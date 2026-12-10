# US3 – Product Search: Requirements, Bug Analysis & Fix

**Project:** CMP7200 – LLM-Driven Automated Test Pipeline
**Target site:** http://opencart.abstracta.us (OpenCart demo store)
**Date:** 2026-12-06
**Status:** ✅ Fixed and verified — **7/7 test cases passing (100%)**

---

## 1. What this user story covers

**US3 – Search:** a shopper can search the OpenCart store for a product and see
matching results; a search for something that does not exist returns no results.

The pipeline generates a Playwright test file for this story
([generated_tests/us3_search_test.py](generated_tests/us3_search_test.py)),
runs it, and records the outcome in
[results/us3_search_results.json](results/us3_search_results.json), which the
dashboard then displays.

### Test cases

| TC  | Type     | Scenario                                   | Expected result            |
|-----|----------|--------------------------------------------|----------------------------|
| TC1 | Positive | Search "MacBook" via the header search box | ≥ 1 product card returned  |
| TC2 | Positive | Search "iPhone" via the header search box  | ≥ 1 product card returned  |
| TC3 | Positive | Search "iPod" via the header search box    | ≥ 1 product card returned  |
| TC4 | Positive | Search "MacBook" via the direct search URL | ≥ 1 product card returned  |
| TC5 | Positive | Search "iPhone" via the direct search URL  | ≥ 1 product card returned  |
| TC6 | Negative | Search "NonExistentProductXYZ" (box)       | **0** product cards        |
| TC7 | Negative | Search "asdfghjkl12345" (direct URL)       | **0** product cards        |

---

## 2. The problem ("US3 not working as expected")

Before the fix, US3 scored **5/7 (71%)** — the two **negative** tests (TC6, TC7)
always failed, and the run therefore sat below the pipeline's 80% pass-rate
threshold (triggering repeated, pointless repair cycles).

```
TC1: PASS   TC2: PASS   TC3: PASS   TC4: PASS   TC5: PASS
TC6: FAIL   TC7: FAIL
Summary: 5/7 passed.
```

### Root cause

The negative tests used the **wrong success oracle**. They asserted that the
page would contain the text:

> `there is no product that matches`

That is the standard OpenCart "empty search" message — but **this particular
demo store does not render it**. A no-results search just shows the search form
with an empty results area and no message at all. Diagnostic run against the
live site:

```
=== DIRECT SEARCH (asdfghjkl12345) ===
has 'no product that matches': False
has 'no product':             False
.product-thumb count:         0
```

Because that text never appears, TC6 and TC7 could **never** pass — the test was
checking for something the site does not produce.

A secondary weakness: the **positive** tests passed only by luck. Their oracle
was `if term in content or "search" in page.url`, and `"search"` is always in a
search URL — so they would have reported PASS even if the search returned
nothing.

---

## 3. The fix

The reliable, site-accurate signal for both outcomes is the **number of product
result cards** (`.product-thumb`), confirmed against the live site:

| Search term            | `.product-thumb` count |
|------------------------|------------------------|
| MacBook                | 3                      |
| iPhone                 | 1                      |
| iPod                   | 4                      |
| NonExistentProductXYZ  | 0                      |
| asdfghjkl12345         | 0                      |

So the oracle is now:

- **Positive (TC1–TC5):** `page.locator(".product-thumb").count() > 0`
- **Negative (TC6, TC7):** `page.locator(".product-thumb").count() == 0`

### Files changed

1. **[generated_tests/us3_search_test.py](generated_tests/us3_search_test.py)** —
   rewritten so every test case asserts on the `.product-thumb` count instead of
   page text. Shared `_search_via_box()` / `_search_via_url()` helpers remove the
   duplication, and the file keeps the pipeline's required shape (7 `tcN`
   functions, each self-contained with its own browser, `headless=True`,
   try/except → `"FAIL"`, `finally` close, and a `main()` that prints
   `TCn: PASS/FAIL` + a summary line).

2. **[main.py](main.py)** (`USER_STORIES["us3_search"]`) — the story brief that
   the LLM uses to generate the test had the wrong oracle baked in
   (`body contains 'there is no product that matches'`). It now instructs the LLM
   to judge results **only** by `.product-thumb` count, so a future
   regeneration cannot reintroduce the same bug.

> **Note on the two flows.** The project has two entry points that share the same
> generate → run → parse → repair logic:
> - **CLI flow** — [main.py](main.py), with the 7 hard-coded story briefs in
>   `USER_STORIES`. Fix #2 above lives here.
> - **UI flow** — [server.py](server.py) → [pipeline.py](pipeline.py), where the
>   stories are extracted from an uploaded SRS by the LLM at runtime.
>
> The CLI flow is what produced the failing `us3_search_test.py`, so aligning it
> fixes the story at the source. In the UI flow, the oracle comes from the SRS /
> LLM, so the correct search oracle should be stated in the SRS for US3.

---

## 4. Smoke test (verification)

Direct run of the regenerated test file:

```
> python generated_tests\us3_search_test.py
TC1: PASS  TC2: PASS  TC3: PASS  TC4: PASS  TC5: PASS
TC6: PASS  TC7: PASS
Summary: 7/7 passed.
```

Through the full pipeline (generate step skipped with `--use-existing`, so no LLM
call; run → parse → threshold → save JSON all exercised):

```
> python main.py --story us3_search --use-existing
--- Run attempt 1 ---
...
Results: 7/7 passed (100%)
[Done] No repairs needed. Results saved to results/us3_search_results.json
```

Result recorded in
[results/us3_search_results.json](results/us3_search_results.json):
`"passed": 7, "failed": 0, "pass_rate": "100%", "repair_count": 0`. US3 now
clears the 80% threshold with no repair cycles.

---

## 5. How to run

```powershell
# one story (generate with the LLM, then run + auto-repair)
python main.py --story us3_search

# one story, reuse the saved test file (no LLM call)
python main.py --story us3_search --use-existing

# all seven stories, then open the dashboard
python main.py --all

# just rebuild/open the dashboard from saved results
python main.py --dashboard
```

**Requirements:** Python 3.13, `playwright` (1.64) with Chromium installed
(`playwright install chromium`), and a valid `GROQ_API_KEY` in `.env` (only
needed when generating or repairing — not for `--use-existing` runs). See
[requirement.txt](requirement.txt).

---

## 6. Takeaway

The failure was **not** a flaky browser or timing issue — it was an **oracle that
did not match the site under test**. When a target application behaves
differently from the "textbook" version (here, a missing no-results message), the
test must assert on something the application actually produces. Counting the
rendered result cards is both accurate and stable, and it makes the positive
tests genuinely meaningful instead of passing by coincidence.
