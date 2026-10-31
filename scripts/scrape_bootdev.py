#!/usr/bin/env python3
"""
Boot.dev Catalogue Ingestion Pipeline
=====================================
Crawls the public boot.dev catalogue into a resumable SQLite store: every
course, chapter and lesson (readmes, starter code, tests, quiz questions and
answers, CLI checks), learning paths, teachers, pricing, platform activity,
course reviews, blog posts and the sitemap. Then builds data/bootdev.db.

Usage:
    python scripts/scrape_bootdev.py                       # fetch what is missing, then build data/bootdev.db
    python scripts/scrape_bootdev.py --refresh snapshots   # re-fetch enrollments, ratings, pricing, activity
    python scripts/scrape_bootdev.py --status              # show crawl progress and exit

Source: https://www.boot.dev — server-rendered Nuxt pages, no login, no API keys.
robots.txt is honoured. Videos and images are never downloaded.

Interruptions: every page is committed together with the pages it reveals,
in one transaction. Stop it at any time (Ctrl-C, closed laptop, lost
network, crash) and run it again: it carries on where it left off.
"""

import argparse
import asyncio
import json
import logging
import math
import os
import random
import re
import signal
import sqlite3
import sys
import time
import zlib
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib import robotparser

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nuxt import decode, dig, extract_payload  # noqa: E402

# ---------------------------------------------------------------------------
# Paths and constants
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW_DB = DATA / "raw" / "crawl.db"
LOG_FILE = DATA / "raw" / "scrape.log"

SITE = "https://www.boot.dev"
API = "https://api.boot.dev"  # serves the course pages' "load more reviews"
REVIEWS_PAGE = 36  # the most reviews the API returns per request
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Safari/605.1.15"
)

# Catalogue pages first, so lessons are discovered as early as possible.
PRIORITY = {
    "robots": 0, "sitemap": 1, "courses": 2, "pricing": 3, "org_pricing": 3, "gift_pricing": 3, "community": 3, "it_teams": 3,
    "blog": 4, "blog_post": 4, "course": 5, "path": 5, "teacher": 6, "lesson": 7, "reviews": 8,
}
# Pages whose numbers change over time; every fetch is kept as a snapshot.
SNAPSHOT_KINDS = {"courses", "course", "pricing", "org_pricing", "gift_pricing", "community"}
SEEDS = [
    ("/robots.txt", "robots"),
    ("/sitemap.xml", "sitemap"),
    ("/courses", "courses"),
    ("/pricing", "pricing"),
    ("/organizations", "org_pricing"),
    ("/gifts", "gift_pricing"),
    ("/community", "community"),
    ("/for-it-teams", "it_teams"),
    ("/blog", "blog"),
]
REFRESH_GROUPS = {
    "snapshots": {"courses", "course", "pricing", "org_pricing", "gift_pricing", "community"},
    "catalog": {"sitemap", "courses", "course", "path", "teacher", "it_teams", "pricing", "org_pricing", "gift_pricing", "community"},
    "lessons": {"lesson"},
    "blog": {"blog", "blog_post"},
    "reviews": {"reviews"},
    "all": set(PRIORITY),
}

