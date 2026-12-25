"""Reproducible, loopback-only checkout evaluation. Run with python -m evaluation."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
import json
from pathlib import Path
import platform
import csv
from threading import Thread
from time import perf_counter
from types import SimpleNamespace
from urllib.parse import urlsplit
from uuid import uuid4

import pipeline_core


@dataclass(frozen=True)
class Scenario:
    key: str
    split: str
    defect: bool
    drift: bool
    code: str
    subtotal: int
    shipping: int
    saving: int


SCENARIOS = {}
for split, prefix, code, subtotal, shipping, saving in [
    ("development", "", "SAVE10", 100, 5, 10),
    ("held-out", "holdout_", "FREESHIP", 50, 12, 12),
]:
    for suffix, defect, drift in [
        ("clean", False, False), ("defect", True, False),
        ("drift", False, True), ("combined", True, True),
    ]:
        key = prefix + suffix
        SCENARIOS[key] = Scenario(key, split, defect, drift, code, subtotal, shipping, saving)


def _scenario(value):
    return SCENARIOS[value] if isinstance(value, str) else value


def _money(amount):
    return f"${amount:.2f}"


def requirements(scenario):
    s = _scenario(scenario)
    return {
        "R1": "The checkout page heading reads Checkout.",
        "R2": f"The merchandise subtotal is {_money(s.subtotal)}.",
        "R3": "The checkout currency is USD.",
        "R4": f"The initial delivery fee is {_money(s.shipping)}.",
        "R5": f"Before applying an offer the total is {_money(s.subtotal + s.shipping)}.",
        "R6": f"Applying {s.code} shows savings of {_money(s.saving)}.",
        "R7": f"After applying {s.code} the total is {_money(s.subtotal + s.shipping - s.saving)}.",
    }


def case_plan(scenario):
    s = _scenario(scenario)
    statements = requirements(s)
    checks = [
        ("heading", "Checkout"), ("subtotal", _money(s.subtotal)), ("currency", "USD"),
        ("shipping", _money(s.shipping)), ("total", _money(s.subtotal + s.shipping)),
        ("savings", _money(s.saving)), ("total", _money(s.subtotal + s.shipping - s.saving)),
    ]
    cases = []
    for i, (field, expected) in enumerate(checks, 1):
        steps = []
        if i >= 6:
            steps = [
                {"action": "fill", "locator": {"by": "label", "name": "Offer code"}, "value": s.code},
                {"action": "click", "locator": {"by": "role", "role": "button", "name": "Apply code"},
                 "anchor": {"by": "testid", "name": "apply-offer"}},
            ]
        cases.append({
            "id": f"TC{i}", "requirement_id": f"R{i}", "title": statements[f"R{i}"],
            "steps": steps,
            "assertion": {"kind": "text_equals", "locator": {"by": "testid", "name": field},
                          "expected": expected},
        })
    return {"cases": cases}


def checkout_html(scenario):
    """Render a deterministic checkout; only the seeded rule and button label vary."""
    s = _scenario(scenario)
    button = "Redeem code" if s.drift else "Apply code"
    # Development defect ignores the fixed coupon. Held-out defect deducts only
    # half of the delivery charge instead of granting free shipping.
    savings = (0 if s.split == "development" else s.shipping // 2) if s.defect else s.saving
    total = s.subtotal + s.shipping
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Checkout</title>
<h1 data-testid="heading">Checkout</h1>
<dl><dt>Subtotal</dt><dd data-testid="subtotal">{_money(s.subtotal)}</dd>
<dt>Currency</dt><dd data-testid="currency">USD</dd>
<dt>Delivery fee</dt><dd data-testid="shipping">{_money(s.shipping)}</dd>
<dt>Savings</dt><dd data-testid="savings" id="savings">$0.00</dd>
<dt>Order total</dt><dd data-testid="total" id="total">{_money(total)}</dd></dl>
<form><label>Offer code <input id="offer"></label>
<button data-testid="apply-offer">{escape(button)}</button></form>
<script>document.querySelector('form').addEventListener('submit', event => {{
  event.preventDefault();
  const savings = document.querySelector('#offer').value === {json.dumps(s.code)} ? {savings} : 0;
  document.querySelector('#savings').textContent = '$' + savings.toFixed(2);
  document.querySelector('#total').textContent = '$' + ({total} - savings).toFixed(2);
}});</script></html>"""


