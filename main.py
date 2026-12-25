import sys
import json
import argparse
import webbrowser
import datetime
from contextlib import nullcontext
from html import escape
from pathlib import Path
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL, MAX_REPAIR_CYCLES, TARGET_URL
import pipeline_core as core
import pipeline
from run_store import RunBusyError, RunFinishedError
from srs_parser import extract_text

USER_STORIES = {
    "us1_register": """
User Story 1: Register
The registration page URL is: http://opencart.abstracta.us/index.php?route=account/register
Fields: firstname, lastname, email, telephone, password, confirm (password confirm)
Privacy policy checkbox name: agree
Submit button: input[value="Continue"]
Success: URL contains 'account/success' OR body contains 'your account has been created'
Duplicate email error: body contains 'e-mail address is already registered'
Password mismatch error: body contains 'password confirmation does not match'
Use a unique email for positive tests: f"sne{random.randint(100000,999999)}@mailtest.com"
""",
    "us2_login": """
User Story 2: Login
The login page URL is: http://opencart.abstracta.us/index.php?route=account/login
Fields: input[name="email"], input[name="password"]
Submit button: input[value="Login"]
Success: URL contains 'account/account' OR body contains 'my account'
Wrong credentials error: body contains 'no match for e-mail address'
Use the configured test account described below.
""",
    "us3_search": """
User Story 3: Product Search
Search URL pattern: http://opencart.abstracta.us/index.php?route=product/search&search=TERM
Search box selector: input[name="search"]
Search button selector: button.btn-default[type="button"]
IMPORTANT ORACLE: this OpenCart demo does NOT show a "there is no product that matches"
message. Judge results ONLY by the number of product cards: page.locator(".product-thumb").count().
Matching search (success): page.locator(".product-thumb").count() > 0
Non-matching search (no results): page.locator(".product-thumb").count() == 0
Do NOT assert on any "no product" / "no results" text — it never appears on this site.
Test products that exist: MacBook, iPhone, iPod
Test terms that return nothing: NonExistentProductXYZ, asdfghjkl12345
""",
    "us4_add_to_cart": """
User Story 4: Add to Cart
MacBook product page: http://opencart.abstracta.us/index.php?route=product/search&search=MacBook
Click first product: page.locator(".product-thumb h4 a").first.click()
Add to cart button: #button-cart
Success: page.locator(".alert-success").count() > 0
Cart page URL: http://opencart.abstracta.us/index.php?route=checkout/cart
""",
    "us5_checkout": """
User Story 5: Checkout
Must be logged in first. Login: http://opencart.abstracta.us/index.php?route=account/login
Add MacBook to cart then go to: http://opencart.abstracta.us/index.php?route=checkout/checkout
Success: URL contains 'checkout' AND (body contains 'billing' OR 'payment' OR 'shipping')
Without login: redirects away from checkout
Use the configured test account described below.
""",
    "us6_write_review": """
User Story 6: Write Review
Must be logged in. Login: http://opencart.abstracta.us/index.php?route=account/login
Search MacBook, click first product, click tab: a[href="#tab-review"]
Review name field: #input-name
Review text field: #input-review  (minimum 25 characters)
IMPORTANT: Star rating inputs are hidden. Use this exact code to click them:
  page.locator('input[name="rating"]').nth(3).evaluate("el => el.click()")  (4 stars, index 3)
  page.locator('input[name="rating"]').nth(4).evaluate("el => el.click()")  (5 stars, index 4)
  Do NOT use .rating label selector - it will timeout on hidden inputs.
Submit: #button-review
Success: page.locator(".alert-success").count() > 0
No rating error: body contains 'please select a review rating'
Short text error: body contains 'minimum of 25 characters'
Use the configured test account described below.
timeout for this story should be 360 seconds
""",
    "us7_wishlist": """
User Story 7: Wishlist
Must be logged in. Login: http://opencart.abstracta.us/index.php?route=account/login
Search iPhone: http://opencart.abstracta.us/index.php?route=product/search&search=iphone
Wishlist button: .product-thumb button[data-original-title="Add to Wish List"] OR .product-thumb .btn-group button (nth 1)
Success: page.locator(".alert-success").count() > 0 OR body contains 'wish list'
Without login: redirects to login page
Wishlist page: http://opencart.abstracta.us/index.php?route=account/wishlist
Use the configured test account described below.
"""
}

