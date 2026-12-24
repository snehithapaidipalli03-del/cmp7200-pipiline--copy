import contextlib
import io
import json
import sqlite3
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

import evaluation
import main
import pipeline
import server
from plan_runner import Case, execute_case, repair_case, validate_target
from run_store import RunBusyError, RunFinishedError, RunStore

PASS = {"classification": "passed", "reason": "Assertion met."}
MISMATCH = {"classification": "product_mismatch", "reason": "Wrong total", "actual": "$105.00"}
DRIFT = {"classification": "locator_drift", "step_index": 1, "reason": "Button moved",
         "verified_anchor": {"by": "testid", "name": "apply-offer"}}
ENV = {"classification": "environment_error", "reason": "HTTP 503"}
CONFIG = {"api_key": "secret-fixture", "model": "offline", "target_url": "http://127.0.0.1/",
          "max_repair_cycles": 2, "srs_text": "Check heading. Check price. Check total."}


def reply(data):
    return Mock(choices=[Mock(message=Mock(content=json.dumps(data)))])


def requirements(*names):
    return reply({"requirements": [{"label": name, "source": f"Check {name}."} for name in names]})


def cases(*indices):
    plan = evaluation.case_plan("clean")["cases"]
    return reply({"cases": [{k: v for k, v in plan[i-1].items() if k not in ("id", "requirement_id")}
                             for i in indices]})


class GuardedTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.enterContext(patch.object(pipeline, "DB_PATH", self.root / "db.sqlite3"))
        self.enterContext(patch.object(pipeline, "RESULTS_DIR", self.root / "results"))
        self.groq = self.enterContext(patch.object(pipeline, "Groq"))
        self.model = self.groq.return_value.chat.completions.create
        self.execute = self.enterContext(patch.object(pipeline, "execute_case"))
        self.db = pipeline.run_store()

    def test_partial_generation_resume_only_fills_unplanned_requirements(self):
        self.model.side_effect = [requirements("heading", "price", "total"), cases(1),
                                  RuntimeError(CONFIG["api_key"]), cases(7), cases(2)]
        self.execute.side_effect = [PASS, MISMATCH, PASS]
        first = pipeline.run_pipeline(CONFIG)
        self.assertEqual((first["status"], first["mapped"], first["checked"]), ("partial", 2, 2))
        self.assertEqual((first["failed"], first["total_tcs"], first["repairs"]), (1, 2, 0))
        report = self.root / first["dashboard"].lstrip("/")
        self.assertIn("Wrong total", report.read_text(encoding="utf-8"))
        self.assertNotIn(CONFIG["api_key"], report.with_name("report.json").read_text(encoding="utf-8"))
        saved = self.db.detail(first["run_id"])
        self.assertNotIn("api_key", saved["spec"])
        self.assertEqual(saved["plan"]["planned"], ["R1", "R3"])
        resumed = pipeline.run_pipeline({"resume": first["run_id"], "api_key": "fresh"})
        self.assertEqual((resumed["status"], resumed["checked"], resumed["failed"]), ("completed", 3, 1))
        self.assertEqual(resumed["dashboard"], first["dashboard"])
        self.assertEqual(self.model.call_count, 5)
        self.assertEqual([call.args[0]["id"] for call in self.execute.call_args_list],
                         ["R1-TC1", "R3-TC1", "R2-TC1"])
        with self.assertRaises(RunFinishedError):
            pipeline.run_pipeline({"resume": first["run_id"]})

    def test_guarded_cli_srs_and_preset_reports(self):
        srs = self.root / "story.txt"
        srs.write_text("Check heading.", encoding="utf-8")
        self.model.side_effect = [requirements("heading"), cases(1), cases(*range(1, 8))]
        self.execute.side_effect = [PASS] * 7 + [MISMATCH]
        with (contextlib.redirect_stdout(io.StringIO()), patch.object(main, "GROQ_API_KEY", "fixture"),
              patch.object(main.core, "run_story") as legacy):
            self.assertEqual(main.main(["--srs", str(srs)]), 0)
            self.assertEqual(main.main(["--story", "us3_search"]), 1)
            self.assertEqual(main.main(["--runs"]), 0)
            legacy.assert_not_called()
        self.assertEqual(self.model.call_count, 3)
        latest = self.db.detail(self.db.list_runs()[0]["run_id"])
        self.assertEqual(latest["summary"]["failed"], 1)
        self.assertEqual(latest["plan"]["requirements"][0]["checks"], main.EXPECTED_RESULTS["us3_search"])
        self.assertEqual(latest["plan"]["cases"][-1]["title"], evaluation.requirements("clean")["R7"])

    def test_disconnect_after_drift_resumes_pending_repair_without_provider(self):
        self.model.side_effect = [requirements("total"), cases(7)]
        self.execute.side_effect = [DRIFT, MISMATCH]

        def stop(event):
            if "replace_button_locator" in event.get("msg", ""):
                raise server._RunStopped

        with self.assertRaises(server._RunStopped):
            pipeline.run_pipeline(CONFIG, stop)
        saved, = self.db.list_runs()
        self.assertEqual(saved["status"], "paused")
        self.assertTrue((pipeline.RESULTS_DIR / "runs" / saved["run_id"] / "dashboard.html").exists())
        result = pipeline.run_pipeline({"resume": saved["run_id"]})
        self.assertEqual((result["repairs"], result["failed"], result["unreported"]), (1, 1, 0))
        attempts = self.db.detail(saved["run_id"])["attempts"]["R1-TC1"]
        self.assertEqual([a["attempt_no"] for a in attempts], [1, 2])
        first, last = [a["data"]["case"] for a in attempts]
        self.assertEqual(first["assertion"], last["assertion"])
        self.assertEqual(first["steps"][1]["anchor"], last["steps"][1]["locator"])
        self.assertNotEqual(first["steps"][1]["locator"], last["steps"][1]["locator"])
        self.groq.assert_called_once()

    def test_zero_budget_and_ambiguous_results_are_unreported(self):
        self.model.side_effect = [requirements("total"), cases(7, 1)]
        self.execute.side_effect = [DRIFT, {"classification": "test_error", "reason": "ambiguous"}]
        result = pipeline.run_pipeline({**CONFIG, "max_repair_cycles": 0})
        self.assertEqual((result["unreported"], result["failed"], result["repairs"]), (2, 0, 0))
        self.assertEqual(result["checked"], 0)
        self.assertEqual(self.execute.call_count, 2)
        attempt = self.db.detail(result["run_id"])["attempts"]["R1-TC1"][0]
        self.assertEqual(attempt["data"]["decision"], "budget_exhausted")

    def test_environment_failure_is_retried_only_on_manual_resume(self):
        self.model.side_effect = [requirements("heading"), cases(1, 2)]
        self.execute.side_effect = [ENV, PASS, PASS]
        result = pipeline.run_pipeline(CONFIG)
        self.assertEqual((result["status"], result["unreported"], result["repairs"]), ("partial", 1, 0))
        resumed = pipeline.run_pipeline({"resume": result["run_id"]})
        self.assertEqual((resumed["total_pass"], resumed["repairs"]), (2, 0))
        self.assertEqual(self.execute.call_count, 3)
        self.assertEqual(len(self.db.detail(result["run_id"])["attempts"]["R1-TC1"]), 2)

    def test_invalid_sources_and_actions_never_reach_browser(self):
        self.model.side_effect = [requirements("invented"), requirements("heading"),
                                  reply({"cases": [{"title": "No code", "steps": [{"action": "evaluate"}],
                                                    "assertion": {"kind": "url_contains", "expected": "/"}}]})]
        first = pipeline.run_pipeline(CONFIG)
        self.assertEqual((first["status"], first["requirements"]), ("partial", 0))
        self.assertIn("run", first["issues"])
        second = pipeline.run_pipeline(CONFIG)
        self.assertIn("R1", second["issues"])
        self.execute.assert_not_called()

    def test_run_claim_exclusion_stale_worker_and_interrupted_recovery(self):
        rid = self.db.create(pipeline._new_run(CONFIG))
        other = RunStore(pipeline.DB_PATH)
        with self.db.claim(rid) as claim:
            self.assertEqual(other.detail(rid)["status"], "running")
            with self.assertRaises(RunBusyError), other.claim(rid):
                self.fail("Two workers claimed the same run.")
            plan = pipeline._demo_plan()
            claim.save_plan(plan)
            claim.record_attempt("TC1", 1, PASS)
            with self.assertRaises(ValueError):
                claim.record_attempt("TC1", 3, PASS)
            with self.assertRaises(ValueError):
                claim.save_case_plan("R1", [plan["cases"][1]])
            with self.assertRaises(ValueError):
                claim.record_attempt("TC1", 1, MISMATCH)
            with self.assertRaises(ValueError):
                claim.save_plan({**plan, "cases": []})
        with sqlite3.connect(pipeline.DB_PATH) as db:
            db.execute("UPDATE runs SET status='running',owner='stale' WHERE run_id=?", (rid,))
        db.close()
        self.assertEqual(other.list_runs()[0]["status"], "interrupted")
        with other.claim(rid) as replacement:
            with self.assertRaises(RuntimeError):
                claim.complete_case("TC1", PASS)
            replacement.finish("partial")

    def test_socket_rejects_invalid_resume_settings_and_hides_srs(self):
        rid = self.db.create(pipeline._new_run(CONFIG))
        with TestClient(server.app) as client:
            listing = client.get("/api/runs").json()
            self.assertEqual(listing[0]["run_id"], rid)
            self.assertNotIn("srs_text", listing[0])
            for payload in ({"resume": rid, "model": "other"}, {"resume": "../bad"},
                            {"demo": True, "target_url": CONFIG["target_url"]}, {"resume": "0"*32}):
                with client.websocket_connect("/ws/run") as socket:
                    socket.send_json(payload)
                    self.assertEqual(socket.receive_json()["type"], "error")
        self.groq.assert_not_called()


