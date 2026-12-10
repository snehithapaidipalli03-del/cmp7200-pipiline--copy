"""
pipeline_core.py — the single source of truth for the test engine.

Both entry points share this module:
  * main.py      — the command-line pipeline (hard-coded USER_STORIES)
  * pipeline.py  — the web-UI pipeline (stories extracted from an SRS)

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

GENERATED_DIR = "generated_tests"
RESULTS_DIR = "results"
TC_PER_STORY = 7          # 5 positive + 2 negative
PASS_THRESHOLD = 80       # percent; below this a story is repaired


def _noop(_event):
    pass


# ----------------------------------------------------------------------------
# text helpers
# ----------------------------------------------------------------------------
def strip_code_fences(code: str) -> str:
    """Drop ```-fenced wrappers an LLM may add around code."""
    if "```" in code:
        out, in_block = [], False
        for line in code.split("\n"):
            if line.startswith("```"):
                in_block = not in_block
                continue
            out.append(line)
        code = "\n".join(out)
    return code.strip()


def extract_json(raw: str):
    """Pull the first JSON object/array out of an LLM response."""
    raw = strip_code_fences(raw)
    obj_start = raw.find("{")
    arr_start = raw.find("[")
    candidates = []
    if arr_start != -1 and (obj_start == -1 or arr_start < obj_start):
        candidates.append(("[", "]"))
        candidates.append(("{", "}"))
    else:
        candidates.append(("{", "}"))
        candidates.append(("[", "]"))
    for opener, closer in candidates:
        start = raw.find(opener)
        end = raw.rfind(closer)
        if start != -1 and end != -1 and end > start:
            try:
                return json.loads(raw[start:end + 1])
            except json.JSONDecodeError:
                continue
    return json.loads(raw)  # let it raise if truly unparseable


