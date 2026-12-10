import os
import json
import argparse
import webbrowser
import datetime
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL, MAX_REPAIR_CYCLES
import pipeline_core as core

client = Groq(api_key=GROQ_API_KEY)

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
Registered test account: email=testuser_snehitha@gmail.com, password=Test@1234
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
Registered test account: email=testuser_snehitha@gmail.com, password=Test@1234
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
Registered test account: email=testuser_snehitha@gmail.com, password=Test@1234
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
Registered test account: email=testuser_snehitha@gmail.com, password=Test@1234
"""
}

# Expected results for each TC — used in dashboard display
EXPECTED_RESULTS = {
    "us1_register": [
        "Registration form opens and displays all required fields",
        "Account created successfully; redirected to success page",
        "Registration rejected with duplicate email error message",
        "Password mismatch error shown; form not submitted",
        "All valid fields accepted; account created successfully",
        "Required field validation triggers; form not submitted",
        "Registration succeeds with minimum required fields only",
    ],
    "us2_login": [
        "Login page displays email and password fields",
        "Login succeeds; My Account dashboard displayed",
        "Login rejected with wrong credentials error",
        "Login rejected with blank fields; validation shown",
        "Login succeeds; logged-in navigation visible",
        "Password field masks characters on input",
        "Logout succeeds; user returned to homepage",
    ],
    "us3_search": [
        "Search results page shows MacBook product",
        "Search results page shows iPhone product",
        "Search results page shows iPod product",
        "No-results message shown for unmatched term",
        "Empty search handled; no crash or error",
        "Search field visible in page header",
        "Results page shows product names, images and prices",
    ],
    "us4_add_to_cart": [
        "MacBook added to cart; success notification shown",
        "Cart page shows MacBook with correct name and price",
        "Cart count in header updates to 1 after adding item",
        "Non-existent product search returns no results; cart unchanged",
        "Cart remains empty after failed add attempt",
        "Multiple quantity add updates cart count correctly",
        "Remove from cart works; cart returns to empty",
    ],
    "us5_checkout": [
        "Checkout page loads with billing/payment sections",
        "Cart shows correct product and price before checkout",
        "Checkout button visible and clickable on cart page",
        "Logged-out user redirected away from checkout",
        "Empty cart prevented from reaching checkout",
        "Order summary matches cart contents on checkout page",
        "Shipping and payment options displayed on checkout",
    ],
    "us6_write_review": [
        "Review submitted successfully; confirmation message shown",
        "Review submitted with 5-star rating; confirmation shown",
        "Review submitted with 1-star rating; confirmation shown",
        "No-rating error shown when star not selected",
        "Short text error shown when review under 25 characters",
        "Review submitted with 3-star rating; confirmation shown",
        "Review submitted with 2-star rating; confirmation shown",
    ],
    "us7_wishlist": [
        "iPhone added to wishlist; success notification shown",
        "Wishlist page shows saved iPhone product",
        "Logged-out user redirected to login when adding to wishlist",
        "Duplicate add handled; no duplicate entry in wishlist",
        "Wishlist control visible on product card",
        "Remove from wishlist works correctly",
        "Wishlist count updates after adding product",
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

TC_TYPES = ["Positive","Positive","Negative","Negative","Positive","Negative","Positive"]


def _console_emit(event):
    """Translate pipeline_core progress events into plain CLI prints."""
    if event.get("type") == "log":
        print(event.get("msg", ""))


def run_story(story_id, use_existing=False):
    """Run one story through the shared engine (pipeline_core)."""
    if story_id not in USER_STORIES:
        print(f"Unknown story: {story_id}")
        return 0, 0, {}

    story = {
        "id": story_id,
        "label": US_LABELS.get(story_id, story_id),
        "info": USER_STORIES[story_id],
        "expected": EXPECTED_RESULTS.get(story_id, [""] * 7),
        "tc_types": TC_TYPES,
    }
    res = core.run_story(
        client, GROQ_MODEL, story, MAX_REPAIR_CYCLES,
        emit=_console_emit, use_existing=use_existing,
    )
    return res["passed"], res["failed"], res["tc_results"]


def generate_dashboard(summary):
    """Generate HTML dashboard and open in browser."""
    os.makedirs("results", exist_ok=True)

    total_pass = sum(r["passed"] for r in summary.values())
    total_tcs = len(summary) * 7
    overall_rate = round(total_pass / total_tcs * 100, 1)
    rq1_met = overall_rate >= 80
    run_time = datetime.datetime.now().strftime("%d %b %Y, %H:%M")

    # Build TC detail rows
    tc_rows_html = ""
    for story_id, r in summary.items():
        label = US_LABELS.get(story_id, story_id)
        tc_res = r.get("tc_results", {})
        expected_list = EXPECTED_RESULTS.get(story_id, [""] * 7)
        repairs = r.get("repair_count", 0)
        for i in range(1, 8):
            tc = f"TC{i}"
            result = tc_res.get(tc, "—")
            expected = expected_list[i-1] if i-1 < len(expected_list) else ""
            tc_type = "Positive" if i <= 5 else "Negative"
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
        label = US_LABELS.get(story_id, story_id)
        p = r["passed"]
        rate = round(p / 7 * 100)
        ok = rate >= 80
        repairs = r.get("repair_count", 0)
        repair_badge = f'<span class="repair-badge">🔧 {repairs} repair{"s" if repairs>1 else ""}</span>' if repairs > 0 else ''
        cards_html += f"""
        <div class="us-card {'ok' if ok else 'warn'}">
          <div class="us-title">{label} {repair_badge}</div>
          <div class="us-rate">{p}/7</div>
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
  .kpi-row{{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:28px}}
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
    <div class="sub">Groq (openai/gpt-oss-120b) + Playwright Python | Site: http://opencart.abstracta.us</div>
  </div>
  <div class="run-time">Last run: {run_time}</div>
