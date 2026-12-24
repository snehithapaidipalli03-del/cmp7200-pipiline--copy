"""
Legacy script engine for cached CLI tests, explicit --legacy runs and the
offline evaluation baseline. Guarded runs use pipeline.py and plan_runner.py.

It owns the four inner steps every run performs:
    generate_test  ->  run_test_file  ->  parse_results  ->  run_story (repair loop)

plus the small text helpers (strip_code_fences, extract_json, slug) and the LLM
prompt that generates each Playwright test file.

Nothing here knows about the CLI or the web layer — callers pass an `emit`
callback to receive progress events, and a plain `story` dict:

    story = {
        "id":       "us3_search",
        "label":    "US3 - Search",
        "info":     "<the brief the test writer / LLM uses>",
        "expected": [...7 strings...],   # optional, for dashboards
        "tc_types": [...7 strings...],   # optional, for dashboards
    }
"""

import os
import re
import sys
import json
import subprocess
import datetime
from pathlib import Path
from uuid import uuid4

GENERATED_DIR = "generated_tests"
RESULTS_DIR = "results"
TC_PER_STORY = 7          # 5 positive + 2 negative
PASS_THRESHOLD = 80       # percent; below this a story is repaired


def _noop(_event):
    pass


def threshold_summary(passed, total, unreported):
    if unreported:
        return False, f"Incomplete results — {unreported} of {total} expected cases have no verdict."
    meets_threshold = total > 0 and passed * 100 >= total * PASS_THRESHOLD
    rate = round(passed * 100 / total, 1) if total else 0
    comparison = "meets" if meets_threshold else "is below"
    return meets_threshold, f"Overall pass rate {rate}% {comparison} the {PASS_THRESHOLD}% threshold."


# ----------------------------------------------------------------------------
# text helpers
# ----------------------------------------------------------------------------
def strip_code_fences(code: str) -> str:
    """Drop ```-fenced wrappers an LLM may add around code."""
    block = re.search(r"^[ \t]*```[^\n]*\n(.*?)^[ \t]*```[ \t\r]*$", code, re.M | re.S)
    return (block.group(1) if block else code).strip()


def extract_json(raw: str):
    """Pull the first JSON object/array out of an LLM response."""
    raw = strip_code_fences(raw)
    decoder = json.JSONDecoder()
    for opener in re.finditer(r"[\[{]", raw):
        try:
            value, _ = decoder.raw_decode(raw, opener.start())
            return value
        except json.JSONDecodeError:
            continue
    return json.loads(raw)  # let it raise if truly unparseable


