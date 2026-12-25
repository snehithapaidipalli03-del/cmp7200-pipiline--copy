import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import pipeline_core as core


def case_output(count=7):
    return "\n".join(f"TC{i}: PASS" for i in range(1, count + 1))


class EngineTests(unittest.TestCase):
    def test_rejects_unreported_duplicate_and_malformed_verdicts(self):
        output = "TC3: PASS later\nTC2: FAIL: PASS\nTC1: PASS\nTC1: FAIL\nTC4: FAIL\nTC5: PASS"
        self.assertEqual(core.parse_results(output), (1, 1, {"TC4": "FAIL", "TC5": "PASS"}))

    def test_normalizes_fenced_model_responses_and_extra_prose(self):
        code = "print(123)"
        self.assertEqual(core.strip_code_fences(f"Here it is:\n```python\n{code}\n```\nDone."), code)
        self.assertEqual(core.extract_json('Answer: {"stories": []}. Example: {"unused": true}'),
                         {"stories": []})

    def test_generation_uses_the_story_case_plan(self):
        prompt = core.build_test_prompt("story", "Check payment", tc_types=["Negative"],
                                        expected=["Declined payment displays an error"])
        self.assertIn("TC1 (Negative): Declined payment displays an error", prompt)

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.generated = Path(temp.name) / "generated"
        self.results = Path(temp.name) / "results"
        self.story = {"id": "sample"}

    def run_sample(self, repairs, **kwargs):
        return core.run_story(None, "offline", self.story, repairs, generated_dir=self.generated,
                              results_dir=self.results, **kwargs)

    def test_one_repair_reruns_partial_high_scoring_output(self):
        runs = [(case_output(6), ""), (case_output(), "harmless Error warning")]
        with patch.object(core, "generate_test", return_value=("sample.py", "# previous version")) as generate, \
             patch.object(core, "run_test_file", side_effect=runs):
            result = self.run_sample(1)
        self.assertEqual(result["passed"], 7)
        self.assertEqual(result["repair_count"], 1)
        self.assertEqual(generate.call_count, 2)
        self.assertIn("TC7", generate.call_args.kwargs["repair_feedback"])
        self.assertIn("# previous version", generate.call_args.kwargs["repair_feedback"])
        report = json.loads((self.results / "sample_results.json").read_text())
        self.assertEqual((report["attempt"], report["failed"]), (2, 0))
        history = self.results / report["history"]
        self.assertEqual(json.loads((history / "attempt-1.json").read_text())["unreported"], 1)
        self.assertEqual(json.loads((history / "attempt-2.json").read_text())["unreported"], 0)
        self.assertEqual((history / "attempt-1.py").read_text(), "# previous version")

    def test_zero_repairs_runs_once_and_persists_unresolved_results(self):
        with patch.object(core, "generate_test", return_value=("sample.py", "")) as generate, \
             patch.object(core, "run_test_file", return_value=("", "TIMEOUT")) as run:
            result = self.run_sample(0)
        self.assertEqual((result["repair_count"], result["passed"], result["failed"]), (0, 0, 0))
        self.assertEqual(result["unreported"], 7)
        generate.assert_called_once()
        run.assert_called_once()
        report = json.loads((self.results / "sample_results.json").read_text())
        self.assertIn("TIMEOUT", report["errors"])

    def test_cached_mode_runs_trusted_fixture_and_never_calls_provider(self):
        self.generated.mkdir()
        path = self.generated / "sample_test.py"
        path.write_text("print('TC1: FAIL')", encoding="utf-8")
        with patch.object(core, "generate_test") as generate:
            result = self.run_sample(3, use_existing=True)
            self.assertEqual((result["failed"], result["unreported"]), (1, 6))
            path.unlink()
            with self.assertRaisesRegex(FileNotFoundError, "Saved test file"):
                self.run_sample(3, use_existing=True)
            generate.assert_not_called()

    def test_abnormal_exit_invalidates_printed_results_and_omits_provider_key(self):
        child = Mock(return_value=subprocess.CompletedProcess([], 2, case_output(), ""))
        with patch.dict(os.environ, {"GROQ_API_KEY": "fixture"}), patch("subprocess.run", child):
            stdout, stderr = core.run_test_file("sample.py")
        self.assertEqual(stdout, "")
        self.assertIn("code 2", stderr)
        self.assertNotIn("GROQ_API_KEY", child.call_args.kwargs["env"])
