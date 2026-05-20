"""
Generates the final HTML QA report from all page analysis results.
"""

from datetime import datetime
from pathlib import Path

from jinja2 import Template

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>Drawing QA Report</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 0; background: #f5f5f5; color: #222; }
    header { background: #1a1a2e; color: white; padding: 24px 32px; }
    header h1 { margin: 0; font-size: 1.6rem; }
    header p { margin: 4px 0 0; opacity: 0.7; font-size: 0.9rem; }
    .summary-bar { display: flex; gap: 24px; padding: 16px 32px; background: white; border-bottom: 1px solid #ddd; }
    .stat { text-align: center; }
    .stat .num { font-size: 2rem; font-weight: bold; }
    .stat .label { font-size: 0.8rem; color: #666; }
    .red { color: #c0392b; } .green { color: #27ae60; } .orange { color: #e67e22; }
    .page-section { margin: 24px 32px; background: white; border-radius: 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); overflow: hidden; }
    .page-header { padding: 14px 20px; font-size: 1.1rem; font-weight: bold; display: flex; justify-content: space-between; align-items: center; }
    .ok { background: #eafaf1; } .bad { background: #fdf2f2; }
    .comparison-img { width: 100%; display: block; border-top: 1px solid #eee; }
    .issues-list { padding: 16px 20px; }
    .issue-card { border-left: 5px solid; border-radius: 4px; padding: 12px 16px; margin-bottom: 12px; }
    .HIGH  { border-color: #e74c3c; background: #fff5f5; }
    .MEDIUM{ border-color: #f39c12; background: #fffbf0; }
    .LOW   { border-color: #3498db; background: #f0f7ff; }
    .issue-type { font-weight: bold; font-size: 0.85rem; text-transform: uppercase; letter-spacing: 0.5px; }
    .issue-zone { display: inline-block; background: #1a1a2e; color: #fff; font-size: 0.75rem; font-weight: bold; padding: 2px 8px; border-radius: 4px; margin-right: 8px; letter-spacing: 0.5px; }
    .issue-loc { color: #666; font-size: 0.85rem; margin: 2px 0 6px; }
    .issue-desc { margin: 0 0 8px; }
    .diff-row { display: flex; gap: 16px; font-size: 0.85rem; }
    .diff-ref { color: #27ae60; } .diff-creo { color: #c0392b; }
    .no-issues { padding: 16px 20px; color: #27ae60; font-weight: bold; }
    .summary-text { padding: 12px 20px; font-size: 0.9rem; color: #555; border-top: 1px solid #f0f0f0; font-style: italic; }
    .zone-key { padding: 10px 20px; font-size: 0.8rem; color: #555; background: #fafafa; border-top: 1px solid #eee; }
    .zone-key code { background: #eee; padding: 1px 5px; border-radius: 3px; font-weight: bold; }
  </style>
</head>
<body>
<header>
  <h1>🔍 Engineering Drawing QA Report</h1>
  <p>Generated: {{ generated_at }} &nbsp;|&nbsp; Pages analyzed: {{ total_pages }} &nbsp;|&nbsp; Total issues: {{ total_issues }}</p>
</header>

<div class="summary-bar">
  <div class="stat"><div class="num red">{{ high_count }}</div><div class="label">HIGH</div></div>
  <div class="stat"><div class="num orange">{{ medium_count }}</div><div class="label">MEDIUM</div></div>
  <div class="stat"><div class="num" style="color:#3498db">{{ low_count }}</div><div class="label">LOW</div></div>
  <div class="stat"><div class="num green">{{ ok_pages }}</div><div class="label">CLEAN PAGES</div></div>
  <div class="stat"><div class="num red">{{ bad_pages }}</div><div class="label">PAGES WITH ISSUES</div></div>
</div>

{% for page in pages %}
<div class="page-section">
  <div class="page-header {{ 'bad' if page.page_has_issues else 'ok' }}">
    <span>Page {{ page.page }}{% if page.tile %} — Tile {{ page.tile }}{% endif %}</span>
    <span>{{ '⚠ ' + page.issues|length|string + ' issue(s)' if page.page_has_issues else '✅ No issues' }}</span>
  </div>

  {% if page.comparison_image %}
  <img class="comparison-img" src="{{ page.comparison_image }}" alt="Page {{ page.page }} comparison">
  {% endif %}

  {% if page.page_has_issues %}
  <div class="issues-list">
    {% for issue in page.issues %}
    <div class="issue-card {{ issue.severity }}">
      <div class="issue-type"><span class="issue-zone">Zone {{ issue.zone }}</span>{{ issue.severity }} — {{ issue.type }}</div>
      <div class="issue-loc">Location: {{ issue.location }}</div>
      <p class="issue-desc">{{ issue.description }}</p>
      <div class="diff-row">
        <span class="diff-ref">✅ Reference: {{ issue.reference_has }}</span>
        <span class="diff-creo">❌ Creo: {{ issue.creo_shows }}</span>
      </div>
    </div>
    {% endfor %}
  </div>
  {% else %}
  <div class="no-issues">✅ This page looks correct. No issues detected.</div>
  {% endif %}

  {% if page.zone_grid %}
  <div class="zone-key">Drawing zone grid (from PDF border): {{ page.zone_grid }}. Issues are labeled by sheet zone (e.g. <code>B4</code> = column B, row 4).</div>
  {% endif %}

  {% if page.summary %}
  <div class="summary-text">{{ page.summary }}</div>
  {% endif %}
</div>
{% endfor %}
</body>
</html>
"""


def generate_report(results: list[dict], output_path: str = "output/report.html"):
    all_issues = [i for r in results for i in r.get("issues", [])]
    total_issues = len(all_issues)
    high_count = sum(1 for i in all_issues if i.get("severity") == "HIGH")
    medium_count = sum(1 for i in all_issues if i.get("severity") == "MEDIUM")
    low_count = sum(1 for i in all_issues if i.get("severity") == "LOW")
    bad_pages = sum(1 for r in results if r.get("page_has_issues"))
    ok_pages = len(results) - bad_pages

    # Convert absolute paths to relative for HTML portability
    for r in results:
        if "comparison_image" in r:
            r["comparison_image"] = Path(r["comparison_image"]).as_posix()

    template = Template(HTML_TEMPLATE)
    html = template.render(
        pages=results,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        total_pages=len(results),
        total_issues=total_issues,
        high_count=high_count,
        medium_count=medium_count,
        low_count=low_count,
        ok_pages=ok_pages,
        bad_pages=bad_pages,
    )

    Path(output_path).write_text(html, encoding="utf-8")
