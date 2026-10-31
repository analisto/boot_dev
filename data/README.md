# Boot.dev Data Inventory

Data produced by `scripts/scrape_bootdev.py` (crawl) and
`scripts/build_database.py` (build) from the public pages of
https://www.boot.dev. See [`docs/INGESTION.md`](../docs/INGESTION.md) for how it
is collected.

---

## Files

| File | Committed | Description |
|------|-----------|-------------|
| `bootdev.db` | yes | SQLite database with every table below |
| `exports/*.csv` | yes | Metadata extracts for quick browsing (no lesson content, no review text) |
| `raw/crawl.db` | yes | Work queue and every page exactly as served (compressed), including reviewers' names as boot.dev displays them; `bootdev.db` can be rebuilt from it offline with `python scripts/build_database.py` |

## Row counts

Crawled 2026-10-31T15:35:45Z – 2026-10-31T16:27:08Z; database built 2026-10-31T16:27:10Z.

| Table | Rows |
|---|---|
| `blog_categories` | 14 |
| `blog_posts` | 503 |
| `chapter_topics` | 0 |
| `chapters` | 437 |
| `check_steps` | 2,648 |
| `course_faqs` | 81 |
| `course_keywords` | 231 |
| `course_prerequisites` | 3 |
| `course_snapshots` | 52 |
| `course_teachers` | 0 |
| `course_technologies` | 53 |
| `course_topics` | 371 |
| `courses` | 52 |
| `crawl_pages` | 4,257 |
| `interview_prompts` | 66 |
| `lesson_content` | 2,925 |
| `lesson_files` | 2,239 |
| `lesson_media` | 847 |
| `lesson_topics` | 6,969 |
| `lessons` | 2,925 |
| `meta` | 8 |
| `path_courses` | 88 |
| `paths` | 4 |
| `platform_stats` | 1 |
| `pricing_plans` | 14 |
| `quiz_questions` | 1,415 |
| `review_totals` | 52 |
| `reviews` | 25,024 |
| `shell_environments` | 33 |
| `sitemap_urls` | 637 |
| `sql_schemas` | 68 |
| `teacher_courses` | 65 |
| `teachers` | 25 |
| `teams_featured_courses` | 12 |

---

## Tables in `bootdev.db`

Every entity table has a `raw_json` column holding the original object as the
site served it, so fields not broken out into columns are still available.

### Catalogue

| Table | Primary key | Contents |
|---|---|---|
| `courses` | `uuid` | One row per course: `slug`, `title`, `type` (Course / Guided Project / Portfolio Project), `language`, `technology`, `skill_level`, `num_lessons`, `num_chapters`, `estimated_hours`, `completion_xp`, **`num_enrolled`** (all-time), `rating_avg` (NULL when nobody has rated yet), `rating_count`, `reviews_total`, `released_at`, `last_updated`, `last_major_update_at`, `featured_for_teams`, descriptions |
| `course_topics` | `course_uuid`, `position` | Topics a course lists |
| `course_keywords` | `course_uuid`, `position` | SEO keywords a course targets |
| `course_technologies` | – | Technologies a course declares |
| `course_prerequisites` | – | Course → prerequisite course |
| `course_teachers` / `teacher_courses` | – | Course ↔ teacher |
| `course_faqs` | `course_uuid`, `position` | FAQ question and answer |
| `chapters` | `uuid` | `course_uuid`, `position`, `slug`, `title`, `description`, `num_lessons` |
| `chapter_topics` | `chapter_uuid`, `position` | Topics per chapter |
| `paths` | `uuid` | Career paths: `title`, `estimated_months`, `num_courses`, `teaches_json`, `differentiating_technologies_json`, `alternatives_json` |
| `path_courses` | `path_uuid`, `position` | Ordered courses of each path |
| `teachers` | `uuid` | Instructor `name`, `subtitle`, `bio` |
| `teams_featured_courses` | `position` | Courses promoted on the page for companies |

### Lessons

