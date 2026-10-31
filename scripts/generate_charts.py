#!/usr/bin/env python3
"""
Boot.dev Catalogue – Chart Generation & Report
==============================================
Reads data/bootdev.db, saves every chart into charts/ and writes
docs/REPORT.md.

Usage:
    python scripts/generate_charts.py
"""

import json
import pathlib
import sqlite3
import warnings
from datetime import datetime, timezone

import matplotlib

matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = pathlib.Path(__file__).parent.parent
DB = ROOT / "data" / "bootdev.db"
CHARTS = ROOT / "charts"
DOCS = ROOT / "docs"
CHARTS.mkdir(parents=True, exist_ok=True)
DOCS.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Styling
# ---------------------------------------------------------------------------
FIGSIZE = (16, 9)
DPI = 100  # 1600×900 px
BG = "#F8F9FA"
ACCENT = "#1B4F72"
MUTED = "#7F8C8D"
PALETTE = [
    "#1B4F72", "#2E86C1", "#1ABC9C", "#F39C12",
    "#C0392B", "#8E44AD", "#16A085", "#D35400",
    "#2C3E50", "#7F8C8D", "#27AE60", "#E74C3C", "#5D6D7E",
]
AZN_PER_USD = 1.70  # the manat is pegged to the dollar at this rate

TECH = {
    "python": "Python", "go": "Go", "typescript": "TypeScript", "javascript": "JavaScript", "shell": "Linux",
    "git": "Git", "sql": "SQL", "c": "C", "docker": "Docker", "kubernetes": "Kubernetes", "aws": "AWS",
    "powerbi": "Power BI", "any": "Career & projects",
}
KIND_LABEL = {
    "code_tests": "Code + tests", "code_output": "Code (output check)", "code_sql": "SQL exercise",
    "shell": "Shell exercise", "cli": "Command line / HTTP checks", "github": "GitHub checks",
    "quiz": "Quiz", "text_input": "Free-text answer", "interview": "AI interview chat",
}
KIND_COLOR = {"code_tests": "#1B4F72", "code_output": "#2E86C1", "code_sql": "#5DADE2", "shell": "#16A085",
              "cli": "#1ABC9C", "github": "#8E44AD", "quiz": "#F39C12", "text_input": "#E67E22", "interview": "#C0392B"}
HANDS_ON = ["code_tests", "code_output", "code_sql", "shell", "cli", "github"]


def style_ax(ax, title="", xlabel="", ylabel=""):
    ax.set_facecolor(BG)
    ax.figure.patch.set_facecolor(BG)
    ax.set_title(title, fontsize=15, fontweight="bold", pad=12)
    ax.set_xlabel(xlabel, fontsize=11)
    ax.set_ylabel(ylabel, fontsize=11)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=10)


def save(fig, name):
    path = CHARTS / name
    fig.savefig(path, dpi=DPI, facecolor=BG)
    plt.close(fig)
    print(f"  Saved {path.name}")
    return name


def fmt_int(v):
    v = float(v)
    if abs(v) >= 1_000_000:
        return f"{v / 1_000_000:.2f}M"
    if abs(v) >= 10_000:
        return f"{v / 1_000:.0f}K"
    if abs(v) >= 1_000:
        return f"{v / 1_000:.1f}K"
    return f"{v:.0f}"


def label_bars(ax, bars, fmt=fmt_int, horizontal=True, pad=0.01):
    lim = ax.get_xlim()[1] if horizontal else ax.get_ylim()[1]
    for b in bars:
        v = b.get_width() if horizontal else b.get_height()
        if horizontal:
            ax.text(v + lim * pad, b.get_y() + b.get_height() / 2, fmt(v), va="center", fontsize=9.5)
        else:
            ax.text(b.get_x() + b.get_width() / 2, v + lim * pad, fmt(v), ha="center", fontsize=9.5)


def figure():
    return plt.subplots(figsize=FIGSIZE, dpi=DPI, layout="constrained")


# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
print("Loading data...")
con = sqlite3.connect(DB)
q = lambda sql: pd.read_sql_query(sql, con)  # noqa: E731

courses = q("SELECT * FROM courses")
courses["tech"] = courses["language"].map(TECH).fillna(courses["language"])
courses["released"] = pd.to_datetime(courses["released_at"], utc=True, errors="coerce")
courses["updated"] = pd.to_datetime(courses["last_updated"], utc=True, errors="coerce")
courses["major_update"] = pd.to_datetime(courses["last_major_update_at"], utc=True, errors="coerce")
lessons = q("SELECT l.*, c.language, c.title AS course_title FROM lessons l LEFT JOIN courses c ON c.uuid = l.course_uuid")
lessons["tech"] = lessons["language"].map(TECH).fillna(lessons["language"])
paths = q("SELECT * FROM paths")
path_courses = q("""SELECT pc.path_uuid, pc.position, pc.course_slug, c.num_enrolled, c.title, p.title AS path_title, p.slug AS path_slug
                    FROM path_courses pc JOIN paths p ON p.uuid = pc.path_uuid LEFT JOIN courses c ON c.uuid = pc.course_uuid""")
