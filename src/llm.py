# src/llm.py
"""Local Ollama client with schema-constrained output and safe image handling."""
import base64
import hashlib
import json
import re
import sqlite3
import time

import requests

from .config import OLLAMA_MODEL, OLLAMA_URL, ROOT


_cache_db = sqlite3.connect(ROOT / "llm_cache.db", check_same_thread=False)
_cache_db.execute("CREATE TABLE IF NOT EXISTS c(k TEXT PRIMARY KEY, v TEXT)")
_cache_db.commit()


class Busy(RuntimeError):
    """Ollama is temporarily overloaded and requests were exhausted."""


def _post(url, body, tries=3):
    last = None
    for attempt in range(tries):
        try:
            response = requests.post(url, json=body, timeout=300)
        except requests.RequestException as exc:
            last = exc
            if attempt + 1 < tries:
                time.sleep(min(2 * 2**attempt, 20))
                continue
            raise RuntimeError(f"Ollama injoignable sur {OLLAMA_URL}: {exc}") from exc
        if response.status_code in (429, 500, 503):
            last = response
            if attempt + 1 < tries:
                time.sleep(min(2 * 2**attempt, 20))
                continue
            raise Busy(f"Ollama est saturé ({response.status_code}) : {response.text[:200]}")
        if response.status_code >= 400:
            raise RuntimeError(f"Erreur Ollama {response.status_code} : {response.text[:300]}")
        try:
            return response.json()
        except ValueError as exc:
            raise RuntimeError("Ollama a renvoyé une réponse qui n'est pas du JSON.") from exc
    raise Busy(f"Ollama est temporairement indisponible : {last}")


def _supports_vision():
    """Only send image bytes to models that advertise vision in their name."""
    name = OLLAMA_MODEL.casefold()
    return "vision" in name or name.startswith(("llava", "bakllava", "moondream"))


def _ollama(system, user, image, temp, as_json, max_tokens, json_schema=None):
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    message = {"role": "user", "content": user}
    if image and _supports_vision():
        message["images"] = [base64.b64encode(image).decode("ascii")]
    messages.append(message)

    options = {"temperature": temp}
    if max_tokens:
        options["num_predict"] = max_tokens
    body = {"model": OLLAMA_MODEL, "messages": messages, "stream": False, "options": options}
    if json_schema is not None:
        body["format"] = json_schema
    elif as_json:
        body["format"] = "json"

    result = _post(f"{OLLAMA_URL.rstrip('/')}/api/chat", body)
    try:
        return result["message"]["content"]
    except (KeyError, TypeError) as exc:
        raise RuntimeError(f"Réponse Ollama incomplète : {str(result)[:300]}") from exc


def call_text(user, system="", image=None, media="image/jpeg", temperature=0.0,
              as_json=False, max_tokens=None, cache=True, json_schema=None):
    """Generate text with Ollama. Images are sent only to vision-capable models."""
    use_cache = cache and temperature == 0
    key_payload = ["ollama-v2", OLLAMA_MODEL, system, user, media,
                   hashlib.sha256(image).hexdigest() if image else "", as_json, json_schema]
    key = hashlib.sha256(json.dumps(key_payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    if use_cache:
        row = _cache_db.execute("SELECT v FROM c WHERE k=?", (key,)).fetchone()
        if row:
            return row[0]

    output = _ollama(system, user, image, temperature, as_json, max_tokens, json_schema)
    if use_cache:
        _cache_db.execute("INSERT OR REPLACE INTO c VALUES(?,?)", (key, output))
        _cache_db.commit()
    return output


def _json_candidate(raw):
    """Tolerate a markdown fence or a short preamble without accepting invalid JSON."""
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw.strip(), flags=re.IGNORECASE)
    try:
        json.loads(cleaned)
        return cleaned
    except json.JSONDecodeError:
        start = min((i for i in (cleaned.find("{"), cleaned.find("[")) if i >= 0), default=-1)
        if start >= 0:
            end = max(cleaned.rfind("}"), cleaned.rfind("]"))
            if end >= start:
                candidate = cleaned[start:end + 1]
                json.loads(candidate)
                return candidate
        raise


def call_json(system, user, schema, image=None, media="image/jpeg", temperature=0.0, retries=2):
    """Return a Pydantic-validated object using Ollama's native JSON Schema mode."""
    schema_dict = schema.model_json_schema()
    system_prompt = system + "\nRéponds uniquement par un objet JSON conforme au schéma fourni."
    last_error = None
    for attempt in range(retries + 1):
        prompt = user
        if last_error:
            prompt += f"\n\nLa réponse précédente était invalide ({last_error}). Corrige-la."
        raw = call_text(prompt, system_prompt, image=image, media=media,
                        temperature=temperature, as_json=True, cache=(attempt == 0),
                        json_schema=schema_dict)
        try:
            return schema.model_validate_json(_json_candidate(raw))
        except Exception as exc:
            last_error = str(exc)[:300]
    raise ValueError(f"Sortie Ollama invalide après {retries + 1} essais : {last_error}")
