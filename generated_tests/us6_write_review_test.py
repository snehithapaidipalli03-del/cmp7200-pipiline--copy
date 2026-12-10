import time, sys, random
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

BASE_URL = "http://opencart.abstracta.us"
LOGIN_URL = f"{BASE_URL}/index.php?route=account/login"
SEARCH_URL = f"{BASE_URL}/index.php?route=product/search&search=MacBook"
TEST_EMAIL = "testuser_snehitha@gmail.com"
TEST_PASSWORD = "Test@1234"

def _login(page):
    # go to login page
    page.goto(LOGIN_URL)
    time.sleep(2)
    # wait for email field and fill credentials
    page.wait_for_selector('#input-email')
    page.fill('#input-email', TEST_EMAIL)
    page.fill('#input-password', TEST_PASSWORD)
    # click login button
    page.locator('input[value="Login"]').click()
    time.sleep(3)

def _search_and_open_first_product(page):
    # go directly to search results for MacBook
    page.goto(SEARCH_URL)
    time.sleep(2)
    # wait for first product link and click it
    page.wait_for_selector('.product-layout .product-thumb h4 a')
    page.locator('.product-layout .product-thumb h4 a').first.click()
    time.sleep(3)

def _open_review_tab(page):
    # click the Review tab
    page.wait_for_selector('a[href="#tab-review"]')
    page.locator('a[href="#tab-review"]').click()
    time.sleep(3)

def _submit_review(page, name, text, rating_index=None):
    # fill name
    page.wait_for_selector('#input-name')
    page.fill('#input-name', name)
    # fill review text
    page.wait_for_selector('#input-review')
    page.fill('#input-review', text)
    # set rating if provided (rating_index 3 => 4 stars, 4 => 5 stars)
    if rating_index is not None:
        page.locator('input[name="rating"]').nth(rating_index).evaluate("el => el.click()")
    # submit review
    page.wait_for_selector('#button-review')
    page.locator('#button-review').click()
    time.sleep(3)

def tc1():
    """Positive: submit review with 4‑star rating."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(360000)

            _login(page)
            _search_and_open_first_product(page)
            _open_review_tab(page)

            _submit_review(page,
                           name="Alice",
                           text="This MacBook is fantastic! Highly recommended for developers.",
                           rating_index=3)  # 4 stars

            # verify success message
            if page.locator(".alert-success").count() > 0:
                return "PASS"
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc2():
    """Positive: submit review with 5‑star rating."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(360000)

            _login(page)
            _search_and_open_first_product(page)
            _open_review_tab(page)

            _submit_review(page,
                           name="Bob",
                           text="Excellent performance and sleek design. Worth every penny!",
                           rating_index=4)  # 5 stars

            if page.locator(".alert-success").count() > 0:
                return "PASS"
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc3():
    """Positive: different review text, 4‑star rating."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(360000)

            _login(page)
            _search_and_open_first_product(page)
            _open_review_tab(page)

            _submit_review(page,
                           name="Charlie",
                           text="Battery life could be better, but overall a solid laptop for everyday tasks.",
                           rating_index=3)  # 4 stars

            if page.locator(".alert-success").count() > 0:
                return "PASS"
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc4():
    """Positive: different reviewer name, 5‑star rating."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(360000)

            _login(page)
            _search_and_open_first_product(page)
            _open_review_tab(page)

            _submit_review(page,
                           name="Dana",
                           text="Super fast SSD and crisp display. Perfect for graphic designers.",
                           rating_index=4)  # 5 stars

            if page.locator(".alert-success").count() > 0:
                return "PASS"
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc5():
    """Positive: another unique review, 4‑star rating."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(360000)

            _login(page)
            _search_and_open_first_product(page)
            _open_review_tab(page)

            _submit_review(page,
                           name="Eve",
                           text="Great value for money. The keyboard feels comfortable for long typing sessions.",
                           rating_index=3)  # 4 stars

            if page.locator(".alert-success").count() > 0:
                return "PASS"
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc6():
    """Negative: submit review without selecting a rating."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(360000)

            _login(page)
            _search_and_open_first_product(page)
            _open_review_tab(page)

            # omit rating_index to trigger rating error
            _submit_review(page,
                           name="Frank",
                           text="I love this product but forgot to rate it.",
                           rating_index=None)

            # check for rating error message in page content
            body_text = page.content()
            if "please select a review rating" in body_text.lower():
                return "PASS"
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc7():
    """Negative: submit review with text shorter than 25 characters."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            page.set_default_timeout(360000)

            _login(page)
            _search_and_open_first_product(page)
            _open_review_tab(page)

            _submit_review(page,
                           name="Grace",
                           text="Too short",
                           rating_index=3)  # 4 stars

            body_text = page.content()
            if "minimum of 25 characters" in body_text.lower():
                return "PASS"
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def main():
    results = {}
    for i in range(1, 8):
        func = globals()[f"tc{i}"]
        result = func()
        results[f"TC{i}"] = result
        print(f"TC{i}: {result}")

    passed = sum(1 for r in results.values() if r == "PASS")
    total = len(results)
    print(f"Summary: {passed}/{total} tests passed.")

if __name__ == "__main__":
    main()