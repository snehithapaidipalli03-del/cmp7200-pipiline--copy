@echo off
cd /d "%~dp0"
REM Start the LLM Test Pipeline UI, then open it in the browser.
echo Starting LLM Test Pipeline UI on http://127.0.0.1:8000
start "" http://127.0.0.1:8000
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m uvicorn server:app --host 127.0.0.1 --port 8000
) else (
    python -m uvicorn server:app --host 127.0.0.1 --port 8000
)
pause