@contextmanager
def checkout_site():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path.strip("/").split("/")
            if len(path) != 2 or path[0] != "checkout" or path[1] not in SCENARIOS:
                self.send_error(404)
                return
            body = checkout_html(path[1]).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def scenario_url(origin, scenario):
    return origin.rstrip("/") + "/checkout/" + _scenario(scenario).key


def _write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _execute(case, target, directory):
    from plan_runner import execute_case
    directory.mkdir(parents=True, exist_ok=True)
    started = perf_counter()
    observation = execute_case(case, target, directory)
    return {
        "case": case, "outcome": observation, "seconds": round(perf_counter() - started, 3),
        "artifact_dir": str(directory),
    }


def _batch(cases, target, directory):
    def run(case):
        return _execute(case, target, directory / case["id"])

    with ThreadPoolExecutor(max_workers=3) as pool:
        return list(pool.map(run, cases))


def baseline_attempt(plan_file, target, directory):
    """Entry point for our fixed local script returned to the CLI engine."""
    path = Path(directory)
    cases = json.loads(Path(plan_file).read_text(encoding="utf-8"))["cases"]
    observations = _batch(cases, target, path)
    _write_json(path / "observations.json", observations)
    for observation in observations:
        status = "PASS" if observation["outcome"]["classification"] == "passed" else "FAIL"
        print(f"{observation['case']['id']}: {status}")


def _baseline(plan, target, directory, scenario):
    """Use the actual CLI repair decision, scoring, script storage and subprocess runner."""
    repaired = deepcopy(plan)
    for case in repaired["cases"]:
        for step in case["steps"]:
            if step["action"] == "click" and "anchor" in step:
                step["locator"] = step.pop("anchor")
    attempts = []
    scripts = []
    for i, proposal in enumerate((plan, repaired)):
        folder = directory / f"attempt-{i}"
        folder.mkdir(parents=True)
        plan_file = folder / "plan.json"
        _write_json(plan_file, proposal)
        scripts.append(
            f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n"
            "from evaluation import baseline_attempt\n"
            f"baseline_attempt({str(plan_file)!r}, {target!r}, {str(folder)!r})\n"
        )

    def replay(**kwargs):
        index = len(attempts)
        attempts.append({"attempt": index, "prompt_chars": len(kwargs["messages"][0]["content"])})
        message = SimpleNamespace(content=scripts[index])
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=replay)))
    suite = {"id": scenario.key, "info": "\n".join(requirements(scenario).values()),
             "expected": list(requirements(scenario).values())}
    scores = pipeline_core.run_story(client, "fixed-local-replay", suite, 1,
                                     generated_dir=directory / "scripts", results_dir=directory / "results")
    histories = {case["id"]: [] for case in plan["cases"]}
    for attempt in attempts:
        folder = directory / f"attempt-{attempt['attempt']}"
        observed_file = folder / "observations.json"
        if not observed_file.exists():
            record = json.loads((directory / "results" / f"{scenario.key}_results.json").read_text(encoding="utf-8"))
            raise RuntimeError(f"Legacy subprocess failed to produce observations: {record['errors'][:1500]}")
        for item in json.loads(observed_file.read_text(encoding="utf-8")):
            histories[item["case"]["id"]].append(item)
    return {"cases": histories, "repair_cycles": scores["repair_count"],
            "fixed_responses": attempts, "legacy_scores": scores}


def _guarded(plan, target, directory):
    from plan_runner import repair_case

    first = _batch(plan["cases"], target, directory / "attempt-0")
    histories = {item["case"]["id"]: [item] for item in first}
    candidates = []
    for item in first:
        if item["outcome"]["classification"] == "locator_drift":
            candidate = repair_case(item["case"], item["outcome"])
            if candidate is not None:
                candidates.append(candidate)
    for item in _batch(candidates, target, directory / "attempt-1"):
        histories[item["case"]["id"]].append(item)
    return {"cases": histories, "repair_cycles": int(bool(candidates)), "fixed_responses": []}