def slug(text: str, fallback: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return s[:40] or fallback


# ----------------------------------------------------------------------------
# step 2 — the generation prompt + call
# ----------------------------------------------------------------------------
def build_test_prompt(story_id: str, info: str, repair_feedback: str = None, *,
                      expected=(), tc_types=()) -> str:
    """The prompt that turns a story brief into a runnable Playwright test file."""
    case_plan = []
    for i in range(TC_PER_STORY):
        case_type = tc_types[i] if i < len(tc_types) else ("Positive" if i < 5 else "Negative")
        outcome = expected[i] if i < len(expected) else ""
        case_plan.append(f"TC{i + 1} ({case_type}): {outcome}")
    return f"""
You are an expert Python + Playwright tester.

Write a complete Python test file for the following user story.
The file must be ready to run with: python {story_id}_test.py

SITE INFO:
{info}

TEST CASES (implement in this order and check each expected outcome):
{chr(10).join(case_plan)}

STRICT RULES:
1. Write exactly {TC_PER_STORY} functions named tc1 through tc{TC_PER_STORY}.
2. Each function must:
   - Create its own browser with sync_playwright, headless=True
   - After every page.goto(), call page.wait_for_load_state("load")
   - Before filling, clicking or asserting on an element, call
     page.wait_for_selector(selector, timeout=20000)
   - Prefer these adaptive waits over fixed sleeps; use at most ONE short
     time.sleep(1) only if truly unavoidable (never time.sleep(2)/sleep(3))
   - Return the string "PASS" or "FAIL" (nothing else)
   - Catch ALL exceptions with try/except and return "FAIL"
   - Close the browser in a finally block
3. For unique emails in positive registration tests use: f"sne{{random.randint(100000,999999)}}@mailtest.com"
4. Never click dropdown menus to navigate - always use page.goto() with the full URL
5. After clicking a submit button, call page.wait_for_load_state("load") and then
   wait_for_selector() for whatever should appear next — do NOT use a fixed sleep
6. For negative cases, check the stated rejection or absence. NEVER call
   wait_for_selector() on the element you
   expect to be MISSING — it will time out and wrongly return FAIL. Instead call
   page.wait_for_load_state("load"), then assert on a count being zero
   (e.g. page.locator(".product-thumb").count() == 0) OR wait_for_selector() only for
   an error element that IS expected to appear.
7. Write step-by-step comments inside each function explaining what it does
8. At the end write a main() that runs tc1 through tc{TC_PER_STORY} CONCURRENTLY using
   concurrent.futures.ThreadPoolExecutor(max_workers=3). Collect each result, then
   print "TC1: PASS" or "TC1: FAIL" for each test in order from TC1 to TC{TC_PER_STORY},
   and finally print a summary line "Summary: X/{TC_PER_STORY} passed.".
   Each test opens its own browser so they are safe to run in parallel; keep
   max_workers at 3 so several browsers do not overload the machine.
9. Import only: time, sys, random, concurrent.futures, playwright.sync_api
   and, for a test account named in the brief, from os import getenv for TEST_EMAIL
   and TEST_PASSWORD. Read these values at runtime and keep them out of printed output.

OUTPUT: Python code ONLY. No markdown. No triple backticks. No explanation.

{f'PREVIOUS ERRORS TO FIX:{chr(10)}{repair_feedback}' if repair_feedback else ''}
"""


def generate_test(client, model, story, repair_feedback=None, emit=_noop, *, generated_dir=GENERATED_DIR):
    """Ask the LLM for a test file for `story` and save it. Returns (path, code)."""
    os.makedirs(generated_dir, exist_ok=True)
    story_id = story["id"]
    test_file = os.path.join(generated_dir, f"{story_id}_test.py")

    prompt = build_test_prompt(story_id, story.get("info", ""), repair_feedback,
                               expected=story.get("expected") or (), tc_types=story.get("tc_types") or ())
    emit({"type": "log", "level": "info", "msg": f"[Groq] Generating tests for {story_id}…"})

    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=4000,
    )
    code = strip_code_fences(resp.choices[0].message.content)
    with open(test_file, "w", encoding="utf-8") as f:
        f.write(code)

    emit({"type": "log", "level": "ok", "msg": f"[Saved] {test_file}"})
    return test_file, code


# ----------------------------------------------------------------------------
# step 3 — run a generated test file + parse its output
# ----------------------------------------------------------------------------
def run_test_file(test_file, timeout=360, emit=_noop):
    emit({"type": "log", "level": "run", "msg": f"[Run] {test_file} (timeout {timeout}s)…"})
    env = os.environ.copy()
    env.pop("GROQ_API_KEY", None)
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        result = subprocess.run(
            [sys.executable, test_file],
            capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, env=env,
        )
        if result.returncode != 0:
            diagnostics = f"Test process exited with code {result.returncode}.\n{result.stderr}"
            if result.stdout:
                diagnostics += f"\nOutput before exit:\n{result.stdout}"
            return "", diagnostics
        return result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return "", "TIMEOUT: Test took too long"
    except Exception as e:  # noqa: BLE001
        return "", f"ERROR: {e}"


def parse_results(stdout):
    """Count each expected TC once. Omit missing or ambiguous verdicts from the map."""
    tc_results = {}
    seen = set()
    expected = {f"TC{i}" for i in range(1, TC_PER_STORY + 1)}
    for line in stdout.splitlines():
        tc, _, verdict = line.strip().partition(":")
        if tc not in expected:
            continue
        verdict = verdict.strip()
        if tc in seen or verdict not in {"PASS", "FAIL"}:
            tc_results.pop(tc, None)
        else:
            tc_results[tc] = verdict
        seen.add(tc)
    passed = sum(v == "PASS" for v in tc_results.values())
    return passed, len(tc_results) - passed, tc_results