# Expected results for each TC — used in dashboard display
EXPECTED_RESULTS = {
    "us1_register": [
        "Valid registration opens the account success page",
        "A second customer can register with a different email",
        "Registration accepts a numeric telephone and mixed-case password",
        "Registration accepts a long first name and short last name",
        "Registration accepts special characters in the name fields",
        "A previously registered email produces the duplicate email error",
        "A mismatched confirmation produces the password error",
    ],
    "us2_login": [
        *(["Valid credentials open My Account"] * 5),
        "Login with the wrong password shows a credentials error",
        "Login with an unregistered email shows a credentials error",
    ],
    "us3_search": [
        "Searching for MacBook in the header returns at least one product card",
        "Searching for iPhone in the header returns at least one product card",
        "Searching for iPod in the header returns at least one product card",
        "The direct MacBook search URL returns at least one product card",
        "The direct iPhone search URL returns at least one product card",
        "Searching for NonExistentProductXYZ in the header returns zero product cards",
        "The direct search URL for asdfghjkl12345 returns zero product cards",
    ],
    "us4_add_to_cart": [
        "MacBook added to cart; success notification shown",
        "Adding the MacBook twice shows a success alert each time",
        "After adding the MacBook the cart page opens",
        "A guest can add a MacBook and see the success alert",
        "The cart summary contains a row after the MacBook is added",
        "The home page shows no product-detail add-to-cart success alert",
        "A nonexistent product page shows no add-to-cart success alert",
    ],
    "us5_checkout": [
        "A signed-in shopper with a MacBook in the cart can reach checkout",
        "Repeating login and adding a MacBook still opens checkout",
        "Direct navigation opens checkout for a signed-in shopper with a cart",
        "Checkout remains available after a short pause",
        "Reloading checkout preserves the signed-in checkout session",
        "A guest with an empty cart cannot access checkout",
        "A guest with a MacBook in the cart cannot access checkout",
    ],
    "us6_write_review": [
        "Review submitted with 4-star rating; confirmation shown",
        "Review submitted with 5-star rating; confirmation shown",
        "Different review text with a 4-star rating is accepted",
        "A different reviewer name with a 5-star rating is accepted",
        "Another 4-star review with valid text is accepted",
        "Submitting without a star rating shows the rating error",
        "Submitting fewer than 25 characters shows the length error",
    ],
    "us7_wishlist": [
        "iPhone added to wishlist; success notification shown",
        "The wishlist shows iPhone and MacBook after both are added",
        "The iPhone remains in the wishlist after logging out and back in",
        "Opening the wishlist directly shows the saved iPhone",
        "The iPhone remains visible after it is added twice",
        "A guest adding an iPhone to the wishlist is prompted to log in",
        "A guest opening the wishlist is prompted to log in",
    ],
}

US_LABELS = {
    "us1_register": "US1 – Register",
    "us2_login": "US2 – Login",
    "us3_search": "US3 – Search",
    "us4_add_to_cart": "US4 – Add to Cart",
    "us5_checkout": "US5 – Checkout",
    "us6_write_review": "US6 – Write Review",
    "us7_wishlist": "US7 – Wishlist",
}

TC_TYPES = ["Positive"] * 5 + ["Negative"] * 2


def _console_emit(event):
    """Translate pipeline_core progress events into plain CLI prints."""
    if event.get("msg"):
        print(event.get("msg", ""))