reviews = q("SELECT * FROM reviews")
blog = q("SELECT * FROM blog_posts")
blog["year"] = pd.to_datetime(blog["date"], utc=True, errors="coerce").dt.year
pricing = q("SELECT * FROM pricing_plans")
platform = q("SELECT * FROM platform_stats ORDER BY observed_at")
topics = q("SELECT t.topic, l.course_uuid FROM lesson_topics t JOIN lessons l ON l.uuid = t.lesson_uuid")
crawl = q("SELECT kind, status, COUNT(*) AS n FROM crawl_pages GROUP BY kind, status")
meta = dict(con.execute("SELECT key, value FROM meta").fetchall())
counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in (
    "courses", "chapters", "lessons", "lesson_files", "quiz_questions", "check_steps", "lesson_topics",
    "lesson_media", "paths", "teachers", "reviews", "blog_posts", "course_faqs", "sitemap_urls")}
snapshot_at = pd.to_datetime(meta.get("crawl_last_fetch"), utc=True)
snapshot = snapshot_at.strftime("%B %Y")
print(f"  courses={len(courses)} lessons={len(lessons)} reviews={len(reviews)} blog={len(blog)}")

facts: dict = {}
charts: dict = {}

# ---------------------------------------------------------------------------
# 01 Dataset overview
# ---------------------------------------------------------------------------
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=FIGSIZE, dpi=DPI, layout="constrained", gridspec_kw={"width_ratios": [3, 2]})
labels = {"lessons": "Lessons", "lesson_files": "Code files", "quiz_questions": "Quiz questions",
          "check_steps": "CLI / HTTP / GitHub check steps", "lesson_topics": "Lesson topic tags", "chapters": "Chapters",
          "reviews": "Learner reviews (sampled)", "blog_posts": "Blog posts", "course_faqs": "Course FAQs",
          "lesson_media": "Media references (not downloaded)", "courses": "Courses", "teachers": "Teachers", "paths": "Career paths"}
items = sorted(((labels[k], counts[k]) for k in labels), key=lambda x: x[1])
bars = ax1.barh([i[0] for i in items], [i[1] for i in items], color=ACCENT)
style_ax(ax1, "What the database holds", "Records", "")
label_bars(ax1, bars)
ax1.set_xlim(0, max(i[1] for i in items) * 1.15)
pivot = crawl.pivot_table(index="kind", columns="status", values="n", aggfunc="sum", fill_value=0)
pivot = pivot.reindex(columns=[c for c in ["done", "pending", "failed", "gone", "blocked"] if c in pivot.columns])
order = pivot.sum(axis=1).sort_values().index
left = np.zeros(len(order))
for status, color in zip(pivot.columns, ["#27AE60", "#F39C12", "#C0392B", MUTED, "#8E44AD"]):
    vals = pivot.loc[order, status].values
    ax2.barh(order, vals, left=left, color=color, label=status)
    left += vals
for i, k in enumerate(order):
    ax2.text(left[i] * 1.01 + 5, i, f"{int(pivot.loc[k].get('done', 0))}/{int(pivot.loc[k].sum())}", va="center", fontsize=9.5)
style_ax(ax2, "Crawl coverage by page type", "Pages", "")
ax2.set_xscale("symlog", linthresh=10)
ax2.legend(frameon=False, fontsize=9, loc="lower right")
done_pages = int(pivot.get("done", pd.Series(dtype=int)).sum())
total_pages = int(pivot.values.sum())
facts["coverage"] = (done_pages, total_pages)
charts["overview"] = save(fig, "01_dataset_overview.png")

# ---------------------------------------------------------------------------
# 02 Demand by technology
# ---------------------------------------------------------------------------
by_tech = courses.groupby("tech").agg(enrolled=("num_enrolled", "sum"), courses=("uuid", "count"),
                                      lessons=("num_lessons", "sum"), hours=("estimated_hours", "sum")).sort_values("enrolled")
fig, ax = figure()
bars = ax.barh(by_tech.index, by_tech["enrolled"], color=[ACCENT if t != "Python" else "#2E86C1" for t in by_tech.index])
style_ax(ax, "Enrollments by technology (all courses, all-time)", "Enrollments", "")
ax.set_xlim(0, by_tech["enrolled"].max() * 1.22)
for b, (tech, row) in zip(bars, by_tech.iterrows()):
    ax.text(b.get_width() + by_tech["enrolled"].max() * 0.01, b.get_y() + b.get_height() / 2,
            f"{fmt_int(row.enrolled)}  ·  {int(row.courses)} course{'s' if row.courses != 1 else ''}", va="center", fontsize=10)
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: fmt_int(v)))
total_enrolled = int(courses["num_enrolled"].sum())
facts["by_tech"] = by_tech.sort_values("enrolled", ascending=False)
facts["total_enrolled"] = total_enrolled
charts["by_tech"] = save(fig, "02_enrollments_by_technology.png")

# ---------------------------------------------------------------------------
# 03 Top courses
# ---------------------------------------------------------------------------
top = courses.sort_values("num_enrolled", ascending=False).head(15).iloc[::-1]
techs = list(by_tech.sort_values("enrolled", ascending=False).index)
color_of = {t: PALETTE[i % len(PALETTE)] for i, t in enumerate(techs)}
fig, ax = figure()
bars = ax.barh(top["title"], top["num_enrolled"], color=[color_of[t] for t in top["tech"]])
style_ax(ax, "The 15 most-enrolled courses", "Enrollments", "")
ax.set_xlim(0, top["num_enrolled"].max() * 1.12)
label_bars(ax, bars)
handles = [plt.Rectangle((0, 0), 1, 1, color=color_of[t]) for t in dict.fromkeys(top["tech"][::-1])]
ax.legend(handles, list(dict.fromkeys(top["tech"][::-1])), frameon=False, loc="lower right")
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: fmt_int(v)))
facts["top"] = courses.sort_values("num_enrolled", ascending=False).head(15)
charts["top"] = save(fig, "03_top_courses.png")

