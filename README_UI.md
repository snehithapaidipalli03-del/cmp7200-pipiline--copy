# CMP7200 · LLM test pipeline

The web UI and CLI turn an SRS into requirements, validated test plans and Playwright checks. Each result links a source excerpt to the initial assertion, observed value, repair decision and available screenshots. You can try the entire execution and reporting flow locally without Groq.

## Start on Windows

Use Python 3.11+ and Node.js with npm. In PowerShell, run the following from the project directory. Skip the first three commands if the virtual environment and Chromium are already installed.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
npm.cmd run setup
.\.venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000
```

Open [the local UI](http://127.0.0.1:8000) and select **Run local demo**. You can also double-click `run_ui.bat`. With an active virtual environment, `npm.cmd start` runs the server and `npm.cmd run dev` enables auto-reload.

The demo starts a temporary checkout on this computer. It ignores the form settings and uses seven fixed checks. A renamed button blocks the last two checks on the first attempt. After the locator is repaired, the checkout ignores the discount. Expect **5 passes, 2 mismatches, 2 repairs and 9 attempts**. Open the dashboard and expand TC7 to see the expected $95 and observed $105.

## Run an SRS

1. Copy `.env.example` to `.env` if you do not already have one. Set `GROQ_API_KEY`, `GROQ_MODEL`, `TARGET_URL` and `MAX_REPAIR_CYCLES` as needed. Restart the server after editing. Rotate any old key previously committed to the repository.
2. Enter an authorized test URL and upload a TXT, Markdown, DOCX or text-based PDF file. You can also paste the requirements. Include specific inputs, expected outcomes and stable selectors where possible.
3. Select **Run Pipeline**. **Requirements** shows per-case results and **Live Log** shows the active step. Open the dashboard for the evidence or download its JSON report.
4. **Stop** allows an in-flight request or case to finish. Open **Run history** and use **Refresh** until it pauses. Select **Resume** to continue under the same run ID. The latest 50 runs are listed.

The Groq client receives the SRS and target for planning. Use synthetic data. Guarded plans allow browser actions such as filling and submitting forms, so use a test environment where these actions are appropriate. The runner uses fresh Chromium contexts and filters requests to the target origin. Sites that rely on third-party resources, external sign-in or unsupported interactions can need manual testing. Keep the server on loopback. It has no user authentication.

### Settings and supported checks

| Setting in `.env` | How the app uses it |
| --- | --- |
| `GROQ_API_KEY` | Required for live planning. Replace the example placeholder with a valid key. |
| `GROQ_MODEL` | Defaults to `openai/gpt-oss-120b`. Choose a model available to your account. |
| `TARGET_URL` | Defaults to `http://opencart.abstracta.us`. Set an authorized target before running. The web form can override it. |
| `MAX_REPAIR_CYCLES` | Defaults to 3. The web form accepts whole numbers from 0 to 6. |

Each guarded case starts at the target URL in a fresh browser. Steps can click, fill, check, uncheck, select or navigate to a root-relative path. Locators can use a role, label, test ID, placeholder, text or CSS. Assertions support exact or partial text, input values, visibility, element counts and URL fragments.

## How to read the evidence

- **Requirements** are up to 20 model-selected, distinct excerpts verified against the submitted text. Each can have 1–7 cases. Coverage measures these extracted requirements. Review the SRS for omissions and compare the assertion with the quoted requirement.
- **Mapped** means at least one saved assertion. **Fully checked** means every mapped case has a verdict. A mismatch counts as checked. Pass rate divides passed cases by planned cases. An unmapped requirement keeps the run partial even if all planned cases passed.
- **Product mismatch** means the browser observed a value inconsistent with the assertion. Review the plan before confirming a defect. Test errors, unresolved locators and environment failures remain unreported. An absent element can only satisfy a zero-count check if the designated ready marker is visible.
- **Repair** is limited to a missing named button whose predeclared test ID identifies one visible, enabled button. Only the action locator changes. Assertions, actions and input values remain fixed. A zero repair budget still runs each case once. The budget is 0–6 repairs per case.
- **Partial** means planning or environment work remains. Resume retries that work. **Paused** or **interrupted** runs resume from the last checkpoint. Completed cases are skipped. A completed run can contain mismatches or inconclusive tests. Start a new run to change the test plan. A crash during an action before checkpointing can cause that case to repeat.

The SQLite database in `.pipeline/runs.sqlite3` contains the SRS, settings, plans, attempts and verdicts. An OS lock prevents two workers from resuming the same run. API keys are supplied at runtime. Reports live in `results/runs/<id>/` with a dashboard, `report.json` and failure screenshots when available. Treat these files as sensitive because they can contain entered values and page contents. Keep each report folder together for relative screenshot links.

## CLI

Activate the project environment before running npm commands.

```powershell
.\.venv\Scripts\Activate.ps1
npm.cmd run demo
python main.py --srs .\my-srs.txt
python main.py --runs
python main.py --resume RUN_ID
python main.py --story us3_search
python main.py --all
```