def _run_story(story_id, use_existing):
    if not use_existing and not GROQ_API_KEY:
        raise ValueError("Set GROQ_API_KEY in .env to generate tests, or use --use-existing.")
    info = USER_STORIES[story_id].replace("http://opencart.abstracta.us", TARGET_URL.rstrip("/"))
    if story_id in {"us2_login", "us5_checkout", "us6_write_review", "us7_wishlist"}:
        info += ('\nRead the test account at runtime with from os import getenv. '
                 'Use getenv("TEST_EMAIL", "testuser_snehitha@gmail.com") as the email and '
                 'getenv("TEST_PASSWORD", "Test@1234") as the password.')
    story = {
        "id": story_id,
        "label": US_LABELS.get(story_id, story_id),
        "info": info,
        "expected": EXPECTED_RESULTS.get(story_id, [""] * 7),
        "tc_types": TC_TYPES,
    }
    with (nullcontext(None) if use_existing else Groq(api_key=GROQ_API_KEY)) as client:
        return core.run_story(
            client, GROQ_MODEL, story, MAX_REPAIR_CYCLES,
            emit=_console_emit, use_existing=use_existing,
        )


def run_story(story_id, use_existing=False):
    """Run one story and return its pass count, fail count and individual outcomes."""
    if story_id not in USER_STORIES:
        print(f"Unknown story: {story_id}")
        return 0, 0, {}
    res = _run_story(story_id, use_existing)
    return res["passed"], res["failed"], res["tc_results"]


