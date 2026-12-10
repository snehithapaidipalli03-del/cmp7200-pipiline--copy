import time, sys, random
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

LOGIN_URL = "http://opencart.abstracta.us/index.php?route=account/login"
MACBOOK_URL = "http://opencart.abstracta.us/index.php?route=product/product&product_id=43"
CHECKOUT_URL = "http://opencart.abstracta.us/index.php?route=checkout/checkout"
TEST_EMAIL = "testuser_snehitha@gmail.com"
TEST_PASSWORD = "Test@1234"

def _login(page):
    # Navigate to login page
    page.goto(LOGIN_URL)
    time.sleep(2)
    # Wait for email field and fill credentials
    page.wait_for_selector('input[name="email"]')
    page.fill('input[name="email"]', TEST_EMAIL)
    page.fill('input[name="password"]', TEST_PASSWORD)
    # Click the Login button
    page.click('input[value="Login"]')
    time.sleep(3)

def _add_macbook_to_cart(page):
    # Open MacBook product page directly
    page.goto(MACBOOK_URL)
    time.sleep(2)
    # Wait for the Add to Cart button and click it
    page.wait_for_selector('button#button-cart')
    page.click('button#button-cart')
    time.sleep(3)

def _verify_checkout_success(page):
    # Go to checkout page
    page.goto(CHECKOUT_URL)
    time.sleep(2)
    # Verify URL contains 'checkout'
    if 'checkout' not in page.url.lower():
        return False
    # Verify body contains at least one of the expected keywords
    content = page.content().lower()
    if any(k in content for k in ['billing', 'payment', 'shipping']):
        return True
    return False

def tc1():
    # Positive test: login, add MacBook, checkout – expect success
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            _login(page)
            _add_macbook_to_cart(page)
            if _verify_checkout_success(page):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc2():
    # Positive test: repeat the same flow to ensure consistency
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            _login(page)
            _add_macbook_to_cart(page)
            if _verify_checkout_success(page):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc3():
    # Positive test: login, add MacBook, directly navigate to checkout URL
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            _login(page)
            _add_macbook_to_cart(page)
            # Direct navigation to checkout (already covered in verification)
            if _verify_checkout_success(page):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc4():
    # Positive test: login, add MacBook, wait longer before checkout to simulate user pause
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            _login(page)
            _add_macbook_to_cart(page)
            time.sleep(3)  # additional pause
            if _verify_checkout_success(page):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc5():
    # Positive test: login, add MacBook, refresh checkout page to ensure session persists
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            _login(page)
            _add_macbook_to_cart(page)
            # First visit
            page.goto(CHECKOUT_URL)
            time.sleep(2)
            # Refresh
            page.reload()
            time.sleep(2)
            # Verify after refresh
            if 'checkout' in page.url.lower() and any(k in page.content().lower() for k in ['billing', 'payment', 'shipping']):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc6():
    # Negative test: attempt checkout without logging in – expect redirect away from checkout
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            # Directly go to checkout without prior login
            page.goto(CHECKOUT_URL)
            time.sleep(2)
            # If redirected, URL will NOT contain 'checkout' or body will lack expected keywords
            url_ok = 'checkout' not in page.url.lower()
            content = page.content().lower()
            body_ok = not any(k in content for k in ['billing', 'payment', 'shipping'])
            if url_ok or body_ok:
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except Exception:
            pass

def tc7():
    # Negative test: add MacBook to cart without logging in, then try checkout – should be blocked
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()
            # Add MacBook without login
            _add_macbook_to_cart(page)
            # Attempt checkout
            page.goto(CHECKOUT_URL)
            time.sleep(2)
            # Verify that we are not on the proper checkout page
            url_ok = 'checkout' not in page.url.lower()
            content = page.content().lower()
            body_ok = not any(k in content for k in ['billing', 'payment', 'shipping'])
            if url_ok or body_ok:
                return "PASS"
            else:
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
    print(f"Summary: {passed} PASS, {total - passed} FAIL")

if __name__ == "__main__":
    main()