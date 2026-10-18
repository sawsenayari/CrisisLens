"""Non-destructive tests for the additive React-facing API adapter."""
import io
import json
import sqlite3
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src import frontend_api, store
from src.api import app


@pytest.fixture
def client_db(monkeypatch):
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.execute("""
        CREATE TABLE reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, chat_id TEXT DEFAULT '',
            raw_text TEXT DEFAULT '', lang TEXT, img_hash TEXT, emb BLOB,
            intake TEXT NOT NULL, verif TEXT NOT NULL, protocol TEXT NOT NULL,
            dispatch TEXT NOT NULL, is_dup INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'pending_review', image BLOB, latency REAL DEFAULT 0,
            review_decision TEXT, human_urgency INTEGER DEFAULT 0, review_comment TEXT,
            reviewed_at REAL, ai_urgency INTEGER, audio BLOB, audio_name TEXT,
            transcription_status TEXT DEFAULT 'none', transcription_error TEXT
        )
    """)
    monkeypatch.setattr(store, "db", db)

    def seed(*, text, urgency=3, team="logistics", hazard="flood", status="pending_review",
             duplicate=0, image=None, audio=None, audio_name=None, review=None, age_seconds=30):
        intake = {"hazard_type": hazard, "summary_fr": f"Résumé {text}", "needs": ["evacuation"],
                  "visible_hazards": ["water"]}
        dispatch = {"urgency": urgency, "team": team, "reasoning_fr": "reasoning",
                    "needs_human_review": status == "pending_review", "agreement": 0.67}
        protocol = {"actions": [{"step_fr": "Évacuer", "source_id": "Sphere.pdf#S1"}],
                    "no_protocol_found": False}
        verification = {"credibility": 0.8, "flags": [], "reasoning_fr": "cohérent"}
        review = review or (None, None, None, None, None)
        cur = db.execute(
            "INSERT INTO reports(ts,raw_text,intake,verif,protocol,dispatch,is_dup,status,image,latency,"
            "review_decision,human_urgency,review_comment,reviewed_at,ai_urgency,audio,audio_name,"
            "transcription_status,transcription_error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (time.time() - age_seconds, text, json.dumps(intake), json.dumps(verification),
             json.dumps(protocol), json.dumps(dispatch), duplicate, status, image, 1.25,
             *review, audio, audio_name, "completed" if audio else "none", None),
        )
        db.commit()
        return cur.lastrowid

    with TestClient(app) as client:
        yield client, db, seed
    db.close()


def image_png():
    out = io.BytesIO()
    Image.new("RGB", (16, 16), (20, 80, 140)).save(out, format="PNG")
    return out.getvalue()


def test_reports_are_paginated_filtered_and_do_not_return_blobs(client_db):
    client, _db, seed = client_db
    seed(text="flood near school", urgency=5)
    seed(text="fire at warehouse", urgency=3, hazard="fire", status="auto")
    seed(text="duplicate flood", urgency=5, duplicate=1, status="duplicate")

    response = client.get("/reports", params={"q": "school", "urgency": 5, "status": "pending_review"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["urgency"] == 5
    assert body["items"][0]["has_image"] is False
    assert "image" not in body["items"][0]


def test_report_detail_exposes_review_metadata_and_media_routes(client_db):
    client, _db, seed = client_db
    image = image_png()
    audio = b"fake wav bytes"
    report_id = seed(
        text="person trapped", urgency=5, image=image, audio=audio, audio_name=".wav",
        review=("approved", 4, "rescued", time.time(), 5),
    )

    detail = client.get(f"/reports/{report_id}")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["intake"]["hazard_type"] == "flood"
    assert payload["protocol"]["actions"][0]["source_id"] == "Sphere.pdf#S1"
    assert payload["review"]["decision"] == "approved"
    assert payload["has_image"] and payload["has_audio"]

    image_response = client.get(payload["image_url"])
    audio_response = client.get(payload["audio_url"])
    assert image_response.status_code == 200
    assert image_response.content == image
    assert image_response.headers["content-type"] == "image/png"
    assert audio_response.status_code == 200
    assert audio_response.content == audio
    assert audio_response.headers["content-type"].startswith("audio/")


def test_dashboard_summary_uses_stored_reports(client_db):
    client, _db, seed = client_db
    seed(text="critical flood", urgency=5, age_seconds=600)
    seed(text="ordinary fire", urgency=2, hazard="fire", status="auto")
    seed(text="repeat flood", urgency=4, duplicate=1, status="duplicate")

    response = client.get("/dashboard/summary")
    assert response.status_code == 200
    summary = response.json()
    assert summary["totals"]["reports"] == 3
    assert summary["totals"]["critical"] == 2
    assert summary["totals"]["pending_review"] == 1
    assert summary["totals"]["duplicates"] == 1
    assert {item["label"] for item in summary["hazard_distribution"]} == {"flood", "fire"}


def test_human_review_submission_persists_using_existing_store_logic(client_db):
    client, db, seed = client_db
    report_id = seed(text="review me", urgency=5, age_seconds=20)
    response = client.post(
        f"/review/{report_id}",
        data={"decision": "approved", "human_urgency": "4", "comment": "Operator confirmed lower urgency."},
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    row = db.execute("SELECT status,review_decision,human_urgency,review_comment,ai_urgency,dispatch FROM reports WHERE id=?",
                     (report_id,)).fetchone()
    assert row[:5] == ("auto", "approved", 4, "Operator confirmed lower urgency.", 5)
    assert json.loads(row[5])["urgency"] == 4


def test_report_n8n_proxy_forwards_validated_multipart(monkeypatch, client_db):
    client, _db, _seed = client_db
    monkeypatch.setattr(frontend_api, "N8N_URL", "http://n8n.test")
    captured = {}

    def fake_post(url, **kwargs):
        captured.update(url=url, **kwargs)
        return SimpleNamespace(status_code=200, content=b'{"id":91}',
                               headers={"content-type": "application/json"})

    monkeypatch.setattr(frontend_api.requests, "post", fake_post)
    response = client.post(
        "/report_n8n",
        data={"text": "test report", "chat_id": "frontend-test"},
        files={"image": ("evidence.png", image_png(), "image/png")},
    )
    assert response.status_code == 200
    assert response.json() == {"id": 91}
    assert captured["url"] == "http://n8n.test/webhook/crisislens"
    assert captured["data"]["chat_id"] == "frontend-test"
    assert captured["files"]["image"][0] == "evidence.png"
    assert captured["timeout"] == 1200


def test_report_n8n_proxy_rejects_invalid_image_before_forwarding(client_db):
    client, _db, _seed = client_db
    response = client.post(
        "/report_n8n", data={"text": "bad image"},
        files={"image": ("evidence.png", b"not an image", "image/png")},
    )
    assert response.status_code == 400
    assert "image" in response.json()["detail"].lower()


def test_optional_mailpit_status_and_cors(client_db, monkeypatch):
    client, _db, _seed = client_db
    monkeypatch.setattr(frontend_api, "MAILPIT_ENABLED", False)
    assert client.get("/alerts").json() == {"enabled": False, "messages": []}
    options = client.options(
        "/reports", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    )
    assert options.status_code == 200
    assert options.headers["access-control-allow-origin"] == "http://localhost:5173"
