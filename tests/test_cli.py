import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import main as cli


class CliTests(unittest.TestCase):
    def test_cached_story_runs_without_model_credentials(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.chdir(temp):
            scripts = Path("generated_tests")
            scripts.mkdir()
            script = scripts / "us3_search_test.py"
            script.write_text('for i in range(1, 8): print(f"TC{i}: PASS")', encoding="utf-8")
            with (patch.object(cli, "GROQ_API_KEY", ""), patch.object(cli, "Groq") as client,
                  contextlib.redirect_stdout(io.StringIO())):
                self.assertEqual(cli.main(["--story", "us3_search", "--use-existing"]), 0)
                client.assert_not_called()
                saved = json.loads(Path("results/us3_search_results.json").read_text(encoding="utf-8"))
                self.assertEqual(saved["tc_types"], ["Positive"] * 5 + ["Negative"] * 2)
                self.assertIn("zero product cards", saved["expected"][5])
                # Six passes without TC7 cannot validate a whole story.
                script.write_text('for i in range(1, 7): print(f"TC{i}: PASS")', encoding="utf-8")
                self.assertEqual(cli.main(["--story", "us3_search", "--use-existing"]), 1)

    def test_saved_report_uses_only_readable_results(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.chdir(temp):
            results = Path("results")
            results.mkdir()
            (results / "us3_search_results.json").write_text(json.dumps({
                "tc_results": {"TC1": "PASS", "TC2": "FAIL"}, "repair_count": 1,
                "expected": ["Historical <criterion>"], "tc_types": ["Negative"],
            }), encoding="utf-8")
            (results / "us2_login_results.json").write_text("{", encoding="utf-8")
            with (patch.object(cli, "Groq") as client, patch.object(cli.webbrowser, "open") as browser,
                  contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as errors):
                self.assertEqual(cli.main(["--dashboard"]), 0)
            client.assert_not_called()
            self.assertIn("us2_login_results.json", errors.getvalue())
            dashboard = (results / "dashboard.html").resolve()
            browser.assert_called_once_with(dashboard.as_uri())
            report = dashboard.read_text(encoding="utf-8")
            self.assertIn("US3 – Search", report)
            self.assertIn("Historical &lt;criterion&gt;", report)
            self.assertIn("type-badge neg", report)
            self.assertIn('Tests Failed</div><div class="kpi-value red">1', report)
            self.assertIn('No verdict</div><div class="kpi-value amber">5', report)
            self.assertIn("filterTable(this, 'No verdict')", report)
            self.assertNotIn("US2 – Login", report)
            self.assertNotIn("US1 – Register", report)

    def test_dashboard_without_results_does_not_replace_existing_report(self):
        with tempfile.TemporaryDirectory() as temp, contextlib.chdir(temp):
            report = Path("results/dashboard.html")
            report.parent.mkdir()
            report.write_text("Previous report", encoding="utf-8")
            with patch.object(cli.webbrowser, "open") as browser, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.main(["--dashboard"]), 1)
            browser.assert_not_called()
            self.assertEqual(report.read_text(encoding="utf-8"), "Previous report")
