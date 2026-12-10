import time
import sys
import random
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

BASE_URL = "http://opencart.abstracta.us/index.php?route=account/register"
DASHBOARD_URL_PART = "route=account/account"
REGISTER_URL_PART = "route=account/register"

def tc1():
    # Positive test: valid registration with random email
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Navigate to registration page
            page.goto(BASE_URL)
            time.sleep(2)
            # Wait for each input and fill data
            page.wait_for_selector("#input-firstname")
            page.fill("#input-firstname", "John")
            page.wait_for_selector("#input-lastname")
            page.fill("#input-lastname", "Doe")
            page.wait_for_selector("#input-email")
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill("#input-email", email)
            page.wait_for_selector("#input-password")
            page.fill("#input-password", "Password123")
            # Accept privacy policy
            page.wait_for_selector("#input-privacy")
            page.check("#input-privacy")
            # Submit the form
            page.wait_for_selector("#button-register")
            page.click("#button-register")
            time.sleep(3)
            # Verify success alert and URL
            try:
                page.wait_for_selector(".alert-success", timeout=5000)
                success_text = page.inner_text(".alert-success")
                if "Your Account Has Been Created!" in success_text and DASHBOARD_URL_PART in page.url:
                    return "PASS"
            except PlaywrightTimeoutError:
                pass
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc2():
    # Positive test: another valid registration with different random email
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(BASE_URL)
            time.sleep(2)
            page.wait_for_selector("#input-firstname")
            page.fill("#input-firstname", "Alice")
            page.wait_for_selector("#input-lastname")
            page.fill("#input-lastname", "Smith")
            page.wait_for_selector("#input-email")
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill("#input-email", email)
            page.wait_for_selector("#input-password")
            page.fill("#input-password", "SecurePass!9")
            page.wait_for_selector("#input-privacy")
            page.check("#input-privacy")
            page.wait_for_selector("#button-register")
            page.click("#button-register")
            time.sleep(3)
            try:
                page.wait_for_selector(".alert-success", timeout=5000)
                if "Your Account Has Been Created!" in page.inner_text(".alert-success") and DASHBOARD_URL_PART in page.url:
                    return "PASS"
            except PlaywrightTimeoutError:
                pass
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc3():
    # Positive test: registration with mixed case name fields
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(BASE_URL)
            time.sleep(2)
            page.wait_for_selector("#input-firstname")
            page.fill("#input-firstname", "MiChaEl")
            page.wait_for_selector("#input-lastname")
            page.fill("#input-lastname", "O'Neal")
            page.wait_for_selector("#input-email")
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill("#input-email", email)
            page.wait_for_selector("#input-password")
            page.fill("#input-password", "MyPass1234")
            page.wait_for_selector("#input-privacy")
            page.check("#input-privacy")
            page.wait_for_selector("#button-register")
            page.click("#button-register")
            time.sleep(3)
            try:
                page.wait_for_selector(".alert-success", timeout=5000)
                if "Your Account Has Been Created!" in page.inner_text(".alert-success") and DASHBOARD_URL_PART in page.url:
                    return "PASS"
            except PlaywrightTimeoutError:
                pass
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc4():
    # Positive test: registration using a long password
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(BASE_URL)
            time.sleep(2)
            page.wait_for_selector("#input-firstname")
            page.fill("#input-firstname", "Bob")
            page.wait_for_selector("#input-lastname")
            page.fill("#input-lastname", "Builder")
            page.wait_for_selector("#input-email")
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill("#input-email", email)
            page.wait_for_selector("#input-password")
            page.fill("#input-password", "A"*20)  # 20-character password
            page.wait_for_selector("#input-privacy")
            page.check("#input-privacy")
            page.wait_for_selector("#button-register")
            page.click("#button-register")
            time.sleep(3)
            try:
                page.wait_for_selector(".alert-success", timeout=5000)
                if "Your Account Has Been Created!" in page.inner_text(".alert-success") and DASHBOARD_URL_PART in page.url:
                    return "PASS"
            except PlaywrightTimeoutError:
                pass
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc5():
    # Positive test: registration with spaces trimmed (input includes leading/trailing spaces)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(BASE_URL)
            time.sleep(2)
            page.wait_for_selector("#input-firstname")
            page.fill("#input-firstname", "  Emma  ")
            page.wait_for_selector("#input-lastname")
            page.fill("#input-lastname", "  Watson ")
            page.wait_for_selector("#input-email")
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill("#input-email", f"  {email}  ")
            page.wait_for_selector("#input-password")
            page.fill("#input-password", "  PassWithSpaces1  ")
            page.wait_for_selector("#input-privacy")
            page.check("#input-privacy")
            page.wait_for_selector("#button-register")
            page.click("#button-register")
            time.sleep(3)
            try:
                page.wait_for_selector(".alert-success", timeout=5000)
                if "Your Account Has Been Created!" in page.inner_text(".alert-success") and DASHBOARD_URL_PART in page.url:
                    return "PASS"
            except PlaywrightTimeoutError:
                pass
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc6():
    # Negative test: missing password field
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(BASE_URL)
            time.sleep(2)
            page.wait_for_selector("#input-firstname")
            page.fill("#input-firstname", "NoPass")
            page.wait_for_selector("#input-lastname")
            page.fill("#input-lastname", "User")
            page.wait_for_selector("#input-email")
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill("#input-email", email)
            # Intentionally skip password
            page.wait_for_selector("#input-privacy")
            page.check("#input-privacy")
            page.wait_for_selector("#button-register")
            page.click("#button-register")
            time.sleep(3)
            # Expect error alert and stay on register page
            try:
                page.wait_for_selector(".alert-danger", timeout=5000)
                if REGISTER_URL_PART in page.url:
                    return "PASS"
            except PlaywrightTimeoutError:
                pass
            return "FAIL"
    except Exception:
        return "FAIL"
    finally:
        try:
            browser.close()
        except:
            pass

def tc7():
    # Negative test: privacy policy not accepted
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(BASE_URL)
            time.sleep(2)
            page.wait_for_selector("#input-firstname")
            page.fill("#input-firstname", "NoPolicy")
            page.wait_for_selector("#input-lastname")
            page.fill("#input-lastname", "User")
            page.wait_for_selector("#input-email")
            email = f"sne{random.randint(100000,999999)}@mailtest.com"
            page.fill("#input-email", email)
            page.wait_for_selector("#input-password")
            page.fill("#input-password", "SomePass123")
            # Do NOT check privacy policy
            page.wait_for_selector("#button-register")
            page.click("#button-register")
            time.sleep(3)
            # Expect error alert and stay on register page
            try:
                page.wait_for_selector(".alert-danger", timeout=5000)
                if REGISTER_URL_PART in page.url:
                    return "PASS"
            except PlaywrightTimeoutError:
                pass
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
    results['TC1'] = tc1()
    results['TC2'] = tc2()
    results['TC3'] = tc3()
    results['TC4'] = tc4()
    results['TC5'] = tc5()
    results['TC6'] = tc6()
    results['TC7'] = tc7()
    pass_count = 0
    for tc, outcome in results.items():
        print(f"{tc}: {outcome}")
        if outcome == "PASS":
            pass_count += 1
    print(f"SUMMARY: {pass_count} PASS / {len(results)} TOTAL")
    sys.exit(0 if pass_count == len(results) else 1)

if __name__ == "__main__":
    main()