def slug(text: str, fallback: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return s[:40] or fallback


# ----------------------------------------------------------------------------
# step 2 — the generation prompt + call
# ----------------------------------------------------------------------------
def build_test_prompt(story_id: str, info: str, repair_feedback: str = None) -> str:
    """The prompt that turns a story brief into a runnable Playwright test file."""
    return f"""
You are an expert Python + Playwright tester.

Write a complete Python test file for the following user story.
The file must be ready to run with: python {story_id}_test.py

SITE INFO:
{info}

STRICT RULES:
1. Write exactly {TC_PER_STORY} functions: tc1..tc5 (positive), tc6, tc7 (negative)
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
6. NEGATIVE tests (tc6, tc7) verify that something is ABSENT (no search results, or
   an expected error message). NEVER call wait_for_selector() on the element you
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

OUTPUT: Python code ONLY. No markdown. No triple backticks. No explanation.

{f'PREVIOUS ERRORS TO FIX:{chr(10)}{repair_feedback}' if repair_feedback else ''}
"""


def generate_test(client, model, story, repair_feedback=None, emit=_noop):
    """Ask the LLM for a test file for `story` and save it. Returns (path, code)."""
    os.makedirs(GENERATED_DIR, exist_ok=True)
    story_id = story["id"]
    test_file = os.path.join(GENERATED_DIR, f"{story_id}_test.py")

    prompt = build_test_prompt(story_id, story.get("info", ""), repair_feedback)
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
    try:
        result = subprocess.run(
            [sys.executable, test_file],
            capture_output=True, text=True, timeout=timeout,
        )
        return result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return "", "TIMEOUT: Test took too long"
    except Exception as e:  # noqa: BLE001
        return "", f"ERROR: {e}"


def parse_results(stdout):
    """Turn 'TC1: PASS' lines into (passed, failed, {TCn: PASS/FAIL})."""
    tc_results = {}
    for line in stdout.split("\n"):
        line = line.strip()
        for i in range(1, TC_PER_STORY + 1):
            tc = f"TC{i}"
            if line.startswith(tc + ":"):
                tc_results[tc] = "PASS" if ": PASS" in line else "FAIL"
    passed = sum(1 for v in tc_results.values() if v == "PASS")
    failed = sum(1 for v in tc_results.values() if v == "FAIL")
    return passed, failed, tc_results


# ----------------------------------------------------------------------------
# step 2+3+4 — generate, run, and repair one story (the repair loop)
# ----------------------------------------------------------------------------
def run_story(client, model, story, max_repair_cycles, emit=_noop, use_existing=False):
    """
    Generate -> run -> parse -> repair for a single story.

    Writes results/<id>_results.json each attempt and returns:
        {"passed", "failed", "tc_results", "repair_count"}
    """
    os.makedirs(RESULTS_DIR, exist_ok=True)
    story_id = story["id"]
    emit({"type": "story_start", "story_id": story_id, "label": story.get("label", story_id)})

    existing = os.path.join(GENERATED_DIR, f"{story_id}_test.py")
    if use_existing and os.path.exists(existing):
        emit({"type": "log", "level": "info", "msg": f"[Using existing] {existing}"})
        test_file = existing
    else:
        test_file, _ = generate_test(client, model, story, emit=emit)

    passed = failed = 0
    tc_results = {}
    repair_count = 0
    timeout = 480 if "review" in story_id else 360

    for attempt in range(max_repair_cycles):
        emit({"type": "log", "level": "info",
              "msg": f"--- {story_id}: run attempt {attempt + 1} ---"})
        stdout, stderr = run_test_file(test_file, timeout=timeout, emit=emit)
        if stdout:
            emit({"type": "log", "level": "out", "msg": stdout.strip()})
        if stderr:
            emit({"type": "log", "level": "err", "msg": stderr[:500]})

        passed, failed, tc_results = parse_results(stdout)
        total = passed + failed
        pass_rate = round(passed / TC_PER_STORY * 100)
        emit({"type": "log", "level": "info",
              "msg": f"Results: {passed}/{total} passed ({pass_rate}%)"})

        has_error = ("Error" in stderr or "Traceback" in stderr
                     or "SyntaxError" in stderr or total == 0)
        low_pass_rate = pass_rate < PASS_THRESHOLD and total > 0
        needs_repair = has_error or low_pass_rate

        result_data = {
            "story_id": story_id,
            "label": story.get("label", story_id),
            "attempt": attempt + 1,
            "repair_count": repair_count,
            "passed": passed,
            "failed": failed,
            "total_tcs": TC_PER_STORY,
            "pass_rate": f"{pass_rate}%",
            "tc_results": tc_results,
            "expected": story.get("expected", []),
            "tc_types": story.get("tc_types", []),
            "output": stdout,
            "errors": stderr,
            "timestamp": datetime.datetime.now().isoformat(),
        }
        with open(os.path.join(RESULTS_DIR, f"{story_id}_results.json"), "w",
                  encoding="utf-8") as f:
            json.dump(result_data, f, indent=2)

        emit({
            "type": "story_result",
            "story_id": story_id,
            "label": story.get("label", story_id),
            "passed": passed,
            "pass_rate": pass_rate,
            "repair_count": repair_count,
            "tc_results": tc_results,
        })

        if needs_repair and attempt < max_repair_cycles - 1:
            if low_pass_rate and not has_error:
                emit({"type": "log", "level": "warn",
                      "msg": f"[Smart Repair] {pass_rate}% < {PASS_THRESHOLD}% — asking Groq to fix failing TCs…"})
            else:
                emit({"type": "log", "level": "warn",
                      "msg": "[Repair] Errors found — asking Groq to fix…"})
            repair_count += 1
            feedback = (stdout + "\n" + stderr)[:2000]
            if low_pass_rate:
                failing = [tc for tc, r in tc_results.items() if r == "FAIL"]
                feedback += (f"\n\nFailing TCs that need fixing: {', '.join(failing)}\n"
                             "Please fix these specific test cases to make them PASS.")
            test_file, _ = generate_test(client, model, story,
                                         repair_feedback=feedback, emit=emit)
        else:
            note = f"used {repair_count} repair cycle(s)" if repair_count else "no repairs needed"
            emit({"type": "log", "level": "ok", "msg": f"[Done] {story_id} — {note}."})
            break

    return {
        "passed": passed,
        "failed": failed,
        "tc_results": tc_results,
        "repair_count": repair_count,
    }