`npm.cmd run cli` is equivalent to `python main.py --all`. Use `python main.py --help` to list the available story IDs and flags.

Replace the example document path and run ID with your own. Guarded CLI runs print the report path and return a nonzero exit code for mismatches, missing verdicts or unfinished work. The demo checks for its deliberately seeded outcome. The seven built-in OpenCart stories supply their own briefs and seven expected checks each. Guarded generation still requires Groq. The browser runner does not inject real account credentials.

### Earlier CLI workflows

`python main.py --story us3_search --use-existing` runs the saved local Python script with its original URL, without a model request. `python main.py --dashboard` opens the dashboard for earlier CLI results. `--legacy` with `--story` or `--all` explicitly enables execution of model-written Python and whole-story retries when verdicts are missing or fewer than 80% pass. These modes execute Python with your account's permissions. Only run trusted scripts in an isolated test environment. Script and result snapshots are stored under `results/attempts/`. The web UI accepts structured plans only.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| The browser opens before the server is ready | Wait for Uvicorn to start, then refresh [the local UI](http://127.0.0.1:8000). |
| PowerShell blocks environment activation | Run `.\.venv\Scripts\python.exe -m pip install -r requirement.txt` and `.\.venv\Scripts\python.exe -m playwright install chromium`, then double-click `run_ui.bat`. |
| The demo works but planning fails | Check the key and model in `.env`, restart the server and inspect **Live Log**. The demo uses a fixed plan. |
| Resume is unavailable after stopping | Wait for the active step to finish and refresh **Run history**. Only one worker can own a run. |
| A PDF produces no text | Paste the text or upload a searchable document. Scanned pages require text extraction first. |
| A run shows 100% passed and still says partial | Check for unmapped requirements. The percentage only includes planned cases. |

## Check and reproduce the experiment

```powershell
npm.cmd run build
npm.cmd test
python -m pip check
npm.cmd run evaluate
python -m evaluation --repeats 3
```

The last command is an optional repeat experiment. Add `--output PATH` to choose a different parent folder. The tests use local Groq fixtures and real Chromium. The evaluation starts its own loopback server. It exercises four variants of each checkout rule — clean, incorrect calculation, renamed button, and both changes together. The development rule is a fixed discount. The held-out variant uses free shipping. Each policy sees the same seven cases per page, with alternating policy order. The baseline replays fixed scripts through the original CLI threshold loop. The guarded policy retries eligible cases individually. Both use the same browser checks.

Each `evaluations/<id>/` folder contains `evaluation.json`, `summary.csv` and per-scenario histories. The metrics count checks, so one seeded calculation bug affects both savings and total.

| Metric | Calculation |
| --- | --- |
| Detection | Final mismatches on affected checks divided by affected checks |
| False failure | Unaffected checks without a final pass divided by unaffected checks |
| Drift repair | Retried drift cases reaching a pass or mismatch divided by retried drift cases |
| Masking | Retried affected mismatches becoming passes divided by retried affected mismatches |
| Reruns | Executions beyond the first attempt for each case |

An empty CSV rate or JSON `null` means the denominator is zero. Compare the two methods on the same machine. These fixed local examples measure retry decisions and preservation of assertions. They do not establish model quality or general effectiveness on external applications.

### Local results on 25 December 2026

Two complete runs on Windows with Python 3.12.10 and Playwright 1.66.1 produced the same verdict counts. Each method started with 56 checks per run. Two calculation defects across four faulty pages affected eight checks in total.

| Per run | Original threshold policy | Guarded policy |
| --- | ---: | ---: |
| Affected checks detected | 8/8 | 8/8 |
| False failures | 0/48 | 0/48 |
| Renamed-button checks resolved | 8/8 | 8/8 |
| Reruns | 42 | 8 |
| Initial mismatches retried | 4 | 0 |
| Assertions changed | 0 | 0 |
| Time in the two runs | 63.74 s, 79.64 s | 41.44 s, 47.24 s |

The guarded policy saved 34 reruns per experiment. Neither policy masked a seeded defect. The guarded masking rate is undefined because it retried no initial mismatches. The baseline also preserves expectations in this fixed replay. Timing includes the original policy's subprocess overhead.

## Source map

| File | Responsibility |
| --- | --- |
| `server.py`, `static/` | FastAPI, WebSocket progress, file uploads and run history |
| `srs_parser.py` | Text, DOCX and PDF extraction |
| `pipeline.py`, `run_store.py` | Planning, checkpoints, recovery and repair decisions |
| `plan_runner.py` | Validated action schema, Playwright execution and locator substitution |
| `reporting.py` | Shared summaries and standalone HTML and JSON reports |
| `main.py`, `pipeline_core.py` | CLI, saved scripts and legacy baseline |
| `evaluation.py` | Local checkout fixtures, comparison and metrics |
