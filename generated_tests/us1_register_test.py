import time
import sys
import random
from playwright.sync_api import sync_playwright

# Global variable to hold the email created in the first successful registration
duplicate_email = None

def tc1():
    """Positive test: register a new account with valid data."""
    try:
        # Start Playwright and launch a headless Chromium browser
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Navigate to the registration page
            page.goto("http://opencart.abstracta.us/index.php?route=account/register")
            time.sleep(2)  # wait for page load
            # Ensure the first name field is present before interacting
            page.wait_for_selector('input[name="firstname"]')
            # Fill in all required fields with valid data
            page.fill('input[name="firstname"]', 'John')
            page.fill('input[name="lastname"]', 'Doe')
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill('input[name="email"]', email)
            page.fill('input[name="telephone"]', '1234567890')
            page.fill('input[name="password"]', 'Password123')
            page.fill('input[name="confirm"]', 'Password123')
            # Accept the privacy policy
            page.check('input[name="agree"]')
            # Submit the registration form
            page.click('input[value="Continue"]')
            time.sleep(3)  # wait for response
            # Verify success by URL or page content
            if ('account/success' in page.url) or ('your account has been created' in page.content().lower()):
                # Store the email for the duplicate‑email negative test
                global duplicate_email
                duplicate_email = email
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc2():
    """Positive test: register another new account with different data."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("http://opencart.abstracta.us/index.php?route=account/register")
            time.sleep(2)
            page.wait_for_selector('input[name="firstname"]')
            page.fill('input[name="firstname"]', 'Emily')
            page.fill('input[name="lastname"]', 'Clark')
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill('input[name="email"]', email)
            page.fill('input[name="telephone"]', '5551112222')
            page.fill('input[name="password"]', 'SecurePass!1')
            page.fill('input[name="confirm"]', 'SecurePass!1')
            page.check('input[name="agree"]')
            page.click('input[value="Continue"]')
            time.sleep(3)
            if ('account/success' in page.url) or ('your account has been created' in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc3():
    """Positive test: register with numeric telephone and mixed‑case password."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("http://opencart.abstracta.us/index.php?route=account/register")
            time.sleep(2)
            page.wait_for_selector('input[name="firstname"]')
            page.fill('input[name="firstname"]', 'Michael')
            page.fill('input[name="lastname"]', 'Brown')
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill('input[name="email"]', email)
            page.fill('input[name="telephone"]', '9876543210')
            page.fill('input[name="password"]', 'PassWord123')
            page.fill('input[name="confirm"]', 'PassWord123')
            page.check('input[name="agree"]')
            page.click('input[value="Continue"]')
            time.sleep(3)
            if ('account/success' in page.url) or ('your account has been created' in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc4():
    """Positive test: register using a long first name and short last name."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("http://opencart.abstracta.us/index.php?route=account/register")
            time.sleep(2)
            page.wait_for_selector('input[name="firstname"]')
            page.fill('input[name="firstname"]', 'Alexanderthegreat')
            page.fill('input[name="lastname"]', 'Li')
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill('input[name="email"]', email)
            page.fill('input[name="telephone"]', '3216549870')
            page.fill('input[name="password"]', 'MyPass123')
            page.fill('input[name="confirm"]', 'MyPass123')
            page.check('input[name="agree"]')
            page.click('input[value="Continue"]')
            time.sleep(3)
            if ('account/success' in page.url) or ('your account has been created' in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc5():
    """Positive test: register with special characters in the name fields."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("http://opencart.abstracta.us/index.php?route=account/register")
            time.sleep(2)
            page.wait_for_selector('input[name="firstname"]')
            page.fill('input[name="firstname"]', "O'Connor")
            page.fill('input[name="lastname"]', 'Núñez')
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill('input[name="email"]', email)
            page.fill('input[name="telephone"]', '7778889999')
            page.fill('input[name="password"]', 'Special123')
            page.fill('input[name="confirm"]', 'Special123')
            page.check('input[name="agree"]')
            page.click('input[value="Continue"]')
            time.sleep(3)
            if ('account/success' in page.url) or ('your account has been created' in page.content().lower()):
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc6():
    """Negative test: attempt to register using an email that already exists."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("http://opencart.abstracta.us/index.php?route=account/register")
            time.sleep(2)
            page.wait_for_selector('input[name="firstname"]')
            page.fill('input[name="firstname"]', 'Laura')
            page.fill('input[name="lastname"]', 'White')
            # Use the email created in tc1; if unavailable, generate a new one (test will then fail)
            email = duplicate_email if duplicate_email else f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill('input[name="email"]', email)
            page.fill('input[name="telephone"]', '1112223333')
            page.fill('input[name="password"]', 'DupPass123')
            page.fill('input[name="confirm"]', 'DupPass123')
            page.check('input[name="agree"]')
            page.click('input[value="Continue"]')
            time.sleep(3)
            if 'e-mail address is already registered' in page.content().lower():
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc7():
    """Negative test: password and confirmation do not match."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto("http://opencart.abstracta.us/index.php?route=account/register")
            time.sleep(2)
            page.wait_for_selector('input[name="firstname"]')
            page.fill('input[name="firstname"]', 'Sam')
            page.fill('input[name="lastname"]', 'Green')
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill('input[name="email"]', email)
            page.fill('input[name="telephone"]', '4445556666')
            page.fill('input[name="password"]', 'Password123')
            page.fill('input[name="confirm"]', 'Password321')  # mismatch
            page.check('input[name="agree"]')
            page.click('input[value="Continue"]')
            time.sleep(3)
            if 'password confirmation does not match' in page.content().lower():
                return "PASS"
            else:
                return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def main():
    results = {}
    test_functions = [tc1, tc2, tc3, tc4, tc5, tc6, tc7]
    for idx, func in enumerate(test_functions, start=1):
        result = func()
        results[f"TC{idx}"] = result
        print(f"TC{idx}: {result}")
    passed = sum(1 for r in results.values() if r == "PASS")
    total = len(results)
    print(f"Summary: {passed}/{total} passed")

if __name__ == "__main__":
    main()