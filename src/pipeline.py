# src/pipeline.py
import io, json, time
from collections import Counter
import imagehash, numpy as np
from PIL import Image
from .config import *
from .schemas import *
from .prompts import *
from .llm import call_json, call_text
from . import store

LIFE_KW = ("trapped", "coincé", "bloqué", "blessé", "injured", "unconscious", "inconscient", "bébé", "baby",
           "gas leak", "fuite de gaz", "electrocut", "نجدة", "مصاب")
_tc = _ic = _adv = _dense = None

def mime(b):
    return {"PNG": "image/png", "WEBP": "image/webp"}.get((Image.open(io.BytesIO(b)).format or "").upper(), "image/jpeg")

def hints(text, image):
    """Sorties de TES modèles entraînés, passées à l'agent Intake comme indices."""
    global _tc, _ic
    out = {}
    try:
        from transformers import pipeline as hf
        d = MODELS/TEXT_MODEL
        if text and d.exists():
            _tc = _tc or hf("text-classification", model=str(d), top_k=3, truncation=True)
            r = _tc(text[:500]); r = r[0] if isinstance(r[0], list) else r
            out["text_model"] = [(x["label"], round(x["score"], 2)) for x in r]
        d = MODELS/"image_clf"
        if image and d.exists():
            _ic = _ic or hf("image-classification", model=str(d), top_k=3)
            out["image_damage_model"] = [(x["label"], round(x["score"], 2))
                                         for x in _ic(Image.open(io.BytesIO(image)).convert("RGB"))]
    except Exception as e:
        out["note"] = f"modèles indisponibles : {str(e)[:80]}"
    return out

def find_duplicate(emb, ihash):
    for rid, eb, hh in store.db.execute(
            "SELECT id, emb, img_hash FROM reports WHERE ts > ? AND is_dup=0", (time.time() - 6 * 3600,)):
        cos = float(np.dot(emb, np.frombuffer(eb, dtype="float32"))) if (emb is not None and eb) else 0.0
        hd = (imagehash.hex_to_hash(ihash) - imagehash.hex_to_hash(hh)) if (ihash and hh) else 99
        if cos > DUP_COS or hd <= DUP_PHASH: return rid
    return None

def protocol_step(intake):
    """Self-RAG -> Advanced RAG -> Corrective RAG -> génération avec citations obligatoires."""
    global _adv, _dense
    if set(intake.needs) <= {"none"}:                                  # Self-RAG : rien à chercher
        return Protocol(actions=[], no_protocol_found=False), "skipped"
    from .rag import Retriever
    q = f"{intake.hazard_type} {' '.join(intake.needs)} {intake.summary_fr}"
    try:
        if LITE:
            _dense = _dense or Retriever("structure")
            cands = [c for c in _dense.search(q, 5) if c["score"] >= RAG_MIN_SCORE]
            verdict = "correct" if cands else "incorrect"
        else:
            from .rag_advanced import AdvancedRetriever, corrective
            _adv = _adv or AdvancedRetriever("structure")
            cands, verdict = corrective(intake.summary_fr, _adv.search(q, 5, hazard=intake.hazard_type))
    except Exception as e:                                            # index absent ou erreur : on n'invente rien
        return Protocol(actions=[], no_protocol_found=True), f"erreur_rag: {str(e)[:60]}"
    if verdict == "incorrect": return Protocol(actions=[], no_protocol_found=True), verdict
    from .rag_advanced import edge_reorder
    cands = edge_reorder(cands)
    ctx = "\n\n".join(f"[{c['id']}] ({c['source']}, p.{c.get('page', '?')}) {c['text']}" for c in cands)
    proto = call_json(PROTO_SYS, f"Situation : {intake.model_dump_json()}\nEXTRAITS :\n{ctx}", Protocol)
    valid = {c["id"] for c in cands}
    proto.actions = [a for a in proto.actions if a.source_id in valid]      # supprime les citations inventées
    proto.no_protocol_found = not proto.actions
    return proto, verdict

def dispatch_step(user_prompt):
    """CoT + self-consistency : N votes, le désaccord déclenche la revue humaine."""
    outs = [call_json(DISP_SYS, user_prompt, Dispatch, temperature=0.7 if SC_VOTES > 1 else 0.0) for _ in range(SC_VOTES)]
    (u, votes), = Counter(o.urgency for o in outs).most_common(1)
    d = next(o for o in outs if o.urgency == u)
    d.agreement = votes / len(outs)
    if votes < len(outs): d.needs_human_review = True
    return d