# ----------------------------------------------------------------------------
# step 2+3+4 — generate, run, and repair one story (the repair loop)
# ----------------------------------------------------------------------------
def run_story(client, model, story, max_repair_cycles, emit=_noop, use_existing=False, *,
              generated_dir=GENERATED_DIR, results_dir=RESULTS_DIR):
    """
    Generate -> run -> parse -> repair for a single story.

    Writes results/<id>_results.json each attempt and returns:
        {"passed", "failed", "unreported", "tc_results", "repair_count"}
    """
    if max_repair_cycles < 0:
        raise ValueError("max_repair_cycles must be nonnegative")
    os.makedirs(results_dir, exist_ok=True)
    story_id = story["id"]
    emit({"type": "story_start", "story_id": story_id, "label": story.get("label", story_id)})

    if use_existing:
        test_file = os.path.join(generated_dir, f"{story_id}_test.py")
        if not os.path.isfile(test_file):
            raise FileNotFoundError(f"Saved test file not found: {test_file}")
        code = Path(test_file).read_text(encoding="utf-8")
        emit({"type": "log", "level": "info", "msg": f"[Using existing] {test_file}"})
        max_repair_cycles = 0
    else:
        test_file, code = generate_test(client, model, story, emit=emit, generated_dir=generated_dir)

    history = Path(results_dir) / "attempts" / story_id / uuid4().hex
    history.mkdir(parents=True)
    timeout = 480 if "review" in story_id else 360

    for repair_count in range(max_repair_cycles + 1):
        emit({"type": "log", "level": "info",
              "msg": f"--- {story_id}: run attempt {repair_count + 1} ---"})
        prefix = history / f"attempt-{repair_count + 1}"
        prefix.with_suffix(".py").write_text(code, encoding="utf-8")
        stdout, stderr = run_test_file(test_file, timeout=timeout, emit=emit)
        if stdout:
            emit({"type": "log", "level": "out", "msg": stdout.strip()})

        passed, failed, tc_results = parse_results(stdout)
        missing = [f"TC{i}" for i in range(1, TC_PER_STORY + 1) if f"TC{i}" not in tc_results]
        if missing:
            stderr = (stderr + "\nMissing or invalid verdict for: " + ", ".join(missing)).strip()
        if stderr:
            emit({"type": "log", "level": "err", "msg": stderr[:500]})

        pass_rate = round(passed / TC_PER_STORY * 100)
        emit({"type": "log", "level": "info",
              "msg": f"Results: {passed}/{TC_PER_STORY} passed ({pass_rate}%)"})

        needs_repair = bool(missing) or pass_rate < PASS_THRESHOLD

        result_data = {
            "story_id": story_id,
            "label": story.get("label", story_id),
            "attempt": repair_count + 1,
            "repair_count": repair_count,
            "passed": passed,
            "failed": failed,
            "unreported": len(missing),
            "total_tcs": TC_PER_STORY,
            "pass_rate": f"{pass_rate}%",
            "tc_results": tc_results,
            "expected": story.get("expected", []),
            "tc_types": story.get("tc_types", []),
            "output": stdout,
            "errors": stderr,
            "history": history.relative_to(results_dir).as_posix(),
            "timestamp": datetime.datetime.now().isoformat(),
        }
        prefix.with_suffix(".json").write_text(json.dumps(result_data, indent=2), encoding="utf-8")
        with open(os.path.join(results_dir, f"{story_id}_results.json"), "w",
                  encoding="utf-8") as f:
            json.dump(result_data, f, indent=2)

        emit({
            "type": "story_result",
            "story_id": story_id,
            "label": story.get("label", story_id),
            "passed": passed,
            "pass_rate": pass_rate,
            "failed": failed,
            "unreported": len(missing),
            "repair_count": repair_count,
            "tc_results": tc_results,
        })

        if not needs_repair:
            note = f"used {repair_count} repair cycle(s)" if repair_count else "no repair needed"
            emit({"type": "log", "level": "ok", "msg": f"[Done] {story_id} — {note}."})
            break
        if repair_count == max_repair_cycles:
            emit({"type": "log", "level": "warn",
                  "msg": f"[Done] {story_id} ended with unresolved results after {repair_count} repair(s)."})
            break

        emit({"type": "log", "level": "warn", "msg": "[Repair] Checking failed or missing test cases…"})
        failing = [tc for tc, result in tc_results.items() if result == "FAIL"]
        feedback = (f"Failed or missing test cases: {', '.join(failing + missing)}. "
                    "Preserve the stated expected outcomes.\n" + stderr + "\n" + stdout)[:2000]
        feedback += "\n\nPrevious test script to repair:\n" + code
        test_file, code = generate_test(client, model, story, repair_feedback=feedback, emit=emit,
                                        generated_dir=generated_dir)

    return {
        "passed": passed,
        "failed": failed,
        "unreported": len(missing),
        "tc_results": tc_results,
        "repair_count": repair_count,
    }
