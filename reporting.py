"""Build live totals and standalone reports from the same immutable case histories."""

from html import escape
import json
from uuid import uuid4


def story_summary(state, requirement):
    rid = requirement["id"]
    cases = [c for c in state["plan"]["cases"] if c["requirement_id"] == rid]
    verdicts = {}
    repairs = 0
    for case in cases:
        cid = case["id"]
        classification = state["cases"].get(cid, {}).get("classification")
        if classification in ("passed", "product_mismatch"):
            verdicts[cid] = "PASS" if classification == "passed" else "FAIL"
        history = state["attempts"].get(cid)
        if history:
            repairs += history[-1]["data"]["repairs"]
    passed = list(verdicts.values()).count("PASS")
    total = len(cases)
    return {"story_id": rid, "label": requirement["label"], "total_tcs": total, "passed": passed,
            "failed": len(verdicts) - passed, "unreported": total - len(verdicts),
            "tc_results": verdicts, "case_ids": [c["id"] for c in cases], "repair_count": repairs,
            "pass_rate": round(100 * passed / total, 1) if total else 0}


def summarize(state, status, issues):
    plan = state["plan"] or {"requirements": []}
    stories = {r["id"]: story_summary(state, r) for r in plan["requirements"]}
    total = sum(s["total_tcs"] for s in stories.values())
    passed = sum(s["passed"] for s in stories.values())
    mapped = sum(s["total_tcs"] > 0 for s in stories.values())
    checked = sum(s["total_tcs"] > 0 and not s["unreported"] for s in stories.values())
    return {"run_id": state["run_id"], "status": status, "issues": issues, "summary": stories,
            "requirements": len(stories), "mapped": mapped, "checked": checked,
            "total_tcs": total, "total_pass": passed, "overall_rate": round(100 * passed / total, 1) if total else 0,
            "unreported": sum(s["unreported"] for s in stories.values()),
            "failed": sum(s["failed"] for s in stories.values()),
            "repairs": sum(s["repair_count"] for s in stories.values())}


def _json(value):
    return escape(json.dumps(value, indent=2, ensure_ascii=False))


def _case_row(case, state, criterion=None):
    cid = case["id"]
    history = state["attempts"].get(cid, [])
    details = []
    for entry in history:
        attempt = entry["data"]
        outcome = attempt["outcome"]
        link = ""
        if outcome.get("screenshot"):
            path = escape(attempt["artifact_dir"])
            link = f' · <a href="{path}/failure.png" target="_blank" rel="noopener">Screenshot</a>'
        details.append(f"""<details>
<summary>Attempt {entry['attempt_no']} · {escape(outcome['classification'])} · {attempt['seconds']}s</summary>
<p>{escape(outcome['reason'])}{link}</p>
<p>Decision · {escape(attempt['decision'])}</p>
<pre>{_json({'steps': attempt['case']['steps'], 'outcome': outcome})}</pre></details>""")
    result = history[-1]["data"]["outcome"] if history else {}
    verdict = result.get("classification", "pending")
    style = {"passed": "pass", "product_mismatch": "fail"}.get(verdict, "na")
    observed = _json(result["actual"]) if "actual" in result else "—"
    expected = f"<p><strong>Requested check</strong><br>{escape(criterion)}</p>" if criterion else ""
    return f"""<tr><td><strong>{escape(cid)}</strong><p>{escape(case['title'])}</p>{expected}</td>
<td><pre>{_json(case['assertion'])}</pre></td>
<td class="{style}-cell">{escape(verdict.replace('_', ' '))}<pre>{observed}</pre></td>
<td>{''.join(details) or 'No attempts yet'}</td></tr>"""