# ---------------------------------------------------------------------------
# 04 Supply vs demand
# ---------------------------------------------------------------------------
st = by_tech.copy()
st["enrolled_per_hour"] = st["enrolled"] / st["hours"].replace(0, np.nan)
fig, ax = figure()
ax.scatter(st["hours"], st["enrolled"], s=st["lessons"] * 2.2 + 60, color=[color_of[t] for t in st.index], alpha=0.75, edgecolor="white")
OFFSETS = {"SQL": (10, -24)}  # keeps neighbouring labels apart
for tech, row in st.iterrows():
    ax.annotate(f"{tech}\n{fmt_int(row.enrolled)} enrolled · {row.hours:.0f} h", (row.hours, row.enrolled),
                textcoords="offset points", xytext=OFFSETS.get(tech, (10, 6)), fontsize=9.5)
ax.set_yscale("log")
style_ax(ax, "Content supply vs learner demand by technology (bubble size = lessons)", "Hours of content offered", "Enrollments (log scale)")
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: fmt_int(v)))
facts["supply"] = st.sort_values("enrolled_per_hour", ascending=False)
charts["supply"] = save(fig, "04_supply_vs_demand.png")

# ---------------------------------------------------------------------------
# 05 Enrollment velocity: what is hot now
# ---------------------------------------------------------------------------
now = snapshot_at
courses["age_months"] = ((now - courses["released"]).dt.days / 30.44).clip(lower=1)
courses["per_month"] = courses["num_enrolled"] / courses["age_months"]
vel = courses.sort_values("per_month", ascending=False).head(15).iloc[::-1]
fig, ax = figure()
recent = vel["released"] >= now - pd.Timedelta(days=548)
bars = ax.barh(vel["title"], vel["per_month"], color=np.where(recent, "#D35400", ACCENT))
style_ax(ax, "Enrollments per month since launch (orange = launched in the last 18 months)", "Average enrollments per month", "")
ax.set_xlim(0, vel["per_month"].max() * 1.15)
for b, (_, r) in zip(bars, vel.iterrows()):
    days = (now - r.released).days
    label = (f"{int(r.num_enrolled):,} in its first {days} days (launched {r.released:%d %b %Y})" if days < 31
             else f"{fmt_int(r.per_month)}/mo  (since {r.released:%b %Y})")
    ax.text(b.get_width() + vel["per_month"].max() * 0.01, b.get_y() + b.get_height() / 2, label, va="center", fontsize=9.5)
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: fmt_int(v)))
facts["velocity"] = courses.sort_values("per_month", ascending=False)
charts["velocity"] = save(fig, "05_enrollment_velocity.png")

# ---------------------------------------------------------------------------
# 06 Catalogue growth
# ---------------------------------------------------------------------------
courses["year"] = courses["released"].dt.year
growth = courses.pivot_table(index="year", columns="tech", values="uuid", aggfunc="count", fill_value=0)
growth = growth[[t for t in techs if t in growth.columns]]
fig, ax = figure()
bottom = np.zeros(len(growth))
for t in growth.columns:
    ax.bar(growth.index.astype(str), growth[t], bottom=bottom, color=color_of[t], label=t)
    bottom += growth[t].values
for x, total in zip(growth.index.astype(str), bottom):
    ax.text(x, total + 0.2, f"{int(total)}", ha="center", fontsize=11, fontweight="bold")
style_ax(ax, "New courses released per year, by technology", "Release year", "Courses")
ax.legend(frameon=False, ncol=2, fontsize=9)
facts["growth"] = growth
charts["growth"] = save(fig, "06_catalog_growth.png")

# ---------------------------------------------------------------------------
# 07 Path funnels
# ---------------------------------------------------------------------------
PATH_LABEL = {"backend-python-golang": "Backend (Python + Go)", "backend-python-typescript": "Backend (Python + TypeScript)",
              "data-analyst-python": "Data Analyst (Python)", "devops-python-golang": "DevOps (Python + Go)"}
fig, ax = figure()
funnels = {}
for i, (slug, g) in enumerate(path_courses.groupby("path_slug")):
    g = g.sort_values("position")
    funnels[slug] = g
    ax.plot(g["position"], g["num_enrolled"], marker="o", lw=2.2, color=PALETTE[i], label=PATH_LABEL.get(slug, g["path_title"].iloc[0]))
    if slug == "backend-python-golang":
        # Courses that pull learners in on their own show up as peaks mid-path.
        prev = g["num_enrolled"].shift(1)
        for _, r in g[(g["position"] > 3) & (g["num_enrolled"] > prev * 2)].iterrows():
            ax.annotate(r.title, (r.position, r.num_enrolled), textcoords="offset points", xytext=(0, 9), ha="center", fontsize=8.5, color=PALETTE[i])
    ax.annotate(fmt_int(g["num_enrolled"].iloc[-1]), (g["position"].iloc[-1], g["num_enrolled"].iloc[-1]),
                textcoords="offset points", xytext=(6, -2), fontsize=9, color=PALETTE[i])
