"""
server.py — FastAPI UI for the LLM test pipeline.

Run it with:
    uvicorn server:app --reload
then open http://127.0.0.1:8000

Endpoints
    GET  /                      -> the UI (static/index.html)
    POST /api/upload            -> parse an uploaded SRS file to text
    GET  /api/config            -> default URL / model / repair cycles from .env
    WS   /ws/run                -> start a run and stream every step live
    /results/...                -> the generated dashboard.html and JSON
"""

import os
import json
import queue
import asyncio
import threading

from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

import pipeline
from srs_parser import extract_text

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
os.makedirs(RESULTS_DIR, exist_ok=True)

app = FastAPI(title="LLM Test Pipeline UI")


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
    return {
        "target_url": os.getenv("TARGET_URL", "http://opencart.abstracta.us"),
        "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        "max_repair_cycles": int(os.getenv("MAX_REPAIR_CYCLES", "3")),
        "has_api_key": bool(os.getenv("GROQ_API_KEY")),
    }


@app.post("/api/upload")
async def upload_srs(file: UploadFile = File(...)):
    data = await file.read()
    try:
        text = extract_text(file.filename, data)
    except RuntimeError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    except Exception as e:  # noqa: BLE001
        return JSONResponse(status_code=400,
                            content={"error": f"Could not read '{file.filename}': {e}"})
    return {"filename": file.filename, "chars": len(text), "text": text}


@app.websocket("/ws/run")
async def ws_run(ws: WebSocket):
    await ws.accept()
    loop = asyncio.get_running_loop()
    events: "queue.Queue" = queue.Queue()

    try:
        params = await ws.receive_json()
    except Exception:
        await ws.close()
        return

    # fill in server-side secrets / defaults
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        await ws.send_json({"type": "error",
                            "msg": "No GROQ_API_KEY found in .env on the server."})
        await ws.close()
        return

    run_params = {
        "api_key": api_key,
        "model": params.get("model") or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        "target_url": params.get("target_url") or os.getenv("TARGET_URL", ""),
        "srs_text": params.get("srs_text", ""),
        "max_repair_cycles": int(params.get("max_repair_cycles",
                                            os.getenv("MAX_REPAIR_CYCLES", 3))),
    }

    if not run_params["srs_text"].strip():
        await ws.send_json({"type": "error", "msg": "SRS text is empty."})
        await ws.close()
        return
    if not run_params["target_url"].strip():
        await ws.send_json({"type": "error", "msg": "Target URL is empty."})
        await ws.close()
        return

    def emit(event):
        events.put(event)

    def worker():
        try:
            pipeline.run_pipeline(run_params, emit=emit)
        except Exception as e:  # noqa: BLE001
            events.put({"type": "error", "msg": f"Pipeline crashed: {e}"})
        finally:
            events.put({"type": "__end__"})

    threading.Thread(target=worker, daemon=True).start()

    # pump events from the worker thread to the websocket
    try:
        while True:
            event = await loop.run_in_executor(None, events.get)
            if event.get("type") == "__end__":
                break
            await ws.send_json(event)
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await ws.close()
        except Exception:
            pass


# static results (dashboard.html + json) and the UI itself
app.mount("/results", StaticFiles(directory=RESULTS_DIR), name="results")


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"))


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