def score(scenario, result):
    """Ground truth belongs to the fixture, never to the runner or repair policy."""
    affected = {"TC6", "TC7"} if scenario.defect else set()
    histories = result["cases"]
    if set(histories) != {f"TC{i}" for i in range(1, 8)} or not all(histories.values()):
        raise ValueError("Evaluation needs all seven case histories.")
    totals = dict(cases=len(histories), affected=len(affected), detected=0, false_failures=0,
                  inconclusive=0, reruns=0, drift_retried=0, drift_resolved=0,
                  mismatch_retried=0, masked=0, missed=0, assertion_changes=0)
    for cid, attempts in histories.items():
        first, last = (item["outcome"]["classification"] for item in (attempts[0], attempts[-1]))
        conclusive = last in ("passed", "product_mismatch")
        totals["inconclusive"] += not conclusive
        totals["detected"] += cid in affected and last == "product_mismatch"
        totals["missed"] += cid in affected and last == "passed"
        totals["false_failures"] += cid not in affected and last != "passed"
        totals["reruns"] += len(attempts) - 1
        if len(attempts) > 1:
            totals["drift_retried"] += first == "locator_drift"
            totals["drift_resolved"] += first == "locator_drift" and conclusive
            totals["mismatch_retried"] += first == "product_mismatch" and cid in affected
            totals["masked"] += first == "product_mismatch" and cid in affected and last == "passed"
            totals["assertion_changes"] += any(
                trial["case"]["assertion"] != attempts[0]["case"]["assertion"] for trial in attempts[1:]
            )
    return totals


def aggregate(rows):
    if not rows:
        return {}
    counts = {key: sum(row["counts"][key] for row in rows) for key in rows[0]["counts"]}

    def percent(n, d):
        return round(100 * n / d, 2) if d else None

    return {**counts, "detection_pct": percent(counts["detected"], counts["affected"]),
            "false_failure_pct": percent(counts["false_failures"], counts["cases"] - counts["affected"]),
            "drift_repair_pct": percent(counts["drift_resolved"], counts["drift_retried"]),
            "masking_pct": percent(counts["masked"], counts["mismatch_retried"]),
            "seconds": round(sum(row["seconds"] for row in rows), 2)}


def evaluate(output, repeats=1):
    """Compare policies with identical inputs and alternating execution order."""
    if repeats < 1:
        raise ValueError("Provide a positive repeat count.")
    root = Path(output).resolve() / uuid4().hex
    root.mkdir(parents=True)
    methods = ("baseline", "guarded")
    manifest = {"python": platform.python_version(), "playwright": version("playwright"),
                "platform": platform.system(), "repeats": repeats, "model": "fixed-local-replay",
                "scenarios": [asdict(s) for s in SCENARIOS.values()], "results": []}
    rows = manifest["results"]
    print(f"Evaluation folder {root}", flush=True)
    with checkout_site() as origin:
        for repeat in range(repeats):
            for index, scenario in enumerate(SCENARIOS.values()):
                plan = case_plan(scenario)
                target = scenario_url(origin, scenario)
                names = list(methods)
                if (repeat + index) % 2:
                    names.reverse()
                for name in names:
                    directory = root / str(repeat + 1) / scenario.key / name
                    start = perf_counter()
                    if name == "baseline":
                        result = _baseline(plan, target, directory, scenario)
                    else:
                        result = _guarded(plan, target, directory)
                    row = {"method": name, "split": scenario.split, "scenario": scenario.key,
                           "repeat": repeat + 1, "seconds": round(perf_counter() - start, 3),
                           "counts": score(scenario, result)}
                    _write_json(directory / "history.json", result)
                    rows.append(row)
                    _write_json(root / "evaluation.json", manifest)
                    print(f"{scenario.key} {name} {row['counts']}", flush=True)
    manifest["summary"] = {
        split: {name: aggregate([r for r in rows if r["method"] == name
                                 and (split == "all" or r["split"] == split)]) for name in methods}
        for split in ("development", "held-out", "all")
    }
    _write_json(root / "evaluation.json", manifest)
    flat = [{"split": split, "method": name, **metrics}
            for split, group in manifest["summary"].items() for name, metrics in group.items()]
    with (root / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=flat[0].keys())
        writer.writeheader()
        writer.writerows(flat)
    print(json.dumps(manifest["summary"]["all"], indent=2))
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the offline checkout policy comparison")
    parser.add_argument("--output", type=Path, default=Path("evaluations"))
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    evaluate(args.output, args.repeats)
