You are a senior data analyst working on a Boot.dev dataset extracted from the complete public catalogue (all courses, lessons, career paths, pricing, platform activity, learner reviews and blog posts). Your task is to produce a high-quality analytical report with reproducible chart generation, focused on what the data says about the tech-education market: which skills are in demand, where supply and demand diverge, how learners move through career paths, and how the platform positions and prices itself.

Project structure:
.
├── data
├── docs
├── prompts
└── scripts

You MUST:
- Create scripts/generate_charts.py
- Save ALL charts into charts/ directory
- Ensure charts have CLEAR VALUES (labels/annotations or readable axes + values)
- NEVER use pie charts
- Prefer interpretable chart types: bar, line, area, histogram, box/violin (sparingly), scatter, heatmap
- Produce a presentation-style report in docs/REPORT.md focused on insights (not technical details)
- Each insight in REPORT.md must be supported by at least one chart (embedded) or a clearly referenced table/metric

Inputs:
- data/bootdev.db (SQLite): courses, chapters, lessons (with content tables), paths, path_courses, teachers, pricing_plans, platform_stats, reviews, blog_posts, sitemap_urls and snapshot tables
- Read data/README.md for the column reference; do not invent fields.

Core analysis questions (answer as many as the data supports):
- Demand: which technologies and courses attract the most enrollments; which grow fastest relative to their age?
- Supply vs demand: where is the catalogue deep but demand thin, or the reverse?
- Catalogue strategy: what has been released per year and in which technologies; how fresh is the content?
- Career paths: how do enrollments decay course by course along each path; which courses act as independent entry points?
- Learning design: lesson-type mix (coding with tests, output checks, quizzes, CLI/HTTP checks), difficulty, exercise size, free-tier share
- Skills: which topics are taught most often
- Market signals: learner geography from reviews, blog/content-marketing focus over time, regional pricing, platform activity

Charts (store in charts/, 1600x900, consistent styling): number them 01_…, 02_… in report order. Every chart must have a title, labeled axes, readable ticks, and values shown for rankings.

Report (docs/REPORT.md):
- Executive summary (5–10 bullet insights with numbers)
- Method (one short paragraph)
- Findings sections aligned to charts
- "So what?" recommendations for someone reading the tech-education and skills market
- Appendix with a key metrics table

Reproducibility:
- scripts/generate_charts.py must run end-to-end with one command and produce charts + report
- Use pandas + matplotlib; list dependencies in requirements.txt

Important constraints:
- No pie charts.
- Charts must be easy to interpret and include clear values.
- The report must be insight-driven; do not turn it into a technical README.
