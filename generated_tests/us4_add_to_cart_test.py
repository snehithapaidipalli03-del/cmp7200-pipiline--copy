import time
import sys
import random
from playwright.sync_api import sync_playwright, TimeoutError

# ----------------------------------------------------------------------
# Positive Test Cases (tc1 - tc5)
# ----------------------------------------------------------------------

def tc1():
    """TC1: Add MacBook to cart and verify success alert."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Navigate to the MacBook search page
            page.goto("http://opencart.abstracta.us/index.php?route=product/search&search=MacBook")
            time.sleep(2)
            # Click the first product in the results
            page.locator(".product-thumb h4 a").first.click()
            time.sleep(2)
            # Wait for the Add to Cart button to be visible
            page.wait_for_selector("#button-cart")
            # Click Add to Cart
            page.locator("#button-cart").click()
            time.sleep(3)
            # Verify that a success alert appears
            if page.locator(".alert-success").count() > 0:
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
    """TC2: Add MacBook to cart twice and verify success each time."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # First addition
            page.goto("http://opencart.abstracta.us/index.php?route=product/search&search=MacBook")
            time.sleep(2)
            page.locator(".product-thumb h4 a").first.click()
            time.sleep(2)
            page.wait_for_selector("#button-cart")
            page.locator("#button-cart").click()
            time.sleep(3)
            # Verify first success
            if page.locator(".alert-success").count() == 0:
                return "FAIL"
            # Second addition (stay on same product page)
            page.locator("#button-cart").click()
            time.sleep(3)
            # Verify second success
            if page.locator(".alert-success").count() > 0:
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
    """TC3: Add MacBook to cart and then navigate to the cart page to verify URL."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Add product to cart
            page.goto("http://opencart.abstracta.us/index.php?route=product/search&search=MacBook")
            time.sleep(2)
            page.locator(".product-thumb h4 a").first.click()
            time.sleep(2)
            page.wait_for_selector("#button-cart")
            page.locator("#button-cart").click()
            time.sleep(3)
            # Verify success alert
            if page.locator(".alert-success").count() == 0:
                return "FAIL"
            # Go to cart page
            page.goto("http://opencart.abstracta.us/index.php?route=checkout/cart")
            time.sleep(2)
            # Verify we are on the cart page
            if "checkout/cart" in page.url:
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
    """TC4: Add MacBook to cart as a guest user and verify success."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Directly go to product page without logging in
            page.goto("http://opencart.abstracta.us/index.php?route=product/search&search=MacBook")
            time.sleep(2)
            page.locator(".product-thumb h4 a").first.click()
            time.sleep(2)
            page.wait_for_selector("#button-cart")
            page.locator("#button-cart").click()
            time.sleep(3)
            # Verify success alert
            if page.locator(".alert-success").count() > 0:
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
    """TC5: Add MacBook to cart, then verify that the cart contains at least one item."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Add product to cart
            page.goto("http://opencart.abstracta.us/index.php?route=product/search&search=MacBook")
            time.sleep(2)
            page.locator(".product-thumb h4 a").first.click()
            time.sleep(2)
            page.wait_for_selector("#button-cart")
            page.locator("#button-cart").click()
            time.sleep(3)
            # Verify success alert
            if page.locator(".alert-success").count() == 0:
                return "FAIL"
            # Open cart dropdown (cart summary is in the header)
            page.wait_for_selector("#cart")
            page.locator("#cart").click()
            time.sleep(3)
            # Check that the cart table has at least one row
            rows = page.locator("#cart .table tbody tr")
            if rows.count() > 0:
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

# ----------------------------------------------------------------------
# Negative Test Cases (tc6 - tc7)
# ----------------------------------------------------------------------

def tc6():
    """TC6: Attempt to add to cart from a page without a product and verify no success alert."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Navigate to the home page (no product details)
            page.goto("http://opencart.abstracta.us/")
            time.sleep(2)
            # Ensure the Add to Cart button is not present
            add_btn = page.query_selector("#button-cart")
            if add_btn is not None:
                # If button exists unexpectedly, try clicking it
                add_btn.click()
                time.sleep(3)
            # Verify that no success alert is shown
            if page.locator(".alert-success").count() == 0:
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
    """TC7: Navigate to a non‑existent product page and verify that adding to cart fails."""
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            # Use a product ID that does not exist
            page.goto("http://opencart.abstracta.us/index.php?route=product/product&product_id=999999")
            time.sleep(2)
            # Try to locate the Add to Cart button (should be absent)
            add_btn = page.query_selector("#button-cart")
            if add_btn:
                add_btn.click()
                time.sleep(3)
            # Verify that no success alert appears
            if page.locator(".alert-success").count() == 0:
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

# ----------------------------------------------------------------------
# Main execution
# ----------------------------------------------------------------------

def main():
    results = {}
    results['TC1'] = tc1()
    results['TC2'] = tc2()
    results['TC3'] = tc3()
    results['TC4'] = tc4()
    results['TC5'] = tc5()
    results['TC6'] = tc6()
    results['TC7'] = tc7()

    passed = 0
    failed = 0
    for name, outcome in results.items():
        print(f"{name}: {outcome}")
        if outcome == "PASS":
            passed += 1
        else:
            failed += 1

    print(f"Summary: Passed {passed}, Failed {failed}")

if __name__ == "__main__":
    main()