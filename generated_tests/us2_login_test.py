import time
import sys
import random
from playwright.sync_api import sync_playwright

LOGIN_URL = "http://opencart.abstracta.us/index.php?route=account/login"
VALID_EMAIL = "testuser_snehitha@gmail.com"
VALID_PASSWORD = "Test@1234"


def tc1():
    # Positive test: login with valid credentials
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # open login page
            page.goto(LOGIN_URL)
            time.sleep(2)  # wait for page load
            # wait for email field and fill it
            page.wait_for_selector('input[name="email"]')
            page.fill('input[name="email"]', VALID_EMAIL)
            # wait for password field and fill it
            page.wait_for_selector('input[name="password"]')
            page.fill('input[name="password"]', VALID_PASSWORD)
            # submit the form
            page.click('input[value="Login"]')
            time.sleep(3)  # wait for response
            # verify successful login
            if ("account/account" in page.url) or ("my account" in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass


def tc2():
    # Positive test: repeat valid login (different sleep timing)
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('input[name="email"]')
            page.fill('input[name="email"]', VALID_EMAIL)
            page.wait_for_selector('input[name="password"]')
            page.fill('input[name="password"]', VALID_PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)
            if ("account/account" in page.url) or ("my account" in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass


def tc3():
    # Positive test: login with valid credentials again
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('input[name="email"]')
            page.fill('input[name="email"]', VALID_EMAIL)
            page.wait_for_selector('input[name="password"]')
            page.fill('input[name="password"]', VALID_PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)
            if ("account/account" in page.url) or ("my account" in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass


def tc4():
    # Positive test: login with valid credentials once more
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('input[name="email"]')
            page.fill('input[name="email"]', VALID_EMAIL)
            page.wait_for_selector('input[name="password"]')
            page.fill('input[name="password"]', VALID_PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)
            if ("account/account" in page.url) or ("my account" in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass


def tc5():
    # Positive test: final repeat of valid login
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('input[name="email"]')
            page.fill('input[name="email"]', VALID_EMAIL)
            page.wait_for_selector('input[name="password"]')
            page.fill('input[name="password"]', VALID_PASSWORD)
            page.click('input[value="Login"]')
            time.sleep(3)
            if ("account/account" in page.url) or ("my account" in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass


def tc6():
    # Negative test: login with wrong password
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('input[name="email"]')
            page.fill('input[name="email"]', VALID_EMAIL)
            page.wait_for_selector('input[name="password"]')
            page.fill('input[name="password"]', "WrongPass123")
            page.click('input[value="Login"]')
            time.sleep(3)
            if "no match for e-mail address" in page.content().lower():
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass


def tc7():
    # Negative test: login with non‑existent email
    browser = None
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(LOGIN_URL)
            time.sleep(2)
            page.wait_for_selector('input[name="email"]')
            page.fill('input[name="email"]', f"sne{random.randint(100000,999999)}@mailtest.com")
            page.wait_for_selector('input[name="password"]')
            page.fill('input[name="password"]', "AnyPass123")
            page.click('input[value="Login"]')
            time.sleep(3)
            if "no match for e-mail address" in page.content().lower():
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass


def main():
    results = {}
    for idx, test_func in enumerate([tc1, tc2, tc3, tc4, tc5, tc6, tc7], start=1):
        result = test_func()
        key = f"TC{idx}"
        results[key] = result
        print(f"{key}: {result}")
    passed = sum(1 for r in results.values() if r == "PASS")
    total = len(results)
    print(f"Summary: {passed}/{total} passed")


if __name__ == "__main__":
    main()