log = logging.getLogger("bootdev")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Store: the crawl queue and raw payloads
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    url           TEXT PRIMARY KEY,
    kind          TEXT NOT NULL,
    priority      INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending',  -- pending | done | failed | gone | blocked
    attempts      INTEGER NOT NULL DEFAULT 0,
    http_status   INTEGER,
    last_error    TEXT,
    discovered_at TEXT NOT NULL,
    fetched_at    TEXT,
    bytes         INTEGER,
    payload       BLOB          -- zlib-compressed raw __NUXT_DATA__ JSON, or the text of non-Nuxt pages
);
CREATE INDEX IF NOT EXISTS pages_queue ON pages (status, priority);
CREATE TABLE IF NOT EXISTS snapshots (
    url        TEXT NOT NULL,
    kind       TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    payload    BLOB NOT NULL,
    PRIMARY KEY (url, fetched_at)
);
CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    outcome     TEXT,
    fetched     INTEGER NOT NULL DEFAULT 0,
    failed      INTEGER NOT NULL DEFAULT 0,
    args        TEXT
);
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA busy_timeout=15000")
        self.db.executescript(SCHEMA)

    def enqueue(self, items) -> int:
        stamp = now_iso()
        before = self.db.total_changes
        self.db.executemany(
            "INSERT OR IGNORE INTO pages (url, kind, priority, discovered_at) VALUES (?, ?, ?, ?)",
            [(u, k, PRIORITY[k], stamp) for u, k in items],
        )
        return self.db.total_changes - before

    def start_run(self, args: str) -> int:
        # Pages that failed in an earlier run get a fresh set of attempts.
        self.db.execute("UPDATE pages SET status = 'pending', attempts = 0 WHERE status IN ('failed', 'blocked')")
        cur = self.db.execute("INSERT INTO runs (started_at, args) VALUES (?, ?)", (now_iso(), args))
        return cur.lastrowid

    def finish_run(self, run_id: int, outcome: str, fetched: int, failed: int):
        self.db.execute(
            "UPDATE runs SET finished_at = ?, outcome = ?, fetched = ?, failed = ? WHERE id = ?",
            (now_iso(), outcome, fetched, failed, run_id),
        )

    def refresh(self, kinds) -> int:
        cur = self.db.execute(
            f"UPDATE pages SET status = 'pending', attempts = 0 WHERE kind IN ({','.join('?' * len(kinds))})",
            sorted(kinds),
        )
        return cur.rowcount

    def pending(self):
        return self.db.execute(
            "SELECT url, kind, attempts FROM pages WHERE status = 'pending' ORDER BY priority, url"
        ).fetchall()

    def save(self, url: str, kind: str, http_status: int, body: bytes, discovered) -> int:
        """Store a fetched page and everything it revealed, atomically."""
        stamp = now_iso()
        blob = zlib.compress(body, 6)
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute(
                "UPDATE pages SET status = 'done', http_status = ?, last_error = NULL, fetched_at = ?, "
                "bytes = ?, payload = ? WHERE url = ?",
                (http_status, stamp, len(body), blob, url),
            )
            if kind in SNAPSHOT_KINDS:
                self.db.execute(
                    "INSERT OR REPLACE INTO snapshots (url, kind, fetched_at, payload) VALUES (?, ?, ?, ?)",
                    (url, kind, stamp, blob),
                )
            added = self.enqueue(discovered)
            self.db.execute("COMMIT")
            return added
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def mark(self, url: str, status: str, error: str, http_status: int | None, attempts: int):
        self.db.execute(
            "UPDATE pages SET status = ?, last_error = ?, http_status = ?, attempts = ?, fetched_at = ? WHERE url = ?",
            (status, error[:500], http_status, attempts, now_iso(), url),
        )

    def close(self):
        """Fold the write-ahead log back in, so the committed file is self-contained."""
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.db.execute("PRAGMA journal_mode=DELETE")
        self.db.close()

    def counts(self) -> dict:
        out: dict = {}
        for kind, status, n in self.db.execute("SELECT kind, status, COUNT(*) FROM pages GROUP BY kind, status"):
            out.setdefault(kind, {})[status] = n
        return out


# ---------------------------------------------------------------------------
# Parsing: validate each page and find the pages it links to
# ---------------------------------------------------------------------------
class PageError(Exception):
    """The page arrived but does not hold the expected data (worth retrying)."""


