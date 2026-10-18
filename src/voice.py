# src/voice.py : Whisper local (gratuit). 1er lancement : télécharge le modèle configuré.
import os
from pathlib import Path

from faster_whisper import WhisperModel

_w = None
MAX_AUDIO_BYTES = int(os.getenv("MAX_AUDIO_BYTES", str(25 * 1024 * 1024)))
SUPPORTED_AUDIO_EXTENSIONS = {".ogg", ".oga", ".mp3", ".wav", ".m4a", ".webm", ".flac"}


def validate_audio(path, original_name=""):
    """Validate a local upload before handing it to the decoder."""
    file_path = Path(path)
    if not file_path.is_file() or file_path.stat().st_size == 0:
        raise ValueError("Fichier audio vide ou introuvable.")
    if file_path.stat().st_size > MAX_AUDIO_BYTES:
        raise ValueError(f"Fichier audio trop volumineux (maximum {MAX_AUDIO_BYTES // (1024 * 1024)} Mo).")
    raw = original_name or file_path.name
    suffix = Path(raw).suffix.lower()
    if not suffix and raw.startswith("."):
        suffix = raw.lower()
    if suffix and suffix not in SUPPORTED_AUDIO_EXTENSIONS:
        raise ValueError("Format audio non supporté. Utilisez OGG, MP3, WAV, M4A, WEBM ou FLAC.")


def transcribe(path, original_name=""):
    global _w
    validate_audio(path, original_name)
    _w = _w or WhisperModel(
        os.getenv("WHISPER_MODEL", "small"),
        device=os.getenv("WHISPER_DEVICE", "auto"),
        compute_type=os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
    )
    segments, info = _w.transcribe(path)
    text = " ".join(segment.text for segment in segments).strip()
    if not text:
        raise ValueError("La transcription audio est vide.")
    return text, info.language