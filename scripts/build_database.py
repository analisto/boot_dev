#!/usr/bin/env python3
"""
Build data/bootdev.db from the raw crawl
========================================
Turns the page payloads stored in data/raw/crawl.db into clean, queryable
tables, and writes small CSV extracts to data/exports/. Needs no network
and can be re-run at any time; the raw store is only read.

Every entity table keeps the original object in a raw_json column, so no
field is lost even where it is not broken out into its own column.

Usage:
    python scripts/build_database.py
"""

import csv
import hashlib
import json
import os
import re
import sqlite3
import sys
import zlib
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nuxt import decode, dig  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW_DB = DATA / "raw" / "crawl.db"
OUT_DB = DATA / "bootdev.db"
EXPORTS = DATA / "exports"

SCHEMA = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE courses (
    uuid TEXT PRIMARY KEY, slug TEXT, title TEXT, generic_title TEXT, type TEXT, language TEXT,
    technology TEXT, skill_level TEXT, status TEXT, num_lessons INTEGER, num_chapters INTEGER,
    estimated_hours REAL, completion_xp INTEGER, num_enrolled INTEGER, rating_avg REAL, rating_count INTEGER,
    reviews_total INTEGER, released_at TEXT, last_updated TEXT, last_major_update_at TEXT, is_demoable INTEGER,
    featured_for_teams INTEGER, first_lesson_uuid TEXT, certificate_title TEXT, short_description TEXT,
    meta_description TEXT, description TEXT, thumbnail_url TEXT, slug_aliases TEXT, alternatives TEXT,
    raw_json TEXT
);
CREATE TABLE course_topics (course_uuid TEXT, position INTEGER, topic TEXT);
CREATE TABLE course_keywords (course_uuid TEXT, position INTEGER, keyword TEXT);
CREATE TABLE course_technologies (course_uuid TEXT, technology TEXT, source TEXT);
CREATE TABLE course_prerequisites (course_uuid TEXT, prerequisite_uuid TEXT);
CREATE TABLE course_teachers (course_uuid TEXT, teacher_uuid TEXT);
CREATE TABLE course_faqs (course_uuid TEXT, position INTEGER, question TEXT, answer TEXT);
CREATE TABLE course_snapshots (
    observed_at TEXT, course_uuid TEXT, num_enrolled INTEGER, rating_avg REAL, rating_count INTEGER,
    num_lessons INTEGER, estimated_hours REAL, last_updated TEXT, PRIMARY KEY (observed_at, course_uuid)
);

CREATE TABLE chapters (
    uuid TEXT PRIMARY KEY, course_uuid TEXT, position INTEGER, slug TEXT, title TEXT, description TEXT,
    num_lessons INTEGER, raw_json TEXT
);
CREATE TABLE chapter_topics (chapter_uuid TEXT, position INTEGER, topic TEXT);

CREATE TABLE lessons (
    uuid TEXT PRIMARY KEY, course_uuid TEXT, chapter_uuid TEXT, course_slug TEXT, chapter_title TEXT,
    position_in_chapter INTEGER, position_in_course INTEGER, slug TEXT, title TEXT, type TEXT, kind TEXT,
    is_required INTEGER, is_free INTEGER, difficulty INTEGER, prog_lang TEXT, generate_challenge INTEGER,
    created_at TEXT, last_mod TEXT, code_last_mod TEXT, canonical_url TEXT,
    readme_chars INTEGER, readme_words INTEGER, readme_code_blocks INTEGER, readme_images INTEGER,
    readme_videos INTEGER, readme_links INTEGER,
    visible_files INTEGER, hidden_files INTEGER, code_lines INTEGER, test_files INTEGER, test_lines INTEGER,
    editable_lines INTEGER, readonly_lines INTEGER,
    expected_output_lines INTEGER, quiz_questions INTEGER, quiz_options INTEGER,
    check_steps INTEGER, check_http_steps INTEGER, check_command_steps INTEGER, check_assertions INTEGER,
    fetched_at TEXT
);
CREATE TABLE lesson_topics (lesson_uuid TEXT, position INTEGER, topic TEXT);
CREATE TABLE lesson_content (lesson_uuid TEXT PRIMARY KEY, readme TEXT, expected_output TEXT, raw_json TEXT);
CREATE TABLE lesson_files (
    lesson_uuid TEXT, position INTEGER, name TEXT, is_hidden INTEGER, is_readonly INTEGER, is_test INTEGER,
    lines INTEGER, content TEXT
);
CREATE TABLE quiz_questions (
    lesson_uuid TEXT, position INTEGER, question TEXT, answers_json TEXT, num_answers INTEGER,
    correct_answer TEXT, correct_index INTEGER
);
CREATE TABLE check_steps (
    lesson_uuid TEXT, position INTEGER, step_type TEXT, description TEXT, action TEXT, assertions INTEGER,
    tests_json TEXT, raw_json TEXT
);
CREATE TABLE lesson_media (lesson_uuid TEXT, kind TEXT, url TEXT);
CREATE TABLE sql_schemas (lesson_uuid TEXT, table_name TEXT, columns_json TEXT, is_default INTEGER);
CREATE TABLE interview_prompts (lesson_uuid TEXT PRIMARY KEY, student_prompt TEXT, acceptance_criteria TEXT);
CREATE TABLE shell_environments (
    lesson_uuid TEXT PRIMARY KEY, cwd TEXT, starter_files_root TEXT, init_commands_json TEXT, starter_dirs_json TEXT,
    tools_json TEXT, raw_json TEXT
);

CREATE TABLE paths (
    uuid TEXT PRIMARY KEY, slug TEXT, url TEXT, title TEXT, curriculum_title TEXT, short_description TEXT,
    meta_description TEXT, description TEXT, estimated_months REAL, last_updated TEXT, num_courses INTEGER,
    teaches_json TEXT, differentiating_technologies_json TEXT, alternatives_json TEXT, raw_json TEXT
);
CREATE TABLE path_courses (path_uuid TEXT, position INTEGER, course_uuid TEXT, course_slug TEXT);

