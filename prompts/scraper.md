You are a senior data engineer. Your task is to build a RELIABLE, repeatable data ingestion pipeline for the complete public Boot.dev catalogue — every course, not only one language.

Project structure:
.
├── data
├── docs
├── prompts
└── scripts

Primary UI entrypoints:
https://www.boot.dev/courses
https://www.boot.dev/lessons/<lesson-uuid>

Observed source of truth:
Boot.dev pages are server-rendered by Nuxt. Each page embeds the data it was rendered from in <script id="__NUXT_DATA__">, a flat JSON array in the "devalue" format (objects refer to other entries by index; tagged arrays such as ["Reactive", 5] wrap values).

Your job:
1) Identify every public page type that carries data about the catalogue, the market or learner demand, and how they link:
   - /courses → all courses with enrollments, ratings, hours, skill level, topics, SEO keywords, FAQs, prerequisites, teachers, release and update dates, chapters
   - /courses/<slug> → course detail, teachers and the latest learner reviews (with the total review count)
   - /lessons/<uuid> → one lesson (readme, starter files, tests, expected output, quiz questions and answers, CLI/HTTP/GitHub check steps, difficulty, topics, free flag, timestamps) plus the full outline of its course
   - /paths/<slug>?tech=… (from the sitemap) → career paths and their ordered courses
   - /teachers/<slug> (from the sitemap) → instructor profiles
   - /pricing → subscription plans as offered to the visitor's region
   - /community → platform activity counters ("today" values and all-time registered students)
   - /for-it-teams → courses promoted to companies
   - /blog?page=N → blog post metadata; /sitemap.xml → every public URL with lastmod
   Skip pages that list individual users (leaderboards, review walls) and never download videos or images; record their URLs only.

2) Implement the crawler in Python as scripts/scrape_bootdev.py using asyncio + aiohttp:
   - Discover pages from the data itself (catalogue → course pages and first lessons → full course outlines → every lesson; blog page 1 → all listing pages; sitemap → paths and teachers)
   - Reconcile against the sitemap so nothing listed there is missed (paginated listings can skip items)
   - Persist the raw payload of every page and keep history for pages whose numbers change (enrollments, pricing, activity)
   - Must be idempotent and resumable after ANY interruption: Ctrl-C, SIGTERM, crash, laptop sleep, lost network
   - Must log progress clearly (pages stored, pending, failed, rate, time left)
   - Robust error handling:
     * retry with exponential backoff for 429/5xx and for pages that arrive without data; honour Retry-After
     * treat 404/410 as gone, stop on repeated 403 instead of pushing further
     * pause everything during network outages and resume when the connection is back, without burning retry attempts

3) Storage: SQLite.
   - data/raw/crawl.db — the work queue (one row per URL with status, attempts, last error) and compressed raw payloads; every page is committed together with the pages it reveals, in one transaction
   - data/bootdev.db — clean tables built from the raw store by scripts/build_database.py, rebuildable offline at any time
   - Keep the original object of every entity in a raw_json column so no field is lost
   - Reviews: keep rating, date, text and country only — drop names, handles, photos and exact locations

4) Compliance and safety:
   - Respect robots.txt
   - Do not attempt to bypass paywalls or authentication; collect only what an anonymous visitor is served
   - Polite rate limiting by default (about 2 requests/second, 3 in flight) with jitter

5) Deliverables:
   - scripts/scrape_bootdev.py, scripts/build_database.py, scripts/nuxt.py
   - data/README.md with the table inventory, row counts and column reference
   - docs/INGESTION.md explaining discovery, the payload format, storage, reliability and how to refresh
   - A short "How to run" section with single-command examples