first = path_courses.sort_values("position").iloc[0]
ax.annotate(f"{first.title}: {fmt_int(first.num_enrolled)}", (1, first.num_enrolled), textcoords="offset points", xytext=(10, 4), fontsize=9.5)
ax.set_yscale("log")
ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: fmt_int(v)))
style_ax(ax, "Enrollments along each career path, course by course", "Position of the course in the path", "Enrollments (log scale)")
ax.legend(frameon=False, fontsize=10)
facts["funnels"] = funnels
charts["funnels"] = save(fig, "07_path_funnels.png")

# ---------------------------------------------------------------------------
# 08 Lesson mix by technology
# ---------------------------------------------------------------------------
mix = lessons.pivot_table(index="tech", columns="kind", values="uuid", aggfunc="count", fill_value=0)
mix_pct = mix.div(mix.sum(axis=1), axis=0) * 100
mix_pct = mix_pct.loc[mix.sum(axis=1).sort_values().index]
fig, ax = figure()
left = np.zeros(len(mix_pct))
for kind in [k for k in KIND_LABEL if k in mix_pct.columns] + [k for k in mix_pct.columns if k not in KIND_LABEL]:
    vals = mix_pct[kind].values
    ax.barh(mix_pct.index, vals, left=left, color=KIND_COLOR.get(kind, MUTED), label=KIND_LABEL.get(kind, kind))
    for y, (l, v) in enumerate(zip(left, vals)):
        if v >= 7:
            ax.text(l + v / 2, y, f"{v:.0f}%", ha="center", va="center", color="white", fontsize=9, fontweight="bold")
    left += vals
for y, tech in enumerate(mix_pct.index):
    ax.text(101, y, f"{int(mix.loc[tech].sum())} lessons", va="center", fontsize=9)
ax.set_xlim(0, 112)
style_ax(ax, "How each technology is taught: share of lesson types", "Share of lessons (%)", "")
ax.legend(frameon=False, ncol=5, loc="upper center", bbox_to_anchor=(0.45, -0.07), fontsize=9.5)
facts["mix"] = mix
charts["mix"] = save(fig, "08_lesson_mix.png")

# ---------------------------------------------------------------------------
# 09 Difficulty by course
# ---------------------------------------------------------------------------
diff = lessons[lessons["difficulty"] > 0]  # 0 means the lesson has no difficulty score yet
order = diff.groupby("course_title")["difficulty"].median().sort_values()
fig, ax = figure()
data = [diff.loc[diff["course_title"] == c, "difficulty"].values for c in order.index]
bp = ax.boxplot(data, vert=False, patch_artist=True, widths=0.6, showfliers=False)
for patch in bp["boxes"]:
    patch.set_facecolor("#AED6F1")
    patch.set_edgecolor(ACCENT)
ax.set_yticks(range(1, len(order) + 1), order.index, fontsize=8)
for i, m in enumerate(order.values, 1):
    ax.text(ax.get_xlim()[1] * 0.99, i, f"median {m:.0f}", va="center", ha="right", fontsize=7.5, color=MUTED)
style_ax(ax, "Lesson difficulty by course (boot.dev's own difficulty score; boxes = middle 50% of lessons)", "Difficulty score", "")
facts["difficulty"] = order
charts["difficulty"] = save(fig, "09_difficulty_by_course.png")

# ---------------------------------------------------------------------------
# 10 Free lessons
# ---------------------------------------------------------------------------
free = lessons.groupby("course_title").agg(free=("is_free", "sum"), total=("uuid", "count"))
free["pct"] = free["free"] / free["total"] * 100
free = free.join(courses.set_index("title")[["num_enrolled"]]).sort_values("num_enrolled", ascending=False).head(20).iloc[::-1]
fig, ax = figure()
bars = ax.barh(free.index, free["pct"], color=np.where(free["pct"] > 0, "#27AE60", MUTED))
for b, (_, r) in zip(bars, free.iterrows()):
    ax.text(b.get_width() + 0.8, b.get_y() + b.get_height() / 2, f"{r.pct:.0f}%  ({int(r.free)} of {int(r.total)} lessons)", va="center", fontsize=9.5)
ax.set_xlim(0, max(100, free["pct"].max() * 1.25))
style_ax(ax, "Free lessons in the 20 most-enrolled courses (everything else needs a membership to submit)", "Free lessons (%)", "")
overall_free = lessons["is_free"].mean() * 100
# The rule behind the free tier: which chapters are free in courses that are only partly free.
chapter_pos = q("SELECT uuid AS chapter_uuid, position AS chapter_position FROM chapters")
lc = lessons.merge(chapter_pos, on="chapter_uuid", how="left")
share = lc.groupby("course_slug")["is_free"].mean()
partly = lc[lc["course_slug"].isin(share[(share > 0) & (share < 1)].index)]
by_chapter = partly.groupby("chapter_position")["is_free"].mean()
free_chapters = 0
while free_chapters + 1 in by_chapter.index and by_chapter[free_chapters + 1] == 1:
    free_chapters += 1
fully_free = courses[courses["slug"].isin(share[share == 1].index)]["title"].tolist()
facts["free"] = (free, overall_free, int(lessons["is_free"].sum()))
facts["free_rule"] = (free_chapters, int(((share > 0) & (share < 1)).sum()), fully_free, int((share == 0).sum()))
charts["free"] = save(fig, "10_free_lessons.png")

