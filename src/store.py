
# src/store.py
import json
import sqlite3
import time
from pathlib import Path

from .config import DB, DATA


# --------------------------------------------------
# 1. Connexion et initialisation SQLite
# --------------------------------------------------

db = sqlite3.connect(
    str(DB),
    timeout=30,
    check_same_thread=False,
)

db.execute("PRAGMA journal_mode=WAL")
db.execute("PRAGMA busy_timeout=30000")

db.execute("""
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    chat_id TEXT DEFAULT '',
    raw_text TEXT DEFAULT '',
    lang TEXT,
    img_hash TEXT,
    emb BLOB,
    intake TEXT NOT NULL,
    verif TEXT NOT NULL,
    protocol TEXT NOT NULL,
    dispatch TEXT NOT NULL,
    is_dup INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending_review',
    image BLOB,
    latency REAL DEFAULT 0,
    review_decision TEXT,
    human_urgency INTEGER DEFAULT 0,
    review_comment TEXT,
    reviewed_at REAL,
    ai_urgency INTEGER
    ,audio BLOB
    ,audio_name TEXT
    ,transcription_status TEXT DEFAULT 'none'
    ,transcription_error TEXT
)
""")

# Migration non destructive pour les bases déjà existantes.
columns = {
    row[1] for row in db.execute("PRAGMA table_info(reports)")
}

migrations = {
    "review_decision": "TEXT",
    "human_urgency": "INTEGER DEFAULT 0",
    "review_comment": "TEXT",
    "reviewed_at": "REAL",
    "ai_urgency": "INTEGER",
    "audio": "BLOB",
    "audio_name": "TEXT",
    "transcription_status": "TEXT DEFAULT 'none'",
    "transcription_error": "TEXT",
}

for column, definition in migrations.items():
    if column not in columns:
        db.execute(
            f"ALTER TABLE reports ADD COLUMN {column} {definition}"
        )

db.execute("""
CREATE INDEX IF NOT EXISTS idx_reports_ts
ON reports(ts)
""")

db.commit()


# --------------------------------------------------
# 2. Écriture SQL
# --------------------------------------------------

def w(sql, params=()):
    """Exécute une requête d'écriture et valide la transaction."""
    cursor = db.execute(sql, params)
    db.commit()
    return cursor


# --------------------------------------------------
# 3. Validation humaine
# --------------------------------------------------

def review(rid, decision, human_urgency=0, comment=""):
    """
    Enregistre une validation humaine.
    L'urgence initiale de l'IA est conservée séparément.
    """
    decision = decision.strip().lower()

    decisions = {
        "approve": "approved",
        "approved": "approved",
        "reject": "rejected",
        "rejected": "rejected",
    }

    if decision not in decisions:
        raise ValueError(
            "decision doit être approve/approved ou reject/rejected"
        )

    if not isinstance(human_urgency, int) or not 0 <= human_urgency <= 5:
        raise ValueError("human_urgency doit être compris entre 0 et 5")

    row = db.execute(
        """
        SELECT dispatch, ai_urgency
        FROM reports
        WHERE id = ?
        """,
        (rid,),
    ).fetchone()

    if row is None:
        raise ValueError(f"Signalement #{rid} introuvable")

    try:
        dispatch = json.loads(row[0])
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Dispatch JSON invalide") from exc

    if not isinstance(dispatch, dict):
        raise ValueError("Format dispatch invalide")

    # Capture la prédiction avant de la modifier.
    # Si le signalement est revu, on garde la première prédiction.
    ai_urgency = row[1]
    if ai_urgency is None:
        ai_urgency = dispatch.get("urgency")

    if ai_urgency is not None:
        try:
            ai_urgency = int(ai_urgency)
        except (TypeError, ValueError):
            ai_urgency = None

    if human_urgency > 0:
        dispatch["urgency"] = human_urgency

    dispatch["needs_human_review"] = False

    status = (
        "rejected"
        if decisions[decision] == "rejected"
        else "auto"
    )

    db.execute(
        """
        UPDATE reports
        SET dispatch = ?,
            status = ?,
            review_decision = ?,
            human_urgency = ?,
            review_comment = ?,
            reviewed_at = ?,
            ai_urgency = ?
        WHERE id = ?
        """,
        (
            json.dumps(dispatch, ensure_ascii=False),
            status,
            decisions[decision],
            human_urgency,
            comment,
            time.time(),
            ai_urgency,
            rid,
        ),
    )
    db.commit()


# --------------------------------------------------
# 4. Statistiques de feedback humain
# --------------------------------------------------

