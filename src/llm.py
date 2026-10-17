# src/llm.py
import base64, hashlib, json, re, sqlite3, time, requests
from .config import *

_c = sqlite3.connect(ROOT/"llm_cache.db", check_same_thread=False)
_c.execute("CREATE TABLE IF NOT EXISTS c(k TEXT PRIMARY KEY, v TEXT)")

class Busy(RuntimeError):
    """Modèle saturé (503) ou quota atteint (429) : on peut essayer un autre modèle."""

def _post(url, body, headers=None, tries=3):
    last = None
    for i in range(tries):
        r = requests.post(url, json=body, headers=headers or {}, timeout=300)
        if r.status_code in (429, 500, 503):
            last = r; time.sleep(min(2 * 2 ** i, 20)); continue
        if r.status_code >= 400: raise RuntimeError(f"Erreur API {r.status_code} : {r.text[:300]}")
        return r.json()
    raise Busy(f"Modèle saturé ou quota atteint ({last.status_code}) : {last.text[:200]}")

SAFETY = [{"category": c, "threshold": "BLOCK_NONE"} for c in
          ("HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH",
           "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT")]   # photos de blessés/dégâts

def _gemini(system, user, image, media, temp, as_json, max_tokens):
    parts = []
    if image: parts.append({"inline_data": {"mime_type": media, "data": base64.b64encode(image).decode()}})
    parts.append({"text": user})
    cfg = {"temperature": temp}
    if as_json: cfg["responseMimeType"] = "application/json"
    if max_tokens: cfg["maxOutputTokens"] = max_tokens
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": cfg, "safetySettings": SAFETY}
    if system: body["system_instruction"] = {"parts": [{"text": system}]}
    last = None
    for m in [GEMINI_MODEL] + [x for x in GEMINI_FALLBACKS if x != GEMINI_MODEL]:
        try:
            j = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                      body, {"x-goog-api-key": GEMINI_KEY})
            try:
                return "".join(p.get("text", "") for p in j["candidates"][0]["content"]["parts"] if not p.get("thought"))
            except (KeyError, IndexError):
                raise RuntimeError(f"Réponse Gemini vide ou bloquée : {str(j)[:300]}")
        except Busy as e:
            last = e; print(f"[llm] {m} indisponible ({str(e)[:70]}), essai du modèle suivant…")
    raise last

def _ollama(system, user, image, temp, as_json, max_tokens):
    msgs = ([{"role": "system", "content": system}] if system else [])
    m = {"role": "user", "content": user}
    if image: m["images"] = [base64.b64encode(image).decode()]
    msgs.append(m)
    opts = {"temperature": temp, **({"num_predict": max_tokens} if max_tokens else {})}
    body = {"model": OLLAMA_MODEL, "messages": msgs, "stream": False, "options": opts}
    if as_json: body["format"] = "json"
    return _post(f"{OLLAMA_URL}/api/chat", body)["message"]["content"]

def call_text(user, system="", image=None, media="image/jpeg", temperature=0.0,
              as_json=False, max_tokens=None, cache=True):
    use_cache = cache and temperature == 0
    k = hashlib.sha256(json.dumps([PROVIDER, GEMINI_MODEL if PROVIDER == "gemini" else OLLAMA_MODEL, system, user,
                       hashlib.md5(image).hexdigest() if image else "", as_json]).encode()).hexdigest()
    if use_cache:
        row = _c.execute("SELECT v FROM c WHERE k=?", (k,)).fetchone()
        if row: return row[0]
    out = (_gemini(system, user, image, media, temperature, as_json, max_tokens) if PROVIDER == "gemini"
           else _ollama(system, user, image, temperature, as_json, max_tokens))
    if use_cache:
        _c.execute("INSERT OR REPLACE INTO c VALUES(?,?)", (k, out)); _c.commit()
    return out

def call_json(system, user, schema, image=None, media="image/jpeg", temperature=0.0, retries=2):
    """Sortie structurée : JSON validé par Pydantic, avec relance en cas d'erreur."""
    sys_ = system + "\nRéponds UNIQUEMENT par un JSON valide conforme au schéma, sans markdown."
    full = f"{user}\n\nSCHÉMA JSON : {json.dumps(schema.model_json_schema(), ensure_ascii=False)}"
    last = None
    for i in range(retries + 1):
        raw = call_text(full + (f"\n(Ta réponse précédente était invalide : {last})" if last else ""),
                        sys_, image, media, temperature, as_json=True, cache=(i == 0))
        raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
        try: return schema.model_validate_json(raw)
        except Exception as e: last = str(e)[:200]
    raise ValueError(f"Sortie invalide après {retries + 1} essais : {last}")