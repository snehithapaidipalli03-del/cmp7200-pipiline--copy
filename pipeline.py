"""
pipeline.py — the LLM test pipeline, refactored so a UI can drive it and watch
every step live.

Flow:
    1. SRS text ---> Groq ---> list of user stories (JSON)
    2. for each story:  Groq ---> Playwright test file
    3. run the test file (subprocess)
    4. if it errors / low pass-rate: ask Groq to repair, re-run (up to N cycles)
    5. collect results, render dashboard.html

Every meaningful step calls emit(event_dict) so the server can stream it to the
browser over a WebSocket. The pipeline itself knows nothing about the web layer.
"""

import os
import re
import time
import datetime

from groq import Groq

from pipeline_core import (
    _noop, slug, extract_json, run_story,
    RESULTS_DIR, TC_PER_STORY,
)


# ----------------------------------------------------------------------------
# step 1 — SRS  ->  user stories
# ----------------------------------------------------------------------------
def generate_stories_from_srs(client, model, target_url, srs_text, emit=_noop):
    emit({"type": "stage", "stage": "srs", "msg": "Reading SRS and asking the LLM to extract user stories…"})

    prompt = f"""
You are a senior QA analyst. Read the Software Requirements Specification (SRS)
below and extract the distinct, testable USER STORIES for an end-to-end web test suite.

TARGET WEBSITE: {target_url}

Return STRICT JSON only (no markdown, no prose) in exactly this shape:
{{
  "stories": [
    {{
      "id": "us1_short_name",
      "label": "US1 - Short Title",
      "info": "A detailed brief the test writer will use. Include the exact page URL(s) under {target_url}, the key form fields / selectors, the submit control, and clear PASS and FAIL (error-message) success criteria. Be concrete.",
      "tc_types": ["Positive","Positive","Negative","Negative","Positive","Negative","Positive"],
      "expected": ["one sentence expected result for TC1", "... TC2", "... TC3", "... TC4", "... TC5", "... TC6", "... TC7"]
    }}
  ]
}}

RULES:
- Produce between 1 and 10 stories, whichever the SRS actually supports.
- Each story MUST have exactly {TC_PER_STORY} entries in both "tc_types" and "expected".
- "id" must be lowercase with underscores and start with us1_, us2_, ... in order.
- Base every URL on the target website above.
- If the SRS lacks selectors, infer sensible ones from common web conventions.

SRS DOCUMENT:
\"\"\"
{srs_text[:12000]}
\"\"\"
"""

    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=4000,
    )
    raw = resp.choices[0].message.content
    data = extract_json(raw)
    stories = data["stories"] if isinstance(data, dict) else data

    # normalise & guard
    clean = []
    for i, s in enumerate(stories, start=1):
        sid = slug(s.get("id", ""), f"us{i}_story")
        if not sid.startswith(f"us{i}_"):
            sid = f"us{i}_" + re.sub(r"^us\d+_?", "", sid) or f"us{i}_story"
        tc_types = (s.get("tc_types") or [])[:TC_PER_STORY]
        while len(tc_types) < TC_PER_STORY:
            tc_types.append("Positive" if len(tc_types) < 5 else "Negative")
        expected = (s.get("expected") or [])[:TC_PER_STORY]
        while len(expected) < TC_PER_STORY:
            expected.append("")
        clean.append({
            "id": sid,
            "label": s.get("label") or f"US{i}",
            "info": s.get("info") or "",
            "tc_types": tc_types,
            "expected": expected,
        })

    emit({
        "type": "stories",
        "msg": f"LLM extracted {len(clean)} user stories from the SRS.",
        "stories": [{"id": c["id"], "label": c["label"]} for c in clean],
    })
    return clean


