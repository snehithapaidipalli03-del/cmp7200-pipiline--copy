# CMP7200 · LLM test pipeline

Turn a Software Requirements Specification (SRS) into browser tests. Groq extracts requirements and proposes structured checks. Playwright runs them in Chromium. The dashboard links each requirement to its expected result, observed value, attempts and screenshots.

## Try the demo on Windows

If setup is complete, double-click [run_ui.bat](run_ui.bat) and select **Run local demo**. No Groq key is needed.

For a first run, install Python 3.11 or later and Node.js with npm. Open PowerShell in the project folder and run these commands.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
npm.cmd run setup
npm.cmd start
```

Open [the local dashboard](http://127.0.0.1:8000) and select **Run local demo**. Expect **5 passes, 2 mismatches and 2 locator repairs**. The checkout deliberately ignores a discount. Open the full report and expand TC7 to see why the expected $95 total came to $105.

## Test your own requirements

Copy [.env.example](.env.example) to `.env` if that file does not already exist. Replace the placeholder with your own `GROQ_API_KEY` and restart the server. Keep the key private. Enter an authorized test URL, upload a TXT, Markdown, DOCX or text-based PDF file, and select **Run Pipeline**.

Use synthetic data and a test environment where submitting forms is safe. The SRS goes to Groq for planning. Keep the server on this computer because the UI has no authentication.

## What the pipeline preserves

- A repair can change a missing button locator when a declared test ID matches one visible, enabled button. The assertion and expected value stay fixed.
- **Run history** lets you resume paused, interrupted or partial runs. SQLite stores checkpoints so completed cases can be skipped.
- Each run saves an HTML dashboard, JSON report and available failure screenshots under `results/runs/<id>/`.

## Verification

On 25 December 2026 the build, dependency check and all 27 automated tests passed locally. The tests used real Chromium and fixed Groq responses. Live Groq generation and external OpenCart testing remain unverified.

In two offline checkout experiments, both policies detected all 8 affected checks out of 56 checks per run. Guarded repairs reduced reruns from 42 to 8 per run. [See the experiment design, metrics and limitations](README_UI.md#check-and-reproduce-the-experiment).

## Detailed guide

The [full guide](README_UI.md) covers [configuration and uploads](README_UI.md#run-an-srs), [results and recovery](README_UI.md#how-to-read-the-evidence), [CLI commands](README_UI.md#cli), [troubleshooting](README_UI.md#troubleshooting) and the [source map](README_UI.md#source-map).