# ---------------------------------------------------------------------------
# 11 Skill topics
# ---------------------------------------------------------------------------
tags = topics["topic"].str.strip()
display = tags.groupby(tags.str.lower()).agg(lambda s: s.value_counts().index[0])  # most common original casing
top_topics = tags.str.lower().value_counts().head(25).rename(index=display).iloc[::-1]
fig, ax = figure()
bars = ax.barh(top_topics.index, top_topics.values, color=ACCENT)
label_bars(ax, bars, fmt=lambda v: f"{v:.0f}")
ax.set_xlim(0, top_topics.max() * 1.1)
style_ax(ax, "The 25 skills tagged most often across all lessons", "Lessons tagged", "")
facts["topics"] = top_topics.iloc[::-1]
charts["topics"] = save(fig, "11_top_skills.png")

# ---------------------------------------------------------------------------
# 12 Learner geography from reviews
# ---------------------------------------------------------------------------
geo = reviews["country"].fillna("Not given").value_counts()
geo_known = geo.drop(labels=[c for c in ("Other/unknown", "Not given") if c in geo.index])
top_geo = geo_known.head(15).iloc[::-1]
fig, ax = figure()
bars = ax.barh(top_geo.index, top_geo.values, color="#2E86C1")
total_reviews = int(geo.sum())
for b in bars:
    ax.text(b.get_width() + 2, b.get_y() + b.get_height() / 2, f"{b.get_width():.0f}  ({b.get_width() / total_reviews * 100:.1f}%)", va="center", fontsize=9.5)
ax.set_xlim(0, top_geo.max() * 1.2)
style_ax(ax, f"Where reviewers are from (all course reviews, n = {total_reviews:,})", "Reviews", "")
facts["geo"] = (geo_known, total_reviews, int(geo.get("Other/unknown", 0) + geo.get("Not given", 0)))
charts["geo"] = save(fig, "12_learner_geography.png")

# ---------------------------------------------------------------------------
# 13 Blog focus
# ---------------------------------------------------------------------------
heat = blog.pivot_table(index="category", columns="year", values="uuid", aggfunc="count", fill_value=0)
heat = heat.loc[heat.sum(axis=1).sort_values(ascending=False).index]
fig, ax = figure()
im = ax.imshow(heat.values, aspect="auto", cmap="Blues")
ax.set_xticks(range(len(heat.columns)), [str(int(c)) for c in heat.columns])
ax.set_yticks(range(len(heat.index)), heat.index)
for y in range(heat.shape[0]):
    for x in range(heat.shape[1]):
        v = heat.values[y, x]
        if v:
            ax.text(x, y, str(v), ha="center", va="center", fontsize=9, color="white" if v > heat.values.max() * 0.5 else "#1B2631")
style_ax(ax, "Blog posts per category and year: where the content marketing is going", "Year", "")
fig.colorbar(im, ax=ax, shrink=0.6, label="Posts")
facts["blog"] = heat
charts["blog"] = save(fig, "13_blog_focus.png")

# ---------------------------------------------------------------------------
# 14 Pricing
# ---------------------------------------------------------------------------
individual = pricing[pricing["audience"] == "individual"]
latest = individual[individual["observed_at"] == individual["observed_at"].max()] if len(individual) else individual
team = pricing[pricing["audience"] == "team"]
team = team[team["observed_at"] == team["observed_at"].max()] if len(team) else team
fig, ax = figure()
if len(latest):
    p = latest.pivot_table(index="interval", columns="price_kind", values="amount_per_month", aggfunc="first").reindex(["month", "year"])
    x = np.arange(len(p))
    w = 0.36
    currency = latest["currency"].iloc[0]
    for i, (kind, color) in enumerate([("full", MUTED), ("offered", "#27AE60")]):
        if kind in p.columns:
            bars = ax.bar(x + (i - 0.5) * w, p[kind], w, color=color, label="List price" if kind == "full" else "Price offered to this region")
            for b in bars:
                usd = b.get_height() / AZN_PER_USD if currency == "AZN" else None
                ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.8,
                        f"{b.get_height():.2f} {currency}" + (f"\n≈ ${usd:.2f}" if usd else ""), ha="center", fontsize=10)
    if {"full", "offered"} <= set(p.columns):
        for xi, (_, r) in zip(x, p.iterrows()):
            ax.text(xi, max(r.full, r.offered) * 1.18, f"{(1 - r.offered / r.full) * 100:.0f}% regional discount", ha="center", fontsize=11, fontweight="bold", color="#C0392B")
    ax.set_xticks(x, ["Monthly plan", "Annual plan (per month)"])
    ax.set_ylim(0, p.max().max() * 1.35)
    ax.legend(frameon=False)
    facts["pricing"] = latest
style_ax(ax, "Membership price per month, as offered when crawling from Azerbaijan", "", "Price per month")
charts["pricing"] = save(fig, "14_pricing.png")

# ---------------------------------------------------------------------------
# 15 Freshness
# ---------------------------------------------------------------------------
fresh = courses.dropna(subset=["major_update"]).copy()
fresh["months_since_major"] = ((now - fresh["major_update"]).dt.days / 30.44).round(1)
fresh["months_since_any"] = ((now - fresh["updated"]).dt.days / 30.44).round(1)
fresh = fresh.sort_values("months_since_major")
fig, ax = figure()
ax.barh(fresh["title"], fresh["months_since_major"], color=np.where(fresh["months_since_major"] <= 12, "#27AE60", np.where(fresh["months_since_major"] <= 24, "#F39C12", "#C0392B")))
ax.invert_yaxis()
ax.set_yticks(range(len(fresh)), fresh["title"], fontsize=7.5)
for y, v in enumerate(fresh["months_since_major"]):
    ax.text(v + 0.3, y, f"{v:.0f}", va="center", fontsize=7.5)
