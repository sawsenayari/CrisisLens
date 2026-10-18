"""Inventory the existing corpus without downloading or modifying source files."""
import hashlib
import json
import re
import sys
from pathlib import Path

import fitz

from .config import CORPUS, DATA


def _languages(text):
    languages = []
    if re.search(r"[\u0600-\u06ff]", text):
        languages.append("ar")
    if re.search(r"\b(le|la|les|des|une|dans|pour|aux)\b", text.lower()):
        languages.append("fr")
    if re.search(r"\b(the|and|for|with|warning|emergency)\b", text.lower()):
        languages.append("en")
    return languages or ["unknown"]


def inspect_pdf(path):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    item = {
        "filename": path.name,
        "title": None,
        "issuing_organization": None,
        "publication_date": None,
        "original_url": None,
        "language": None,
        "hazards": [],
        "format": path.suffix.lower().lstrip("."),
        "size_bytes": path.stat().st_size,
        "sha256": digest,
        "pages": None,
        "text_characters": 0,
        "ingestion_status": "error",
        "processing_error": None,
    }
    try:
        with fitz.open(path) as doc:
            text = "\n".join(page.get_text() for page in doc)
            metadata = doc.metadata or {}
            item["title"] = metadata.get("title") or None
            item["pages"] = len(doc)
            item["text_characters"] = len(text.strip())
            item["language"] = _languages(text)
            lower_name = path.stem.lower()
            item["hazards"] = [hazard for marker, hazard in (
                ("inond", "flood"), ("flood", "flood"), ("incend", "fire"),
                ("fire", "fire"), ("catast", "multi-hazard"), ("multi-ris", "multi-hazard"),
                ("urgenc", "general-emergency"), ("humanit", "humanitarian"),
            ) if marker in lower_name]
            item["ingestion_status"] = "ok" if item["text_characters"] else "empty"
    except Exception as exc:
        item["processing_error"] = str(exc)
    return item


def build_manifest(output=None):
    output = Path(output or DATA / "corpus_manifest.json")
    items = [inspect_pdf(path) for path in sorted(CORPUS.iterdir())
             if path.is_file() and path.suffix.lower() == ".pdf"]
    manifest = {"corpus": str(CORPUS), "documents": items}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    result = build_manifest(sys.argv[1] if len(sys.argv) > 1 else None)
    print(json.dumps({"documents": len(result["documents"]), "output": str(DATA / "corpus_manifest.json")}, ensure_ascii=False))