# ----------------------------------------------------------------------------
# orchestrator — the whole run
# ----------------------------------------------------------------------------
def run_pipeline(params, emit=_noop):
    """
    params = {
        api_key, model, target_url, srs_text,
        max_repair_cycles, stories (optional pre-extracted list)
    }
    """
    start = time.time()
    client = Groq(api_key=params["api_key"])
    model = params["model"]
    target_url = params["target_url"]
    max_repair_cycles = int(params.get("max_repair_cycles", 3))

    emit({"type": "stage", "stage": "start",
          "msg": f"Pipeline started · site={target_url} · model={model}"})

    stories = params.get("stories")
    if not stories:
        stories = generate_stories_from_srs(
            client, model, target_url, params["srs_text"], emit=emit)

    if not stories:
        emit({"type": "error", "msg": "No user stories could be extracted from the SRS."})
        return

    summary = {}
    meta = {}
    for story in stories:
        emit({"type": "stage", "stage": "story",
              "msg": f"Processing {story['label']} ({story['id']})"})
        res = run_story(client, model, story, max_repair_cycles, emit=emit)
        summary[story["id"]] = res
        meta[story["id"]] = {
            "label": story["label"],
            "expected": story["expected"],
            "tc_types": story["tc_types"],
        }

    dashboard_path = generate_dashboard(summary, meta, target_url, model)
    elapsed = round(time.time() - start, 1)

    total_pass = sum(r["passed"] for r in summary.values())
    total_tcs = len(summary) * TC_PER_STORY
    overall = round(total_pass / total_tcs * 100, 1) if total_tcs else 0

    emit({
        "type": "done",
        "msg": f"Pipeline finished in {elapsed}s · overall pass rate {overall}%.",
        "overall_rate": overall,
        "total_pass": total_pass,
        "total_tcs": total_tcs,
        "elapsed": elapsed,
        "dashboard": "/results/dashboard.html",
        "summary": {sid: {**summary[sid], "label": meta[sid]["label"]} for sid in summary},
    })