style_ax(ax, "Months since each course's last major update (green ≤ 12, amber ≤ 24, red older)", "Months", "")
facts["fresh"] = fresh
charts["fresh"] = save(fig, "15_content_freshness.png")

# ---------------------------------------------------------------------------
# 16 Rating vs demand
# ---------------------------------------------------------------------------
rated = courses.dropna(subset=["rating_avg"])
fig, ax = figure()
for i, (kind, g) in enumerate(rated.groupby("type")):
    ax.scatter(g["num_enrolled"], g["rating_avg"], s=np.sqrt(g["rating_count"]) * 6 + 30, color=PALETTE[i], alpha=0.75, label=kind, edgecolor="white")
for _, r in pd.concat([rated.nlargest(6, "num_enrolled"), rated.nsmallest(5, "rating_avg")]).drop_duplicates("uuid").iterrows():
    ax.annotate(r.title, (r.num_enrolled, r.rating_avg), textcoords="offset points", xytext=(8, 4), fontsize=8.5)
ax.set_xscale("log")
ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: fmt_int(v)))
style_ax(ax, "Average rating vs enrollments (bubble size = number of ratings)", "Enrollments (log scale)", "Average rating (out of 5)")
ax.legend(frameon=False)
facts["rated"] = rated
charts["rating"] = save(fig, "16_rating_vs_enrollment.png")

# ---------------------------------------------------------------------------
# 17 Hands-on depth
# ---------------------------------------------------------------------------
code = lessons[lessons["kind"].isin(["code_tests", "code_output", "code_sql"])]
depth = code.groupby("tech").agg(editable=("editable_lines", "median"), provided=("readonly_lines", "median"),
                                 readme_words=("readme_words", "median"), lessons=("uuid", "count"))
depth = depth[depth["lessons"] >= 10].sort_values("provided")
fig, ax = figure()
y = np.arange(len(depth))
ax.barh(y - 0.2, depth["editable"], 0.4, color="#2E86C1", label="Code you start from and edit (lines)")
ax.barh(y + 0.2, depth["provided"], 0.4, color=ACCENT, label="Provided read-only code: tests, harness, schema (lines)")
for yi, (_, r) in zip(y, depth.iterrows()):
    ax.text(r.editable + 1, yi - 0.2, f"{r.editable:.0f}", va="center", fontsize=9)
    ax.text(r.provided + 1, yi + 0.2, f"{r.provided:.0f}  ·  {int(r.lessons)} coding lessons · {r.readme_words:.0f}-word brief", va="center", fontsize=9)
ax.set_yticks(y, depth.index)
ax.set_xlim(0, depth[["editable", "provided"]].max().max() * 1.6)
style_ax(ax, "Median size of a coding exercise by technology", "Lines (median per lesson)", "")
ax.legend(frameon=False, loc="lower right")
facts["depth"] = depth
charts["depth"] = save(fig, "17_exercise_depth.png")

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
print("Writing docs/REPORT.md...")
bt = facts["by_tech"]
top1 = facts["top"].iloc[0]
vel_top = facts["velocity"].head(5)
mix = facts["mix"]
mix_share = (mix.sum() / mix.values.sum() * 100).sort_values(ascending=False)
funnel_lines = []
months = paths.set_index("slug")["estimated_months"]
for slug, g in facts["funnels"].items():
    g = g.dropna(subset=["num_enrolled"])
    first, second = g.iloc[0], g.iloc[1]
    weakest = g.loc[g["num_enrolled"].idxmin()]
    funnel_lines.append(
        f"| {PATH_LABEL.get(slug, slug)} | {len(g)} | {months.get(slug, float('nan')):.0f} | {second.title}: {fmt_int(second.num_enrolled)} "
        f"({second.num_enrolled / first.num_enrolled * 100:.0f}% of course 1) | {fmt_int(g['num_enrolled'].median())} | "
        f"{weakest.title}: {fmt_int(weakest.num_enrolled)} | {fmt_int(g['num_enrolled'].iloc[-1])} |")
geo_known, total_reviews, unknown = facts["geo"]
plat = platform.iloc[-1] if len(platform) else None
blog_2026 = blog[blog["year"] == blog["year"].max()]["category"].value_counts()
free_tbl, overall_free, free_n = facts["free"]
p_latest = facts.get("pricing")


def pct(a, b):
    return f"{a / b * 100:.1f}%"


