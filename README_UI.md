# LLM Test Pipeline — Web UI

A browser UI for the CMP7200 pipeline. You give it a **target URL** and an **SRS
document**; it uses Groq to extract user stories from the SRS, generates Playwright
tests for each, runs and auto-repairs them, and streams **every step live** into the
page. A full dashboard is produced at the end.

## Stack
| Layer        | Choice                                             |
|--------------|----------------------------------------------------|
| Web server   | FastAPI + Uvicorn                                  |
| Live updates | WebSocket (`/ws/run`), one connection per run      |
| SRS parsing  | python-docx (.docx), pdfplumber (.pdf), text (.txt/.md/paste) |
| LLM          | Groq (`openai/gpt-oss-120b` by default)            |
| Tests        | Playwright (Python, sync API)                      |
| Secrets      | python-dotenv (`.env`)                             |
| Frontend     | Plain HTML + CSS + vanilla JS (no framework)       |

## One-time setup
```powershell
npm run setup          # pip install -r requirement.txt + playwright install chromium
```
Then put your key in `.env` (copy `.env.example`). **Rotate the old key** — it was
previously committed in `config.py`.

## Run
```powershell
npm run dev            # start the UI with auto-reload (dev)
npm start              # start the UI without auto-reload
```
Then open http://127.0.0.1:8000

Equivalents without npm:
```powershell
python -m uvicorn server:app --reload     # same as "npm run dev"
python main.py --all                       # the original CLI (same as "npm run cli")
```
or just double-click **run_ui.bat**.

### npm scripts
| Command         | What it does                                              |
|-----------------|-----------------------------------------------------------|
| `npm run dev`   | Start the web UI with auto-reload (development)           |
| `npm start`     | Start the web UI (no auto-reload)                         |
| `npm run cli`   | Run the original command-line pipeline over all 7 stories |
| `npm run setup` | Install Python deps + the Playwright Chromium browser     |

## Files
| File            | Role                                                        |
|-----------------|-------------------------------------------------------------|
| `server.py`     | FastAPI app: upload endpoint + WebSocket runner             |
| `pipeline.py`   | Streamable pipeline: SRS→stories→tests→run→repair→dashboard |
| `srs_parser.py` | Extracts text from uploaded SRS files                       |
| `static/`       | The UI (index.html, style.css, app.js)                      |
| `config.py`     | Still used by the original CLI `main.py`; now reads `.env`  |
| `results/`      | Per-story JSON + generated `dashboard.html`                 |

The original CLI (`python main.py --all`) still works unchanged.
