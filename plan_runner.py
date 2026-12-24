"""Validated data-only Playwright cases. No model-authored source is executed."""

from copy import deepcopy
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import Error, TimeoutError, expect, sync_playwright
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
WAIT_MS = 3000


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Locator(StrictModel):
    by: Literal["testid", "role", "label", "placeholder", "text", "css"]
    name: Name
    role: Literal["button", "link", "textbox", "checkbox", "heading", "combobox",
                  "radio", "option", "tab", "alert", "status"] | None = None

    @model_validator(mode="after")
    def validate_role(self):
        if (self.by == "role") != (self.role is not None):
            raise ValueError("Only role locators require a role.")
        if self.by == "css" and ">>" in self.name:
            raise ValueError("Use a single CSS selector.")
        return self


class Step(StrictModel):
    action: Literal["click", "fill", "check", "uncheck", "select", "goto"]
    locator: Locator | None = None
    value: str | None = Field(default=None, max_length=2000)
    anchor: Locator | None = None

    @model_validator(mode="after")
    def validate_step(self):
        if (self.action == "goto") != (self.locator is None):
            raise ValueError("Every action except goto needs a locator.")
        if (self.action in ("fill", "select", "goto")) != (self.value is not None):
            raise ValueError("Only fill, select and goto require a value.")
        if self.action == "goto" and (
            not self.value.startswith("/") or self.value.startswith("//") or "\\" in self.value
            or any(ord(c) < 32 for c in self.value)
        ):
            raise ValueError("Navigation requires a root-relative path.")
        if self.anchor and not (self.action == "click" and self.locator.role == "button"
                                and self.anchor.by == "testid"):
            raise ValueError("Only a named button click can have a testid fallback.")
        return self


class Assertion(StrictModel):
    kind: Literal["text_equals", "text_contains", "value_equals", "visible", "count_equals",
                  "url_contains"]
    locator: Locator | None = None
    expected: str | int | bool
    ready: Locator | None = None

    @model_validator(mode="after")
    def validate_expected(self):
        if (self.kind == "url_contains") != (self.locator is None):
            raise ValueError("Only url_contains omits the locator.")
        if self.kind == "visible":
            if self.expected is not True:
                raise ValueError("visible requires true.")
        elif self.kind == "count_equals":
            if type(self.expected) is not int or self.expected < 0:
                raise ValueError("Expected count must be a non-negative integer.")
            if self.expected == 0 and not self.ready:
                raise ValueError("Absence checks require a visible page-ready marker.")
        elif not isinstance(self.expected, str) or not self.expected.strip() or len(self.expected) > 2000:
            raise ValueError("Expected text must be a non-empty string.")
        return self


class Case(StrictModel):
    id: Name
    requirement_id: Name
    title: Name
    steps: list[Step] = Field(max_length=15)
    assertion: Assertion


def validate_target(target):
    if not isinstance(target, str):
        raise ValueError("Enter an HTTP or HTTPS target URL.")
    target = target.strip()
    parts = urlsplit(target)
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username is not None or parts.port == 0 or "\\" in target
            or any(c.isspace() or ord(c) < 32 for c in target)):
        raise ValueError("Enter an HTTP or HTTPS target URL without credentials.")
    return target


def _origin(url):
    parts = urlsplit(url)
    return parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)


def _locate(page, spec):
    if spec.by == "role":
        return page.get_by_role(spec.role, name=spec.name, exact=True)
    if spec.by == "testid":
        return page.get_by_test_id(spec.name)
    if spec.by == "css":
        return page.locator("css=" + spec.name)
    return getattr(page, "get_by_" + spec.by)(spec.name, exact=True)


def _outcome(classification, reason, **data):
    return {"classification": classification, "reason": reason, **data}


def _action(page, step, index):
    locator = _locate(page, step.locator)
    try:
        locator.wait_for(state="visible")
    except TimeoutError:
        if step.anchor and locator.count() == 0:
            anchor = _locate(page, step.anchor)
            if (anchor.count() == 1 and anchor.and_(page.get_by_role("button")).count() == 1
                    and anchor.is_visible() and anchor.is_enabled()):
                return _outcome("locator_drift", "Named button missing. One enabled button matches its test ID.",
                                step_index=index, verified_anchor=step.anchor.model_dump(exclude_none=True))
        return _outcome("test_error", "Action target unavailable. No verified fallback.", step_index=index)
    if step.action == "fill":
        locator.fill(step.value)
    elif step.action == "select":
        locator.select_option(step.value)
    else:
        getattr(locator, step.action)()
    return None