lines = [
    "# Boot.dev Catalogue Intelligence Report",
    f"### All {len(courses)} courses, {len(lessons):,} lessons — snapshot {snapshot}",
    "",
    "## Executive Summary",
    "",
    f"- **{fmt_int(total_enrolled)} course enrollments** across {len(courses)} courses; **{bt.index[0]}** alone accounts for "
    f"{pct(bt['enrolled'].iloc[0], total_enrolled)} ({fmt_int(bt['enrolled'].iloc[0])}), led by *{top1.title}* with {fmt_int(top1.num_enrolled)}.",
    f"- Beyond the first language, the most-enrolled skills are foundations: " + ", ".join(
        f"{t} ({fmt_int(bt.loc[t, 'enrolled'])})" for t in bt.index[1:5]) + ".",
    f"- Fastest-growing by enrollments per month since launch: " + ", ".join(
        f"*{r.title}* ({fmt_int(r.per_month)}/mo)" for _, r in vel_top.iterrows()) + ".",
    f"- The catalogue keeps expanding: {int(facts['growth'].loc[facts['growth'].index.max()].sum())} new courses in {int(facts['growth'].index.max())} "
    f"({', '.join(sorted(set(courses[courses['year'] == courses['year'].max()]['tech'])))}).",
    f"- Teaching is hands-on: {sum(mix_share.get(k, 0) for k in HANDS_ON):.0f}% of lessons are exercises checked automatically "
    f"(code tests or output {mix_share.get('code_tests', 0) + mix_share.get('code_output', 0):.0f}%, command-line/HTTP checks on the learner's own machine "
    f"{mix_share.get('cli', 0):.0f}%, SQL and shell {mix_share.get('code_sql', 0) + mix_share.get('shell', 0):.0f}%); "
    f"{mix_share.get('quiz', 0):.0f}% are quizzes and {mix_share.get('interview', 0) + mix_share.get('text_input', 0):.0f}% AI interview or free-text lessons.",
    f"- The free tier follows one rule: the first {facts['free_rule'][0]} chapters of every course are free to submit, the rest needs a membership "
    f"({free_n:,} lessons, {overall_free:.0f}% of all); {len(facts['free_rule'][2])} project courses are free in full.",
]
if plat is not None:
    lines.append(f"- Platform scale: **{int(plat.registered_students_alltime):,} registered students** all-time; on the crawl day "
                 f"{int(plat.lessons_completed_today):,} lessons were completed and {int(plat.ai_tutor_chats_today):,} AI-tutor chats held by "
                 f"{pd.to_datetime(plat.observed_at):%H:%M} UTC.")
if p_latest is not None and len(p_latest):
    full_m = p_latest[(p_latest.price_kind == "full") & (p_latest.interval == "month")]["amount"]
    off_m = p_latest[(p_latest.price_kind == "offered") & (p_latest.interval == "month")]["amount"]
    if len(full_m) and len(off_m):
        lines.append(f"- Regional pricing: from Azerbaijan the monthly plan costs {off_m.iloc[0]:.0f} {p_latest.currency.iloc[0]} "
                     f"instead of {full_m.iloc[0]:.0f} ({(1 - off_m.iloc[0] / full_m.iloc[0]) * 100:.0f}% off).")