def feedback_metrics():
    """
    Compare les urgences initialement prédites par l'IA
    aux urgences renseignées par les évaluateurs humains.

    Les signalements sans les deux valeurs sont exclus.
    """
    rows = db.execute("""
        SELECT ai_urgency, human_urgency
        FROM reports
        WHERE review_decision IN ('approved', 'rejected')
          AND ai_urgency BETWEEN 1 AND 5
          AND human_urgency BETWEEN 1 AND 5
    """).fetchall()

    if not rows:
        return None

    n = len(rows)
    errors = [human - ai for ai, human in rows]

    agreement = sum(error == 0 for error in errors) / n
    mean_absolute_error = sum(abs(e) for e in errors) / n
    under_triage = sum(error > 0 for error in errors) / n
    over_triage = sum(error < 0 for error in errors) / n

    return {
        "n": n,
        "accord": agreement,
        "erreur_abs_moyenne": mean_absolute_error,
        "sous_triage": under_triage,
        "sur_triage": over_triage,
    }


# --------------------------------------------------
# 5. Export de préférences au format JSONL
# --------------------------------------------------

def export_pairs():
    """
    Exporte des exemples de préférences au format JSONL.

    Pour limiter les faux labels, on ne retient que les rapports
    approuvés dont l'urgence humaine diffère de la prédiction IA.

    chosen : sortie avec urgence corrigée par l'humain.
    rejected : sortie initiale de l'IA.

    Ce sont des préférences faibles dérivées des corrections,
    pas des préférences explicites recueillies séparément.
    """
    rows = db.execute("""
        SELECT id, raw_text, intake, dispatch,
               ai_urgency, human_urgency
        FROM reports
        WHERE review_decision = 'approved'
          AND ai_urgency BETWEEN 1 AND 5
          AND human_urgency BETWEEN 1 AND 5
          AND ai_urgency != human_urgency
          AND raw_text IS NOT NULL
          AND TRIM(raw_text) != ''
        ORDER BY reviewed_at
    """).fetchall()

    DATA.mkdir(parents=True, exist_ok=True)
    output_path = DATA / "preferences.jsonl"

    count = 0

    with output_path.open("w", encoding="utf-8") as f:
        for rid, raw_text, intake_json, dispatch_json, ai_u, human_u in rows:
            try:
                intake = json.loads(intake_json)
                original_dispatch = json.loads(dispatch_json)
            except (TypeError, json.JSONDecodeError):
                continue

            # Le dispatch enregistré contient l'urgence corrigée.
            # On reconstruit explicitement les deux alternatives.
            corrected_dispatch = dict(original_dispatch)
            corrected_dispatch["urgency"] = int(human_u)

            rejected_dispatch = dict(original_dispatch)
            rejected_dispatch["urgency"] = int(ai_u)

            prompt = (
                "Évalue et priorise ce signalement de crise.\n"
                f"Signalement : {raw_text}\n"
                "Analyse initiale : "
                + json.dumps(intake, ensure_ascii=False)
            )

            pair = {
                "prompt": prompt,
                "chosen": json.dumps(
                    corrected_dispatch, ensure_ascii=False
                ),
                "rejected": json.dumps(
                    rejected_dispatch, ensure_ascii=False
                ),
                "metadata": {
                    "report_id": rid,
                    "source": "human_urgency_correction",
                    "ai_urgency": int(ai_u),
                    "human_urgency": int(human_u),
                },
            }

            f.write(json.dumps(pair, ensure_ascii=False) + "\n")
            count += 1

    return count

def pending_older(minutes=0):
    """Signalements en attente de validation depuis au moins `minutes` minutes."""
    now = time.time()
    out = []
    for rid, ts, intake, disp in db.execute(
            "SELECT id, ts, intake, dispatch FROM reports WHERE status='pending_review' ORDER BY ts").fetchall():
        age = (now - ts) / 60
        if age < minutes: continue
        i, d = json.loads(intake), json.loads(disp)
        out.append({"id": rid, "age_min": round(age), "urgency": d["urgency"], "team": d["team"],
                    "hazard": i["hazard_type"], "summary": i["summary_fr"]})
    return out

def recent_stats(minutes=30):
    """Compteurs par danger sur les dernières minutes (les doublons sont comptés à part)."""
    rows = db.execute("SELECT intake, dispatch, is_dup FROM reports WHERE ts > ?",
                      (time.time() - minutes * 60,)).fetchall()
    by = {}
    for intake, disp, dup in rows:
        h, u = json.loads(intake)["hazard_type"], json.loads(disp)["urgency"]
        b = by.setdefault(h, {"total": 0, "urgent": 0, "duplicates": 0, "max_urgency": 0})
        if dup: b["duplicates"] += 1; continue
        b["total"] += 1; b["urgent"] += int(u >= 4); b["max_urgency"] = max(b["max_urgency"], u)
    pend = db.execute("SELECT COUNT(*) FROM reports WHERE status='pending_review'").fetchone()[0]
    return {"minutes": minutes, "by_hazard": by, "pending": pend}