CREATE TABLE teachers (
    uuid TEXT PRIMARY KEY, slug TEXT, name TEXT, first_name TEXT, last_name TEXT, subtitle TEXT, bio TEXT,
    raw_json TEXT
);
CREATE TABLE teacher_courses (teacher_uuid TEXT, course_uuid TEXT, PRIMARY KEY (teacher_uuid, course_uuid));

CREATE TABLE pricing_plans (
    observed_at TEXT, audience TEXT, product_id TEXT, product_name TEXT, price_kind TEXT, price_id TEXT, interval TEXT,
    interval_count INTEGER, currency TEXT, amount REAL, amount_per_month REAL, tier INTEGER,
    tier_discount REAL, raw_json TEXT
);
-- Counters the site labels "today" (since its day started) plus two all-time totals.
CREATE TABLE platform_stats (
    observed_at TEXT PRIMARY KEY, registered_students_alltime INTEGER, lessons_completed_today INTEGER,
    xp_earned_today INTEGER, ai_tutor_chats_today INTEGER, solutions_peeked_today INTEGER,
    karma_earned_today INTEGER, discord_members INTEGER, raw_json TEXT
);

CREATE TABLE reviews (
    review_id TEXT PRIMARY KEY, course_uuid TEXT, course_title TEXT, rating INTEGER, created_at TEXT,
    country TEXT, review TEXT
);
CREATE TABLE review_totals (observed_at TEXT, course_uuid TEXT, reviews_total INTEGER, sampled INTEGER,
                            PRIMARY KEY (observed_at, course_uuid));

CREATE TABLE blog_categories (slug TEXT PRIMARY KEY, title TEXT, description TEXT, is_hidden INTEGER);
CREATE TABLE blog_posts (
    uuid TEXT PRIMARY KEY, slug TEXT, category TEXT, title TEXT, date TEXT, author_key TEXT, author_name TEXT,
    description TEXT, has_toc INTEGER, faq_items INTEGER, faq_json TEXT, body_markdown TEXT, body_words INTEGER,
    related_posts_json TEXT, raw_json TEXT
);
CREATE TABLE sitemap_urls (url TEXT PRIMARY KEY, section TEXT, lastmod TEXT);
CREATE TABLE teams_featured_courses (position INTEGER, course_slug TEXT);
CREATE TABLE crawl_pages (url TEXT PRIMARY KEY, kind TEXT, status TEXT, http_status INTEGER, fetched_at TEXT,
                          bytes INTEGER, attempts INTEGER, last_error TEXT);
