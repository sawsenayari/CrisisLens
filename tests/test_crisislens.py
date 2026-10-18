"""Fast, isolated API/pipeline integration tests (Ollama and models are stubbed)."""
import hashlib
import io
import json
import sqlite3
import sys
import types
import uuid
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src import automation, pipeline, store, voice
from src import llm
from src.api import app
from src.schemas import Dispatch, Intake, Protocol, Verification


ROOT = Path(__file__).resolve().parents[1]
AUDIO_FIXTURE = ROOT / "test_audio.wav"
REAL_TRANSCRIBE = voice.transcribe


@pytest.fixture
def test_db(monkeypatch, tmp_path):
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    connection.execute("""
        CREATE TABLE reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, chat_id TEXT, raw_text TEXT,
            lang TEXT, img_hash TEXT, emb BLOB, intake TEXT NOT NULL, verif TEXT NOT NULL,
            protocol TEXT NOT NULL, dispatch TEXT NOT NULL, is_dup INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'pending_review', image BLOB, latency REAL DEFAULT 0,
            audio BLOB, audio_name TEXT, transcription_status TEXT DEFAULT 'none', transcription_error TEXT
        )
    """)
    monkeypatch.setattr(store, "db", connection)

    def fake_json(_system, _user, schema, **_kwargs):
        if schema is Intake:
            return Intake(hazard_type="flood", needs=["none"], confidence=0.9,
                          summary_fr="Signalement de test", visible_hazards=["flood"])
        if schema is Verification:
            return Verification(credibility=0.9, reasoning_fr="Test contrôlé")
        if schema is Protocol:
            return Protocol()
        if schema is Dispatch:
            return Dispatch(reasoning_fr="Test contrôlé", urgency=3, team="logistics")
        raise AssertionError(f"Unexpected schema: {schema}")

    def fake_embedding(texts, *_args, **_kwargs):
        vectors = []
        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).digest()
            vector = np.resize(np.frombuffer(digest, dtype=np.uint8).astype("float32") - 127.5, 384)
            norm = np.linalg.norm(vector)
            vectors.append(vector / norm if norm else vector)
        return np.asarray(vectors, dtype="float32")

    monkeypatch.setattr(pipeline, "call_json", fake_json)
    fake_rag = types.ModuleType("src.rag")
    fake_rag.embed = fake_embedding
    monkeypatch.setitem(sys.modules, "src.rag", fake_rag)
    monkeypatch.setattr(pipeline, "hints", lambda *_args: {})
    monkeypatch.setattr(pipeline, "protocol_step", lambda _intake: (Protocol(), "skipped"))
    monkeypatch.setattr(voice, "transcribe", lambda _path, _name="": ("Transcription simulée: rue inondée", "fr"))
    with TestClient(app) as client:
        yield client, connection
    connection.close()


def png_bytes(color=(20, 120, 220)):
    image = Image.new("RGB", (64, 64), color)
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def post_report(client, *, text="", image=None, audio=None, audio_name="incident.wav"):
    files = {}
    if image is not None:
        files["image"] = ("evidence.png", image, "image/png")
    if audio is not None:
        files["audio"] = (audio_name, audio, "audio/wav")
    return client.post("/report", data={"text": text, "chat_id": "pytest"}, files=files or None)


def test_api_health(test_db):
    client, _ = test_db
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_text_only_report_and_database_persistence(test_db):
    client, db = test_db
    response = post_report(client, text="Flood water is rising beside the school.")
    assert response.status_code == 200, response.text
    report = response.json()
    row = db.execute("SELECT raw_text, image, audio, transcription_status FROM reports WHERE id=?",
                     (report["id"],)).fetchone()
    assert row == ("Flood water is rising beside the school.", None, None, "none")


def test_audio_only_report_with_real_wav_and_status_persistence(test_db):
    client, db = test_db
    assert AUDIO_FIXTURE.is_file(), "Expected repository audio fixture test_audio.wav"
    audio_bytes = AUDIO_FIXTURE.read_bytes()
    response = post_report(client, audio=audio_bytes)
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["transcription_status"] == "completed"
    row = db.execute("SELECT raw_text, audio, audio_name, transcription_status, transcription_error "
                     "FROM reports WHERE id=?", (report["id"],)).fetchone()
    assert row[0] == "Transcription simulée: rue inondée"
    assert row[1] == audio_bytes
    assert row[2] == ".wav"
    assert row[3:] == ("completed", None)


def test_image_only_report_persists_original_blob(test_db):
    client, db = test_db
    image = png_bytes()
    response = post_report(client, image=image)
    assert response.status_code == 200, response.text
    row = db.execute("SELECT image, img_hash FROM reports WHERE id=?", (response.json()["id"],)).fetchone()
    assert row[0] == image
    assert row[1] is not None


