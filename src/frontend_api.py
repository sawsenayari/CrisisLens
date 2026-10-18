"""Additive HTTP adapter for the React operations frontend.

The existing pipeline and SQLite store remain the sole sources of processing
and persistence behavior. These routes expose bounded, typed-in-practice views
of those existing records and proxy only fixed local services.
"""
import json
import io
import mimetypes
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote

import requests
from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import PlainTextResponse, Response
from PIL import Image

from . import store
from .config import DATA
from .upload_validation import validate_audio, validate_image


router = APIRouter()
N8N_URL = os.getenv("N8N_URL", "http://localhost:5678").rstrip("/")
MAILPIT_URL = os.getenv("MAILPIT_URL", "http://localhost:8025").rstrip("/")
MAILPIT_ENABLED = os.getenv("MAILPIT_ENABLED", "0") == "1"
SLA_LIMITS = {5: 5, 4: 10, 3: 30, 2: 60, 1: 120}


def _json(value):
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value) if value else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def _iso(ts):
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat() if ts else None


def _report_summary(row):
    (rid, ts, raw_text, intake_json, verif_json, protocol_json, dispatch_json,
     is_dup, status, latency, image_exists, audio_exists, audio_name,
     transcription_status, transcription_error, review_decision, human_urgency,
     review_comment, reviewed_at, ai_urgency) = row
    intake = _json(intake_json)
    dispatch = _json(dispatch_json)
    return {
        "id": rid,
        "ts": ts,
        "submitted_at": _iso(ts),
        "raw_text": raw_text or "",
        "summary": intake.get("summary_fr") or (raw_text or "")[:180],
        "hazard": intake.get("hazard_type", "unknown"),
        "urgency": dispatch.get("urgency", 1),
        "team": dispatch.get("team", "none"),
        "status": status,
        "duplicate": bool(is_dup),
        "latency_s": latency,
        "has_image": bool(image_exists),
        "has_audio": bool(audio_exists),
        "audio_name": audio_name,
        "transcription_status": transcription_status or "none",
        "transcription_error": transcription_error,
        "needs_human_review": bool(dispatch.get("needs_human_review", False)),
        "review": {
            "decision": review_decision,
            "human_urgency": human_urgency,
            "comment": review_comment,
            "reviewed_at": _iso(reviewed_at),
            "ai_urgency": ai_urgency,
        } if review_decision or reviewed_at else None,
    }


_REPORT_COLUMNS = """
    id, ts, raw_text, intake, verif, protocol, dispatch, is_dup, status, latency,
    image IS NOT NULL AS has_image, audio IS NOT NULL AS has_audio, audio_name,
    transcription_status, transcription_error, review_decision, human_urgency,
    review_comment, reviewed_at, ai_urgency
"""


def _list_reports(page, page_size, q, status, urgency, team, hazard, from_ts, to_ts,
                  include_duplicates, sort="newest"):
    where, params = [], []
    if not include_duplicates:
        where.append("is_dup=0")
    if status:
        where.append("status=?")
        params.append(status)
    if from_ts is not None:
        where.append("ts>=?")
        params.append(from_ts)
    if to_ts is not None:
        where.append("ts<=?")
        params.append(to_ts)
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("(raw_text LIKE ? ESCAPE '\\' OR intake LIKE ? ESCAPE '\\')")
        params.extend((f"%{escaped}%", f"%{escaped}%"))
    if urgency is not None:
        where.append("CAST(json_extract(dispatch, '$.urgency') AS INTEGER)=?")
        params.append(urgency)
    if team:
        where.append("json_extract(dispatch, '$.team')=?")
        params.append(team)
    if hazard:
        where.append("json_extract(intake, '$.hazard_type')=?")
        params.append(hazard)

    clause = " WHERE " + " AND ".join(where) if where else ""
    total = store.db.execute(f"SELECT COUNT(*) FROM reports{clause}", params).fetchone()[0]
    order_by = {
        "newest": "ts DESC, id DESC",
        "oldest": "ts ASC, id ASC",
        "urgency_high": "CAST(json_extract(dispatch, '$.urgency') AS INTEGER) DESC, ts DESC",
        "urgency_low": "CAST(json_extract(dispatch, '$.urgency') AS INTEGER) ASC, ts DESC",
    }[sort]
    rows = store.db.execute(
        f"SELECT {_REPORT_COLUMNS} FROM reports{clause} ORDER BY {order_by} LIMIT ? OFFSET ?",
        (*params, page_size, (page - 1) * page_size),
    ).fetchall()
    return {"items": [_report_summary(row) for row in rows], "total": total,
            "page": page, "page_size": page_size}


