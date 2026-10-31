# Ingestion: how the Boot.dev catalogue is collected

## Source

Boot.dev is a Nuxt application. Every page is rendered on the server, and the
data it was rendered from is embedded in the HTML as
`<script id="__NUXT_DATA__">`. That payload is a flat JSON array in the
*devalue* format: objects and arrays refer to other entries by index, and
tagged arrays such as `["Reactive", 5]` or `["Set", 3, 4]` wrap values.
`scripts/nuxt.py` rebuilds the value graph (including shared and cyclic
references).

No login, API key or private endpoint is used. Everything collected is what an
anonymous visitor's browser receives. `robots.txt` is checked before every URL;
it currently disallows only `/lesson-difficulty/`, `/try/`, `/onboarding/` and
`/demo/`, none of which are needed.

## What is collected, and how pages are discovered

| Page | Found from | Data used |
|---|---|---|
| `/robots.txt`, `/sitemap.xml` | seeds | crawl rules; every public URL with `lastmod` |
| `/courses` | seed | all courses: enrollments, ratings, hours, level, topics, SEO keywords, FAQs, prerequisites, teacher IDs, release/update dates, chapters |
| `/courses/<slug>` | `/courses` | course detail, teachers, latest 36 reviews and the total review count |
| `api.boot.dev/v1/static/courses/reviews/<slug>?limit=36&offset=N` | each course's review total | every review, 36 per request: the endpoint the course page uses to load more |
| `/lessons/<uuid>` | each course's first lesson, then that page's course outline | lesson content and metadata, and the full outline of its course |
| `/paths/<slug>?tech=…` | sitemap | career paths and their ordered courses |
| `/teachers/<slug>` | sitemap | instructor profiles |
| `/pricing` | seed | individual subscription plans as offered to the visitor's region |
| `/organizations` | seed | team (organization) membership plans |
| `/gifts` | seed | gift membership codes and their prices |
| `/community` | seed | platform counters: lessons completed, XP, AI-tutor chats, solutions peeked and karma *today*; registered students all-time; Discord members |
| `/for-it-teams` | seed | courses promoted to companies |
| `/blog`, `/blog?page=N` | seed, then the total on page 1 | blog post metadata and categories |
| `/blog/<category>/<slug>` | sitemap | every post page, for the full article text |

Paged blog listings are not stable: several posts share a date, so a post can
appear on two pages while another falls between them. The crawler therefore also
fetches the page of every post the sitemap lists, which brings the article text
and guarantees no post is missed.

A course page embeds only its latest 36 reviews and loads the rest on demand
from a public, unauthenticated endpoint. The crawler pages through that endpoint
for every course, so all reviews are collected (the stored count matches each
course's published total). The API host has no robots.txt.

Not collected on purpose: leaderboards (they rank individual users), and videos
and images. Lesson media are recorded as URLs in
`lesson_media` only.

## Storage

Two SQLite files:

- **`data/raw/crawl.db`**: the work queue and the raw source.
  `pages` has one row per URL with its kind, status (`pending`, `done`,
  `failed`, `gone`, `blocked`), attempts, last error, HTTP status and the
  zlib-compressed raw payload. `snapshots` keeps every fetch of pages whose
  numbers change (`/courses`, course pages, `/pricing`, `/organizations`, `/gifts`, `/community`). `runs`
  logs each run and how it ended.
- **`data/bootdev.db`**: clean tables built from the raw store by
  `scripts/build_database.py`. It can be rebuilt offline at any time and never
  modifies the raw store. See [`data/README.md`](../data/README.md) for the
  tables.

## Reliability

- **Atomic progress.** A page's payload, its status and the URLs it reveals are
  committed in one transaction. Whatever stops the process, the store is
  consistent and nothing is half-written.
- **Resume.** A run fetches every page that is not yet `done`. Pages that failed
  in an earlier run get a fresh set of attempts.
- **Retries.** 429 and 5xx responses, and pages that arrive without data, are
  retried with exponential backoff and jitter; `Retry-After` is honoured. 404
  and 410 mark a page as gone. Five 403s in a row stop the crawl rather than
  push against a block.
- **Network outages and sleep.** Connection errors pause all requests (growing
  up to 5 minutes) and do not use up a page's attempts. After 60 minutes
  without a connection the run stops cleanly (`--give-up-minutes`). A single
  URL that keeps failing while others succeed is given up on after 10 tries.
- **Stopping.** Ctrl-C or SIGTERM finishes the requests in flight and exits. A
  second Ctrl-C quits at once, and the database is still consistent.
- **Politeness.** At most about 2 requests per second, 3 in flight, with jitter
  (`--rate`, `--concurrency`).

## How to run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

.venv/bin/python scripts/scrape_bootdev.py            # crawl what is missing, then build data/bootdev.db
.venv/bin/python scripts/scrape_bootdev.py --status   # progress by page type, last runs
.venv/bin/python scripts/build_database.py            # rebuild data/bootdev.db and data/exports/ offline
.venv/bin/python scripts/generate_charts.py           # charts/ and docs/REPORT.md
```

A full crawl is about 3,000 pages and takes roughly half an hour.

### Tracking change over time

```bash
.venv/bin/python scripts/scrape_bootdev.py --refresh snapshots   # enrollments, ratings, reviews, pricing, activity
.venv/bin/python scripts/scrape_bootdev.py --refresh catalog     # also paths, teachers, sitemap
.venv/bin/python scripts/scrape_bootdev.py --refresh lessons     # re-fetch every lesson
.venv/bin/python scripts/scrape_bootdev.py --refresh all
```

Each refresh adds rows to `course_snapshots`, `review_totals`, `pricing_plans`
and `platform_stats`, so repeated runs build a time series.