def run_report(text="", image=None, audio_path=None, chat_id="", audio_bytes=None, audio_name=""):
    t0, lang = time.time(), None
    transcription_status, transcription_error = ("none", None)
    if audio_path:
        from .voice import transcribe
        try:
            tr, lang = transcribe(audio_path, audio_name)
            text = (text + " " + tr).strip()
            transcription_status = "completed"
        except Exception as exc:
            transcription_status, transcription_error = "failed", str(exc)[:500]
            if not text:
                raise ValueError(f"Transcription audio impossible : {transcription_error}") from exc
    if not text and not image: raise ValueError("Signalement vide : texte, photo ou vocal requis.")
    low = text.lower()
    media = mime(image) if image else "image/jpeg"

    # 1. INTAKE : vision + texte + indices des modèles entraînés
    intake = call_json(INTAKE_SYS, f"<report>\n{text or '(aucun texte)'}\n</report>\nHINTS_ML: {json.dumps(hints(text, image))}",
                       Intake, image=image, media=media)
    if GUARDRAILS and any(k in low for k in LIFE_KW) and not ({"medical", "fire_rescue"} & set(intake.needs)):
        intake.needs.append("medical"); intake.confidence = min(intake.confidence, 0.5)   # danger vital manqué

    # 2. VERIFIER : doublons déterministes + crédibilité par LLM
    from .rag import embed
    emb = embed([text])[0] if text else None
    ihash = str(imagehash.phash(Image.open(io.BytesIO(image)))) if image else None
    dup_of = find_duplicate(emb, ihash)
    ver = call_json(VERIF_SYS, f"<report>\n{text}\n</report>\nIntake : {intake.model_dump_json()}",
                    Verification, image=image, media=media)
    if dup_of: ver.flags.append(f"doublon de #{dup_of}")

    # 3. PROTOCOLE
    proto, verdict = protocol_step(intake)

    # 4. DISPATCHER
    disp = dispatch_step(f"Intake : {intake.model_dump_json()}\nVérification : {ver.model_dump_json()}\n"
                         f"Protocole : {proto.model_dump_json()}")
    if GUARDRAILS:                                                  # règles de sécurité en code
        if intake.people_at_risk == "many" or any(k in low for k in LIFE_KW): disp.urgency = max(disp.urgency, 4)
        if ver.credibility < 0.3: disp.urgency = min(disp.urgency, 2); disp.needs_human_review = True
        if (intake.confidence < 0.5 or verdict == "ambiguous" or disp.urgency >= 4
                or (proto.no_protocol_found and disp.urgency >= 3)):
            disp.needs_human_review = True                          # humain dans la boucle
    status = "duplicate" if dup_of else ("pending_review" if disp.needs_human_review else "auto")
    lat = time.time() - t0
    cur = store.w("INSERT INTO reports(ts,chat_id,raw_text,lang,img_hash,emb,intake,verif,protocol,dispatch,is_dup,status,image,latency,audio,audio_name,transcription_status,transcription_error)"
                  " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (time.time(), chat_id, text, lang, ihash, emb.tobytes() if emb is not None else b"",
                   intake.model_dump_json(), ver.model_dump_json(), proto.model_dump_json(), disp.model_dump_json(),
                   int(bool(dup_of)), status, image, lat, audio_bytes, audio_name,
                   transcription_status, transcription_error))
    return {"id": cur.lastrowid, "transcript": text, "status": status, "duplicate": bool(dup_of),
            "transcription_status": transcription_status, "transcription_error": transcription_error,
            "intake": intake.model_dump(), "verification": ver.model_dump(), "protocol": proto.model_dump(),
            "dispatch": disp.model_dump(), "rag_verdict": verdict, "latency_s": round(lat, 1)}

def sitrep(hours=6):
    rows = store.db.execute("SELECT id, intake, dispatch FROM reports WHERE ts>? AND status!='rejected' AND is_dup=0 "
                            "ORDER BY ts DESC LIMIT 60", (time.time() - hours * 3600,)).fetchall()
    if not rows: return {"report": "Aucun signalement sur la période.", "n": 0}
    data = [{"id": r[0], "resume": json.loads(r[1])["summary_fr"], "danger": json.loads(r[1])["hazard_type"],
             "urgence": json.loads(r[2])["urgency"], "equipe": json.loads(r[2])["team"]} for r in rows]
    txt = call_text("Rédige un rapport de situation en français (zones et dangers, besoins, urgences, actions "
                    "prioritaires, incertitudes) à partir de ces signalements :\n" + json.dumps(data, ensure_ascii=False),
                    temperature=0.3, max_tokens=2048)
    return {"report": txt[:3500], "n": len(data)}
