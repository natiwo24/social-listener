"""Generate local HTML reports and JSON/CSV exports."""

import argparse
import csv
import html
import io
import json
import logging
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlparse

from src.config import get_config
from src.database.db_manager import DatabaseManager

logger = logging.getLogger(__name__)

EXPORT_FIELDS = (
    "id",
    "platform",
    "source",
    "title",
    "content",
    "author",
    "url",
    "score",
    "created_at",
    "collected_at",
    "processed",
    "sentiment",
    "topics",
    "summary",
    "analyzed_at",
)


def export_rows(rows: List[Dict], output_format: str) -> str:
    """Serialize report rows as JSON or CSV."""
    if output_format == "json":
        return json.dumps(rows, indent=2, ensure_ascii=False)
    if output_format == "csv":
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=EXPORT_FIELDS, extrasaction="ignore")
        writer.writeheader()
        safe_rows = (
            {
                key: "'{}".format(value)
                if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@"))
                else value
                for key, value in row.items()
            }
            for row in rows
        )
        writer.writerows(safe_rows)
        return buffer.getvalue()
    raise ValueError(f"Unsupported export format: {output_format}")


def render_html_report(rows: List[Dict]) -> str:
    """Render a self-contained, filterable dashboard for collected posts."""
    analyses = [row for row in rows if row.get("sentiment")]
    sentiments = Counter(row["sentiment"] for row in analyses)
    days = Counter(
        str(row.get("collected_at") or row.get("created_at") or "")[:10]
        for row in rows
    )
    date_labels = sorted(day for day in days if day)
    max_count = max((days[day] for day in date_labels), default=1)
    bars = "".join(
        '<div class="bar-item"><span>{}</span><div class="bar" style="width:{}%"></div>'
        '<strong>{}</strong></div>'.format(
            html.escape(day),
            round(days[day] / max_count * 100),
            days[day],
        )
        for day in date_labels[-14:]
    ) or "<p>No collected posts in this period.</p>"

    table_rows = []
    for row in rows:
        title = row.get("title") or "(untitled)"
        url = row.get("url") or ""
        safe_title = html.escape(str(title))
        url_scheme = urlparse(str(url)).scheme.lower()
        safe_url = str(url) if url_scheme in {"http", "https"} else ""
        title_cell = (
            f'<a href="{html.escape(safe_url, quote=True)}" rel="noopener noreferrer">'
            f"{safe_title}</a>"
            if safe_url
            else safe_title
        )
        table_rows.append(
            '<tr data-platform="{platform}" data-sentiment="{sentiment}">'
            "<td>{date}</td><td>{platform}</td><td>{source}</td>"
            "<td>{title}</td><td>{score}</td><td>{sentiment}</td>"
            "<td>{summary}</td></tr>".format(
                date=html.escape(str(row.get("collected_at") or "")[:10]),
                platform=html.escape(str(row.get("platform") or "")),
                source=html.escape(str(row.get("source") or "")),
                title=title_cell,
                score=html.escape(str(row.get("score") or 0)),
                sentiment=html.escape(str(row.get("sentiment") or "unprocessed")),
                summary=html.escape(str(row.get("summary") or "")),
            )
        )
    table_body = "\n".join(table_rows) or (
        '<tr><td colspan="7">No posts found for this period.</td></tr>'
    )

    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Social Listener report</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;margin:2rem auto;max-width:1200px;padding:0 1rem;color:#172b4d}}
h1,h2{{line-height:1.2}} .cards{{display:flex;flex-wrap:wrap;gap:1rem}}
.card{{background:#f4f7fb;border-radius:.5rem;padding:1rem;min-width:130px}}
.value{{font-size:1.6rem;font-weight:700}} .filters{{display:flex;gap:.75rem;margin:1rem 0}}
input,select{{font:inherit;padding:.45rem}} .bar-item{{display:flex;align-items:center;gap:.6rem;margin:.3rem 0}}
.bar-item span{{width:7rem}} .bar{{background:#0969da;height:1rem;min-width:2px}}
table{{border-collapse:collapse;width:100%;margin-top:1rem}} th,td{{border-bottom:1px solid #d8dee8;padding:.55rem;text-align:left;vertical-align:top}}
th{{background:#f4f7fb}} td:last-child{{max-width:28rem}} .muted{{color:#57606a}}
</style>
</head>
<body>
<h1>Social Listener report</h1>
<p class="muted">Generated {generated}. Summaries and sentiment are model-generated and may be inaccurate.</p>
<section class="cards" aria-label="Summary metrics">
<div class="card"><div class="value">{posts}</div><div>Posts collected</div></div>
<div class="card"><div class="value">{analyzed}</div><div>Posts analyzed</div></div>
<div class="card"><div class="value">{positive}</div><div>Positive</div></div>
<div class="card"><div class="value">{neutral}</div><div>Neutral</div></div>
<div class="card"><div class="value">{negative}</div><div>Negative</div></div>
</section>
<h2>Collection trend</h2>
<div aria-label="Posts collected per day">{bars}</div>
<h2>Posts</h2>
<div class="filters">
<label>Search <input id="search" type="search" placeholder="Title, source, summary"></label>
<label>Platform <select id="platform"><option value="">All</option></select></label>
<label>Sentiment <select id="sentiment"><option value="">All</option></select></label>
</div>
<table>
<thead><tr><th>Date</th><th>Platform</th><th>Source</th><th>Title</th><th>Score</th><th>Sentiment</th><th>Summary</th></tr></thead>
<tbody id="posts">{table_body}</tbody>
</table>
<script>
const rows=[...document.querySelectorAll("#posts tr[data-platform]")];
const platform=document.querySelector("#platform"), sentiment=document.querySelector("#sentiment");
for (const value of [...new Set(rows.map(row=>row.dataset.platform))].sort()) {{
  const option=document.createElement("option"); option.value=value; option.textContent=value; platform.append(option);
}}
for (const value of [...new Set(rows.map(row=>row.dataset.sentiment))].sort()) {{
  const option=document.createElement("option"); option.value=value; option.textContent=value; sentiment.append(option);
}}
function filterRows() {{
  const query=document.querySelector("#search").value.toLowerCase();
  for (const row of rows) {{
    row.hidden=(platform.value && row.dataset.platform!==platform.value)
      || (sentiment.value && row.dataset.sentiment!==sentiment.value)
      || !row.textContent.toLowerCase().includes(query);
  }}
}}
document.querySelector("#search").addEventListener("input",filterRows);
platform.addEventListener("change",filterRows);
sentiment.addEventListener("change",filterRows);
</script>
</body>
</html>""".format(
        generated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        posts=len(rows),
        analyzed=len(analyses),
        positive=sentiments["positive"],
        neutral=sentiments["neutral"],
        negative=sentiments["negative"],
        bars=bars,
        table_body=table_body,
    )


def main(argv=None) -> int:
    """Run the report CLI."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=("html", "json", "csv"), default="html")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.days < 1:
        parser.error("--days must be at least 1")

    config = get_config()
    since = (datetime.now(timezone.utc) - timedelta(days=args.days)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    rows = DatabaseManager(config.DB_PATH).get_report_rows(since=since)
    content = render_html_report(rows) if args.format == "html" else export_rows(rows, args.format)
    if args.output:
        args.output.write_text(content, encoding="utf-8")
        logger.info("Wrote %s report with %d posts to %s", args.format, len(rows), args.output)
    else:
        print(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
