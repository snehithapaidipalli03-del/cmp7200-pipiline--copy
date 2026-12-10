import time
import random
import concurrent.futures
from playwright.sync_api import sync_playwright

BASE_URL = "http://opencart.abstracta.us/"

def tc1():
    """Positive test: search for 'MacBook' and expect at least one result."""
    browser = None
    playwright = None
    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(BASE_URL)
        page.wait_for_load_state("load")
        page.wait_for_selector('input[name="search"]', timeout=20000)
        page.fill('input[name="search"]', "MacBook")
        page.wait_for_selector('button.btn-default[type="button"]', timeout=20000)
        page.click('button.btn-default[type="button"]')
        page.wait_for_load_state("load")
        page.wait_for_selector('.product-thumb', timeout=20000)
        count = page.locator('.product-thumb').count()
        return "PASS" if count > 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            browser.close()
        if playwright:
            playwright.stop()

def tc2():
    """Positive test: search for 'iPhone' and expect at least one result."""
    browser = None
    playwright = None
    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(BASE_URL)
        page.wait_for_load_state("load")
        page.wait_for_selector('input[name="search"]', timeout=20000)
        page.fill('input[name="search"]', "iPhone")
        page.wait_for_selector('button.btn-default[type="button"]', timeout=20000)
        page.click('button.btn-default[type="button"]')
        page.wait_for_load_state("load")
        page.wait_for_selector('.product-thumb', timeout=20000)
        count = page.locator('.product-thumb').count()
        return "PASS" if count > 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            browser.close()
        if playwright:
            playwright.stop()

def tc3():
    """Positive test: search for 'Canon' and expect at least one result."""
    browser = None
    playwright = None
    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(BASE_URL)
        page.wait_for_load_state("load")
        page.wait_for_selector('input[name="search"]', timeout=20000)
        page.fill('input[name="search"]', "Canon")
        page.wait_for_selector('button.btn-default[type="button"]', timeout=20000)
        page.click('button.btn-default[type="button"]')
        page.wait_for_load_state("load")
        page.wait_for_selector('.product-thumb', timeout=20000)
        count = page.locator('.product-thumb').count()
        return "PASS" if count > 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            browser.close()
        if playwright:
            playwright.stop()

def tc4():
    """Positive test: search for 'Samsung' and expect at least one result."""
    browser = None
    playwright = None
    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(BASE_URL)
        page.wait_for_load_state("load")
        page.wait_for_selector('input[name="search"]', timeout=20000)
        page.fill('input[name="search"]', "Samsung")
        page.wait_for_selector('button.btn-default[type="button"]', timeout=20000)
        page.click('button.btn-default[type="button"]')
        page.wait_for_load_state("load")
        page.wait_for_selector('.product-thumb', timeout=20000)
        count = page.locator('.product-thumb').count()
        return "PASS" if count > 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            browser.close()
        if playwright:
            playwright.stop()

def tc5():
    """Positive test: search for 'Camera' and expect at least one result."""
    browser = None
    playwright = None
    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(BASE_URL)
        page.wait_for_load_state("load")
        page.wait_for_selector('input[name="search"]', timeout=20000)
        page.fill('input[name="search"]', "Camera")
        page.wait_for_selector('button.btn-default[type="button"]', timeout=20000)
        page.click('button.btn-default[type="button"]')
        page.wait_for_load_state("load")
        page.wait_for_selector('.product-thumb', timeout=20000)
        count = page.locator('.product-thumb').count()
        return "PASS" if count > 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            browser.close()
        if playwright:
            playwright.stop()

def tc6():
    """Negative test: search for a gibberish term and expect zero results."""
    browser = None
    playwright = None
    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(BASE_URL)
        page.wait_for_load_state("load")
        page.wait_for_selector('input[name="search"]', timeout=20000)
        page.fill('input[name="search"]', "asdfghjkl12345")
        page.wait_for_selector('button.btn-default[type="button"]', timeout=20000)
        page.click('button.btn-default[type="button"]')
        page.wait_for_load_state("load")
        # Directly count without waiting for .product-thumb (should be absent)
        count = page.locator('.product-thumb').count()
        return "PASS" if count == 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            browser.close()
        if playwright:
            playwright.stop()

def tc7():
    """Negative test: search for a non‑existent product and expect zero results."""
    browser = None
    playwright = None
    try:
        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(BASE_URL)
        page.wait_for_load_state("load")
        page.wait_for_selector('input[name="search"]', timeout=20000)
        page.fill('input[name="search"]', "nonexistentproductxyz")
        page.wait_for_selector('button.btn-default[type="button"]', timeout=20000)
        page.click('button.btn-default[type="button"]')
        page.wait_for_load_state("load")
        count = page.locator('.product-thumb').count()
        return "PASS" if count == 0 else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            browser.close()
        if playwright:
            playwright.stop()

def main():
    tests = [tc1, tc2, tc3, tc4, tc5, tc6, tc7]
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        future_to_name = {executor.submit(test): f"TC{i+1}" for i, test in enumerate(tests)}
        for future in concurrent.futures.as_completed(future_to_name):
            name = future_to_name[future]
            try:
                results[name] = future.result()
            except Exception:
                results[name] = "FAIL"
    passed = 0
    for i in range(1, 8):
        name = f"TC{i}"
        outcome = results.get(name, "FAIL")
        print(f"{name}: {outcome}")
        if outcome == "PASS":
            passed += 1
    print(f"Summary: {passed}/7 passed.")

if __name__ == "__main__":
    main()