def generate_dashboard(summary, *, generated=False):
    """Generate HTML dashboard and open in browser."""
    Path(core.RESULTS_DIR).mkdir(parents=True, exist_ok=True)

    total_pass = sum(r["passed"] for r in summary.values())
    total_tcs = len(summary) * core.TC_PER_STORY
    total_fail = sum(r["failed"] for r in summary.values())
    total_unreported = total_tcs - total_pass - total_fail
    overall_rate = round(total_pass / total_tcs * 100, 1) if total_tcs else 0
    rq1_met, banner = core.threshold_summary(total_pass, total_tcs, total_unreported)
    run_time = datetime.datetime.now().strftime("%d %b %Y, %H:%M")
    subtitle = (f"Groq ({escape(GROQ_MODEL)}) + Playwright Python | Site: {escape(TARGET_URL)}"
                if generated else "Saved Playwright test results")

    # Build TC detail rows
    tc_rows_html = ""
    for story_id, r in summary.items():
        label = escape(US_LABELS.get(story_id, story_id))
        tc_res = r.get("tc_results", {})
        expected_list = r.get("expected", EXPECTED_RESULTS.get(story_id, [""] * core.TC_PER_STORY))
        tc_types = r.get("tc_types", TC_TYPES)
        for i in range(1, core.TC_PER_STORY + 1):
            tc = f"TC{i}"
            result = escape(tc_res.get(tc, "No verdict"))
            expected = escape(expected_list[i-1]) if i-1 < len(expected_list) else ""
            tc_type = tc_types[i-1]
            status_cls = "pass" if result == "PASS" else ("fail" if result == "FAIL" else "na")
            tc_rows_html += f"""
            <tr>
              <td>{label}</td>
              <td>{tc}</td>
              <td><span class="type-badge {'pos' if tc_type=='Positive' else 'neg'}">{tc_type}</span></td>
              <td>{expected}</td>
              <td class="{status_cls}-cell">{result}</td>
            </tr>"""

    # Build summary cards
    cards_html = ""
    for story_id, r in summary.items():
        label = escape(US_LABELS.get(story_id, story_id))
        p = r["passed"]
        rate = round(p / core.TC_PER_STORY * 100)
        ok = _meets_threshold(p, r["tc_results"])
        repairs = r.get("repair_count", 0)
        repair_badge = f'<span class="repair-badge">🔧 {repairs} repair{"s" if repairs>1 else ""}</span>' if repairs > 0 else ''
        cards_html += f"""
        <div class="us-card {'ok' if ok else 'warn'}">
          <div class="us-title">{label} {repair_badge}</div>
          <div class="us-rate">{p}/{core.TC_PER_STORY}</div>
          <div class="us-pct">{rate}% {'✅' if ok else '⚠️'}</div>
          <div class="us-bar-wrap"><div class="us-bar" style="width:{rate}%;background:{'#22c55e' if ok else '#f59e0b'}"></div></div>
        </div>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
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
  .kpi-row{{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:16px;margin-bottom:28px}}
  .kpi{{background:#1e293b;border-radius:12px;padding:20px 24px;border:1px solid #334155}}
  .kpi-label{{font-size:.75rem;color:#94a3b8;text-transform:uppercase;letter-spacing:.05em}}
  .kpi-value{{font-size:2.2rem;font-weight:800;margin-top:6px}}
  .kpi-value.green{{color:#4ade80}}
  .kpi-value.amber{{color:#fbbf24}}
  .kpi-value.blue{{color:#60a5fa}}
  .kpi-value.red{{color:#f87171}}
  .rq1-banner{{background:{'#14532d' if rq1_met else '#7f1d1d'};border:1px solid {'#22c55e' if rq1_met else '#ef4444'};border-radius:10px;padding:14px 20px;margin-bottom:28px;font-weight:600;font-size:1rem;color:{'#86efac' if rq1_met else '#fca5a5'}}}
  .section-title{{font-size:1.05rem;font-weight:700;color:#94a3b8;text-transform:uppercase;letter-spacing:.06em;margin-bottom:14px}}
  .cards-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:32px}}
  .us-card{{background:#1e293b;border-radius:10px;padding:16px;border:1px solid #334155;position:relative}}
  .us-card.warn{{border-color:#f59e0b55}}
  .us-card.ok{{border-color:#22c55e44}}
  .us-title{{font-size:.8rem;font-weight:600;color:#94a3b8;margin-bottom:8px}}
  .us-rate{{font-size:1.7rem;font-weight:800;color:#f1f5f9}}
  .us-pct{{font-size:.85rem;color:#94a3b8;margin:4px 0 8px}}
  .us-bar-wrap{{height:6px;background:#334155;border-radius:3px}}
  .us-bar{{height:6px;border-radius:3px;transition:width .4s}}
  .repair-badge{{font-size:.7rem;background:#78350f;color:#fcd34d;padding:2px 7px;border-radius:20px;margin-left:6px;font-weight:600}}
  .table-wrap{{background:#1e293b;border-radius:12px;border:1px solid #334155;overflow:hidden;margin-bottom:32px}}
  table{{width:100%;border-collapse:collapse;font-size:.82rem}}
  thead th{{background:#0f172a;padding:12px 14px;text-align:left;font-weight:600;color:#94a3b8;text-transform:uppercase;font-size:.72rem;letter-spacing:.05em}}
  tbody tr{{border-top:1px solid #1e293b}}
  tbody tr:hover{{background:#263048}}
  td{{padding:10px 14px;color:#cbd5e1}}
  .pass-cell{{color:#4ade80;font-weight:700}}
  .fail-cell{{color:#f87171;font-weight:700}}
  .na-cell{{color:#64748b}}
  .type-badge{{font-size:.7rem;padding:2px 8px;border-radius:20px;font-weight:600}}
  .type-badge.pos{{background:#1e3a5f;color:#60a5fa}}
  .type-badge.neg{{background:#3b1f1f;color:#f87171}}
  .footer{{text-align:center;padding:20px;color:#475569;font-size:.78rem;border-top:1px solid #1e293b}}
  .filter-row{{display:flex;gap:10px;margin-bottom:16px;flex-wrap:wrap}}
  .filter-btn{{background:#1e293b;border:1px solid #334155;color:#94a3b8;padding:6px 14px;border-radius:6px;cursor:pointer;font-size:.8rem;transition:all .2s}}
  .filter-btn:hover,.filter-btn.active{{background:#2563eb;border-color:#2563eb;color:#fff}}
</style>
</head>
<body>
<div class="header">
  <div>
    <h1>🤖 CMP7200 — LLM Test Pipeline Dashboard</h1>
    <div class="sub">{subtitle}</div>
  </div>
  <div class="run-time">Report generated: {run_time}</div>
</div>
<div class="main">
  <div class="kpi-row">
    <div class="kpi"><div class="kpi-label">Overall Pass Rate</div><div class="kpi-value {'green' if rq1_met else 'amber'}">{overall_rate}%</div></div>
    <div class="kpi"><div class="kpi-label">Tests Passed</div><div class="kpi-value green">{total_pass}</div></div>
    <div class="kpi"><div class="kpi-label">Tests Failed</div><div class="kpi-value red">{total_fail}</div></div>
    <div class="kpi"><div class="kpi-label">No verdict</div><div class="kpi-value amber">{total_unreported}</div></div>
    <div class="kpi"><div class="kpi-label">Expected test cases</div><div class="kpi-value blue">{total_tcs}</div></div>
  </div>

  <div class="rq1-banner">
    {banner}
  </div>

  <div class="section-title">Results by User Story</div>
  <div class="cards-grid">{cards_html}</div>

  <div class="section-title">Detailed Test Case Results</div>
  <div class="filter-row">
    <button class="filter-btn active" onclick="filterTable(this, 'all')">All TCs</button>
    <button class="filter-btn" onclick="filterTable(this, 'PASS')">✅ Pass only</button>
    <button class="filter-btn" onclick="filterTable(this, 'FAIL')">❌ Fail only</button>
    <button class="filter-btn" onclick="filterTable(this, 'No verdict')">No verdict</button>
  </div>
  <div class="table-wrap">
    <table id="tc-table">
      <thead><tr><th>User Story</th><th>TC</th><th>Type</th><th>Expected Result</th><th>Result</th></tr></thead>
      <tbody>{tc_rows_html}</tbody>
    </table>
  </div>
</div>
<div class="footer">CMP7200 Masters Research Project | Illinois Institute of Technology | Automated Test Pipeline</div>

<script>
function filterTable(button, filter) {{
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  button.classList.add('active');
  document.querySelectorAll('#tc-table tbody tr').forEach(row => {{
    const cell = row.querySelector('td:last-child');
    if (!cell) return;
    if (filter === 'all') row.style.display = '';
    else row.style.display = cell.textContent.trim() === filter ? '' : 'none';
  }});
}}
</script>
</body>
</html>"""

    dashboard_file = (Path(core.RESULTS_DIR) / "dashboard.html").resolve()
    dashboard_file.write_text(html, encoding="utf-8")

    print(f"\n[Dashboard] Saved to {dashboard_file}")
    webbrowser.open(dashboard_file.as_uri())
    return str(dashboard_file)


