"""Docker-free CrisisLens automation: incoming alerts, SLA escalation, and surge detection."""
import argparse
import json
import logging
import os
import smtplib
import time
from email.message import EmailMessage

from . import store

LOG = logging.getLogger("crisislens.automation")
SLA = {5: 5, 4: 10, 3: 30, 2: 60, 1: 120}
SURGE = {"total": 4, "urgent": 2, "duplicates": 2}
STATE_PATH = store.DATA / "automation_state.json"


def _state():
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"alerts": {}}


def _save(state):
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def notify(subject, body, key):
    state = _state()
    if key in state["alerts"]:
        return False
    host = os.getenv("SMTP_HOST", "")
    if not host:
        LOG.warning("SMTP_HOST absent; alert not sent: %s", subject)
        return False
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.getenv("SMTP_FROM", "crisislens@localhost")
    message["To"] = os.getenv("ALERT_RECIPIENTS", "").replace(";", ",")
    if not message["To"]:
        LOG.warning("ALERT_RECIPIENTS absent; alert not sent: %s", subject)
        return False
    message.set_content(body)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "25")), timeout=10) as smtp:
        if os.getenv("SMTP_STARTTLS", "0") == "1":
            smtp.starttls()
        user, password = os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
        if user and password:
            smtp.login(user, password)
        smtp.send_message(message)
    state["alerts"][key] = time.time()
    _save(state)
    return True


def incoming_alerts():
    rows = store.db.execute(
        "SELECT id, raw_text, intake, dispatch FROM reports WHERE is_dup=0 ORDER BY id DESC LIMIT 100"
    ).fetchall()
    sent = 0
    for rid, text, intake_json, dispatch_json in rows:
        intake, dispatch = json.loads(intake_json), json.loads(dispatch_json)
        urgency = dispatch["urgency"]
        if urgency < 3:
            continue
        label = "Pré-alerte équipe" if urgency >= 4 else "Alerte grave"
        if notify(f"[{label}] CrisisLens #{rid}",
                  f"Signalement #{rid}\nUrgence: U{urgency}\nÉquipe: {dispatch['team']}\n{text}",
                  f"report:{rid}:{label}"):
            sent += 1
    return sent


def overdue_alerts(now=None):
    now = now or time.time()
    sent = 0
    for rid, ts, intake_json, dispatch_json in store.db.execute(
        "SELECT id, ts, intake, dispatch FROM reports WHERE status='pending_review'"
    ):
        dispatch, intake = json.loads(dispatch_json), json.loads(intake_json)
        if (now - ts) / 60 < SLA.get(dispatch["urgency"], 120):
            continue
        if notify(f"[Validation en retard] CrisisLens #{rid}",
                  f"Le signalement #{rid} attend une validation depuis {(now-ts)/60:.0f} minutes.\n"
                  f"{intake['summary_fr']}", f"sla:{rid}"):
            sent += 1
    return sent


def surge_alerts(minutes=30):
    since = time.time() - minutes * 60
    grouped = {}
    for intake_json, dispatch_json, duplicate in store.db.execute(
        "SELECT intake, dispatch, is_dup FROM reports WHERE ts>?", (since,)
    ):
        intake, dispatch = json.loads(intake_json), json.loads(dispatch_json)
        bucket = grouped.setdefault(intake["hazard_type"], {"total": 0, "urgent": 0, "duplicates": 0})
        bucket["duplicates" if duplicate else "total"] += 1
        bucket["urgent"] += int(not duplicate and dispatch["urgency"] >= 4)
    sent = 0
    for hazard, counts in grouped.items():
        if any(counts[key] >= threshold for key, threshold in SURGE.items()):
            if notify(f"[Pic d'activité] CrisisLens {hazard}", json.dumps(counts), f"surge:{hazard}:{int(since // 600)}"):
                sent += 1
    return sent


def run_once():
    return {"incoming": incoming_alerts(), "overdue": overdue_alerts(), "surge": surge_alerts()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="run all workflows once")
    parser.add_argument("--interval", type=int, default=int(os.getenv("AUTOMATION_INTERVAL_SECONDS", "300")))
    args = parser.parse_args()
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    while True:
        LOG.info("automation result: %s", run_once())
        if args.once:
            return
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
