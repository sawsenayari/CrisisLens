# src/api.py   —   uvicorn src.api:app --host 0.0.0.0 --port 8000
import base64, os, tempfile
from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from .pipeline import run_report, sitrep
from . import store

app = FastAPI(title="CrisisLens")

class ReportJSON(BaseModel):
    text: str = ""
    chat_id: str = ""
    image_b64: Optional[str] = None
    audio_b64: Optional[str] = None
    audio_ext: str = "ogg"

def _run(text, img, audio_bytes, ext, chat_id):
    path = None
    if audio_bytes:
        with tempfile.NamedTemporaryFile(suffix="." + (ext or "ogg").lstrip("."), delete=False) as f:
            f.write(audio_bytes); path = f.name
    try: return run_report(text, img, path, chat_id)
    except ValueError as e: raise HTTPException(400, str(e))
    finally:
        if path and os.path.exists(path): os.remove(path)

@app.get("/health")
def health(): return {"ok": True}

@app.post("/report")                       # multipart : dashboard, curl
def report(text: str = Form(""), chat_id: str = Form(""),
           image: Optional[UploadFile] = File(None), audio: Optional[UploadFile] = File(None)):
    ext = os.path.splitext(audio.filename or "")[1] if audio else ""
    return _run(text, image.file.read() if image else None, audio.file.read() if audio else None, ext, chat_id)

@app.post("/report_json")                  # JSON + base64 : appelé par n8n
def report_json(r: ReportJSON):
    return _run(r.text, base64.b64decode(r.image_b64) if r.image_b64 else None,
                base64.b64decode(r.audio_b64) if r.audio_b64 else None, r.audio_ext, r.chat_id)

@app.post("/review/{rid}")
def review(rid: int, decision: str = Form(...), human_urgency: int = Form(0), comment: str = Form("")):
    store.review(rid, decision, human_urgency, comment); return {"ok": True}

@app.get("/sitrep")
def get_sitrep(hours: int = 6): return sitrep(hours)

@app.get("/pending")
def pending(minutes: int = 0): return {"pending": store.pending_older(minutes)}

@app.get("/stats")
def stats(minutes: int = 30): return store.recent_stats(minutes)