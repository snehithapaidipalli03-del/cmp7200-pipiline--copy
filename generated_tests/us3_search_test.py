import time
import sys
import random
import concurrent.futures
from playwright.sync_api import sync_playwright

# ---------------------------------------------------------------------------
# User Story 3 - Product Search (http://opencart.abstracta.us)
#
# Oracle: this OpenCart demo does NOT render a "no product that matches" message.
# The reliable signal is the number of product result cards (.product-thumb):
#   * a matching search   -> at least one .product-thumb
#   * a non-matching one  -> zero .product-thumb
#
# Speed + stability: the test cases run concurrently (small pool), and each uses
# Playwright's adaptive waits (wait_for_selector / wait_for_load_state) instead of
# fixed time.sleep(), so a case waits exactly as long as the page needs - which
# stays correct even when several browsers run at once.
# ---------------------------------------------------------------------------

SEARCH_URL = "http://opencart.abstracta.us/index.php?route=product/search&search={term}"
MAX_WORKERS = 3          # keep CPU/browser contention low for stable results
FOUND_TIMEOUT = 20000    # ms to wait for a product card to appear


def _search_via_box(page, term):
    # open the home page, type the term in the header search box and submit
    page.goto("http://opencart.abstracta.us/")
    page.wait_for_selector('input[name="search"]', timeout=FOUND_TIMEOUT)
    page.fill('input[name="search"]', term)
    page.click('button.btn-default[type="button"]')
    page.wait_for_load_state("load")


def _search_via_url(page, term):
    # go straight to the search results URL for the given term
    page.goto(SEARCH_URL.format(term=term))
    page.wait_for_load_state("load")


def _positive(search_fn, term):
    # PASS if at least one product card appears for a matching search
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            search_fn(page, term)
            # OpenCart renders results server-side; wait for the first card
            page.wait_for_selector(".product-thumb", timeout=FOUND_TIMEOUT)
            return "PASS" if page.locator(".product-thumb").count() > 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except Exception:
                pass


def _negative(search_fn, term):
    # PASS if a non-matching search returns zero product cards
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            search_fn(page, term)
            # page is fully loaded; a no-results search renders no cards
            return "PASS" if page.locator(".product-thumb").count() == 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except Exception:
                pass


def tc1():  # Positive - "MacBook" via the header search box
    return _positive(_search_via_box, "MacBook")


def tc2():  # Positive - "iPhone" via the header search box
    return _positive(_search_via_box, "iPhone")


def tc3():  # Positive - "iPod" via the header search box
    return _positive(_search_via_box, "iPod")


def tc4():  # Positive - "MacBook" via the direct search URL
    return _positive(_search_via_url, "MacBook")


def tc5():  # Positive - "iPhone" via the direct search URL
    return _positive(_search_via_url, "iPhone")


def tc6():  # Negative - non-existent product via the header search box
    return _negative(_search_via_box, "NonExistentProductXYZ")


def tc7():  # Negative - gibberish term via the direct search URL
    return _negative(_search_via_url, "asdfghjkl12345")


def main():
    # Run the test cases concurrently (small pool) for speed; each opens its own
    # browser so they are independent. Results are printed in TC order.
    tests = [tc1, tc2, tc3, tc4, tc5, tc6, tc7]
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        future_to_i = {ex.submit(t): i for i, t in enumerate(tests, start=1)}
        for fut in concurrent.futures.as_completed(future_to_i):
            i = future_to_i[fut]
            try:
                results[i] = fut.result()
            except Exception:
                results[i] = "FAIL"
    passed = 0
    for i in range(1, len(tests) + 1):
        r = results.get(i, "FAIL")
        if r == "PASS":
            passed += 1
        print(f"TC{i}: {r}")
    print(f"Summary: {passed}/{len(tests)} passed.")


if __name__ == "__main__":
    main()
