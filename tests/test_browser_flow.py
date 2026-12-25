import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from playwright.sync_api import expect, sync_playwright
import uvicorn

import pipeline
import server
from generated_tests import us3_search_test as search


class BrowserFlowTests(unittest.TestCase):
    def test_cached_search_distinguishes_empty_results_from_failed_requests(self):
        class Store(BaseHTTPRequestHandler):
            results_status = 503

            def do_GET(self):
                self.send_response(self.results_status if self.path.startswith("/index.php") else 200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"""<form action="/index.php"><input name="search">
                  <input type="hidden" name="route" value="product/search">
                  <button class="btn-default" type="button" onclick="this.form.submit()">Search</button>
                  </form>""")

            def log_message(self, format, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Store) as store:
            worker = threading.Thread(target=store.serve_forever, daemon=True)
            worker.start()
            url = f"http://127.0.0.1:{store.server_port}/"
            try:
                with patch.object(search, "HOME_URL", url):
                    self.assertEqual(search.tc6(), "FAIL")
                    Store.results_status = 200
                    self.assertEqual(search.tc6(), "PASS")
                Store.results_status = 503
                for path, verdict in [("index.php", "FAIL"), ("ok", "PASS")]:
                    with patch.object(search, "SEARCH_URL", url + path + "?route=product/search&search={term}"):
                        self.assertEqual(search.tc7(), verdict)
            finally:
                store.shutdown()
                worker.join(timeout=10)

    def test_upload_run_and_open_dashboard(self):
        with (socket.socket() as listener, tempfile.TemporaryDirectory() as tmp,
              patch.dict(os.environ, {"GROQ_API_KEY": "local-test", "MAX_REPAIR_CYCLES": "0"})):
            listener.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{listener.getsockname()[1]}"
            story = {"label": "Search <item>", "source": "Check the form."}
            provider = Mock()
            stories = json.dumps({"requirements": [story]})

            def assertion(selector, kind="visible", expected=True):
                return {"title": f"Check {selector}", "steps": [], "assertion": {
                    "kind": kind, "locator": {"by": "css", "name": selector}, "expected": expected}}

            cases = [assertion("h1", "text_equals", "LLM Test Pipeline"), assertion("#run"),
                     assertion("#url"), assertion("#srs"), assertion("#file[hidden]", "count_equals", 1),
                     assertion("#stop[hidden]", "count_equals", 1), assertion("#dash-link[hidden]", "count_equals", 1)]
            replies = []
            for content in (stories, json.dumps({"cases": cases}), stories, "invalid plan",
                            json.dumps({"cases": [assertion("#srs")]})):
                replies.append(Mock(choices=[Mock(message=Mock(content=content))]))
            provider.chat.completions.create.side_effect = replies
            results = Path(tmp) / "results"
            results.mkdir()
            mount = next(route for route in server.app.routes if route.name == "results")
            with (patch.object(pipeline, "Groq", return_value=provider),
                  patch.object(pipeline, "RESULTS_DIR", results),
                  patch.object(pipeline, "DB_PATH", Path(tmp) / "runs.sqlite3"),
                  patch.object(mount.app, "all_directories", [str(results)]),
                  sync_playwright() as playwright):
                service = uvicorn.Server(uvicorn.Config(server.app, log_level="error"))
                worker = threading.Thread(target=service.run, kwargs={"sockets": [listener]}, daemon=True)
                worker.start()
                try:
                    deadline = time.monotonic() + 10
                    while worker.is_alive() and not service.started and time.monotonic() < deadline:
                        time.sleep(0.01)
                    self.assertTrue(service.started)
                    browser = playwright.chromium.launch()
                    page = browser.new_page()
                    errors = []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    page.goto(url)
                    expect(page.locator("#repair")).to_have_value("0")
                    page.locator("#url").fill(url)
                    page.locator("#file").set_input_files({
                        "name": "checkout.txt", "mimeType": "text/plain", "buffer": b"Check the form.",
                    })
                    expect(page.locator("#srs")).to_have_value("Check the form.")
                    page.get_by_role("button", name="Run Pipeline").click()
                    expect(page.locator("#result-banner")).to_contain_text("7/7", timeout=45000)
                    expect(page.locator(".scard .label")).to_have_text("Search <item>")
                    expect(page.locator(".dot.pass")).to_have_count(7)
                    with page.expect_popup() as popup:
                        page.locator("#dash-link").click()
                    report = popup.value
                    expect(report.locator("tbody tr")).to_have_count(7)
                    expect(report.locator(".pass-cell")).to_have_count(7)
                    expect(report.locator(".us-title")).to_contain_text("Search <item>")
                    self.assertEqual(provider.chat.completions.create.call_count, 2)
                    page.get_by_role("button", name="Run Pipeline").click()
                    expect(page.locator("#result-banner")).to_contain_text("Resume from Run history")
                    expect(page.locator(".scard .pill")).to_have_text("incomplete")
                    with page.expect_popup() as second_popup:
                        page.locator("#dash-link").click()
                    expect(second_popup.value.locator(".rq1-banner")).to_contain_text("Incomplete")
                    self.assertNotEqual(report.url, second_popup.value.url)
                    page.get_by_role("button", name="Run history").click()
                    expect(page.locator("#history article")).to_have_count(2)
                    page.get_by_role("button", name="Resume").click()
                    expect(page.locator("#result-banner")).to_contain_text("1/1 checks passed", timeout=30000)
                    self.assertTrue(second_popup.value.url.endswith(page.locator("#dash-link").get_attribute("href")))
                    second_popup.value.reload()
                    expect(second_popup.value.locator(".pass-cell")).to_have_count(1)
                    self.assertEqual(provider.chat.completions.create.call_count, 5)
                    with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
                        page.set_viewport_size({"width": 375, "height": 812})
                        page.get_by_role("button", name="Run local demo").click()
                        expect(page.locator("#result-banner")).to_contain_text("5/7 checks passed", timeout=60000)
                        expect(page.locator("#result-banner")).to_contain_text("2 mismatches")
                        expect(page.locator(".dot.fail")).to_have_count(2)
                        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), 375)
                        with page.expect_popup() as demo:
                            page.locator("#dash-link").click()
                        expect(demo.value.locator(".fail-cell")).to_have_count(2)
                        expect(demo.value.locator("details")).to_have_count(9)
                        expect(demo.value.locator("a[href$='.png']")).to_have_count(4)
                        screenshot = demo.value.locator("a[href$='.png']").first.get_attribute("href")
                        from urllib.parse import urljoin
                        self.assertEqual(page.request.get(urljoin(demo.value.url, screenshot)).status, 200)
                    self.assertFalse(errors, errors)
                    browser.close()
                finally:
                    service.should_exit = True
                    worker.join(timeout=10)