| Table | Primary key | Contents |
|---|---|---|
| `lessons` | `uuid` | `course_uuid`, `chapter_uuid`, `position_in_chapter`, `position_in_course`, `title`, `type`, `kind` (`code_tests`, `code_output`, `code_sql`, `shell`, `cli`, `github`, `quiz`, `text_input`, `interview`), `is_required`, `is_free`, `difficulty`, `prog_lang`, `created_at`, `last_mod`, readme metrics (`readme_words`, `readme_code_blocks`, `readme_images`, `readme_videos`, `readme_links`), code metrics (`visible_files`, `hidden_files`, `editable_lines` = code the learner edits, `readonly_lines` = provided tests, harness or schema, `code_lines`/`test_lines` by file name, `expected_output_lines`), `quiz_questions`, `quiz_options`, check metrics (`check_steps`, `check_http_steps`, `check_command_steps`, `check_assertions`) |
| `lesson_content` | `lesson_uuid` | Full `readme` (markdown), `expected_output`, and the complete lesson object in `raw_json` |
| `lesson_files` | `lesson_uuid`, `position` | Every starter file: `name`, `is_hidden`, `is_readonly`, `is_test`, `lines`, `content` |
| `quiz_questions` | `lesson_uuid`, `position` | `question`, all `answers_json`, `correct_answer`, `correct_index` |
| `check_steps` | `lesson_uuid`, `position` | CLI, HTTP, shell and GitHub checks: `step_type`, `description`, `action` (command, `METHOD URL`, or the tokens a shell command must contain), `assertions`, `tests_json` |
| `sql_schemas` | – | Tables and columns available in each SQL exercise (`table_name`, `columns_json`, `is_default`) |
| `interview_prompts` | `lesson_uuid` | The question of each AI interview-chat lesson (`student_prompt`, `acceptance_criteria`) |
| `shell_environments` | `lesson_uuid` | Working directory, init commands and starter folders of each shell exercise |
| `lesson_topics` | `lesson_uuid`, `position` | Skill tags per lesson |
| `lesson_media` | – | URLs of images and videos referenced by lessons (nothing downloaded) |

Free-text lessons (`text_input`) are graded on the server, so their answer rules are not part of the page; the question is in the readme.

### Demand, pricing and activity

| Table | Primary key | Contents |
|---|---|---|
| `course_snapshots` | `observed_at`, `course_uuid` | Enrollments, ratings, lessons and hours at every crawl of `/courses` |
| `review_totals` | `observed_at`, `course_uuid` | Total reviews per course at every crawl |
| `reviews` | `review_id` | Every course review (25,024, matching `courses.reviews_total`): `rating`, `created_at`, `country`, `review`. Names, handles, photos and exact locations are not stored; `review_id` is a hash |
| `pricing_plans` | – | `observed_at`, `audience` (`individual` from /pricing, `team` from /organizations, `gift` codes from /gifts), `price_kind` (`offered` to the visitor's region / `full` list price), `interval`, `currency`, `amount`, `amount_per_month`, `tier`, `tier_discount` |
| `platform_stats` | `observed_at` | `registered_students_alltime`, `discord_members`, and counters for the site's current day: `lessons_completed_today`, `xp_earned_today`, `ai_tutor_chats_today`, `solutions_peeked_today`, `karma_earned_today` |

### Content marketing and crawl metadata

| Table | Primary key | Contents |
|---|---|---|
| `blog_posts` | `uuid` | `category`, `title`, `date`, `author_name`, `description`, `has_toc`, `faq_items`, `faq_json`, full article `body_markdown`, `body_words`, `related_posts_json`. One old post (`news/introducing-boots-ai-code-explainer`) has no body: its URL now redirects to `wiki/boots`, which is stored |
| `blog_categories` | `slug` | Category titles and descriptions |
| `sitemap_urls` | `url` | Every URL in the sitemap with `section` and `lastmod` |
| `crawl_pages` | `url` | Crawl status of every page (`status`, `http_status`, `fetched_at`, `bytes`, `attempts`, `last_error`) |
| `meta` | `key` | `built_at`, crawl time range, row counts, build problems, `robots_txt` |

---

## Example queries

```sql
-- Enrollments by technology
SELECT technology, COUNT(*) AS courses, SUM(num_enrolled) AS enrolled
FROM courses GROUP BY technology ORDER BY enrolled DESC;

-- Every quiz question of a course, with the correct answer
SELECT l.position_in_course, l.title, q.question, q.correct_answer
FROM quiz_questions q JOIN lessons l ON l.uuid = q.lesson_uuid
WHERE l.course_slug = 'learn-golang' ORDER BY l.position_in_course, q.position;

-- The tests of a coding lesson
SELECT f.name, f.content FROM lesson_files f
JOIN lessons l ON l.uuid = f.lesson_uuid
WHERE l.title = 'Connections' AND f.is_test = 1;

-- Enrollment funnel along a career path
SELECT pc.position, c.title, c.num_enrolled
FROM path_courses pc JOIN paths p ON p.uuid = pc.path_uuid JOIN courses c ON c.uuid = pc.course_uuid
WHERE p.slug = 'backend-python-golang' ORDER BY pc.position;
```