def _check(page, assertion):
    import re

    if assertion.ready:
        _locate(page, assertion.ready).wait_for(state="visible")
    kind, expected = assertion.kind, assertion.expected
    locator = _locate(page, assertion.locator) if assertion.locator else None
    if locator is not None and kind != "count_equals":
        # A missing/ambiguous selector cannot establish a product mismatch.
        locator.wait_for(state="attached")
    try:
        if kind == "url_contains":
            expect(page).to_have_url(re.compile(re.escape(expected)), timeout=WAIT_MS)
        elif kind == "visible":
            expect(locator).to_be_visible(timeout=WAIT_MS)
        elif kind == "count_equals":
            expect(locator).to_have_count(expected, timeout=WAIT_MS)
        elif kind == "value_equals":
            expect(locator).to_have_value(expected, timeout=WAIT_MS)
        elif kind == "text_equals":
            expect(locator).to_have_text(expected, use_inner_text=True, timeout=WAIT_MS)
        else:
            expect(locator).to_contain_text(expected, use_inner_text=True, timeout=WAIT_MS)
        passed = True
    except AssertionError:
        passed = False
    if kind == "url_contains":
        actual = page.url
    elif kind == "visible":
        actual = locator.is_visible()
    elif kind == "count_equals":
        actual = locator.count()
    elif kind == "value_equals":
        actual = locator.input_value()[:2000]
    else:
        actual = locator.inner_text()[:2000]
    if passed:
        return _outcome("passed", "Assertion met.", actual=actual)
    return _outcome("product_mismatch", "Observed value disagrees with the saved assertion. Review required.",
                    actual=actual)


def _exercise(page, target, case):
    page.goto(target, wait_until="domcontentloaded", timeout=15000)
    for index, step in enumerate(case.steps):
        if step.action == "goto":
            page.goto(urljoin(target, step.value), wait_until="domcontentloaded", timeout=15000)
        else:
            issue = _action(page, step, index)
            if issue:
                return issue
    return _check(page, case.assertion)


def execute_case(case, target, directory):
    """Launch a fresh browser and collect evidence without trusting a reported verdict."""
    case = Case.model_validate(case)
    target = validate_target(target)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    failures = []

    def restrict(route):
        if _origin(route.request.url) != _origin(target):
            if route.request.is_navigation_request():
                failures.append("Blocked a cross-origin navigation.")
            route.abort()
        else:
            route.continue_()

    def record_response(response):
        if response.request.resource_type == "document" and response.status >= 400:
            failures.append(f"Document request returned HTTP {response.status}.")

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                context = browser.new_context(service_workers="block", accept_downloads=False)
                context.route("**/*", restrict)
                page = context.new_page()
                page.set_default_timeout(WAIT_MS)
                page.on("response", record_response)
                try:
                    result = _exercise(page, target, case)
                except Error as exc:
                    reason = str(exc).splitlines()[0][:300]
                    classification = "environment_error" if "Page.goto" in reason or "net::" in reason else "test_error"
                    result = _outcome(classification, reason)
                if failures or _origin(page.url) != _origin(target):
                    result = _outcome("environment_error", failures[0] if failures else "Target page unavailable.")
                if result["classification"] != "passed":
                    try:
                        page.screenshot(path=directory / "failure.png", timeout=3000)
                        result["screenshot"] = "failure.png"
                    except Error:
                        result["screenshot_error"] = "Could not capture the page."
                return result
            finally:
                browser.close()
    except (Error, OSError) as exc:
        return _outcome("environment_error", str(exc).splitlines()[0][:300])


def repair_case(case, outcome):
    """Substitute one verified locator. Keep the assertion, actions and inputs fixed."""
    index = outcome.get("step_index")
    if (outcome.get("classification") != "locator_drift" or type(index) is not int
            or not 0 <= index < len(case["steps"])):
        return None
    step = Case.model_validate(case).steps[index]
    if not step.anchor or step.anchor.model_dump(exclude_none=True) != outcome.get("verified_anchor"):
        return None
    candidate = deepcopy(case)
    action = candidate["steps"][index]
    action["locator"] = action.pop("anchor")
    Case.model_validate(candidate)
    return candidate