@router.get("/reports")
def list_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    q: Optional[str] = Query(None, max_length=500),
    status: Optional[str] = Query(None, max_length=32),
    urgency: Optional[int] = Query(None, ge=1, le=5),
    team: Optional[str] = Query(None, max_length=32),
    hazard: Optional[str] = Query(None, max_length=32),
    from_ts: Optional[float] = Query(None, ge=0),
    to_ts: Optional[float] = Query(None, ge=0),
    include_duplicates: bool = False,
    sort: Literal["newest", "oldest", "urgency_high", "urgency_low"] = "newest",
):
    return _list_reports(page, page_size, q, status, urgency, team, hazard, from_ts, to_ts,
                         include_duplicates, sort)


@router.get("/dashboard/summary")
def dashboard_summary():
    totals = {"reports": 0, "critical": 0, "pending_review": 0, "resolved": 0,
              "duplicates": 0, "late_reviews": 0, "avg_latency_s": 0.0}
    urgency_counts, hazard_counts, team_counts, team_urgency_counts = {}, {}, {}, {}
    latency_sum = 0.0
    now = time.time()
    rows = store.db.execute("SELECT ts, intake, dispatch, status, is_dup, latency FROM reports").fetchall()
    for ts, intake_json, dispatch_json, status, duplicate, latency in rows:
        intake, dispatch = _json(intake_json), _json(dispatch_json)
        urgency = int(dispatch.get("urgency", 1))
        hazard = intake.get("hazard_type", "unknown")
        team = dispatch.get("team", "none")
        totals["reports"] += 1
        totals["critical"] += int(urgency >= 4)
        totals["pending_review"] += int(status == "pending_review")
        totals["resolved"] += int(status in ("auto", "rejected"))
        totals["duplicates"] += int(bool(duplicate))
        latency_sum += float(latency or 0)
        urgency_counts[str(urgency)] = urgency_counts.get(str(urgency), 0) + 1
        hazard_counts[hazard] = hazard_counts.get(hazard, 0) + 1
        team_counts[team] = team_counts.get(team, 0) + 1
        team_urgency_counts[(team, urgency)] = team_urgency_counts.get((team, urgency), 0) + 1
        if status == "pending_review":
            age_minutes = max(0, (now - float(ts)) / 60)
            totals["late_reviews"] += int(age_minutes >= SLA_LIMITS.get(urgency, 120))
    if totals["reports"]:
        totals["avg_latency_s"] = round(latency_sum / totals["reports"], 1)
    return {
        "totals": totals,
        "urgency_distribution": [{"label": label, "value": urgency_counts.get(label, 0)}
                                 for label in ("5", "4", "3", "2", "1")],
        "hazard_distribution": [{"label": label, "value": count}
                                for label, count in sorted(hazard_counts.items())],
        "team_distribution": [{"label": label, "value": count}
                              for label, count in sorted(team_counts.items())],
        "urgency_team_distribution": [
            {"team": team, "urgency": urgency,
             "value": team_urgency_counts.get((team, urgency), 0)}
            for team in sorted(team_counts) for urgency in (5, 4, 3, 2, 1)
        ],
        "recent_reports": _list_reports(1, 8, None, None, None, None, None, None, None, False)["items"],
    }


