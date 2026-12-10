import time, sys, random
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

# URLs and credentials
LOGIN_URL = "http://opencart.abstracta.us/index.php?route=account/login"
SEARCH_IPHONE_URL = "http://opencart.abstracta.us/index.php?route=product/search&search=iphone"
SEARCH_MACBOOK_URL = "http://opencart.abstracta.us/index.php?route=product/search&search=macbook"
WISHLIST_URL = "http://opencart.abstracta.us/index.php?route=account/wishlist"
EMAIL = "testuser_snehitha@gmail.com"
PASSWORD = "Test@1234"


def tc1():
    """Positive: Login, add first iPhone to wishlist, verify success message."""
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()

            # 1. Open login page
            page.goto(LOGIN_URL)
            time.sleep(2)

            # 2. Fill email
            page.wait_for_selector('#input-email')
            page.fill('#input-email', EMAIL)

            # 3. Fill password
            page.wait_for_selector('#input-password')
            page.fill('#input-password', PASSWORD)

            # 4. Submit login form
            page.click('input[value="Login"]')
            time.sleep(3)

            # 5. Search for iPhone
            page.goto(SEARCH_IPHONE_URL)
            time.sleep(2)

            # 6. Click the first "Add to Wish List" button
            page.wait_for_selector('.product-thumb button[data-original-title="Add to Wish List"]')
            page.locator('.product-thumb button[data-original-title="Add to Wish List"]').first.click()
            time.sleep(3)

            # 7. Verify success alert or body text
            success = False
            try:
                if page.locator('.alert-success').count() > 0:
                    success = True
                elif 'wish list' in page.content().lower():
                    success = True
            except PlaywrightTimeoutError:
                pass

            return "PASS" if success else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except:
                pass


def tc2():
    """Positive: Login, add iPhone and MacBook to wishlist, verify both appear in wishlist page."""
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()

            # Login
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('#input-email')
            page.fill('#input-email', EMAIL)
            page.wait_for_selector('#input-password')
            page.fill('#input-password', PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)

            # Add iPhone
            page.goto(SEARCH_IPHONE_URL)
            time.sleep(2)
            page.wait_for_selector('.product-thumb button[data-original-title="Add to Wish List"]')
            page.locator('.product-thumb button[data-original-title="Add to Wish List"]').first.click()
            time.sleep(3)

            # Add MacBook
            page.goto(SEARCH_MACBOOK_URL)
            time.sleep(2)
            page.wait_for_selector('.product-thumb button[data-original-title="Add to Wish List"]')
            page.locator('.product-thumb button[data-original-title="Add to Wish List"]').first.click()
            time.sleep(3)

            # Open wishlist page
            page.goto(WISHLIST_URL)
            time.sleep(2)

            # Verify both product names appear
            content = page.content().lower()
            if ('iphone' in content) and ('macbook' in content):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except:
                pass


def tc3():
    """Positive: Add iPhone to wishlist, logout, login again, verify item persists."""
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()

            # Login
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('#input-email')
            page.fill('#input-email', EMAIL)
            page.wait_for_selector('#input-password')
            page.fill('#input-password', PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)

            # Add iPhone to wishlist
            page.goto(SEARCH_IPHONE_URL)
            time.sleep(2)
            page.wait_for_selector('.product-thumb button[data-original-title="Add to Wish List"]')
            page.locator('.product-thumb button[data-original-title="Add to Wish List"]').first.click()
            time.sleep(3)

            # Logout
            page.goto("http://opencart.abstracta.us/index.php?route=account/logout")
            time.sleep(2)

            # Login again
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('#input-email')
            page.fill('#input-email', EMAIL)
            page.wait_for_selector('#input-password')
            page.fill('#input-password', PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)

            # Open wishlist page
            page.goto(WISHLIST_URL)
            time.sleep(2)

            # Verify iPhone is still present
            if 'iphone' in page.content().lower():
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except:
                pass


def tc4():
    """Positive: Directly navigate to wishlist after adding item, verify presence without extra clicks."""
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()

            # Login
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('#input-email')
            page.fill('#input-email', EMAIL)
            page.wait_for_selector('#input-password')
            page.fill('#input-password', PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)

            # Search and add iPhone
            page.goto(SEARCH_IPHONE_URL)
            time.sleep(2)
            page.wait_for_selector('.product-thumb button[data-original-title="Add to Wish List"]')
            page.locator('.product-thumb button[data-original-title="Add to Wish List"]').first.click()
            time.sleep(3)

            # Immediately go to wishlist page
            page.goto(WISHLIST_URL)
            time.sleep(2)

            # Verify iPhone appears
            return "PASS" if 'iphone' in page.content().lower() else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except:
                pass


def tc5():
    """Positive: Add iPhone to wishlist twice, verify that wishlist page shows the item (duplicate handling not required)."""
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()

            # Login
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('#input-email')
            page.fill('#input-email', EMAIL)
            page.wait_for_selector('#input-password')
            page.fill('#input-password', PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)

            # Search iPhone
            page.goto(SEARCH_IPHONE_URL)
            time.sleep(2)
            page.wait_for_selector('.product-thumb button[data-original-title="Add to Wish List"]')
            # First addition
            page.locator('.product-thumb button[data-original-title="Add to Wish List"]').first.click()
            time.sleep(3)
            # Second addition (same button)
            page.locator('.product-thumb button[data-original-title="Add to Wish List"]').first.click()
            time.sleep(3)

            # Open wishlist
            page.goto(WISHLIST_URL)
            time.sleep(2)

            # Verify iPhone appears at least once
            return "PASS" if 'iphone' in page.content().lower() else "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except:
                pass


def tc6():
    """Negative: Attempt to add to wishlist without logging in; expect redirect to login page."""
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()

            # Directly go to search page (not logged in)
            page.goto(SEARCH_IPHONE_URL)
            time.sleep(2)

            # Click wishlist button
            page.wait_for_selector('.product-thumb button[data-original-title="Add to Wish List"]')
            page.locator('.product-thumb button[data-original-title="Add to Wish List"]').first.click()
            time.sleep(3)

            # Expect redirect to login page
            current_url = page.url
            if "account/login" in current_url:
                return "PASS"
            # Fallback: check for login form presence
            try:
                page.wait_for_selector('#input-email', timeout=3000)
                return "PASS"
            except PlaywrightTimeoutError:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except:
                pass


def tc7():
    """Negative: Access wishlist page without login; should be redirected to login page."""
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context()
            page = context.new_page()

            # Directly navigate to wishlist page (no login)
            page.goto(WISHLIST_URL)
            time.sleep(2)

            # Verify redirect to login
            if "account/login" in page.url:
                return "PASS"
            try:
                page.wait_for_selector('#input-email', timeout=3000)
                return "PASS"
            except PlaywrightTimeoutError:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        if browser:
            try:
                browser.close()
            except:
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