def test_combined_text_audio_image_report(test_db):
    client, db = test_db
    audio = AUDIO_FIXTURE.read_bytes()
    image = png_bytes((190, 60, 30))
    response = post_report(client, text="The river entered the ground floor.", image=image, audio=audio)
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["transcription_status"] == "completed"
    row = db.execute("SELECT image, audio, raw_text FROM reports WHERE id=?", (report["id"],)).fetchone()
    assert row[0] == image and row[1] == audio
    assert "river entered" in row[2] and "Transcription simulée" in row[2]


@pytest.mark.parametrize(
    ("filename", "content", "limit", "expected"),
    [
        ("empty.wav", b"", None, "Fichier audio vide ou introuvable."),
        ("payload.exe", b"not audio", None, "Format audio non supporté."),
        ("large.wav", b"x" * 129, 128, "Fichier audio trop volumineux"),
    ],
)
def test_invalid_audio_is_rejected(test_db, monkeypatch, filename, content, limit, expected):
    client, _ = test_db
    monkeypatch.setattr(voice, "transcribe", REAL_TRANSCRIBE)
    if limit is not None:
        monkeypatch.setattr(voice, "MAX_AUDIO_BYTES", limit)
    response = post_report(client, audio=content, audio_name=filename)
    assert response.status_code == 400
    assert expected in response.json()["detail"]


def test_duplicate_detection_by_cosine_similarity(test_db):
    client, db = test_db
    text = "Flood water is covering the village road."
    first = post_report(client, text=text)
    second = post_report(client, text=text)
    assert first.status_code == second.status_code == 200
    assert not first.json()["duplicate"]
    assert second.json()["duplicate"]
    rows = db.execute("SELECT is_dup, status FROM reports ORDER BY id").fetchall()
    assert rows[1] == (1, "duplicate")


def test_duplicate_detection_by_phash(test_db, monkeypatch):
    client, db = test_db
    first_image = png_bytes()
    post_report(client, image=first_image)

    # Use different text embeddings so this asserts the perceptual-hash path.
    monkeypatch.setattr(sys.modules["src.rag"], "embed",
                        lambda texts, *_args, **_kwargs: np.eye(1, 384, dtype="float32"))
    response = post_report(client, text="A completely unrelated report.", image=first_image)
    assert response.status_code == 200, response.text
    assert response.json()["duplicate"]
    assert db.execute("SELECT COUNT(*) FROM reports WHERE is_dup=1").fetchone()[0] == 1


def test_automation_notification_is_deduplicated(test_db, monkeypatch, tmp_path):
    class FakeSMTP:
        sent = 0

        def __init__(self, *_args, **_kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def send_message(self, _message): self.sent += 1

    smtp = FakeSMTP()
    monkeypatch.setattr(automation, "STATE_PATH", tmp_path / "automation_state.json")
    monkeypatch.setattr(automation.smtplib, "SMTP", lambda *_args, **_kwargs: smtp)
    monkeypatch.setenv("SMTP_HOST", "localhost")
    monkeypatch.setenv("SMTP_PORT", "25")
    monkeypatch.setenv("ALERT_RECIPIENTS", "coordination@example.test")

    assert automation.notify("Test alert", "Test", "same-event") is True
    assert automation.notify("Test alert", "Test", "same-event") is False
    assert smtp.sent == 1
    assert json.loads((tmp_path / "automation_state.json").read_text(encoding="utf-8"))["alerts"]["same-event"]


def test_llama_text_model_uses_schema_json_without_sending_image(monkeypatch):
    sent = {}
    monkeypatch.setattr(llm, "OLLAMA_MODEL", "llama3.2:latest-schema-test")
    monkeypatch.setattr(llm, "_post", lambda _url, body: sent.update(body=body) or
                        {"message": {"content": '{"reasoning_fr":"ok","urgency":3,"team":"logistics"}'}})

    result = llm.call_json("dispatch", f"test situation {uuid.uuid4()}", Dispatch,
                           image=png_bytes(), retries=0)

    assert result.urgency == 3
    assert isinstance(sent["body"]["format"], dict)
    assert "images" not in sent["body"]["messages"][-1]


def test_vision_model_receives_image_bytes(monkeypatch):
    sent = {}
    monkeypatch.setattr(llm, "OLLAMA_MODEL", "llama3.2-vision:latest")
    monkeypatch.setattr(llm, "_post", lambda _url, body: sent.update(body=body) or
                        {"message": {"content": "ok"}})
    llm._ollama("", "describe", b"image-bytes", 0, False, None)
    assert sent["body"]["messages"][-1]["images"] == ["aW1hZ2UtYnl0ZXM="]
