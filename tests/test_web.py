import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Event
import unittest
from unittest.mock import Mock, patch

from docx import Document
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import pipeline
import server


def response(content):
    reply = Mock()
    reply.choices = [Mock()]
    reply.choices[0].message.content = content
    return reply


class WebTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        self.addCleanup(self.client.close)
        env = patch.dict(os.environ, {"GROQ_API_KEY": "local-test", "MAX_REPAIR_CYCLES": "0"})
        env.start()
        self.addCleanup(env.stop)

    def test_upload_preserves_encoding_and_table_order(self):
        doc = Document()
        doc.add_paragraph("Checkout")
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "Pay by card"
        doc.add_paragraph("Receipt")
        file = io.BytesIO()
        doc.save(file)
        cases = [
            ("stories.docx", file.getvalue(), "Checkout\nPay by card\nReceipt"),
            ("stories.txt", "Café".encode("latin-1"), "Café"),
            ("stories.md", "Receipt".encode("utf-8-sig"), "Receipt"),
            ("stories.txt", "Total £5".encode("utf-16"), "Total £5"),
        ]
        for name, data, expected in cases:
            with self.subTest(name=name):
                result = self.client.post("/api/upload", files={"file": (name, data)})
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json()["text"], expected)
        empty = self.client.post("/api/upload", files={"file": ("empty.txt", b"  ")})
        self.assertEqual(empty.status_code, 400)

    def test_invalid_input_returns_socket_error_without_starting_work(self):
        self.assertEqual(self.client.get("/api/config").json()["max_repair_cycles"], 0)
        with patch.object(pipeline, "run_pipeline") as runner:
            for params in ([], {}, {"srs_text": "Test", "max_repair_cycles": -1},
                           {"srs_text": "Test", "max_repair_cycles": 1.5},
                           {"srs_text": "Test", "target_url": "no host"}):
                with self.subTest(params=params), self.client.websocket_connect("/ws/run") as socket:
                    socket.send_json(params)
                    self.assertEqual(socket.receive_json()["type"], "error")
                    with self.assertRaises(WebSocketDisconnect):
                        socket.receive_json()
            with self.assertRaises(WebSocketDisconnect):
                with self.client.websocket_connect("/ws/run", headers={"Origin": "http://elsewhere.test"}):
                    self.fail("Unexpected WebSocket acceptance")
            with patch.dict(os.environ, {"GROQ_API_KEY": ""}), self.client.websocket_connect("/ws/run") as socket:
                socket.send_json({"srs_text": "Search"})
                self.assertIn("GROQ_API_KEY", socket.receive_json()["msg"])
            runner.assert_not_called()

    def test_socket_disconnect_stops_worker_at_next_event(self):
        started, resume, finished, progressed = Event(), Event(), Event(), Event()

        def worker(params, emit):
            try:
                started.set()
                resume.wait(5)
                emit({"type": "log", "msg": "next step"})
                progressed.set()
            finally:
                finished.set()

        with patch.object(pipeline, "run_pipeline", worker):
            try:
                with self.client.websocket_connect("/ws/run") as socket:
                    socket.send_json({"srs_text": "Search"})
                    self.assertTrue(started.wait(5))
            finally:
                resume.set()
            self.assertTrue(finished.wait(5))
            self.assertFalse(progressed.is_set())

    def test_two_runs_with_same_story_id_keep_independent_artifacts(self):
        barrier = Barrier(2)
        labels = ["Checkout <card>", "Search & filter"]

        def completion(*, model, messages, **kwargs):
            prompt = messages[0]["content"]
            if "SRS DOCUMENT:" in prompt:
                self.assertIn("end of requirements", prompt)
                requirement = {"label": model, "source": "end of requirements"}
                return response(json.dumps({"requirements": [requirement]}))
            self.assertIn(model, prompt)
            barrier.wait(timeout=10)
            return response(json.dumps({"cases": [
                {"title": model, "steps": [], "assertion": {"kind": "url_contains", "expected": model}}
            ]}))

        providers = [Mock(), Mock()]
        for provider in providers:
            provider.chat.completions.create.side_effect = completion
        def run_socket(label):
            with TestClient(server.app) as client, client.websocket_connect("/ws/run") as ws:
                ws.send_json({"srs_text": "QA " * 4100 + "end of requirements", "model": label})
                while True:
                    event = ws.receive_json()
                    if event["type"] == "error":
                        self.fail(event["msg"])
                    if event["type"] == "done":
                        return event

        with TemporaryDirectory() as tmp:
            results = Path(tmp) / "results"
            database = Path(tmp) / "runs.db"
            with (patch.object(pipeline, "Groq", side_effect=providers),
                  patch.object(pipeline, "RESULTS_DIR", results),
                  patch.object(pipeline, "DB_PATH", database),
                  patch.object(pipeline, "execute_case", return_value={"classification": "passed", "reason": "OK"}),
                  ThreadPoolExecutor(max_workers=2) as pool):
                events = list(pool.map(run_socket, labels))
            self.assertNotEqual(events[0]["dashboard"], events[1]["dashboard"])
            for label, event in zip(labels, events):
                self.assertEqual((event["total_pass"], event["total_tcs"]), (1, 1))
                report = Path(tmp) / event["dashboard"].lstrip("/")
                result = json.loads((report.parent / "report.json").read_text(encoding="utf-8"))
                self.assertEqual(result["summary"]["R1"]["label"], label)
                self.assertEqual(result["attempts"]["R1-TC1"][0]["data"]["case"]["title"], label)
                self.assertNotIn("local-test", json.dumps(result))
                html = report.read_text(encoding="utf-8")
                self.assertNotIn("<card>", html)
                self.assertIn("Checkout &lt;card&gt;" if label == labels[0] else "Search &amp; filter", html)
            for provider in providers:
                provider.close.assert_called_once()
