"""Shared validation for report uploads from both the legacy UI and web API."""
import io
import os
from pathlib import Path

from PIL import Image, UnidentifiedImageError


MAX_IMAGE_BYTES = int(os.getenv("MAX_IMAGE_BYTES", str(25 * 1024 * 1024)))
MAX_AUDIO_BYTES = int(os.getenv("MAX_AUDIO_BYTES", str(25 * 1024 * 1024)))
SUPPORTED_AUDIO_EXTENSIONS = {".ogg", ".oga", ".mp3", ".wav", ".m4a", ".webm", ".flac"}
SUPPORTED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


def validate_image(data: bytes | None, filename: str = "") -> None:
    if data is None:
        return
    if not data:
        raise ValueError("Fichier image vide ou introuvable.")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError(f"Fichier image trop volumineux (maximum {MAX_IMAGE_BYTES // (1024 * 1024)} Mo).")
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in SUPPORTED_IMAGE_FORMATS:
                raise ValueError("Format image non supporté. Utilisez JPEG, PNG ou WEBP.")
            image.verify()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Fichier image invalide ou illisible.") from exc


def validate_audio(data: bytes | None, filename: str = "") -> None:
    if data is None:
        return
    if not data:
        raise ValueError("Fichier audio vide ou introuvable.")
    if len(data) > MAX_AUDIO_BYTES:
        raise ValueError(f"Fichier audio trop volumineux (maximum {MAX_AUDIO_BYTES // (1024 * 1024)} Mo).")
    suffix = Path(filename).suffix.lower()
    if not suffix and filename.startswith("."):
        suffix = filename.lower()
    if suffix and suffix not in SUPPORTED_AUDIO_EXTENSIONS:
        raise ValueError("Format audio non supporté. Utilisez OGG, MP3, WAV, M4A, WEBM ou FLAC.")