</div>
<div class="main">
  <div class="kpi-row">
    <div class="kpi"><div class="kpi-label">Overall Pass Rate</div><div class="kpi-value {'green' if overall_rate>=80 else 'amber'}">{overall_rate}%</div></div>
    <div class="kpi"><div class="kpi-label">Tests Passed</div><div class="kpi-value green">{total_pass}</div></div>
    <div class="kpi"><div class="kpi-label">Tests Failed</div><div class="kpi-value red">{total_tcs - total_pass}</div></div>
    <div class="kpi"><div class="kpi-label">Total TCs Run</div><div class="kpi-value blue">{total_tcs}</div></div>
  </div>

  <div class="rq1-banner">
    {'✅ RQ1 ANSWERED — Overall pass rate ' + str(overall_rate) + '% exceeds the 80% threshold. LLM-generated tests are effective.' if rq1_met else '⚠️ RQ1 NOT MET — Overall pass rate ' + str(overall_rate) + '% is below the 80% threshold.'}
  </div>

  <div class="section-title">Results by User Story</div>
  <div class="cards-grid">{cards_html}</div>

  <div class="section-title">Detailed Test Case Results</div>
  <div class="filter-row">
    <button class="filter-btn active" onclick="filterTable('all')">All TCs</button>
    <button class="filter-btn" onclick="filterTable('PASS')">✅ Pass only</button>
    <button class="filter-btn" onclick="filterTable('FAIL')">❌ Fail only</button>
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
function filterTable(filter) {{
  document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
  event.target.classList.add('active');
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

    dashboard_file = os.path.abspath("results/dashboard.html")
    with open(dashboard_file, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"\n[Dashboard] Saved to {dashboard_file}")
    webbrowser.open(f"file:///{dashboard_file}")
    print("[Dashboard] Opened in browser!")
    return dashboard_file


def run_all_stories(use_existing=False):
    summary = {}
    for story_id in USER_STORIES:
        print(f"\n{'='*50}")
        print(f"Running: {story_id}")
        print('='*50)
        passed, failed, tc_results = run_story(story_id, use_existing=use_existing)
        # read repair count from saved JSON
        repair_count = 0
        try:
            with open(f"results/{story_id}_results.json") as f:
                repair_count = json.load(f).get("repair_count", 0)
        except Exception:
            pass
        summary[story_id] = {
            "passed": passed,
            "failed": failed,
            "tc_results": tc_results,
            "repair_count": repair_count,
        }

    print("\n" + "="*50)
    print("FINAL SUMMARY — ALL USER STORIES")
    print("="*50)
    for sid, r in summary.items():
        rate = round(r["passed"] / 7 * 100)
        status = "✅" if rate >= 80 else "❌"
        repairs = r.get("repair_count", 0)
        repair_note = f" [repaired {repairs}x]" if repairs > 0 else ""
        print(f"{status} {sid}: {r['passed']}/7 passed ({rate}%){repair_note}")

    # Generate and open dashboard
    generate_dashboard(summary)


def main():
    parser = argparse.ArgumentParser(description="LLM Test Pipeline")
    parser.add_argument("--story", help="Run one story e.g. us1_register")
    parser.add_argument("--all", action="store_true", help="Run all 7 user stories")
    parser.add_argument("--use-existing", action="store_true", help="Skip Groq, use saved test file")
    parser.add_argument("--dashboard", action="store_true", help="Just regenerate dashboard from saved results")
    args = parser.parse_args()

    if args.dashboard:
        # Reload from JSON files and regenerate dashboard
        summary = {}
        for story_id in USER_STORIES:
            try:
                with open(f"results/{story_id}_results.json") as f:
                    data = json.load(f)
                summary[story_id] = {
                    "passed": data["passed"],
                    "failed": data["failed"],
                    "tc_results": data.get("tc_results", {}),
                    "repair_count": data.get("repair_count", 0),
                }
            except Exception:
                summary[story_id] = {"passed": 0, "failed": 7, "tc_results": {}, "repair_count": 0}
        generate_dashboard(summary)
    elif args.all:
        run_all_stories(use_existing=args.use_existing)
    elif args.story:
        passed, failed, tc_results = run_story(args.story, use_existing=args.use_existing)
    else:
        print("\nLLM Test Pipeline — Commands:")
        print("  python main.py --story us1_register              (generate + run US1)")
        print("  python main.py --story us1_register --use-existing  (run saved file)")
        print("  python main.py --all                              (run all 7)")
        print("  python main.py --all --use-existing               (run all saved files)")
        print("  python main.py --dashboard                        (just open dashboard)")


if __name__ == "__main__":
    main()