"""

INDEXES = """
CREATE INDEX lessons_course ON lessons (course_uuid, position_in_course);
CREATE INDEX lesson_files_lesson ON lesson_files (lesson_uuid);
CREATE INDEX quiz_lesson ON quiz_questions (lesson_uuid);
CREATE INDEX steps_lesson ON check_steps (lesson_uuid);
CREATE INDEX topics_lesson ON lesson_topics (lesson_uuid);
CREATE INDEX reviews_course ON reviews (course_uuid);
CREATE INDEX chapters_course ON chapters (course_uuid, position);
"""

KINDS = {
    "type_code": "code_output", "type_code_tests": "code_tests", "type_code_sql": "code_sql", "type_choice": "quiz",
    "type_cli": "cli", "type_github_checks": "github", "type_shell": "shell", "type_text_input": "text_input",
    "type_interview_chat": "interview",
}
VIDEO = re.compile(r"\.(mp4|m4v|mov|webm|mkv)(\?|#|$)|youtube\.com/|youtu\.be/|vimeo\.com/", re.I)


def j(v) -> str | None:
    return None if v is None else json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def as_int(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def as_bool(v):
    return None if v is None else int(bool(v))


def rating_or_none(rating: dict):
    """A course nobody has rated yet reports an average of 0; that is no rating, not a bad one."""
    return rating.get("average") if as_int(rating.get("totalCount")) else None


def lines(text: str | None) -> int:
    return len(text.splitlines()) if text else 0


# ---------------------------------------------------------------------------
# Reading the raw store
# ---------------------------------------------------------------------------
def raw_pages(raw: sqlite3.Connection):
    for url, kind, fetched_at, payload in raw.execute(
        "SELECT url, kind, fetched_at, payload FROM pages WHERE status = 'done' AND payload IS NOT NULL ORDER BY priority, url"
    ):
        yield url, kind, fetched_at, zlib.decompress(payload).decode("utf-8", "replace")


def snapshots(raw: sqlite3.Connection, kind: str):
    for url, fetched_at, payload in raw.execute(
        "SELECT url, fetched_at, payload FROM snapshots WHERE kind = ? ORDER BY fetched_at", (kind,)
    ):
        yield url, fetched_at, zlib.decompress(payload).decode("utf-8", "replace")


def nuxt_data(text: str):
    root = decode(text)
    return root, (root.get("data") or {}) if isinstance(root, dict) else {}


# ---------------------------------------------------------------------------
# Readme metrics and media references
# ---------------------------------------------------------------------------
MD_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)")
HTML_SRC = re.compile(r"<(?:img|video|source|iframe)[^>]*?\ssrc=[\"']([^\"']+)[\"']", re.I)
MD_LINK = re.compile(r"(?<!!)\[[^\]]+\]\(\s*<?(https?://[^)\s>]+|/[^)\s>]*)")


def readme_metrics(text: str):
    media = []
    for url in MD_IMAGE.findall(text) + HTML_SRC.findall(text):
        media.append(("video" if VIDEO.search(url) else "image", url))
    for url in re.findall(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[\w-]+", text):
        media.append(("video", url))
    seen, unique = set(), []
    for m in media:
        if m not in seen:
            seen.add(m)
            unique.append(m)
    return {
        "readme_chars": len(text),
        "readme_words": len(re.findall(r"[\w'-]+", text)),
        "readme_code_blocks": len(re.findall(r"(?m)^\s*(```|~~~)", text)) // 2,
        "readme_images": sum(1 for k, _ in unique if k == "image"),
        "readme_videos": sum(1 for k, _ in unique if k == "video"),
        "readme_links": len(MD_LINK.findall(text)),
    }, unique


# ---------------------------------------------------------------------------
# Country from a free-text location, so reviews keep geography but no address
# ---------------------------------------------------------------------------
COUNTRIES = """Afghanistan Albania Algeria Andorra Angola Argentina Armenia Australia Austria Azerbaijan Bahamas Bahrain
Bangladesh Barbados Belarus Belgium Belize Benin Bhutan Bolivia Bosnia Botswana Brazil Brunei Bulgaria Burundi Cambodia
Cameroon Canada Chad Chile China Colombia Congo Croatia Cuba Cyprus Czechia Denmark Djibouti Dominica Ecuador Egypt
Estonia Eswatini Ethiopia Fiji Finland France Gabon Gambia Georgia Germany Ghana Greece Grenada Guatemala Guinea Guyana
Haiti Honduras Hungary Iceland India Indonesia Iran Iraq Ireland Israel Italy Jamaica Japan Jordan Kazakhstan Kenya
Kosovo Kuwait Kyrgyzstan Laos Latvia Lebanon Lesotho Liberia Libya Liechtenstein Lithuania Luxembourg Madagascar Malawi
Malaysia Maldives Mali Malta Mauritania Mauritius Mexico Moldova Monaco Mongolia Montenegro Morocco Mozambique Myanmar
Namibia Nepal Netherlands Nicaragua Niger Nigeria Norway Oman Pakistan Palestine Panama Paraguay Peru Philippines Poland
Portugal Qatar Romania Russia Rwanda Samoa Senegal Serbia Seychelles Singapore Slovakia Slovenia Somalia Spain Sudan
Suriname Sweden Switzerland Syria Taiwan Tajikistan Tanzania Thailand Togo Tonga Tunisia Turkey Turkmenistan Uganda
Ukraine Uruguay Uzbekistan Vanuatu Venezuela Vietnam Yemen Zambia Zimbabwe""".split()
MULTIWORD = ["South Africa", "South Korea", "North Korea", "New Zealand", "Saudi Arabia", "Sri Lanka", "Costa Rica",
             "Puerto Rico", "Dominican Republic", "El Salvador", "Hong Kong", "Ivory Coast", "North Macedonia",
             "Papua New Guinea", "Sierra Leone", "Trinidad and Tobago", "United Arab Emirates", "United Kingdom",
             "United States", "Czech Republic", "Burkina Faso", "Cape Verde", "Equatorial Guinea", "San Marino"]
ALIASES = {
    "usa": "United States", "us": "United States", "u.s.": "United States", "u.s.a.": "United States",
    "united states of america": "United States", "america": "United States", "uk": "United Kingdom",
    "u.k.": "United Kingdom", "england": "United Kingdom", "scotland": "United Kingdom", "wales": "United Kingdom",
    "northern ireland": "United Kingdom", "great britain": "United Kingdom", "britain": "United Kingdom",
    "deutschland": "Germany", "brasil": "Brazil", "méxico": "Mexico", "españa": "Spain", "türkiye": "Turkey",
    "turkiye": "Turkey", "czech republic": "Czechia", "uae": "United Arab Emirates", "korea": "South Korea",
    "holland": "Netherlands", "the netherlands": "Netherlands", "russian federation": "Russia",
    "viet nam": "Vietnam", "côte d'ivoire": "Ivory Coast", "bosnia and herzegovina": "Bosnia",
}
US_STATES = """AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH
OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC""".split()
US_STATE_NAMES = """alabama alaska arizona arkansas california colorado connecticut delaware florida hawaii idaho
illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri
montana nebraska nevada ohio oklahoma oregon pennsylvania tennessee texas utah vermont virginia wisconsin wyoming""".split() + [
    "new hampshire", "new jersey", "new mexico", "new york", "north carolina", "north dakota", "rhode island",
    "south carolina", "south dakota", "west virginia", "washington", "district of columbia"]
CA_PROVINCES = ["ontario", "quebec", "québec", "british columbia", "alberta", "manitoba", "saskatchewan", "nova scotia",
                "new brunswick", "newfoundland", "prince edward island", "on", "qc", "bc", "ab", "mb", "sk", "ns"]
COUNTRY_INDEX = {c.lower(): c for c in COUNTRIES + MULTIWORD}


def country_of(location: str | None) -> str | None:
    if not location or not location.strip():
        return None
    parts = [p.strip() for p in re.split(r"[,/|·-]", location) if p.strip()]
    for part in reversed(parts):
        low = part.lower().strip(". ")
        if low in ALIASES:
            return ALIASES[low]
        if low in COUNTRY_INDEX:
            return COUNTRY_INDEX[low]
        if part.strip() in US_STATES or low in US_STATE_NAMES:
            return "United States"
        if low in CA_PROVINCES:
            return "Canada"
    low = location.lower()
    for name, country in sorted(COUNTRY_INDEX.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(name)}\b", low):
            return country
    return "Other/unknown"


# ---------------------------------------------------------------------------
# Builders, one per page kind
# ---------------------------------------------------------------------------
class Builder:
    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.courses: dict[str, dict] = {}
        self.course_by_slug: dict[str, str] = {}
        self.chapter_meta: dict[str, dict] = {}
        self.outlines: dict[str, list] = {}
        self.lessons: dict[str, tuple] = {}
        self.teams_slugs: list[str] = []
        self.teachers: dict[str, dict] = {}
        self.teacher_courses: set[tuple[str, str]] = set()
        self.reviews_total: dict[str, int] = {}
        self.blog: dict[str, dict] = {}
        self.counts = defaultdict(int)

    def insert(self, table: str, row: dict):
        cols = ", ".join(row)
        self.db.execute(f"INSERT OR REPLACE INTO {table} ({cols}) VALUES ({', '.join('?' * len(row))})", list(row.values()))
        self.counts[table] += 1

    # -- catalogue ------------------------------------------------------------
    def add_course(self, c: dict):
        uuid = c.get("uuid")
        if not uuid:
            return
        merged = {**self.courses.get(uuid, {}), **{k: v for k, v in c.items() if v is not None}}
        self.courses[uuid] = merged
        if merged.get("slug"):
            self.course_by_slug[merged["slug"]] = uuid
        for ch in merged.get("chapters") or []:
            if isinstance(ch, dict) and ch.get("uuid"):
                self.chapter_meta[ch["uuid"]] = {**ch, "courseUUID": uuid}

    def courses_page(self, data: dict):
        for c in data.get("coursesOverview") or []:
            self.add_course(c)

    def course_page(self, url: str, fetched_at: str, data: dict):
        slug = url.rsplit("/", 1)[-1]
        detail = data.get(slug) or {}
        course = detail.get("course") or {}
        self.add_course(course)
        uuid = course.get("uuid") or self.course_by_slug.get(slug)
        for t in detail.get("teachers") or []:
            if isinstance(t, dict) and t.get("uuid"):
                self.teachers.setdefault(t["uuid"], {}).update({k: v for k, v in t.items() if v is not None})
                if uuid:
                    self.teacher_courses.add((t["uuid"], uuid))
        for key, value in data.items():
            if key.startswith("course-reviews:") and isinstance(value, dict) and uuid:
                self.reviews_total[uuid] = as_int(value.get("total")) or 0
                for r in value.get("reviews") or []:
                    self.add_review(uuid, r)

    def add_review(self, course_uuid: str, r: dict):
        rid = r.get("uuid") or f"{r.get('handle')}|{r.get('createdAt')}|{course_uuid}"
        self.insert("reviews", {
            # Names, handles, photos and exact locations are left out on purpose.
            "review_id": hashlib.sha256(rid.encode()).hexdigest()[:16],
            "course_uuid": course_uuid,
            "course_title": r.get("courseTitle"),
            "rating": as_int(r.get("rating")),
            "created_at": r.get("createdAt"),
            "country": country_of(r.get("location")),
            "review": r.get("publicReview"),
        })

    def path_page(self, url: str, data: dict):
        for key, p in data.items():
            if not (isinstance(p, dict) and isinstance(p.get("courses"), list)):
                continue
            for c in p["courses"]:
                if isinstance(c, dict):
                    self.add_course(c)
            self.insert("paths", {
                "uuid": p.get("uuid"), "slug": p.get("slug"), "url": url, "title": p.get("title"),
                "curriculum_title": p.get("curriculumTitle"), "short_description": p.get("shortDescription"),
                "meta_description": p.get("metaDescription"), "description": p.get("description"),
                "estimated_months": p.get("estimatedCompletionTimeMonths"), "last_updated": p.get("lastUpdated"),
                "num_courses": len(p["courses"]), "teaches_json": j(p.get("teaches")),
                "differentiating_technologies_json": j(p.get("differentiatingTechnologies")),
                "alternatives_json": j(p.get("alternatives")),
                "raw_json": j({k: v for k, v in p.items() if k != "courses"} | {"courseUUIDs": [c.get("uuid") for c in p["courses"] if isinstance(c, dict)]}),
            })
            for i, c in enumerate(p["courses"], 1):
                if isinstance(c, dict):
                    self.insert("path_courses", {"path_uuid": p.get("uuid"), "position": i, "course_uuid": c.get("uuid"), "course_slug": c.get("slug")})

    def teacher_page(self, data: dict):
        for key, value in data.items():
            if key.startswith("teacher:") and isinstance(value, dict):
                t = value.get("teacher") if isinstance(value.get("teacher"), dict) else value
                if t.get("uuid"):
                    self.teachers.setdefault(t["uuid"], {}).update({k: v for k, v in t.items() if v is not None})
                    for c in value.get("courses") or []:
                        cu = c.get("uuid") if isinstance(c, dict) else c
                        if isinstance(cu, str):
                            self.teacher_courses.add((t["uuid"], cu))
            elif key == "courses-overview" and isinstance(value, list):
                for c in value:
                    if isinstance(c, dict):
                        self.add_course(c)

    def teams_page(self, root, data: dict):
        slugs = [k for k, v in data.items() if isinstance(v, dict) and isinstance(v.get("course"), dict)]
        self.teams_slugs = slugs
        for i, slug in enumerate(slugs, 1):
            self.insert("teams_featured_courses", {"position": i, "course_slug": slug})
            self.add_course(data[slug]["course"])

    # -- lessons --------------------------------------------------------------
    def lesson_page(self, url: str, fetched_at: str, root):
        uuid = url.rsplit("/", 1)[-1]
        lesson = dig(root, "pinia", "courses", "lessons", uuid, "lesson")
        if not isinstance(lesson, dict):
            return
        self.lessons[uuid] = (lesson, fetched_at)
        for course_uuid, progress in (dig(root, "pinia", "courses", "courseProgress") or {}).items():
            chapters = (progress or {}).get("chapters") or []
            if sum(len(c.get("lessons") or []) for c in chapters) >= sum(len(c.get("lessons") or []) for c in self.outlines.get(course_uuid, [])):
                self.outlines[course_uuid] = chapters

    def write_lessons(self):
        position: dict[str, tuple] = {}
        for course_uuid, chapters in self.outlines.items():
            n = 0
            for ci, ch in enumerate(chapters, 1):
                meta = self.chapter_meta.get(ch.get("uuid"), {})
                self.insert("chapters", {
                    "uuid": ch.get("uuid"), "course_uuid": course_uuid, "position": ci,
                    "slug": meta.get("slug"), "title": ch.get("title") or meta.get("title"),
                    "description": meta.get("description"), "num_lessons": len(ch.get("lessons") or []),
                    "raw_json": j({**{k: v for k, v in meta.items() if k != "lessons"}, "lessons": ch.get("lessons")}),
                })
                for ti, topic in enumerate(meta.get("topics") or [], 1):
                    self.insert("chapter_topics", {"chapter_uuid": ch.get("uuid"), "position": ti, "topic": topic})
                for li, l in enumerate(ch.get("lessons") or [], 1):
                    n += 1
                    position[l.get("uuid")] = (course_uuid, ch.get("uuid"), li, n, l.get("isRequired"))

        for uuid, (l, fetched_at) in self.lessons.items():
            course_uuid, chapter_uuid, in_chapter, in_course, required = position.get(uuid, (l.get("courseUUID"), l.get("chapterUUID"), None, None, None))
            data_key = next((k for k, v in l.items() if k.startswith("lessonData") and isinstance(v, dict)), None)
            data = l.get(data_key) or {}
            readme = data.get("readme") or ""
            metrics, media = readme_metrics(readme)
            row = {
                "uuid": uuid, "course_uuid": course_uuid, "chapter_uuid": chapter_uuid,
                "course_slug": l.get("courseSlug"), "chapter_title": l.get("chapterTitle"),
                "position_in_chapter": in_chapter, "position_in_course": in_course,
                "slug": l.get("slug"), "title": l.get("title"), "type": l.get("type"),
                "kind": KINDS.get(l.get("type"), (l.get("type") or "unknown").removeprefix("type_")),
                "is_required": as_bool(required), "is_free": as_bool(l.get("isFree")),
                "difficulty": as_int(l.get("absoluteDifficulty")), "prog_lang": data.get("progLang"),
                "generate_challenge": as_bool(l.get("generateChallenge")), "created_at": l.get("createdAt"),
                "last_mod": l.get("lastMod"), "code_last_mod": l.get("codeLastMod"),
                "canonical_url": l.get("canonicalURL"), **metrics, "fetched_at": fetched_at,
            }
            self.lesson_files(uuid, data, row)
            self.quiz(uuid, data, row)
            self.steps(uuid, data, row)
            self.extras(uuid, data)
            row["expected_output_lines"] = lines(data.get("codeExpectedOutput"))
            self.insert("lessons", row)
            self.insert("lesson_content", {"lesson_uuid": uuid, "readme": readme,
                                           "expected_output": data.get("codeExpectedOutput"), "raw_json": j(l)})
            for ti, topic in enumerate(l.get("topics") or [], 1):
                self.insert("lesson_topics", {"lesson_uuid": uuid, "position": ti, "topic": topic})
            for kind, url in media:
                self.insert("lesson_media", {"lesson_uuid": uuid, "kind": kind, "url": url})

    def lesson_files(self, uuid: str, data: dict, row: dict):
        files = data.get("starterFiles") or []
        row.update(visible_files=0, hidden_files=0, code_lines=0, test_files=0, test_lines=0, editable_lines=0, readonly_lines=0)
        for i, f in enumerate(files, 1):
            content = f.get("content") or ""
            name = f.get("name") or ""
            is_test = bool(re.search(r"(^|[_./-])test|spec\.", name, re.I))
            if f.get("isHidden"):
                row["hidden_files"] += 1
            else:
                row["visible_files"] += 1
                # Editable files are where the learner writes code; read-only ones are provided (tests, harness, schema).
                row["readonly_lines" if f.get("isReadonly") else "editable_lines"] += lines(content)
                if is_test:
                    row["test_files"] += 1
                    row["test_lines"] += lines(content)
                else:
                    row["code_lines"] += lines(content)
            self.insert("lesson_files", {"lesson_uuid": uuid, "position": i, "name": name,
                                         "is_hidden": as_bool(f.get("isHidden")), "is_readonly": as_bool(f.get("isReadonly")),
                                         "is_test": int(is_test), "lines": lines(content), "content": content})

    def quiz(self, uuid: str, data: dict, row: dict):
        questions = data.get("questions") or []
        row["quiz_questions"] = len(questions)
        row["quiz_options"] = sum(len(q.get("answers") or []) for q in questions)
        for i, q in enumerate(questions, 1):
            answers = q.get("answers") or []
            correct = q.get("answer")
            self.insert("quiz_questions", {
                "lesson_uuid": uuid, "position": i, "question": q.get("question"), "answers_json": j(answers),
                "num_answers": len(answers), "correct_answer": correct,
                "correct_index": answers.index(correct) if correct in answers else None,
            })

    def steps(self, uuid: str, data: dict, row: dict):
        steps = []
        if isinstance(data.get("cliData"), dict):
            for s in data["cliData"].get("steps") or []:
                if isinstance(s.get("cliCommand"), dict):
                    steps.append(("command", s.get("description"), s["cliCommand"].get("command"), s["cliCommand"].get("tests"), s))
                elif isinstance(s.get("httpRequest"), dict):
                    req = s["httpRequest"].get("request") or {}
                    steps.append(("http", s.get("description"), f"{req.get('method', '')} {req.get('fullURL', '')}".strip(), s["httpRequest"].get("tests"), s))
                else:
                    steps.append(("other", s.get("description"), None, None, s))
        if isinstance(data.get("gitHubChecks"), dict):
            for s in data["gitHubChecks"].get("steps") or []:
                steps.append(("github", s.get("description"), s.get("stepType"), None, s))
        if isinstance(data.get("shellData"), dict):
            for c in data["shellData"].get("checks") or []:
                match = c.get("matchCommand") if isinstance(c.get("matchCommand"), dict) else None
                if match and match.get("lastContains"):
                    steps.append(("shell", "last command contains", " ".join(match["lastContains"]),
                                  [{"lastContains": match["lastContains"]}], c))
                elif c.get("runCommand"):
                    steps.append(("shell", "command is run and checked", c["runCommand"], [{"runCommand": c["runCommand"]}], c))
                else:
                    steps.append(("shell", None, None, None, c))
        row["check_steps"] = len(steps)
        row["check_http_steps"] = sum(1 for s in steps if s[0] == "http")
        row["check_command_steps"] = sum(1 for s in steps if s[0] == "command")
        row["check_assertions"] = 0
        for i, (kind, desc, action, tests, raw) in enumerate(steps, 1):
            asserts = sum(1 for t in tests or [] for v in (t or {}).values() if v not in (None, [], {}))
            row["check_assertions"] += asserts
            self.insert("check_steps", {"lesson_uuid": uuid, "position": i, "step_type": kind, "description": desc,
                                        "action": action, "assertions": asserts, "tests_json": j(tests), "raw_json": j(raw)})

    def extras(self, uuid: str, data: dict):
        """Type-specific data of SQL, interview and shell lessons."""
        schema = data.get("editorSchema") or {}
        for table, columns in (schema.get("schema") or {}).items():
            self.insert("sql_schemas", {"lesson_uuid": uuid, "table_name": table, "columns_json": j(columns),
                                        "is_default": int(table == schema.get("defaultTable"))})
        if "studentPrompt" in data:
            self.insert("interview_prompts", {"lesson_uuid": uuid, "student_prompt": data.get("studentPrompt"),
                                              "acceptance_criteria": data.get("acceptanceCriteria")})
        shell = data.get("shellData")
        if isinstance(shell, dict):
            self.insert("shell_environments", {
                "lesson_uuid": uuid, "cwd": shell.get("cwd"), "starter_files_root": shell.get("starterFilesRoot"),
                "init_commands_json": j(shell.get("initCommands")), "starter_dirs_json": j(shell.get("starterDirs")),
                "tools_json": j(shell.get("tools")), "raw_json": j(shell),
            })
            for i, f in enumerate(shell.get("starterFiles") or [], 1):
                if isinstance(f, dict):
                    content = f.get("content") or ""
                    self.insert("lesson_files", {"lesson_uuid": uuid, "position": 1000 + i, "name": f.get("name") or f.get("path"),
                                                 "is_hidden": as_bool(f.get("isHidden")), "is_readonly": as_bool(f.get("isReadonly")),
                                                 "is_test": 0, "lines": lines(content), "content": content})

    # -- business data ----------------------------------------------------------
    def pricing(self, observed_at: str, data: dict):
        for key, value in data.items():
            if not (key.startswith("subscriptionPlans") or key in ("team-plans", "giftCodePlans")):
                continue
            audience = {"team-plans": "team", "giftCodePlans": "gift"}.get(key, "individual")
            for group in value if isinstance(value, list) else [value]:
                for plan in (group or {}).get("plans") or []:
                    for kind, prices in (("offered", plan.get("prices")), ("full", plan.get("fullPrices"))):
                        for p in prices or []:
                            amount = (p.get("unitAmount") or 0) / 100
                            per_month = (p.get("unitAmountPerMonth") or 0) / 100 or (
                                amount / 12 if p.get("interval") == "year" else amount if p.get("interval") == "month" else None)
                            self.insert("pricing_plans", {
                                "observed_at": observed_at, "audience": audience, "product_id": plan.get("id"), "product_name": plan.get("name"),
                                "price_kind": kind, "price_id": p.get("id"), "interval": p.get("interval"),
                                "interval_count": as_int(p.get("intervalCount")), "currency": (p.get("currencyCode") or "").upper(),
                                "amount": amount, "amount_per_month": per_month, "tier": as_int(p.get("tier")),
                                "tier_discount": p.get("tierDiscount"), "raw_json": j(p),
                            })

    def platform(self, observed_at: str, data: dict):
        s = data.get("leaderboardStats") or {}
        self.insert("platform_stats", {
            "observed_at": observed_at, "registered_students_alltime": as_int(s.get("registeredUsersAlltime")),
            "lessons_completed_today": as_int(s.get("lessonCompletions")), "xp_earned_today": as_int(s.get("xpEarned")),
            "ai_tutor_chats_today": as_int(s.get("bootsChats")), "solutions_peeked_today": as_int(s.get("solutionsPeeked")),
            "karma_earned_today": as_int(s.get("karmaEarned")), "discord_members": as_int(s.get("numSyncedDiscord")),
            "raw_json": j(s),
        })

    def blog_page(self, url: str, data: dict):
        for cat in data.get("blog-categories") or []:
            self.insert("blog_categories", {"slug": cat.get("Slug"), "title": cat.get("Title"),
                                            "description": cat.get("Description"), "is_hidden": as_bool(cat.get("IsHidden"))})
        # A post appears in a listing (metadata) and on its own page (with the article);
        # merge both so neither overwrites the other.
        for key, value in data.items():
            if key.startswith("blog-post:") and isinstance(value, dict):
                posts = [value]
            elif key.startswith("blog-posts:") and isinstance(value, dict):
                posts = value.get("Posts") or []
            else:
                continue
            for p in posts:
                if p.get("UUID"):
                    self.blog.setdefault(p["UUID"], {}).update({k: v for k, v in p.items() if v is not None})

    def write_blog(self):
        for uuid, p in self.blog.items():
            author = p.get("AuthorMetadata") or {}
            body = p.get("BodyMarkdown")
            self.insert("blog_posts", {
                "uuid": uuid, "slug": p.get("Slug"), "category": p.get("CategorySlug"), "title": p.get("Title"),
                "date": p.get("Date"), "author_key": p.get("Author"), "author_name": author.get("Name"),
                "description": p.get("Description"), "has_toc": as_bool(p.get("TOC")),
                "faq_items": len(p["FAQ"]) if isinstance(p.get("FAQ"), list) else 0, "faq_json": j(p.get("FAQ")),
                "body_markdown": body, "body_words": len(re.findall(r"[\w'-]+", body)) if body else None,
                "related_posts_json": j(p.get("RelatedPosts")),
                "raw_json": j({k: v for k, v in p.items() if k != "BodyMarkdown"}),
            })

    def sitemap(self, text: str):
        for block in re.findall(r"<url>(.*?)</url>", text, re.S):
            loc = re.search(r"<loc>\s*([^<\s]+)", block)
            if not loc:
                continue
            path = loc.group(1).replace("https://www.boot.dev", "") or "/"
            lastmod = re.search(r"<lastmod>\s*([^<\s]+)", block)
            self.insert("sitemap_urls", {"url": path, "section": path.strip("/").split("/")[0].split("?")[0] or "home",
                                         "lastmod": lastmod.group(1) if lastmod else None})

    # -- final tables -------------------------------------------------------------
    def write_courses(self):
        teams = set(self.teams_slugs)
        for uuid, c in self.courses.items():
            rating = c.get("rating") or {}
            self.insert("courses", {
                "uuid": uuid, "slug": c.get("slug"), "title": c.get("title"), "generic_title": c.get("genericTitle"),
                "type": c.get("typeDescription"), "language": c.get("language"),
                "technology": c.get("technologyDisplayName"), "skill_level": c.get("skillLevel"), "status": c.get("status"),
                "num_lessons": as_int(c.get("numLessons")), "num_chapters": len(c.get("chapters") or []),
                "estimated_hours": c.get("estimatedCompletionTimeHours"), "completion_xp": as_int(c.get("completionXP")),
                "num_enrolled": as_int(c.get("numEnrolled")), "rating_avg": rating_or_none(rating),
                "rating_count": as_int(rating.get("totalCount")), "reviews_total": self.reviews_total.get(uuid),
                "released_at": c.get("releasedAt"), "last_updated": c.get("lastUpdated"),
                "last_major_update_at": c.get("lastMajorUpdateAt"), "is_demoable": as_bool(c.get("isDemoable")),
                "featured_for_teams": int(c.get("slug") in teams), "first_lesson_uuid": c.get("firstLessonUUID"),
                "certificate_title": c.get("certificateTitle"), "short_description": (c.get("shortDescription") or "").strip(),
                "meta_description": c.get("metaDescription"), "description": c.get("description"),
                "thumbnail_url": c.get("thumbnailURL"), "slug_aliases": j(c.get("slugAliases")),
                "alternatives": j(c.get("alternatives")), "raw_json": j({k: v for k, v in c.items() if k != "chapters"}),
            })
            for i, t in enumerate(c.get("topics") or [], 1):
                self.insert("course_topics", {"course_uuid": uuid, "position": i, "topic": t})
            for i, k in enumerate(c.get("keywords") or [], 1):
                self.insert("course_keywords", {"course_uuid": uuid, "position": i, "keyword": k})
            for source in ("technologiesUsed", "displayTechnologies"):
                for t in c.get(source) or []:
                    name = t.get("name") or t.get("title") if isinstance(t, dict) else t
                    self.insert("course_technologies", {"course_uuid": uuid, "technology": name, "source": source})
            for p in c.get("prerequisiteCourseUUIDs") or []:
                self.insert("course_prerequisites", {"course_uuid": uuid, "prerequisite_uuid": p})
            for t in c.get("teacherUUIDs") or []:
                self.teacher_courses.add((t, uuid))
            for i, f in enumerate(c.get("faqs") or [], 1):
                self.insert("course_faqs", {"course_uuid": uuid, "position": i, "question": f.get("question"), "answer": f.get("answer")})

    def write_teachers(self):
        for uuid, t in self.teachers.items():
            first, last = t.get("firstName") or "", t.get("lastName") or ""
            self.insert("teachers", {"uuid": uuid, "slug": t.get("slug"), "name": t.get("name") or f"{first} {last}".strip(),
                                     "first_name": first, "last_name": last, "subtitle": t.get("subtitle"),
                                     "bio": t.get("bio"), "raw_json": j(t)})
        for teacher, course in sorted(self.teacher_courses):
            self.insert("teacher_courses", {"teacher_uuid": teacher, "course_uuid": course})


# ---------------------------------------------------------------------------
# Exports: small metadata CSVs for quick browsing (no lesson content)
# ---------------------------------------------------------------------------
EXPORT_QUERIES = {
    "courses": """SELECT uuid, slug, title, type, language, technology, skill_level, num_lessons, num_chapters,
                  estimated_hours, num_enrolled, rating_avg, rating_count, reviews_total, released_at, last_updated,
                  last_major_update_at, featured_for_teams, short_description FROM courses ORDER BY num_enrolled DESC""",
    "chapters": "SELECT uuid, course_uuid, position, slug, title, num_lessons FROM chapters ORDER BY course_uuid, position",
    "lessons": """SELECT uuid, course_slug, chapter_title, position_in_course, title, kind, prog_lang, is_free, difficulty,
                  readme_words, readme_code_blocks, readme_images, readme_videos, visible_files, code_lines, test_lines,
                  quiz_questions, check_steps, created_at, last_mod FROM lessons ORDER BY course_slug, position_in_course""",
    "paths": "SELECT uuid, slug, url, title, estimated_months, num_courses, teaches_json, last_updated FROM paths",
    "path_courses": "SELECT path_uuid, position, course_slug FROM path_courses ORDER BY path_uuid, position",
    "course_topics": "SELECT c.slug AS course_slug, t.position, t.topic FROM course_topics t JOIN courses c ON c.uuid = t.course_uuid",
    "course_keywords": "SELECT c.slug AS course_slug, k.position, k.keyword FROM course_keywords k JOIN courses c ON c.uuid = k.course_uuid",
    "lesson_topics": "SELECT lesson_uuid, position, topic FROM lesson_topics",
    "pricing_plans": "SELECT observed_at, audience, product_name, price_kind, interval, currency, amount, amount_per_month, tier, tier_discount FROM pricing_plans",
    "platform_stats": "SELECT observed_at, registered_students_alltime, lessons_completed_today, xp_earned_today, ai_tutor_chats_today, solutions_peeked_today, karma_earned_today, discord_members FROM platform_stats",
    "blog_posts": "SELECT uuid, slug, category, title, date, author_name, has_toc, faq_items, body_words FROM blog_posts ORDER BY date DESC",
    "review_summary": """SELECT c.slug AS course_slug, COUNT(*) AS sampled_reviews, ROUND(AVG(r.rating), 2) AS avg_rating,
                         SUM(r.rating = 5) AS five_star, MIN(r.created_at) AS oldest, MAX(r.created_at) AS newest
                         FROM reviews r JOIN courses c ON c.uuid = r.course_uuid GROUP BY c.slug ORDER BY sampled_reviews DESC""",
    "review_countries": "SELECT country, COUNT(*) AS reviews FROM reviews GROUP BY country ORDER BY reviews DESC",
}


def export_csvs(db: sqlite3.Connection):
    EXPORTS.mkdir(parents=True, exist_ok=True)
    for name, query in EXPORT_QUERIES.items():
        cur = db.execute(query)
        with open(EXPORTS / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([d[0] for d in cur.description])
            w.writerows(cur)


# ---------------------------------------------------------------------------
def build(raw_path: Path = RAW_DB, out_path: Path = OUT_DB):
    raw = sqlite3.connect(f"file:{raw_path}?mode=ro", uri=True)
    tmp = out_path.with_suffix(".building.db")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)
    b = Builder(db)
    problems = []

    for url, kind, fetched_at, text in raw_pages(raw):
        try:
            if kind == "sitemap":
                b.sitemap(text)
                continue
            if kind == "robots":
                b.insert("meta", {"key": "robots_txt", "value": text})
                continue
            if kind == "reviews":  # JSON from the API behind the course pages' "load more reviews"
                course_uuid = b.course_by_slug.get(url.split("?", 1)[0].rsplit("/", 1)[-1])
                for r in json.loads(text).get("reviews") or []:
                    if course_uuid:
                        b.add_review(course_uuid, r)
                continue
            root, data = nuxt_data(text)
            if kind == "courses":
                b.courses_page(data)
            elif kind == "course":
                b.course_page(url, fetched_at, data)
            elif kind == "lesson":
                b.lesson_page(url, fetched_at, root)
            elif kind == "path":
                b.path_page(url, data)
            elif kind == "teacher":
                b.teacher_page(data)
            elif kind == "it_teams":
                b.teams_page(root, data)
            elif kind in ("blog", "blog_post"):
                b.blog_page(url, data)
        except Exception as e:  # keep building; report at the end
            problems.append(f"{url}: {type(e).__name__}: {e}")

    # History: every snapshot of enrollments, review counts, pricing and activity.
    for url, observed_at, text in snapshots(raw, "courses"):
        _, data = nuxt_data(text)
        for c in data.get("coursesOverview") or []:
            rating = c.get("rating") or {}
            b.insert("course_snapshots", {
                "observed_at": observed_at, "course_uuid": c.get("uuid"), "num_enrolled": as_int(c.get("numEnrolled")),
                "rating_avg": rating_or_none(rating), "rating_count": as_int(rating.get("totalCount")),
                "num_lessons": as_int(c.get("numLessons")), "estimated_hours": c.get("estimatedCompletionTimeHours"),
                "last_updated": c.get("lastUpdated"),
            })
    for url, observed_at, text in snapshots(raw, "course"):
        _, data = nuxt_data(text)
        slug = url.rsplit("/", 1)[-1]
        for key, value in data.items():
            if key.startswith("course-reviews:") and isinstance(value, dict) and slug in b.course_by_slug:
                b.insert("review_totals", {"observed_at": observed_at, "course_uuid": b.course_by_slug[slug],
                                           "reviews_total": as_int(value.get("total")), "sampled": len(value.get("reviews") or [])})
    for kind in ("pricing", "org_pricing", "gift_pricing"):
        for _, observed_at, text in snapshots(raw, kind):
            b.pricing(observed_at, nuxt_data(text)[1])
    for _, observed_at, text in snapshots(raw, "community"):
        b.platform(observed_at, nuxt_data(text)[1])

    b.write_courses()
    b.write_lessons()
    b.write_teachers()
    b.write_blog()
    for row in raw.execute("SELECT url, kind, status, http_status, fetched_at, bytes, attempts, last_error FROM pages"):
        b.insert("crawl_pages", dict(zip(("url", "kind", "status", "http_status", "fetched_at", "bytes", "attempts", "last_error"), row)))

    first, last = raw.execute("SELECT MIN(fetched_at), MAX(fetched_at) FROM pages WHERE status = 'done'").fetchone()
    for key, value in {
        "source": "https://www.boot.dev", "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "crawl_first_fetch": first, "crawl_last_fetch": last, "schema_version": "1",
        "row_counts": json.dumps(dict(sorted(b.counts.items()))), "build_problems": json.dumps(problems),
    }.items():
        b.insert("meta", {"key": key, "value": value})
    db.executescript(INDEXES)
    db.commit()
    export_csvs(db)
    db.execute("VACUUM")
    db.close()
    raw.close()
    os.replace(tmp, out_path)

    print(f"built {out_path.relative_to(ROOT)} ({out_path.stat().st_size / 1e6:.1f} MB)")
    out = sqlite3.connect(out_path)
    for table in ("courses", "chapters", "lessons", "lesson_files", "quiz_questions", "check_steps", "interview_prompts",
                  "sql_schemas", "shell_environments", "lesson_media", "paths", "teachers", "reviews", "blog_posts",
                  "pricing_plans", "platform_stats", "course_snapshots"):
        print(f"  {table:18s} {out.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:6d}")
    out.close()
    if problems:
        print(f"  {len(problems)} pages could not be parsed, e.g. {problems[0]}")


if __name__ == "__main__":
    build()
