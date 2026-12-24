"""Durable QA runs. One OS lock per run is held for the worker's lifetime."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class RunBusyError(RuntimeError):
    """Another worker owns this run."""


class RunFinishedError(RuntimeError):
    """A completed run cannot be resumed."""


def _now():
    return datetime.now(timezone.utc).isoformat()


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


@contextmanager
def _lock(path):
    # Keep this file in place. Unlinking it would let another process lock a
    # different inode under the same name while the first worker still runs.
    with path.open("a+b") as handle:
        handle.seek(0)
        try:
            if os.name == "nt":
                # Locking a byte beyond EOF is supported; no contents are required.
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError) as exc:
            raise RunBusyError("This run already has an active worker.") from exc
        # Closing the descriptor releases the lock, including on process exit.
        yield


def _ids(items, field):
    ids = []
    for item in items:
        identifier = item.get("id") or item.get(field)
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError(f"Missing {field}.")
        ids.append(identifier)
    if len(set(ids)) != len(ids):
        raise ValueError(f"Duplicate {field} in plan.")
    return set(ids)


def _load_plan(db, run_id, initial):
    if initial is None:
        return None
    plan = json.loads(initial)
    planned = plan.setdefault("planned", [])
    cases = plan.setdefault("cases", [])
    for row in db.execute(
        "SELECT requirement_id, cases FROM case_plans WHERE run_id=? ORDER BY rowid",
        (run_id,),
    ):
        planned.append(row["requirement_id"])
        cases.extend(json.loads(row["cases"]))
    return plan


class RunStore:
    def __init__(self, db_path):
        self.path = Path(db_path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_dir = self.path.with_name(self.path.name + ".locks")
        self.lock_dir.mkdir(exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY, spec TEXT NOT NULL, status TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    owner TEXT, plan TEXT, summary TEXT
                );
                CREATE TABLE IF NOT EXISTS case_plans (
                    run_id TEXT REFERENCES runs(run_id), requirement_id TEXT NOT NULL,
                    cases TEXT NOT NULL, PRIMARY KEY(run_id, requirement_id)
                );
                CREATE TABLE IF NOT EXISTS attempts (
                    run_id TEXT REFERENCES runs(run_id), case_id TEXT NOT NULL,
                    attempt_no INTEGER NOT NULL CHECK(attempt_no > 0), data TEXT NOT NULL,
                    PRIMARY KEY(run_id, case_id, attempt_no)
                );
                CREATE TABLE IF NOT EXISTS completed_cases (
                    run_id TEXT REFERENCES runs(run_id), case_id TEXT NOT NULL,
                    result TEXT NOT NULL, PRIMARY KEY(run_id, case_id)
                );
            """)

    @contextmanager
    def _connect(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    def create(self, spec):
        # The caller may also supply the provider client or its credentials.
        # Persist only the configuration necessary to resume a run.
        fields = ("srs_text", "target_url", "model", "max_repair_cycles", "prompt_version")
        config = {key: spec[key] for key in fields}
        run_id, now = uuid4().hex, _now()
        with self._connect() as db:
            db.execute(
                "INSERT INTO runs(run_id,spec,status,created_at,updated_at) VALUES(?,?,'pending',?,?)",
                (run_id, _json(config), now, now),
            )
        return run_id

    @contextmanager
    def claim(self, run_id):
        # Verify the ID in the database before using it as a filename.
        with self._connect() as db:
            if not db.execute("SELECT 1 FROM runs WHERE run_id=?", (run_id,)).fetchone():
                raise KeyError(run_id)
        with _lock(self.lock_dir / run_id):
            owner = uuid4().hex
            with self._connect() as db:
                updated = db.execute(
                    "UPDATE runs SET status='running',owner=?,updated_at=?,summary=NULL "
                    "WHERE run_id=? AND status!='completed'", (owner, _now(), run_id),
                )
                if not updated.rowcount:
                    raise RunFinishedError("This run has already completed.")
            try:
                yield RunClaim(self, run_id, owner)
            finally:
                with self._connect() as db:
                    db.execute(
                        "UPDATE runs SET status='paused',owner=NULL,updated_at=? "
                        "WHERE run_id=? AND owner=?", (_now(), run_id, owner),
                    )

    def _visible_status(self, run_id, status):
        if status != "running":
            return status
        try:
            with _lock(self.lock_dir / run_id), self._connect() as db:
                # A worker might have finished between the first read and this
                # lock probe. Read its final status under the lock.
                current = db.execute("SELECT status FROM runs WHERE run_id=?", (run_id,)).fetchone()[0]
                return "interrupted" if current == "running" else current
        except RunBusyError:
            return "running"

    def detail(self, run_id):
        with self._connect() as db:
            db.execute("BEGIN")
            row = db.execute("SELECT * FROM runs WHERE run_id=?", (run_id,)).fetchone()
            if row is None:
                raise KeyError(run_id)
            result = {key: row[key] for key in ("run_id", "status", "created_at", "updated_at")}
            result["spec"] = json.loads(row["spec"])
            result["plan"] = _load_plan(db, run_id, row["plan"])
            result["summary"] = json.loads(row["summary"]) if row["summary"] else None
            result["cases"] = {
                case["case_id"]: json.loads(case["result"]) for case in
                db.execute("SELECT case_id,result FROM completed_cases WHERE run_id=?", (run_id,))
            }
            attempts = {}
            for attempt in db.execute(
                "SELECT case_id,attempt_no,data FROM attempts WHERE run_id=? ORDER BY case_id,attempt_no",
                (run_id,),
            ):
                attempts.setdefault(attempt["case_id"], []).append({
                    "attempt_no": attempt["attempt_no"], "data": json.loads(attempt["data"]),
                })
            result["attempts"] = attempts
        status = self._visible_status(run_id, result["status"])
        if result["status"] == "running" and status not in ("running", "interrupted"):
            # The transition also wrote a summary. Take a fresh snapshot.
            return self.detail(run_id)
        result["status"] = status
        return result

    def list_runs(self, limit=50):
        if type(limit) is not int or limit < 0:
            raise ValueError("limit must be a non-negative integer.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT run_id,status,created_at,updated_at,json_extract(spec,'$.target_url') AS target_url,"
                "json_extract(spec,'$.model') AS model FROM runs ORDER BY created_at DESC,rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{**row, "status": self._visible_status(row["run_id"], row["status"])} for row in rows]


class RunClaim:
    """Checkpoint writes are valid only while the caller owns this run."""

    def __init__(self, store, run_id, owner):
        self.store, self.run_id, self._owner = store, run_id, owner

    @contextmanager
    def _write(self):
        with self.store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute(
                "UPDATE runs SET updated_at=? WHERE run_id=? AND owner=? AND status='running'",
                (_now(), self.run_id, self._owner),
            )
            if not updated.rowcount:
                raise RuntimeError("This claim no longer owns the run.")
            yield db

    def save_plan(self, plan):
        requirement_ids = _ids(plan["requirements"], "requirement_id")
        planned = plan.get("planned", [])
        if len(set(planned)) != len(planned) or not set(planned) <= requirement_ids:
            raise ValueError("Invalid planned requirement.")
        if any(case.get("requirement_id") not in planned for case in plan.get("cases", [])):
            raise ValueError("Each case must belong to a planned requirement.")
        _ids(plan.get("cases", []), "case_id")
        data = _json(plan)
        with self._write() as db:
            previous = db.execute("SELECT plan FROM runs WHERE run_id=?", (self.run_id,)).fetchone()[0]
            if previous is not None and previous != data:
                raise ValueError("The saved requirements plan cannot be replaced.")
            if previous is None:
                db.execute("UPDATE runs SET plan=? WHERE run_id=?", (data, self.run_id))

    def save_case_plan(self, requirement_id, cases):
        case_ids = _ids(cases, "case_id")
        if not cases or any(case.get("requirement_id") != requirement_id for case in cases):
            raise ValueError("Each case must belong to the planned requirement.")
        data = _json(cases)
        with self._write() as db:
            previous = db.execute(
                "SELECT cases FROM case_plans WHERE run_id=? AND requirement_id=?",
                (self.run_id, requirement_id),
            ).fetchone()
            if previous is not None:
                if previous[0] != data:
                    raise ValueError("The saved test case plan cannot be replaced.")
                return
            initial = db.execute("SELECT plan FROM runs WHERE run_id=?", (self.run_id,)).fetchone()[0]
            plan = _load_plan(db, self.run_id, initial)
            if plan is None or requirement_id not in _ids(plan["requirements"], "requirement_id"):
                raise ValueError("Unknown requirement in test case plan.")
            if requirement_id in plan["planned"] or case_ids & _ids(plan["cases"], "case_id"):
                raise ValueError("Requirement already planned or test case ID already in use.")
            db.execute(
                "INSERT INTO case_plans(run_id,requirement_id,cases) VALUES(?,?,?)",
                (self.run_id, requirement_id, data),
            )

    def record_attempt(self, case_id, attempt_no, data):
        if type(attempt_no) is not int or attempt_no < 1:
            raise ValueError("attempt_no must be a positive integer.")
        encoded = _json(data)
        with self._write() as db:
            previous = db.execute(
                "SELECT data FROM attempts WHERE run_id=? AND case_id=? AND attempt_no=?",
                (self.run_id, case_id, attempt_no),
            ).fetchone()
            if previous is not None:
                if previous[0] != encoded:
                    raise ValueError("A recorded attempt cannot be replaced.")
                return
            if attempt_no != 1 + db.execute(
                "SELECT COUNT(*) FROM attempts WHERE run_id=? AND case_id=?", (self.run_id, case_id)
            ).fetchone()[0]:
                raise ValueError("Attempt numbers must be consecutive.")
            if db.execute(
                "SELECT 1 FROM completed_cases WHERE run_id=? AND case_id=?", (self.run_id, case_id),
            ).fetchone():
                raise ValueError("This case has already completed.")
            db.execute("INSERT INTO attempts VALUES(?,?,?,?)", (self.run_id, case_id, attempt_no, encoded))

    def complete_case(self, case_id, result):
        encoded = _json(result)
        with self._write() as db:
            previous = db.execute(
                "SELECT result FROM completed_cases WHERE run_id=? AND case_id=?", (self.run_id, case_id),
            ).fetchone()
            if previous is not None:
                if previous[0] != encoded:
                    raise ValueError("A completed case cannot be replaced.")
                return
            db.execute("INSERT INTO completed_cases VALUES(?,?,?)", (self.run_id, case_id, encoded))

    def finish(self, status="completed", summary=None):
        if status not in ("completed", "partial", "paused"):
            raise ValueError("Unknown final run status.")
        with self._write() as db:
            db.execute("UPDATE runs SET status=?,summary=?,owner=NULL WHERE run_id=?",
                       (status, _json(summary), self.run_id))
