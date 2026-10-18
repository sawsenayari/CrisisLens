# src/api.py   —   uvicorn src.api:app --host 0.0.0.0 --port 8000
import base64, binascii, os, tempfile
from typing import Optional
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from .pipeline import run_report, sitrep
from . import store
from .frontend_api import router as frontend_router
from .upload_validation import validate_audio, validate_image

app = FastAPI(title="CrisisLens")
cors_origins = [origin.strip() for origin in os.getenv(
    "FRONTEND_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)

class ReportJSON(BaseModel):
    text: str = ""
    chat_id: str = ""
    image_b64: Optional[str] = None
    audio_b64: Optional[str] = None
    audio_ext: str = "ogg"

def _run(text, img, audio_bytes, ext, chat_id, image_name=""):
    path = None
    clean_ext = "." + (ext or "ogg").lstrip(".") if audio_bytes is not None else ""
    try:
        validate_image(img, image_name)
        validate_audio(audio_bytes, clean_ext)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    if audio_bytes is not None:
        with tempfile.NamedTemporaryFile(suffix=clean_ext, delete=False) as f:
            f.write(audio_bytes); path = f.name
    try: return run_report(text, img, path, chat_id, audio_bytes=audio_bytes, audio_name=ext)
    except ValueError as e: raise HTTPException(400, str(e))
    finally:
        if path and os.path.exists(path): os.remove(path)

@app.get("/health")
def health(): return {"ok": True}

@app.post("/report")                       # multipart : dashboard, curl
def report(text: str = Form(""), chat_id: str = Form(""),
           image: Optional[UploadFile] = File(None), audio: Optional[UploadFile] = File(None)):
    ext = os.path.splitext(audio.filename or "")[1] if audio else ""
    audio_bytes = audio.file.read() if audio else None
    return _run(text, image.file.read() if image else None, audio_bytes, ext, chat_id,
                image.filename if image else "")


def _decode_base64(value: Optional[str], field_name: str):
    if not value:
        return None
    try:
        return base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(400, f"Contenu base64 invalide pour {field_name}.") from exc

@app.post("/report_json")                  # JSON + base64 : appelé par n8n
def report_json(r: ReportJSON):
    return _run(r.text, _decode_base64(r.image_b64, "image"),
                _decode_base64(r.audio_b64, "audio"), r.audio_ext, r.chat_id)

@app.post("/review/{rid}")
def review(rid: int, decision: str = Form(...), human_urgency: int = Form(0), comment: str = Form("")):
    store.review(rid, decision, human_urgency, comment); return {"ok": True}

@app.get("/sitrep")
def get_sitrep(hours: int = 6): return sitrep(hours)

@app.get("/pending")
def pending(minutes: int = 0): return {"pending": store.pending_older(minutes)}

@app.get("/stats")
def stats(minutes: int = 30): return store.recent_stats(minutes)


app.include_router(frontend_router)