def inspect_page(url: str, kind: str, body: bytes) -> tuple[bytes, list]:
    """Return the bytes to store and the newly discovered (url, kind) pairs."""
    text = body.decode("utf-8", "replace")
    if kind == "robots":
        return body, []
    if kind == "reviews":
        try:
            page = json.loads(text)
        except json.JSONDecodeError as e:
            raise PageError(f"reviews response is not JSON: {e}") from e
        if not isinstance(page, dict) or not isinstance(page.get("reviews"), list):
            raise PageError("no reviews in response")
        return body, []
    if kind == "sitemap":
        if "<urlset" not in text:
            raise PageError("sitemap has no <urlset>")
        found = []
        for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text):
            path = loc.replace(SITE, "") or "/"
            if path.startswith("/paths/"):
                found.append((path, "path"))
            elif re.fullmatch(r"/teachers/[\w-]+/?", path):
                found.append((path.rstrip("/"), "teacher"))
        return body, found

    raw = extract_payload(text)
    if raw is None:
        raise PageError("no __NUXT_DATA__ payload in page")
    try:
        root = decode(raw)
    except (ValueError, json.JSONDecodeError) as e:
        raise PageError(f"payload does not decode: {e}") from e
    data = (root.get("data") or {}) if isinstance(root, dict) else {}
    found: list = []

    if kind == "courses":
        courses = data.get("coursesOverview")
        if not isinstance(courses, list) or not courses:
            raise PageError("no coursesOverview")
        for c in courses:
            if c.get("slug"):
                found.append((f"/courses/{c['slug']}", "course"))
            if c.get("firstLessonUUID"):
                found.append((f"/lessons/{c['firstLessonUUID']}", "lesson"))
    elif kind == "lesson":
        uuid = url.rsplit("/", 1)[-1]
        lesson = dig(root, "pinia", "courses", "lessons", uuid, "lesson")
        if not isinstance(lesson, dict) or lesson.get("uuid") != uuid:
            raise PageError("lesson data missing from page")
        for progress in (dig(root, "pinia", "courses", "courseProgress") or {}).values():
            for chapter in (progress or {}).get("chapters") or []:
                for l in chapter.get("lessons") or []:
                    if l.get("uuid"):
                        found.append((f"/lessons/{l['uuid']}", "lesson"))
    elif kind == "course":
        slug = url.rsplit("/", 1)[-1]
        if not isinstance(data.get(slug), dict):
            raise PageError("course data missing from page")
    elif kind == "path":
        if not any(isinstance(v, dict) and isinstance(v.get("courses"), list) for v in data.values()):
            raise PageError("path data missing from page")
    elif kind == "teacher":
        if not any(k.startswith("teacher:") for k in data):
            raise PageError("teacher data missing from page")
    elif kind == "pricing":
        if not any(k.startswith("subscriptionPlans") for k in data):
            raise PageError("no subscription plans on page")
    elif kind == "org_pricing":
        if not isinstance(data.get("team-plans"), dict):
            raise PageError("no team plans on page")
    elif kind == "gift_pricing":
        if not isinstance(data.get("giftCodePlans"), dict):
            raise PageError("no gift plans on page")
    elif kind == "community":
        if not isinstance(data.get("leaderboardStats"), dict):
            raise PageError("no platform statistics on page")
    elif kind == "blog_post":
        if not any(k.startswith("blog-post:") for k in data):
            raise PageError("blog post missing from page")
    elif kind == "blog":
        page = int(dict(re.findall(r"[?&](\w+)=(\d+)", url)).get("page", 1))
        listing = data.get(f"blog-posts:{page}")
        if not isinstance(listing, dict) or not isinstance(listing.get("Posts"), list):
            raise PageError("blog listing missing from page")
        if page == 1:
            pages = math.ceil((listing.get("Total") or 0) / max(listing.get("Limit") or 1, 1))
            found += [(f"/blog?page={n}", "blog") for n in range(2, pages + 1)]
    return raw.encode(), found