@router.get("/reports/{report_id}")
def get_report(report_id: int):
    row = store.db.execute(
        f"SELECT {_REPORT_COLUMNS}, intake, verif, protocol, dispatch FROM reports WHERE id=?", (report_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Signalement introuvable.")
    summary = _report_summary(row[:20])
    return {
        **summary,
        "intake": _json(row[20]),
        "verification": _json(row[21]),
        "protocol": _json(row[22]),
        "dispatch": _json(row[23]),
        "image_url": f"/reports/{report_id}/evidence/image" if summary["has_image"] else None,
        "audio_url": f"/reports/{report_id}/evidence/audio" if summary["has_audio"] else None,
    }


@router.get("/reports/{report_id}/evidence/image")
def report_image(report_id: int):
    row = store.db.execute("SELECT image FROM reports WHERE id=?", (report_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Signalement introuvable.")
    if not row[0]:
        raise HTTPException(status_code=404, detail="Aucune image pour ce signalement.")
    try:
        with Image.open(io.BytesIO(row[0])) as image:
            media_type = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}.get(
                image.format, "application/octet-stream")
    except Exception:
        media_type = "application/octet-stream"
    return Response(content=row[0], media_type=media_type, headers={"Cache-Control": "private, max-age=300"})


@router.get("/reports/{report_id}/evidence/audio")
def report_audio(report_id: int):
    row = store.db.execute("SELECT audio, audio_name FROM reports WHERE id=?", (report_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Signalement introuvable.")
    if not row[0]:
        raise HTTPException(status_code=404, detail="Aucun audio pour ce signalement.")
    filename = Path(row[1] or "audio.wav").name
    if filename.startswith(".") and filename.count(".") == 1:
        filename = f"audio{filename}"
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    return Response(content=row[0], media_type=media_type,
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(filename)}",
                             "Cache-Control": "private, max-age=300"})


def _proxy_mailpit(method, path="", **kwargs):
    if not MAILPIT_ENABLED:
        raise HTTPException(status_code=503, detail="Mailpit est désactivé.")
    try:
        response = requests.request(method, f"{MAILPIT_URL}{path}", timeout=10, **kwargs)
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="Mailpit est temporairement inaccessible.") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail="Mailpit n'a pas pu traiter la demande.")
    return response


@router.get("/alerts")
def list_alerts(limit: int = Query(200, ge=1, le=500)):
    if not MAILPIT_ENABLED:
        return {"enabled": False, "messages": []}
    response = _proxy_mailpit("GET", "/api/v1/messages", params={"limit": limit})
    return {"enabled": True, "messages": response.json().get("messages", [])}


@router.get("/alerts/{message_id}")
def get_alert(message_id: str):
    response = _proxy_mailpit("GET", f"/api/v1/message/{quote(message_id, safe='')}")
    return response.json()


@router.delete("/alerts")
def clear_alerts():
    response = _proxy_mailpit("DELETE", "/api/v1/messages")
    return {"ok": True, "status_code": response.status_code}


@router.get("/system/status")
def system_status():
    services = {"api": True, "ollama": False, "n8n": False, "mailpit": None}
    checks = {
        "ollama": (os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/") + "/api/tags"),
        "n8n": (N8N_URL + "/healthz"),
    }
    for name, url in checks.items():
        try:
            services[name] = requests.get(url, timeout=2).ok
        except requests.RequestException:
            pass
    if MAILPIT_ENABLED:
        try:
            services["mailpit"] = requests.get(MAILPIT_URL + "/api/v1/info", timeout=2).ok
        except requests.RequestException:
            services["mailpit"] = False
    return {"services": services}


def _trigger_n8n(path: str, demo: bool):
    try:
        response = requests.post(f"{N8N_URL}/webhook/{path}", json={"source": "frontend", "demo": demo}, timeout=60)
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="n8n est temporairement inaccessible.") from exc
    if response.status_code >= 400:
        raise HTTPException(status_code=502, detail="Le workflow n8n a renvoyé une erreur.")
    try:
        return response.json()
    except ValueError:
        return {"ok": True, "message": response.text[:500]}


@router.post("/automation/sla")
def run_sla_workflow(demo: bool = Form(False)):
    return _trigger_n8n("crisislens-sla", demo)


@router.post("/automation/surge")
def run_surge_workflow(demo: bool = Form(False)):
    return _trigger_n8n("crisislens-surge", demo)


@router.post("/report_n8n")
def report_via_n8n(
    text: str = Form(""),
    chat_id: str = Form(""),
    image: Optional[UploadFile] = File(None),
    audio: Optional[UploadFile] = File(None),
):
    image_bytes = image.file.read() if image else None
    audio_bytes = audio.file.read() if audio else None
    try:
        validate_image(image_bytes, image.filename if image else "")
        validate_audio(audio_bytes, audio.filename if audio else "")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not text.strip() and not image_bytes and not audio_bytes:
        raise HTTPException(status_code=400, detail="Signalement vide : texte, photo ou vocal requis.")

    files = {}
    if image_bytes is not None:
        files["image"] = (image.filename or "image.jpg", image_bytes, image.content_type or "image/jpeg")
    if audio_bytes is not None:
        files["audio"] = (audio.filename or "audio.ogg", audio_bytes, audio.content_type or "audio/ogg")
    try:
        response = requests.post(
            f"{N8N_URL}/webhook/crisislens",
            data={"text": text, "chat_id": chat_id},
            files=files or None,
            timeout=1200,
        )
    except requests.RequestException as exc:
        raise HTTPException(status_code=502, detail="Le webhook n8n est temporairement inaccessible.") from exc
    media_type = response.headers.get("content-type", "application/json").split(";")[0]
    if response.status_code >= 400:
        try:
            detail = response.json()
        except ValueError:
            detail = "Le workflow n8n a renvoyé une erreur."
        raise HTTPException(status_code=response.status_code, detail=detail)
    return Response(content=response.content, status_code=response.status_code, media_type=media_type)


@router.get("/feedback/metrics")
def feedback_metrics():
    return {"metrics": store.feedback_metrics()}


@router.get("/feedback/export")
def feedback_export():
    count = store.export_pairs()
    path = DATA / "preferences.jsonl"
    content = path.read_text(encoding="utf-8") if path.exists() else ""
    return PlainTextResponse(
        content,
        headers={"Content-Disposition": f'attachment; filename="preferences.jsonl"',
                 "X-Exported-Pairs": str(count)},
        media_type="application/x-ndjson",
    )
