# Boot.dev Catalogue Intelligence
### Full catalogue, all 52 courses — snapshot 31 October 2026

> **52 courses · 2,925 lessons · 1.90M enrollments · 1.51M registered students**
> Every public course, chapter and lesson on boot.dev, with career paths, pricing, live platform activity, learner reviews and all 503 blog posts, crawled into one SQLite database. Fully reproducible — see [How to run](#how-to-run).
>
> **Private repository.** `data/bootdev.db` contains complete course content (lesson text, starter code, tests, quiz answers) and learner reviews, and `data/raw/crawl.db` every page exactly as served, including reviewers' names as boot.dev displays them. Keep it private.

---

## Key Numbers at a Glance

| | |
|---|---|
| **1.90M** course enrollments across 52 courses | **1,508,582** registered students, all-time |
| **887K** in *Learn Python for Beginners*, 47% of all enrollments | **57,737** lessons completed on 31 Oct by 15:35 UTC |
| **62.5%** of all enrollments are in Python courses | **5,032** AI-tutor chats the same day |
| **68%** of lessons are automatically checked exercises | **99,394** members in the Discord community |
| **First 3 chapters** of every course are free; the rest needs a membership | **76%** regional discount from Azerbaijan: 24 AZN instead of 99 AZN a month |
| **25,024** learner reviews, 81% of them five-star | **$59** per seat per month for teams, in USD with no regional discount |

---

## 1 · What the Database Holds

![Dataset overview](charts/01_dataset_overview.png)

4,257 pages crawled, none failed. Each of the 2,925 lessons comes with its full content: 1,415 quiz questions with their correct answers, 2,239 code files including tests, 2,648 command-line, HTTP, shell and GitHub check steps, 66 AI-interview prompts and 68 SQL schemas. Around them sit 52 courses, 437 chapters, 4 career paths, 25 teachers, all 25,024 learner reviews, and 503 blog posts with their full article text. Every count matches what boot.dev publishes: lessons and chapters per course, reviews per course, and blog posts against the sitemap.

---

## 2 · Python Is the Front Door

![Enrollments by technology](charts/02_enrollments_by_technology.png)

Python courses hold **1.19M of 1.90M enrollments (62.5%)**, and a single course, *Learn Python for Beginners*, holds 887K. Go is a distant second with 206K across 13 courses. Next come the foundations, each from one or two courses: Linux (139K), Git (74K) and SQL (60K) all out-enroll the 10-course TypeScript track (52K).

---

## 3 · The Courses People Actually Take

![Top courses](charts/03_top_courses.png)

Beginner content carries the platform. The 7 beginner courses hold 1.27M enrollments (67%), the 25 intermediate courses 497K and the 20 expert courses 126K. Guided projects such as *Build a BookBot* (55K) and *Build Asteroids* (33K) sit among the most popular courses.

---

## 4 · Where Supply Runs Ahead of Demand

![Supply vs demand](charts/04_supply_vs_demand.png)

Linux draws **13.9K enrollments per hour of content**, Python 4.8K and Git 3.7K. TypeScript is the opposite case: 218 hours across 10 courses but only 52K enrollments, or 240 per hour. The newest tracks (AWS, Power BI, Pandas) are still ramping up, at 94–240 per hour.

---

## 5 · What Is Hot Right Now: AI, Cloud and Data

![Enrollment velocity](charts/05_enrollment_velocity.png)

*Learn AI Coding* took **2,687 enrollments in its first 12 days**. *Build an AI Agent in Python* (May 2025) has 20K, faster per month than all but nine other courses, and *Learn Retrieval Augmented Generation* has 4.2K since October 2025. The 2026 data and cloud launches are building up: Pandas has 3.0K since July, AWS 3.8K and Power BI 2.9K.

---

## 6 · A Catalogue Still Expanding

![Catalogue growth](charts/06_catalog_growth.png)

17 courses launched in 2023, 14 in 2024, 8 in 2025 and 7 so far in 2026: AWS, Power BI, Pandas, AI Coding, Logging & Observability in Go, and Web Security in Go and in TypeScript. The catalogue is actively maintained. 51 of 52 courses were edited in the past month, and 13 had a major update in the past year (chart 15).

---

## 7 · The Career-Path Funnel

![Path funnels](charts/07_path_funnels.png)

All four paths start with *Learn Python for Beginners* (887K) and end with *Learn How to Find a Programming Job* (14K). Course 2, *Learn Linux*, already has only 16% of course 1's enrollments. The peaks mid-path, *Learn Go* (127K), *Learn SQL* (60K) and *Learn Docker* (23K), are courses people take on their own, not just as path steps.

| Path | Courses | Months | Median course | Least-enrolled course |
|---|---|---|---|---|
| Backend (Python + Go) | 25 | 12 | 20K | Learn Web Security in Go — 1.1K |
| Backend (Python + TypeScript) | 26 | 12 | 19K | Learn Web Security in TypeScript — 618 |
| Data Analyst (Python) | 17 | 8 | 20K | Build a Web Scraper in Python — 1.3K |
| DevOps (Python + Go) | 20 | 12 | 16K | Learn Web Security in Go — 1.1K |

---

## 8 · How It Is Taught: Mostly Hands-On

![Lesson mix](charts/08_lesson_mix.png)

**68% of lessons are exercises checked automatically.**

- 32.5% are command-line and HTTP checks that run against the learner's own machine and server.
- 29.8% are code checked by tests or by output.
- The rest are SQL, shell and GitHub checks.

Quizzes make up 29%, and 66 lessons are AI interview chats. The styles differ by technology: Go and TypeScript lean on CLI/HTTP projects (40–44% of their lessons), C on tested code (60%), and SQL on query exercises (69%).

---

## 9 · Difficulty

![Difficulty by course](charts/09_difficulty_by_course.png)

By boot.dev's own difficulty score, the hardest courses are *Data Structures and Algorithms 2* (median 68), *Retrieval Augmented Generation* (68), *Data Structures and Algorithms* (64), *Build an AI Agent* (49) and *Memory Management in C* (46). The AI courses sit near the top. The on-ramp is gentle: *Learn Python for Beginners* scores 4 and *BookBot* 8.

---

## 10 · The Free Tier Is a Rule

![Free lessons](charts/10_free_lessons.png)

In every course **the first 3 chapters are free to submit** and the rest needs a membership: 1,001 of 2,925 lessons (34%). Six project courses are free in full: BookBot, both Pokedex projects, the two personal projects and the capstone. No course is entirely behind the paywall.

---

## 11 · The Skills Being Taught

![Top skills](charts/11_top_skills.png)

The most-tagged skills are backend plumbing and data: RabbitMQ (59 lessons), JSON (57), Pandas (55), queues (51), HTTP methods (51), URLs (39), graphs (38), kubectl (31), pointers (30) and AMQP (29).

---

## 12 · Who Is Learning

![Learner geography](charts/12_learner_geography.png)

All 25,024 reviews show where engaged learners are. United States 31.9%, India 5.8%, United Kingdom 4.7%, Germany 3.7%, Canada 3.3%, Brazil 2.5%, Australia 2.2%, Poland 2.0%, France 1.7%, Mexico 1.6% and the Netherlands 1.6%, followed by a long tail. Engagement is growing: 14,051 reviews were written in the first ten months of 2026, against 10,973 in all of 2025.

---

## 13 · A Content-Marketing Push in 2026

![Blog focus](charts/13_blog_focus.png)

After two quiet years, the blog surged in 2026: DevOps 34 posts, Python 33, Education 19, News 19, Backend 18, Go 12. The 138 posts of 2026 are mostly short tutorials and comparisons aimed at search, such as "Functions in Go", "Git Revert: Undo Commits Without Rewriting History" and "11 Best TypeScript Courses in 2026". Security (last post 2021), Vue (2022) and Rust (2020) have gone quiet.

---

## 14 · Regional Pricing

![Pricing](charts/14_pricing.png)

Viewed from Azerbaijan, the individual monthly membership costs **24 AZN (≈ $14) instead of 99 AZN (≈ $58)**. The annual plan costs 179 AZN (≈ $105) instead of 669 AZN. Those are regional discounts of 76% and 73%. Gift codes follow the same regional prices: 24 AZN a month, 49 a quarter and 179 a year. Team memberships are priced separately, in US dollars with no regional discount: **$59 per seat per month or $399 per year**. Prices are those offered to the crawling location; other regions see other tiers.

---

## 15 · Content Freshness

![Freshness](charts/15_content_freshness.png)

13 of 52 courses had a major update in the last 12 months. Nearly every course (51) was edited in the past month.

---

## 16 · Ratings vs Demand

![Ratings](charts/16_rating_vs_enrollment.png)

The 47 rated courses average **4.68 out of 5**, and even the lowest-rated one (*Build an AI Agent in Python*) averages 4.41. Across all 25,024 written reviews the average is 4.74: 81% give five stars and fewer than 1.5% give one or two. About 3.6% of enrollments leave a rating. Five courses launched recently have no ratings yet.

---

## 17 · Exercise Depth

![Exercise depth](charts/17_exercise_depth.png)

A typical coding exercise hands the learner 7–14 lines of starter code and 31–74 lines of provided, read-only code: the tests, harness or database schema it is checked against. Go exercises come with the most test code (median 74 lines).

---

## What This Says About the Market

- **Python is the universal entry point.** Two thirds of all enrollments are Python, and most of it is the first course. Demand for beginner programming is broad. Demand for advanced, specialised courses is about an order of magnitude smaller.
- **Foundations are undersupplied.** Linux, Git and SQL each pull more learners per hour of content than any language track. Tooling and data skills are wanted alongside a language.
- **Backend is still the core career story, with Go as the specialisation.** Go has the second-largest catalogue (13 courses, 714 lessons). Most courses pitched to companies are infrastructure: Docker, Kubernetes, Linux, Git, CI/CD, SQL and Go.
- **AI is where demand moves fastest.** New AI courses (AI coding, AI agents, RAG) gather learners faster than almost anything else, despite being among the hardest.
- **Data and cloud are the expansion frontier.** The 2026 additions (Pandas, Power BI, AWS, observability) and the 8-month Data Analyst path show the catalogue following the job market beyond backend.
- **Price is set by region for individuals, not for companies.** A 73–76% individual discount for Azerbaijan points to purchasing-power pricing for a global audience, where a third of reviewers are in the US. Team seats cost a flat $59 a month everywhere.

To follow these signals over time, re-run `scripts/scrape_bootdev.py --refresh snapshots`. Each run adds enrollments, ratings, review counts, pricing and daily activity to the snapshot tables.

---

## Data

`data/bootdev.db` (SQLite) has one table per entity, and every entity keeps its original JSON in `raw_json`:

- **Catalogue:** `courses`, `chapters`, `paths` and `path_courses`, `teachers`, plus topics, keywords, FAQs, prerequisites and snapshots.
- **Lessons:** `lessons` (metadata and metrics) with `lesson_content`, `lesson_files`, `quiz_questions`, `check_steps`, `interview_prompts`, `sql_schemas`, `shell_environments`, `lesson_topics` and `lesson_media`.
- **Market:** `reviews` (anonymized), `pricing_plans`, `platform_stats`, `blog_posts`, `sitemap_urls`.

See [`data/README.md`](data/README.md) for every table and column, and `data/exports/` for CSV extracts. [`docs/REPORT.md`](docs/REPORT.md) has the full generated report, and [`docs/INGESTION.md`](docs/INGESTION.md) describes how the crawler works.

Reviews in `bootdev.db` are stored without names, handles, photos or exact locations; only rating, date, text and country are kept. All 25,024 reviews are included: the latest from each course page, the rest from the endpoint the course pages use to load more. Videos and images were not downloaded; only their URLs are recorded. Every blog post has its full article text, except one old post whose URL now redirects to its replacement, which is stored.

---

## How to run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

.venv/bin/python scripts/scrape_bootdev.py       # crawl (resumable, ~30 min) and build data/bootdev.db
.venv/bin/python scripts/generate_charts.py      # charts/ and docs/REPORT.md
```

The crawler uses asyncio and aiohttp at about 2 requests per second and honours robots.txt. It keeps its queue in SQLite, so it can be stopped at any point and resumed. `--status` shows progress, and `--refresh snapshots|catalog|lessons|blog|all` re-fetches pages for a new snapshot.

```
data/      bootdev.db, exports/*.csv, README.md, raw/crawl.db (every raw page and the crawl queue)
docs/      REPORT.md, INGESTION.md
prompts/   scraper.md, analyse.md
scripts/   scrape_bootdev.py, build_database.py, generate_charts.py, nuxt.py
charts/    17 charts
```