lines += [
    "",
    "## Method",
    "",
    f"Every public catalogue page of boot.dev was crawled between {meta.get('crawl_first_fetch')} and {meta.get('crawl_last_fetch')} "
    f"({done_pages:,} of {total_pages:,} pages stored): the course catalogue, each course page, every lesson, the four career paths, "
    "teacher pages, pricing, platform activity counters, the most recent reviews of every course and all blog listings. "
    "Enrollment counts are all-time totals as published by the site. Reviews keep rating, date, text and country only.",
    "",
    f"## 1. What was collected\n\n![Dataset overview](../charts/{charts['overview']})\n",
    "| Table | Rows |", "|---|---|",
    *[f"| {k} | {v:,} |" for k, v in counts.items()],
    "",
    f"## 2. Demand by technology\n\n![Enrollments by technology](../charts/{charts['by_tech']})\n",
    "| Technology | Courses | Lessons | Hours | Enrollments | Share |", "|---|---|---|---|---|---|",
    *[f"| {t} | {int(r.courses)} | {int(r.lessons)} | {r.hours:.0f} | {fmt_int(r.enrolled)} | {pct(r.enrolled, total_enrolled)} |" for t, r in bt.iterrows()],
    "",
    f"## 3. The most-enrolled courses\n\n![Top courses](../charts/{charts['top']})\n",
    "| Course | Type | Technology | Level | Enrollments | Rating |", "|---|---|---|---|---|---|",
    *[f"| {r.title} | {r.type} | {r.tech} | {r.skill_level} | {fmt_int(r.num_enrolled)} | "
      f"{'' if pd.isna(r.rating_avg) else f'{r.rating_avg:.2f} ({int(r.rating_count):,})'} |" for _, r in facts["top"].iterrows()],
    "",
    f"## 4. Supply vs demand\n\n![Supply vs demand](../charts/{charts['supply']})\n",
    "Enrollments per hour of content show where the catalogue is ahead of or behind demand:",
    "",
    "| Technology | Hours | Enrollments | Enrollments per content hour |", "|---|---|---|---|",
    *[f"| {t} | {r.hours:.0f} | {fmt_int(r.enrolled)} | {fmt_int(r.enrolled_per_hour)} |" for t, r in facts["supply"].iterrows()],
    "",
    f"## 5. What is growing fastest\n\n![Enrollment velocity](../charts/{charts['velocity']})\n",
    "| Course | Launched | Enrollments | Per month since launch |", "|---|---|---|---|",
    *[f"| {r.title} | {r.released:%Y-%m} | {fmt_int(r.num_enrolled)} | {fmt_int(r.per_month)} |" for _, r in facts["velocity"].head(12).iterrows()],
    "",
    f"## 6. Catalogue growth\n\n![Catalogue growth](../charts/{charts['growth']})\n",
    f"## 7. Career path funnels\n\n![Path funnels](../charts/{charts['funnels']})\n",
    f"Every path starts with *{facts['funnels'][next(iter(facts['funnels']))]['title'].iloc[0]}* "
    f"({fmt_int(facts['funnels'][next(iter(facts['funnels']))]['num_enrolled'].iloc[0])}) and ends with *{facts['funnels'][next(iter(facts['funnels']))]['title'].iloc[-1]}*.",
    "",
    "| Path | Courses | Months | Course 2 | Median course | Least-enrolled course | Last course |", "|---|---|---|---|---|---|---|",
    *funnel_lines,
    "",
    f"## 8. How lessons are taught\n\n![Lesson mix](../charts/{charts['mix']})\n",
    "| Lesson type | Lessons | Share |", "|---|---|---|",
    *[f"| {KIND_LABEL.get(k, k)} | {int(mix[k].sum())} | {v:.1f}% |" for k, v in mix_share.items()],
    "",
    f"## 9. Difficulty\n\n![Difficulty by course](../charts/{charts['difficulty']})\n",
    f"Hardest courses by median lesson difficulty: " + ", ".join(f"{c} ({v:.0f})" for c, v in facts["difficulty"].iloc[::-1].head(5).items()) + ". "
    f"Easiest: " + ", ".join(f"{c} ({v:.0f})" for c, v in facts["difficulty"].head(5).items()) + ".",
    "",
    f"## 10. The free tier\n\n![Free lessons](../charts/{charts['free']})\n",
    f"{free_n:,} of {len(lessons):,} lessons ({overall_free:.1f}%) can be submitted without a membership. In all {facts['free_rule'][1]} courses that are "
    f"partly free, exactly the first {facts['free_rule'][0]} chapters are free; {len(facts['free_rule'][2])} courses are free in full "
    f"({', '.join(facts['free_rule'][2])}); {facts['free_rule'][3]} have no free lessons.",
    "",
    f"## 11. Skills emphasised\n\n![Top skills](../charts/{charts['topics']})\n",
    "| Skill tag | Lessons |", "|---|---|",
    *[f"| {t} | {n} |" for t, n in facts["topics"].head(15).items()],
    "",
    f"## 12. Learner geography\n\n![Learner geography](../charts/{charts['geo']})\n",
    f"Based on all {total_reviews:,} course reviews ({unknown:,} without a recognisable country). "
    "Reviewers are engaged learners, not a random sample of all students.",
    "",
    "| Country | Reviews | Share |", "|---|---|---|",
    *[f"| {c} | {n} | {pct(n, total_reviews)} |" for c, n in geo_known.head(12).items()],
    "",
    f"## 13. Content marketing focus\n\n![Blog focus](../charts/{charts['blog']})\n",
    f"Posts in {int(blog['year'].max())} by category: " + ", ".join(f"{c} ({n})" for c, n in blog_2026.items()) + ".",
    "",
    f"## 14. Pricing\n\n![Pricing](../charts/{charts['pricing']})\n",
    "Prices are shown as the site offered them to a visitor in Azerbaijan; the site adjusts prices by region.",
    "",
    *([f"Team plans ({team['product_name'].iloc[0]}): " + "; ".join(
        f"{r.interval}ly {r.amount:,.2f} {r.currency} ({r.price_kind})" for _, r in team.iterrows())] if len(team) else []),
    "",
    f"## 15. Content freshness\n\n![Freshness](../charts/{charts['fresh']})\n",
    f"{int((facts['fresh']['months_since_major'] <= 12).sum())} of {len(facts['fresh'])} courses had a major update in the last 12 months; "
    f"{int((facts['fresh']['months_since_any'] <= 1).sum())} were edited in the last month.",
    "",
    f"## 16. Ratings vs demand\n\n![Ratings](../charts/{charts['rating']})\n",
    f"{len(facts['rated'])} courses have ratings (average of averages {facts['rated']['rating_avg'].mean():.2f}); "
    f"{len(courses) - len(facts['rated'])} newer courses have none yet.",
    "",
    f"## 17. Exercise depth\n\n![Exercise depth](../charts/{charts['depth']})\n",
    "",
    "## So what?",
    "",
    "- **Entry demand is Python-first.** The beginner Python course is the funnel top for the whole platform; most learners never get past the first course of a path.",
    "- **Foundations sell.** Linux, Git and SQL out-enroll most language tracks: tooling and data skills are in demand alongside languages.",
    "- **Go is the backend specialisation.** It has the second-largest catalogue and is the path's second language, but enrollments drop steeply after *Learn Go*.",
    "- **Watch the new launches.** Enrollment velocity of recent courses (AI agents, cloud, data) is the best early signal of where demand is moving.",
    "- **Monitoring signals:** re-run the crawler with `--refresh snapshots` to track enrollments, ratings, pricing and daily activity over time.",
    "",
    "## Appendix: key metrics",
    "",
    "| Metric | Value |", "|---|---|",
    f"| Courses | {len(courses)} |",
    f"| Chapters | {counts['chapters']} |",
    f"| Lessons | {len(lessons):,} |",
    f"| Quiz questions | {counts['quiz_questions']:,} |",
    f"| Code files | {counts['lesson_files']:,} |",
    f"| Enrollments (sum over courses) | {total_enrolled:,} |",
    f"| Median enrollments per course | {int(courses['num_enrolled'].median()):,} |",
    f"| Median lessons per course | {int(courses['num_lessons'].median())} |",
    f"| Median lesson difficulty | {lessons['difficulty'].median():.0f} |",
    f"| Reviews sampled | {len(reviews):,} |",
    f"| Blog posts | {len(blog)} |",
    "",
    "---",
    f"*Generated by `scripts/generate_charts.py` on {datetime.now(timezone.utc):%Y-%m-%d} from `data/bootdev.db`. "
    "Requires pandas, matplotlib and numpy (see `requirements.txt`).*",
]
(DOCS / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Done.")