# ----------------------------------------------------------------------------
# dashboard (generalised version of main.py's generate_dashboard)
# ----------------------------------------------------------------------------
def generate_dashboard(summary, meta, target_url, model):
    os.makedirs(RESULTS_DIR, exist_ok=True)
    total_pass = sum(r["passed"] for r in summary.values())
    total_tcs = len(summary) * TC_PER_STORY
    overall_rate = round(total_pass / total_tcs * 100, 1) if total_tcs else 0
    rq1_met = overall_rate >= 80
    run_time = datetime.datetime.now().strftime("%d %b %Y, %H:%M")

    tc_rows_html = ""
    for sid, r in summary.items():
        label = meta[sid]["label"]
        tc_res = r.get("tc_results", {})
        expected_list = meta[sid]["expected"]
        tc_types = meta[sid]["tc_types"]
        for i in range(1, TC_PER_STORY + 1):
            tc = f"TC{i}"
            result = tc_res.get(tc, "—")
            expected = expected_list[i - 1] if i - 1 < len(expected_list) else ""
            tc_type = tc_types[i - 1] if i - 1 < len(tc_types) else "Positive"
            status_cls = "pass" if result == "PASS" else ("fail" if result == "FAIL" else "na")
            tc_rows_html += f"""
            <tr>
              <td>{label}</td><td>{tc}</td>
              <td><span class="type-badge {'pos' if tc_type == 'Positive' else 'neg'}">{tc_type}</span></td>
              <td>{expected}</td>
              <td class="{status_cls}-cell">{result}</td>
            </tr>"""

    cards_html = ""
    for sid, r in summary.items():
        label = meta[sid]["label"]
        p = r["passed"]
        rate = round(p / TC_PER_STORY * 100)
        ok = rate >= 80
        repairs = r.get("repair_count", 0)
        repair_badge = (f'<span class="repair-badge">🔧 {repairs} repair{"s" if repairs > 1 else ""}</span>'
                        if repairs > 0 else "")
        cards_html += f"""
        <div class="us-card {'ok' if ok else 'warn'}">
          <div class="us-title">{label} {repair_badge}</div>
          <div class="us-rate">{p}/{TC_PER_STORY}</div>
          <div class="us-pct">{rate}% {'✅' if ok else '⚠️'}</div>
          <div class="us-bar-wrap"><div class="us-bar" style="width:{rate}%;background:{'#22c55e' if ok else '#f59e0b'}"></div></div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>CMP7200 — LLM Test Dashboard</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{font-family:'Segoe UI',Arial,sans-serif;background:#0f172a;color:#e2e8f0;min-height:100vh}}
  .header{{background:linear-gradient(135deg,#1e3a8a,#1d4ed8);padding:28px 40px;display:flex;justify-content:space-between;align-items:center}}
  .header h1{{font-size:1.6rem;font-weight:700;color:#fff}}
  .header .sub{{font-size:.85rem;color:#93c5fd;margin-top:4px}}
  .run-time{{font-size:.8rem;color:#bfdbfe;text-align:right}}
  .main{{padding:28px 40px}}
  .kpi-row{{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:28px}}
  .kpi{{background:#1e293b;border-radius:12px;padding:20px 24px;border:1px solid #334155}}
  .kpi-label{{font-size:.75rem;color:#94a3b8;text-transform:uppercase;letter-spacing:.05em}}
  .kpi-value{{font-size:2.2rem;font-weight:800;margin-top:6px}}
  .kpi-value.green{{color:#4ade80}}.kpi-value.amber{{color:#fbbf24}}
  .kpi-value.blue{{color:#60a5fa}}.kpi-value.red{{color:#f87171}}
  .rq1-banner{{background:{'#14532d' if rq1_met else '#7f1d1d'};border:1px solid {'#22c55e' if rq1_met else '#ef4444'};border-radius:10px;padding:14px 20px;margin-bottom:28px;font-weight:600;font-size:1rem;color:{'#86efac' if rq1_met else '#fca5a5'}}}
  .section-title{{font-size:1.05rem;font-weight:700;color:#94a3b8;text-transform:uppercase;letter-spacing:.06em;margin-bottom:14px}}
  .cards-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:32px}}
  .us-card{{background:#1e293b;border-radius:10px;padding:16px;border:1px solid #334155}}
  .us-card.warn{{border-color:#f59e0b55}}.us-card.ok{{border-color:#22c55e44}}
  .us-title{{font-size:.8rem;font-weight:600;color:#94a3b8;margin-bottom:8px}}
  .us-rate{{font-size:1.7rem;font-weight:800;color:#f1f5f9}}
  .us-pct{{font-size:.85rem;color:#94a3b8;margin:4px 0 8px}}
  .us-bar-wrap{{height:6px;background:#334155;border-radius:3px}}
  .us-bar{{height:6px;border-radius:3px;transition:width .4s}}
  .repair-badge{{font-size:.7rem;background:#78350f;color:#fcd34d;padding:2px 7px;border-radius:20px;margin-left:6px;font-weight:600}}
  .table-wrap{{background:#1e293b;border-radius:12px;border:1px solid #334155;overflow:hidden;margin-bottom:32px}}
  table{{width:100%;border-collapse:collapse;font-size:.82rem}}
  thead th{{background:#0f172a;padding:12px 14px;text-align:left;font-weight:600;color:#94a3b8;text-transform:uppercase;font-size:.72rem;letter-spacing:.05em}}
  tbody tr{{border-top:1px solid #1e293b}}tbody tr:hover{{background:#263048}}
  td{{padding:10px 14px;color:#cbd5e1}}
  .pass-cell{{color:#4ade80;font-weight:700}}.fail-cell{{color:#f87171;font-weight:700}}.na-cell{{color:#64748b}}
  .type-badge{{font-size:.7rem;padding:2px 8px;border-radius:20px;font-weight:600}}
  .type-badge.pos{{background:#1e3a5f;color:#60a5fa}}.type-badge.neg{{background:#3b1f1f;color:#f87171}}
  .footer{{text-align:center;padding:20px;color:#475569;font-size:.78rem;border-top:1px solid #1e293b}}
</style></head><body>
<div class="header">
  <div><h1>🤖 CMP7200 — LLM Test Pipeline Dashboard</h1>
  <div class="sub">Groq ({model}) + Playwright Python | Site: {target_url}</div></div>
  <div class="run-time">Last run: {run_time}</div>
</div>
<div class="main">
  <div class="kpi-row">
    <div class="kpi"><div class="kpi-label">Overall Pass Rate</div><div class="kpi-value {'green' if overall_rate >= 80 else 'amber'}">{overall_rate}%</div></div>
    <div class="kpi"><div class="kpi-label">Tests Passed</div><div class="kpi-value green">{total_pass}</div></div>
    <div class="kpi"><div class="kpi-label">Tests Failed</div><div class="kpi-value red">{total_tcs - total_pass}</div></div>
    <div class="kpi"><div class="kpi-label">Total TCs Run</div><div class="kpi-value blue">{total_tcs}</div></div>
  </div>
  <div class="rq1-banner">
    {'✅ RQ1 ANSWERED — Overall pass rate ' + str(overall_rate) + '% exceeds the 80% threshold.' if rq1_met else '⚠️ RQ1 NOT MET — Overall pass rate ' + str(overall_rate) + '% is below the 80% threshold.'}
  </div>
  <div class="section-title">Results by User Story</div>
  <div class="cards-grid">{cards_html}</div>
  <div class="section-title">Detailed Test Case Results</div>
  <div class="table-wrap"><table>
    <thead><tr><th>User Story</th><th>TC</th><th>Type</th><th>Expected Result</th><th>Result</th></tr></thead>
    <tbody>{tc_rows_html}</tbody>
  </table></div>
</div>
<div class="footer">CMP7200 Masters Research Project | Automated LLM Test Pipeline</div>
</body></html>"""

    path = os.path.abspath(os.path.join(RESULTS_DIR, "dashboard.html"))
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path