# ---------------------------------------------------------------------------
# Crawler
# ---------------------------------------------------------------------------
class Crawler:
    def __init__(self, store: Store, rate: float, concurrency: int, max_attempts: int, timeout: float,
                 limit: int | None, give_up_minutes: float):
        self.store = store
        self.min_interval = 1.0 / rate
        self.concurrency = concurrency
        self.max_attempts = max_attempts
        self.timeout = timeout
        self.limit = limit
        self.give_up_seconds = give_up_minutes * 60
        self.stop = asyncio.Event()
        self.outcome = "complete"
        self.next_slot = 0.0
        self.pause_until = 0.0
        self.slot_lock = asyncio.Lock()
        self.sem = asyncio.Semaphore(concurrency)
        self.network_down_since: float | None = None
        self.net_errors = 0
        self.forbidden_streak = 0
        self.robots: dict[str, robotparser.RobotFileParser | None] = {}
        self.fetched = 0
        self.failed = 0
        self.started = time.monotonic()
        self.last_report = 0.0

    # -- pacing -------------------------------------------------------------
    async def sleep(self, seconds: float):
        """Sleep, but wake up early when a stop is requested."""
        if seconds <= 0:
            return
        try:
            await asyncio.wait_for(self.stop.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            pass

    async def throttle(self):
        loop = asyncio.get_running_loop()
        async with self.slot_lock:
            now = loop.time()
            start = max(now, self.next_slot, self.pause_until)
            self.next_slot = start + self.min_interval * random.uniform(0.75, 1.5)
        await self.sleep(start - now)

    def pause(self, seconds: float, why: str):
        until = asyncio.get_running_loop().time() + seconds
        if until > self.pause_until:
            self.pause_until = until
            log.warning("pausing all requests for %.0fs: %s", seconds, why)

    # -- control --------------------------------------------------------------
    def request_stop(self, outcome: str = "interrupted"):
        if self.stop.is_set():
            if outcome == "interrupted":  # a second Ctrl-C
                log.warning("stopping immediately; the database stays consistent")
                os._exit(130)
            return
        self.outcome = outcome
        self.stop.set()
        if outcome == "interrupted":
            log.warning("finishing the requests in flight (press Ctrl-C again to quit at once)")

    @staticmethod
    def absolute(url: str) -> str:
        return url if url.startswith("http") else SITE + url

    def allowed(self, url: str) -> bool:
        full = self.absolute(url)
        rules = self.robots.get(full.split("/", 3)[2])
        return rules is None or rules.can_fetch(USER_AGENT, full)

    # -- fetching -------------------------------------------------------------
    async def fetch(self, session: aiohttp.ClientSession, url: str):
        await self.throttle()
        if self.stop.is_set():
            return None
        async with self.sem:
            async with session.get(self.absolute(url), allow_redirects=True) as resp:
                body = await resp.read()
                return resp.status, body, resp.headers.get("Retry-After")

    async def process(self, session: aiohttp.ClientSession, url: str, kind: str, attempts: int):
        net_errors = 0
        while not self.stop.is_set():
            try:
                result = await self.fetch(session, url)
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                net_errors += 1
                if net_errors >= 10 and self.network_down_since is None:
                    # Other pages load fine, so this one is the problem.
                    return self.give_up(url, f"{type(e).__name__}: {e}", None, attempts + 1)
                await self.network_trouble(e)
                continue
            if result is None:  # stop requested while waiting
                return
            self.network_recovered()
            status, body, retry_after = result

            if status == 200:
                self.forbidden_streak = 0
                try:
                    stored, discovered = inspect_page(url, kind, body)
                except PageError as e:
                    attempts += 1
                    if attempts >= self.max_attempts:
                        return self.give_up(url, f"{e}", status, attempts)
                    await self.sleep(self.backoff(attempts))
                    continue
                added = self.store.save(url, kind, status, stored, discovered)
                self.fetched += 1
                if added:
                    log.info("found %d new pages on %s", added, url)
                self.report()
                if self.limit and self.fetched >= self.limit:
                    self.request_stop("limit reached")
                return

            if status in (404, 410):
                self.store.mark(url, "gone", f"HTTP {status}", status, attempts + 1)
                log.info("gone: %s (HTTP %d)", url, status)
                return
            attempts += 1
            if status == 403:
                self.forbidden_streak += 1
                if self.forbidden_streak >= 5:
                    self.store.mark(url, "blocked", "HTTP 403", status, attempts)
                    log.error("the site keeps refusing requests (HTTP 403); stopping so it is not pushed further")
                    self.request_stop("blocked")
                    return
                self.pause(60 * self.forbidden_streak, "HTTP 403 from the site")
            elif status == 429 or status >= 500:
                wait = self.retry_after(retry_after) or self.backoff(attempts)
                self.pause(wait, f"HTTP {status} on {url}")
            else:
                return self.give_up(url, f"HTTP {status}", status, attempts)
            if attempts >= self.max_attempts:
                return self.give_up(url, f"HTTP {status}", status, attempts)

    def give_up(self, url, error, status, attempts):
        self.store.mark(url, "failed", error, status, attempts)
        self.failed += 1
        log.warning("failed after %d attempts: %s (%s)", attempts, url, error)

    @staticmethod
    def backoff(attempt: int) -> float:
        return min(120.0, 2.0 ** attempt) * random.uniform(0.8, 1.3)

    @staticmethod
    def retry_after(value: str | None) -> float | None:
        try:
            return min(600.0, max(1.0, float(value)))
        except (TypeError, ValueError):
            return None

    async def network_trouble(self, err: BaseException):
        loop = asyncio.get_running_loop()
        self.net_errors += 1
        if self.network_down_since is None:
            self.network_down_since = loop.time()
        down_for = loop.time() - self.network_down_since
        if down_for > self.give_up_seconds:
            log.error("no connection for %.0f minutes; stopping (run again to resume)", down_for / 60)
            self.request_stop("offline")
            return
        if self.net_errors >= 3:
            self.pause(min(300.0, 5.0 * 2 ** min(self.net_errors - 3, 6)), f"network problem: {type(err).__name__} {err}")
        await self.sleep(random.uniform(1, 3))

    def network_recovered(self):
        if self.network_down_since is not None and self.net_errors >= 3:
            log.info("connection is back")
        self.network_down_since = None
        self.net_errors = 0

    def report(self, force: bool = False):
        now = time.monotonic()
        if not force and now - self.last_report < 20:
            return
        self.last_report = now
        counts = self.store.counts()
        done = sum(c.get("done", 0) for c in counts.values())
        total = sum(sum(c.values()) for c in counts.values())
        pending = sum(c.get("pending", 0) for c in counts.values())
        rate = self.fetched / max(now - self.started, 1) * 60
        eta = pending / rate if rate else float("inf")
        log.info("progress: %d/%d pages stored, %d pending, %d failed this run, %.0f pages/min, ~%.0f min left",
                 done, total, pending, self.failed, rate, eta)

    def reconcile(self) -> int:
        """Queue the page of every blog post the sitemap lists.

        Listings only carry metadata, so each post page is fetched for the
        article text. This also covers posts the listings skip: posts sharing
        a date have no stable order, so paging can show one twice and miss another.
        """
        added = 0
        row = self.store.db.execute("SELECT payload FROM pages WHERE kind = 'sitemap' AND status = 'done'").fetchone()
        if row:
            in_sitemap = {u for u in (loc.replace(SITE, "") for loc in re.findall(r"<loc>\s*([^<\s]+)", zlib.decompress(row[0]).decode()))
                          if re.fullmatch(r"/blog/[\w-]+/[\w-]+", u)}
            n = self.store.enqueue((u, "blog_post") for u in sorted(in_sitemap))
            if n:
                log.info("queued %d blog post pages from the sitemap", n)
            added += n
        # A course page shows its latest reviews; queue every page of the rest.
        pages = []
        for url, payload in self.store.db.execute("SELECT url, payload FROM pages WHERE kind = 'course' AND status = 'done'"):
            slug = url.rsplit("/", 1)[-1]
            data = (decode(zlib.decompress(payload).decode()) or {}).get("data") or {}
            total = max((v.get("total") or 0 for k, v in data.items() if k.startswith("course-reviews:") and isinstance(v, dict)), default=0)
            pages += [(f"{API}/v1/static/courses/reviews/{slug}?limit={REVIEWS_PAGE}&offset={o}", "reviews")
                      for o in range(0, total, REVIEWS_PAGE)]
        n = self.store.enqueue(pages)
        if n:
            log.info("queued %d review pages", n)
        return added + n

    async def load_robots(self, session: aiohttp.ClientSession):
        for base in (SITE, API):
            host = base.split("/", 3)[2]
            for _ in range(3):
                try:
                    async with session.get(base + "/robots.txt") as resp:
                        rp = robotparser.RobotFileParser()
                        rp.parse((await resp.text()).splitlines() if resp.status == 200 else [])
                        self.robots[host] = rp
                        break
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                    log.warning("could not read %s/robots.txt yet: %s", base, e)
                    await self.sleep(5)
            else:
                log.warning("%s/robots.txt unavailable", base)

    async def run(self):
        timeout = aiohttp.ClientTimeout(total=self.timeout, connect=20, sock_read=self.timeout)
        headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9", "Accept": "text/html,application/xhtml+xml"}
        connector = aiohttp.TCPConnector(limit=self.concurrency * 2, ttl_dns_cache=300)
        async with aiohttp.ClientSession(headers=headers, timeout=timeout, connector=connector) as session:
            await self.load_robots(session)
            while not self.stop.is_set():
                rows = []
                for url, kind, attempts in self.store.pending():
                    if self.allowed(url):
                        rows.append((url, kind, attempts))
                    else:
                        self.store.mark(url, "gone", "disallowed by robots.txt", None, attempts)
                if not rows:
                    if self.reconcile():
                        continue
                    break
                kinds = Counter(kind for _, kind, _ in rows)
                log.info("fetching %d pages (%s)", len(rows), ", ".join(f"{k}: {n}" for k, n in sorted(kinds.items())))
                await asyncio.gather(*(self.process(session, *row) for row in rows))
        self.report(force=True)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def setup_logging():
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")
    for handler in (logging.StreamHandler(sys.stderr), logging.FileHandler(LOG_FILE)):
        handler.setFormatter(fmt)
        log.addHandler(handler)
    log.setLevel(logging.INFO)


def print_status(store: Store):
    counts = store.counts()
    print(f"{'kind':10s} {'done':>6s} {'pending':>8s} {'failed':>7s} {'gone':>5s}")
    for kind in sorted(counts, key=lambda k: PRIORITY.get(k, 99)):
        c = counts[kind]
        print(f"{kind:10s} {c.get('done', 0):6d} {c.get('pending', 0):8d} {c.get('failed', 0) + c.get('blocked', 0):7d} {c.get('gone', 0):5d}")
    for row in store.db.execute("SELECT started_at, finished_at, outcome, fetched, failed FROM runs ORDER BY id DESC LIMIT 5"):
        print("run:", " | ".join(str(x) for x in row))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rate", type=float, default=2.0, help="maximum requests per second (default 2)")
    ap.add_argument("--concurrency", type=int, default=3, help="requests in flight at once (default 3)")
    ap.add_argument("--max-attempts", type=int, default=6, help="attempts per page before it is marked failed")
    ap.add_argument("--timeout", type=float, default=60, help="seconds per request")
    ap.add_argument("--refresh", choices=sorted(REFRESH_GROUPS), action="append", default=[],
                    help="fetch these pages again even if already stored (repeatable)")
    ap.add_argument("--limit", type=int, help="stop after storing this many pages (for testing)")
    ap.add_argument("--give-up-minutes", type=float, default=60, help="stop after this long without a connection")
    ap.add_argument("--status", action="store_true", help="print crawl progress and exit")
    ap.add_argument("--no-build", action="store_true", help="do not rebuild data/bootdev.db afterwards")
    args = ap.parse_args()

    store = Store(RAW_DB)
    if args.status:
        print_status(store)
        store.close()
        return
    setup_logging()
    store.enqueue(SEEDS)
    for group in args.refresh:
        log.info("refresh %s: %d pages queued again", group, store.refresh(REFRESH_GROUPS[group]))
    run_id = store.start_run(" ".join(sys.argv[1:]))

    crawler = Crawler(store, args.rate, args.concurrency, args.max_attempts, args.timeout, args.limit, args.give_up_minutes)

    async def runner():
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, crawler.request_stop)
        await crawler.run()

    try:
        asyncio.run(runner())
    except BaseException as e:
        crawler.outcome = "interrupted" if isinstance(e, KeyboardInterrupt) else f"crashed: {type(e).__name__}: {e}"
        raise
    finally:
        store.finish_run(run_id, crawler.outcome, crawler.fetched, crawler.failed)
        log.info("run %s: %d pages stored, %d failed", crawler.outcome, crawler.fetched, crawler.failed)
        store.close()

    if not args.no_build:
        from build_database import build
        build(RAW_DB, DATA / "bootdev.db")


if __name__ == "__main__":
    main()
