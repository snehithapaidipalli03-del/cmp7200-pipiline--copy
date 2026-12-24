"""
server.py — FastAPI UI for the LLM test pipeline.

Run it with:
    npm run dev
then open http://127.0.0.1:8000

Endpoints
    GET  /                      -> the UI (static/index.html)
    POST /api/upload            -> parse an uploaded SRS file to text
    GET  /api/config            -> default URL / model / repair cycles from .env
    WS   /ws/run                -> start a run and stream every step live
    /results/...                -> the generated dashboard.html and JSON
"""

import os
import asyncio
import threading
import re

from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

import pipeline
from plan_runner import validate_target
from run_store import RunBusyError, RunFinishedError
from srs_parser import extract_text

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

app = FastAPI(title="LLM Test Pipeline UI")


def repair_cycles(value):
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdecimal():
        value = int(value)
    if type(value) is not int or not 0 <= value <= 6:
        raise ValueError("Repair cycles must be a whole number between 0 and 6.")
    return value


DEFAULT_TARGET = "http://opencart.abstracta.us"
DEFAULT_MODEL = "openai/gpt-oss-120b"


@app.middleware("http")
async def add_no_cache_headers(request, call_next):
    """Serve the UI fresh every time so edits to static files show on reload."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@app.get("/api/config")
def get_config():
    try:
        cycles = repair_cycles(os.getenv("MAX_REPAIR_CYCLES", "3"))
    except ValueError as exc:
        return JSONResponse(status_code=500, content={"error": str(exc)})
    return {
        "target_url": os.getenv("TARGET_URL", DEFAULT_TARGET),
        "model": os.getenv("GROQ_MODEL", DEFAULT_MODEL),
        "max_repair_cycles": cycles,
        "has_api_key": bool(os.getenv("GROQ_API_KEY")),
    }


@app.get("/api/runs")
def recent_runs():
    runs = pipeline.run_store().list_runs()
    for item in runs:
        path = f"runs/{item['run_id']}/dashboard.html"
        if (pipeline.RESULTS_DIR / path).is_file():
            item["dashboard"] = f"/results/{path}"
    return runs


@app.post("/api/upload")
async def upload_srs(file: UploadFile = File(...)):
    data = await file.read()
    try:
        text = await run_in_threadpool(extract_text, file.filename, data)
        if not text:
            raise ValueError("The document contains no readable SRS text.")
    except RuntimeError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=400,
                            content={"error": f"Could not read '{file.filename}': {e}"})
    return {"filename": file.filename, "chars": len(text), "text": text}


def _run_params(params):
    if not isinstance(params, dict):
        raise ValueError("Expected a JSON object with the run settings.")
    if "resume" in params:
        run_id = params["resume"]
        if set(params) != {"resume"} or not isinstance(run_id, str) or not re.fullmatch("[0-9a-f]{32}", run_id):
            raise ValueError("Resume requires only a valid saved run ID.")
        return {"resume": run_id, "api_key": os.getenv("GROQ_API_KEY")}
    if "demo" in params:
        if set(params) != {"demo"} or params["demo"] is not True:
            raise ValueError("The local demo uses a fixed checkout.")
        return {"demo": True}
    srs = params.get("srs_text")
    if not isinstance(srs, str) or not srs.strip():
        raise ValueError("SRS text is empty.")
    target = validate_target(params.get("target_url", os.getenv("TARGET_URL", DEFAULT_TARGET)))
    model = params.get("model") or os.getenv("GROQ_MODEL", DEFAULT_MODEL)
    if not isinstance(model, str) or not model.strip():
        raise ValueError("Enter a model name.")
    cycles = repair_cycles(params.get("max_repair_cycles", os.getenv("MAX_REPAIR_CYCLES", "3")))
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise ValueError("No GROQ_API_KEY found in .env on the server.")
    return dict(api_key=key, srs_text=srs, target_url=target.strip(), model=model.strip(),
                max_repair_cycles=cycles)


class _RunStopped(Exception):
    pass


@app.websocket("/ws/run")
async def ws_run(ws: WebSocket):
    origin = ws.headers.get("origin")
    scheme = "https" if ws.url.scheme == "wss" else "http"
    if origin and origin != f"{scheme}://{ws.url.netloc}":
        await ws.close(code=1008)
        return
    await ws.accept()
    try:
        run_params = _run_params(await ws.receive_json())
    except WebSocketDisconnect:
        return
    except (KeyError, TypeError, ValueError) as exc:
        await ws.send_json({"type": "error", "msg": str(exc)})
        await ws.close(code=1008)
        return

    loop = asyncio.get_running_loop()
    events = asyncio.Queue()
    stopped = threading.Event()

    def emit(event):
        if stopped.is_set():
            raise _RunStopped
        loop.call_soon_threadsafe(events.put_nowait, event)

    def worker():
        try:
            pipeline.run_pipeline(run_params, emit=emit)
        except _RunStopped:
            return
        except (RunBusyError, RunFinishedError) as exc:
            if not stopped.is_set():
                loop.call_soon_threadsafe(events.put_nowait, {"type": "error", "msg": str(exc)})
        except Exception as e:  # noqa: BLE001
            if not stopped.is_set():
                message = "Run not found." if isinstance(e, KeyError) else f"Run interrupted ({type(e).__name__}). Check run history."
                loop.call_soon_threadsafe(events.put_nowait, {"type": "error", "msg": message})
        finally:
            if not stopped.is_set():
                loop.call_soon_threadsafe(events.put_nowait, None)

    async def send_events():
        while True:
            event = await events.get()
            if event is None:
                await ws.close()
                return
            await ws.send_json(event)

    async def watch_disconnect():
        while True:
            if (await ws.receive())["type"] == "websocket.disconnect":
                stopped.set()
                return

    # Watch the socket even while a slow model request or browser test is in flight.
    tasks = [asyncio.create_task(send_events()), asyncio.create_task(watch_disconnect())]
    threading.Thread(target=worker, daemon=True).start()
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        stopped.set()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


# static results (dashboard.html + json) and the UI itself
app.mount("/results", StaticFiles(directory=RESULTS_DIR), name="results")


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