def render(state, data):
    spec = state["spec"]
    plan = state["plan"] or {"requirements": [], "cases": []}
    blocks = []
    for req in plan["requirements"]:
        rid = req["id"]
        cases = [case for case in plan["cases"] if case["requirement_id"] == rid]
        rows = "".join(_case_row(case, state, req["checks"][i] if "checks" in req else None)
                       for i, case in enumerate(cases))
        content = f"""<div class="scroll"><table>
<thead><tr><th>Case</th><th>Saved assertion</th><th>Result &amp; observed value</th><th>Evidence</th></tr></thead>
<tbody>{rows}</tbody></table></div>""" if rows else "<p>No cases planned yet.</p>"
        blocks.append(f"""<section><h2 class="us-title">{escape(rid)} · {escape(req['label'])}</h2>
<blockquote>{escape(req['source'])}</blockquote>{content}</section>""")
    warnings = "".join(f"<p>{escape(k)} · {escape(v)}</p>" for k, v in data["issues"].items())
    complete = data["status"] == "completed" and not data["unreported"]
    headline = "Incomplete" if not complete else ("Review mismatches" if data["failed"] else "All checks passed")
    counts = [("Passed", f"{data['total_pass']} / {data['total_tcs']}"), ("Mismatches", data["failed"]),
              ("Unreported", data["unreported"]), ("Locator repairs", data["repairs"]),
              ("Requirements mapped", f"{data['mapped']} / {data['requirements']}"),
              ("Fully checked", f"{data['checked']} / {data['requirements']}")]
    stats = "".join(f"<div>{label}<b>{value}</b></div>" for label, value in counts)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>CMP7200 · Run report</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6fa;color:#19263d;font:15px/1.55 'Segoe UI',sans-serif}}
main{{max-width:1240px;margin:auto;padding:3vw;overflow-wrap:anywhere}}
header,section{{background:white;border:1px solid #dce2ed;border-radius:12px;padding:22px;margin:18px 0}}
h1,h2,p{{margin:4px 0 10px}}h2{{font-size:18px}}header{{border-top:4px solid #2563eb}}
blockquote{{margin:12px 0;color:#475569;border-left:3px solid #cbd5e1;padding-left:14px}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:12px;margin:20px 0}}
.stats div{{padding:12px;background:#f1f5f9;font-size:13px;border-radius:6px}}b{{display:block;font-size:22px}}
.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;min-width:790px;table-layout:fixed}}
td,th{{text-align:left;vertical-align:top;padding:12px;border-top:1px solid #e2e8f0}}
th{{font-size:13px;color:#475569}}td:first-child{{width:18%}}details{{margin-bottom:8px}}
summary,a{{cursor:pointer;color:#1d4ed8}}pre{{font-size:12px;white-space:pre-wrap;margin:4px 0}}
.pass-cell{{color:#047857}}.fail-cell{{color:#b91c1c}}.na-cell{{color:#92400e}}
</style><main><header>
<strong>CMP7200 · {escape(data['status'])}</strong>
<h1 class="rq1-banner">{headline} · {data['overall_rate']}% passed</h1>
<p>{escape(spec['target_url'])} · {escape(spec['model'])} · {escape(spec['prompt_version'])}</p>
<div class="stats">{stats}</div>{warnings}
<p>Pass rate uses planned cases. A fully checked requirement has a verdict for every mapped case.
Review each assertion against its source excerpt before treating a mismatch as a confirmed bug.</p>
<a href="report.json" download>Download plan and attempt history</a> · {escape(data['run_id'])}
</header>{''.join(blocks)}</main></html>"""


def publish(state, directory, status, issues):
    data = summarize(state, status, issues)
    directory.mkdir(parents=True, exist_ok=True)
    report = {**data, "plan": state["plan"], "attempts": state["attempts"], "created_at": state["created_at"],
              "settings": {k: v for k, v in state["spec"].items() if k != "srs_text"}}
    for filename, content in (("report.json", json.dumps(report, indent=2, ensure_ascii=False)),
                              ("dashboard.html", render(state, data))):
        tmp = directory / (uuid4().hex + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(directory / filename)
    return data