def run_all_stories(use_existing=False):
    summary = {}
    for story_id in USER_STORIES:
        print(f"\n{'='*50}")
        print(f"Running: {story_id}")
        print('='*50)
        summary[story_id] = _run_story(story_id, use_existing)

    print("\n" + "="*50)
    print("FINAL SUMMARY — ALL USER STORIES")
    print("="*50)
    for sid, r in summary.items():
        rate = round(r["passed"] / 7 * 100)
        status = "OK" if _meets_threshold(r["passed"], r["tc_results"]) else "CHECK"
        repairs = r.get("repair_count", 0)
        repair_note = f" [repaired {repairs}x]" if repairs > 0 else ""
        print(f"{status} {sid}: {r['passed']}/{core.TC_PER_STORY} passed ({rate}%), "
              f"{r['failed']} failed, {r['unreported']} unreported{repair_note}")

    # Generate and open dashboard
    generate_dashboard(summary, generated=not use_existing)
    return summary


def _meets_threshold(passed, tc_results):
    return (len(tc_results) == core.TC_PER_STORY
            and passed * 100 >= core.TC_PER_STORY * core.PASS_THRESHOLD)


def _load_saved_results():
    summary = {}
    case_ids = {f"TC{i}" for i in range(1, core.TC_PER_STORY + 1)}
    for story_id in USER_STORIES:
        path = Path(core.RESULTS_DIR) / f"{story_id}_results.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not isinstance(data.get("tc_results"), dict):
                raise ValueError("expected a tc_results object")
            tc_results = data["tc_results"]
            repairs = data.get("repair_count", 0)
            if type(repairs) is not int or repairs < 0:
                raise ValueError("invalid repair_count")
            for tc, result in tc_results.items():
                if tc not in case_ids or result not in ("PASS", "FAIL"):
                    raise ValueError(f"invalid verdict for {tc}")
        except FileNotFoundError:
            continue
        except (ValueError, OSError) as error:
            print(f"[Dashboard] Skipping {path}: {error}", file=sys.stderr)
            continue
        passed = sum(result == "PASS" for result in tc_results.values())
        record = {
            "passed": passed, "failed": len(tc_results) - passed,
            "unreported": core.TC_PER_STORY - len(tc_results),
            "tc_results": tc_results, "repair_count": repairs,
        }
        for key, defaults in (("expected", EXPECTED_RESULTS[story_id]), ("tc_types", TC_TYPES)):
            saved = data.get(key)
            values = list(defaults)
            if isinstance(saved, list):
                for i, value in enumerate(saved[:core.TC_PER_STORY]):
                    if isinstance(value, str) and value.strip():
                        if key == "expected" or value in ("Positive", "Negative"):
                            values[i] = value
            record[key] = values
        summary[story_id] = record
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description="LLM Test Pipeline")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--story", choices=USER_STORIES, help="Run one story e.g. us1_register")
    action.add_argument("--all", action="store_true", help="Run all 7 user stories")
    action.add_argument("--dashboard", action="store_true", help="Just regenerate dashboard from saved results")
    action.add_argument("--srs", type=Path, help="Run a guarded plan from an SRS file")
    action.add_argument("--demo", action="store_true", help="Run a local checkout with two deliberate mismatches")
    action.add_argument("--runs", action="store_true", help="List recent guarded runs")
    action.add_argument("--resume", metavar="RUN_ID", help="Continue an unfinished guarded run")
    parser.add_argument("--legacy", action="store_true", help="Allow execution of model-generated Python for --story or --all")
    parser.add_argument("--use-existing", action="store_true", help="Skip Groq, use saved test file")
    args = parser.parse_args(argv)
    if (args.use_existing or args.legacy) and not (args.all or args.story):
        parser.error("--use-existing and --legacy each require --all or --story")
    if args.use_existing and args.legacy:
        parser.error("Choose either --use-existing or --legacy.")

    if args.dashboard:
        summary = _load_saved_results()
        if not summary:
            print("No saved CLI story results found.", file=sys.stderr)
            return 1
        generate_dashboard(summary)
        return 0
    try:
        if args.runs:
            for run in pipeline.run_store().list_runs():
                print(run["run_id"], run["status"], run["created_at"], run["target_url"])
            return 0
        if args.demo or args.resume or args.srs or ((args.story or args.all) and not (args.use_existing or args.legacy)):
            params = {"api_key": GROQ_API_KEY, "model": GROQ_MODEL, "target_url": TARGET_URL,
                      "max_repair_cycles": MAX_REPAIR_CYCLES}
            if args.demo:
                params["demo"] = True
            elif args.resume:
                params["resume"] = args.resume
            elif args.srs:
                params["srs_text"] = extract_text(args.srs.name, args.srs.read_bytes())
            else:
                ids = [args.story] if args.story else list(USER_STORIES)
                presets = [{"id": f"R{i}", "label": US_LABELS[sid],
                            "source": USER_STORIES[sid].replace("http://opencart.abstracta.us", TARGET_URL.rstrip("/")),
                            "checks": EXPECTED_RESULTS[sid]} for i, sid in enumerate(ids, 1)]
                params["srs_text"] = json.dumps(presets, ensure_ascii=False)
                params["presets"] = True
            result = pipeline.run_pipeline(params, emit=_console_emit)
            print("Report", pipeline.RESULTS_DIR / "runs" / result["run_id"] / "dashboard.html")
            if args.demo:
                print("This demo deliberately includes two calculation mismatches.")
                return int(result["status"] != "completed" or result["failed"] != 2 or result["total_pass"] != 5
                           or result["repairs"] != 2)
            return int(result["status"] != "completed" or result["failed"] > 0 or result["unreported"] > 0)
        if args.all:
            summary = run_all_stories(use_existing=args.use_existing)
            return int(any(not _meets_threshold(r["passed"], r["tc_results"]) for r in summary.values()))
        if args.story:
            passed, _, tc_results = run_story(args.story, use_existing=args.use_existing)
            return int(not _meets_threshold(passed, tc_results))
    except KeyError:
        parser.exit(1, "Run not found. Use --runs to see the saved IDs.\n")
    except (OSError, ValueError, RunBusyError, RunFinishedError) as error:
        parser.exit(1, f"Error: {error}\n")
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    raise SystemExit(main())