class RunnerTests(unittest.TestCase):
    def test_strict_schema_and_fallback(self):
        case = evaluation.case_plan("combined")["cases"][-1]
        original = deepcopy(case)
        self.assertIsNone(repair_case(case, {**DRIFT, "verified_anchor": {"by": "testid", "name": "other"}}))
        self.assertIsNone(repair_case(case, MISMATCH))
        repaired = repair_case(case, DRIFT)
        self.assertEqual(original, case)
        self.assertEqual(repaired["assertion"], original["assertion"])
        self.assertIsNone(repair_case(repaired, DRIFT))
        for step in ({"action": "goto", "value": "//example.test"}, {"action": "evaluate", "value": "x"},
                     {"action": "goto", "value": "/\\example.test"}):
            with self.assertRaises(ValueError):
                Case.model_validate({**case, "steps": [step]})
        with self.assertRaises(ValueError):
            Case.model_validate({**case, "assertion": {**case["assertion"], "kind": "count_equals", "expected": 0}})
        for target in ("javascript:1", "file:///test", "https://user:pw@host/", "https://site:0/"):
            with self.assertRaises(ValueError):
                validate_target(target)

    def test_error_page_cannot_pass_an_absence_check(self):
        case = evaluation.case_plan("clean")["cases"][0]
        case["assertion"] = {"kind": "count_equals", "expected": 0, "ready": {"by": "css", "name": "body"},
                             "locator": {"by": "testid", "name": "missing"}}
        with TemporaryDirectory() as tmp, evaluation.checkout_site() as origin:
            observed = execute_case(case, origin + "/missing", Path(tmp))
            self.assertEqual(observed["classification"], "environment_error")
            self.assertIn("404", observed["reason"])

    def test_scoring_distinguishes_masking_from_missing_evidence(self):
        histories = {c["id"]: [{"case": c, "outcome": PASS}] for c in evaluation.case_plan("defect")["cases"]}
        histories["TC6"].insert(0, {**histories["TC6"][0], "outcome": MISMATCH})
        histories["TC7"][0]["outcome"] = ENV
        totals = evaluation.score(evaluation.SCENARIOS["defect"], {"cases": histories})
        self.assertEqual((totals["masked"], totals["missed"], totals["inconclusive"]), (1, 1, 1))
        self.assertEqual(evaluation.aggregate([{"counts": totals, "seconds": 1}])["masking_pct"], 100)
