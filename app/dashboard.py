# app/dashboard.py   —   streamlit run app/dashboard.py
import json, mimetypes, os, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pandas as pd, plotly.express as px, requests, streamlit as st
import streamlit.components.v1 as components
from src import store

API = os.getenv("API_URL", "http://localhost:8000")
N8N = os.getenv("N8N_URL", "http://localhost:5678")
MAILPIT = os.getenv("MAILPIT_URL", "http://localhost:8025")
MAILPIT_ENABLED = os.getenv("MAILPIT_ENABLED", "0") == "1"

# Ces seuils doivent rester identiques à ceux des workflows n8n ② et ③
SLA = {5: 5, 4: 10, 3: 30, 2: 60, 1: 120}                 # minutes d'attente tolérées par niveau d'urgence
SURGE = {"total": 4, "urgent": 2, "duplicates": 2}         # seuils d'alerte de pic d'activité
SURGE_MIN = 30                                             # fenêtre d'observation (minutes)

COL = {5: "#FF4B3E", 4: "#FF8A3D", 3: "#FFB020", 2: "#2ECC71", 1: "#2ECC71"}
LAB = {5: "CRITIQUE", 4: "URGENT", 3: "GRAVE", 2: "MODÉRÉ", 1: "INFO"}
ICON = {"flood": "🌊", "fire": "🔥", "earthquake": "🏚️", "storm": "🌪️", "other": "⚠️", "unknown": "❔"}
HAZ_FR = {"flood": "Inondation", "fire": "Incendie", "earthquake": "Séisme", "storm": "Tempête",
          "other": "Autre", "unknown": "Inconnu"}
ALERT_TYPES = [("🚨", "Pré-alerte équipe", "#FF4B3E"), ("⚠", "Alerte grave", "#FFB020"),
               ("⏳", "Validation requise", "#22D3EE"), ("🕵", "Signalement douteux", "#8FA3C4"),
               ("⏰", "Validation en retard", "#FF8A3D"), ("📈", "Pic d'activité", "#FF8A3D")]
SCENARIOS = {
    "U5 · vie en danger": "URGENT: water is up to the ceiling, my grandmother cannot move and we are trapped on the first floor, please send a boat",
    "U3 · dégâts graves": "The bridge on the main road collapsed after the flood, the road is cut but nobody is hurt",
    "U1 · message de soutien": "Thoughts and prayers to everyone affected by the floods",
    "Douteux · spam": "WIN a free phone!!! click here http://bit.ly/xxx #flood #giveaway",
    "Incendie · enfants": "Huge wildfire behind our village, flames are 100 m from the houses, children are still here, smoke everywhere",
    "Doublon A": "Street flooded near the school, water 1 meter high, cars floating",
    "Doublon B": "Water 1 meter high near the school, cars are floating, street flooded",
}

st.set_page_config(page_title="CrisisLens", page_icon="🛰️", layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&family=JetBrains+Mono:wght@500;700&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
.hero { background: linear-gradient(135deg,#142038 0%,#0B1220 65%); border:1px solid #1E2A44; border-radius:16px;
        padding:18px 24px; margin-bottom:14px; }
.hero h1 { margin:0; font-weight:800; letter-spacing:-.5px; }
.hero p { margin:4px 0 0; color:#8FA3C4; }
.card { background:#111A2E; border:1px solid #1E2A44; border-left:6px solid var(--c); border-radius:12px;
        padding:12px 16px; margin-bottom:10px; }
.badge { font-family:'JetBrains Mono',monospace; font-weight:700; padding:2px 10px; border-radius:999px;
         color:#0B1220; background:var(--c); margin-right:8px; }
.meta { color:#8FA3C4; font-size:.82rem; font-family:'JetBrains Mono',monospace; }
.tag { display:inline-block; border:1px solid #2A3A5C; border-radius:6px; padding:0 8px; margin-right:6px;
       font-size:.78rem; color:#BCD0F0; }
.chip { display:inline-block; border:1px solid var(--c); color:var(--c); border-radius:999px; padding:3px 14px;
        margin-right:8px; font-size:.85rem; font-family:'JetBrains Mono',monospace; }
.banner { background:#2A1A1A; border:1px solid #FF4B3E; border-left:6px solid #FF4B3E; border-radius:12px;
          padding:10px 16px; margin-bottom:12px; }
.panel { background:#111A2E; border:1px solid #1E2A44; border-radius:14px; padding:14px 18px; }
[data-testid="stMetricValue"] { font-family:'JetBrains Mono',monospace; }
</style>""", unsafe_allow_html=True)

# ---------------------------------------------------------------- accès aux services
def ping(url):
    try: return requests.get(url, timeout=2).ok
    except Exception: return False

@st.cache_data(ttl=10)
def services():
    result = {"API CrisisLens": ping(f"{API}/health"), "n8n": ping(f"{N8N}/healthz")}
    if MAILPIT_ENABLED:
        result["Boîte mail (Mailpit)"] = ping(f"{MAILPIT}/api/v1/info")
    return result

def mail_fetch():
    if not MAILPIT_ENABLED:
        return None
    try:
        r = requests.get(f"{MAILPIT}/api/v1/messages", params={"limit": 500}, timeout=4)
        return r.json().get("messages", [])
    except Exception:
        return None

@st.cache_data(ttl=3)
def mail_list(): return mail_fetch()

def mail_html(mid):
    if not MAILPIT_ENABLED:
        return ""
    try: return requests.get(f"{MAILPIT}/api/v1/message/{mid}", timeout=5).json().get("HTML", "")
    except Exception: return ""

def alert_kind(subject):
    for p, name, color in ALERT_TYPES:
        if subject[:1] == p[0]: return name, color
    return "Autre", "#8FA3C4"

def alerts_for(rid, msgs):
    return [m for m in (msgs or []) if re.search(rf"#{rid}\b", m.get("Subject", ""))]

def when(iso):
    return pd.to_datetime(iso, utc=True).tz_convert("Africa/Tunis").strftime("%d/%m %H:%M:%S")

def transcription_label(status, error=None):
    labels = {"completed": "✅ transcription terminée", "failed": "❌ transcription échouée",
              "pending": "⏳ transcription en cours", "none": "— aucun audio"}
    label = labels.get(status or "none", status or "—")
    return f"{label} · {error}" if status == "failed" and error else label

def trigger(path, demo=False):
    try:
        r = requests.post(f"{N8N}/webhook/{path}", json={"source": "dashboard", "demo": demo}, timeout=30)
        return r.ok, r.text[:200]
    except Exception as e:
        return False, str(e)

def run_workflow(path, label, demo):
    before = len(mail_fetch() or [])
    ok, msg = trigger(path, demo)
    if not ok:
        st.error(f"Déclenchement impossible : {msg}. Le workflow est-il actif dans n8n ? "
                 f"(URL : {N8N}/webhook/{path})")
        return
    with st.spinner("n8n travaille…"): time.sleep(4)
    new = len(mail_fetch() or []) - before
    st.cache_data.clear()
    if new > 0: st.success(f"{label} exécuté : {new} email(s) envoyé(s). Voir le journal ci-dessous.")
    else: st.info(f"{label} exécuté : rien à signaler (seuils non atteints, ou cas déjà alerté).")

def send_report(text, img, aud, via_n8n):
    files = {}
    if img: files["image"] = (img.name, img.getvalue(), img.type)
    if aud: files["audio"] = (aud.name, aud.getvalue(), aud.type or "audio/ogg")
    url = f"{N8N}/webhook/crisislens" if via_n8n else f"{API}/report"
    return requests.post(url, data={"text": text, "chat_id": "dashboard"}, files=files or None, timeout=1200)

# ---------------------------------------------------------------- calculs locaux (mêmes règles que n8n)
def pending_list():
    now, out = time.time(), []
    for rid, ts, intake, disp in store.db.execute(
            "SELECT id, ts, intake, dispatch FROM reports WHERE status='pending_review' ORDER BY ts").fetchall():
        i, d = json.loads(intake), json.loads(disp)
        age, lim = (now - ts) / 60, SLA.get(d["urgency"], 60)
        out.append({"id": rid, "age": age, "limit": lim, "late": age >= lim, "urgency": d["urgency"],
                    "team": d["team"], "hazard": i["hazard_type"], "summary": i["summary_fr"]})
    return out

def surge_stats(minutes=SURGE_MIN):
    rows = store.db.execute("SELECT intake, dispatch, is_dup FROM reports WHERE ts > ?",
                            (time.time() - minutes * 60,)).fetchall()
    by = {}
    for intake, disp, dup in rows:
        h, u = json.loads(intake)["hazard_type"], json.loads(disp)["urgency"]
        b = by.setdefault(h, {"total": 0, "urgent": 0, "duplicates": 0, "max_u": 0})
        if dup: b["duplicates"] += 1; continue
        b["total"] += 1; b["urgent"] += int(u >= 4); b["max_u"] = max(b["max_u"], u)
    return by

@st.cache_data(ttl=4)
def load():
    df = pd.read_sql("SELECT id, ts, raw_text, intake, verif, protocol, dispatch, is_dup, status, latency, "
                     "image, audio, audio_name, transcription_status, transcription_error "
                     "FROM reports ORDER BY ts DESC", store.db)
    if df.empty: return df
    for k in ("intake", "verif", "protocol", "dispatch"): df[k] = df[k].apply(json.loads)
    df["urgency"] = df.dispatch.apply(lambda d: d["urgency"]); df["team"] = df.dispatch.apply(lambda d: d["team"])
    df["hazard"] = df.intake.apply(lambda d: d["hazard_type"])
    df["time"] = pd.to_datetime(df.ts, unit="s", utc=True).dt.tz_convert("Africa/Tunis")
    return df

# ---------------------------------------------------------------- barre latérale
with st.sidebar:
    st.header("⚙️ Paramètres")
    via_n8n = st.checkbox("Envoyer les signalements via n8n (alertes email)", value=True)
    if st.button("🔄 Actualiser"): st.cache_data.clear(); st.rerun()
    mail_label = MAILPIT if MAILPIT_ENABLED else "SMTP configuré dans n8n"
    st.caption(f"API : {API}\n\nn8n : {N8N}\n\nAlertes : {mail_label}")

# ---------------------------------------------------------------- en-tête, KPI, bandeau d'alerte
df, msgs, pend, surge = load(), mail_list(), pending_list(), surge_stats()
late = [p for p in pend if p["late"]]
hot = {h: b for h, b in surge.items() if b["total"] >= SURGE["total"] or b["urgent"] >= SURGE["urgent"]
       or b["duplicates"] >= SURGE["duplicates"]}

st.markdown('<div class="hero"><h1>🛰️ CrisisLens</h1><p>Assistant de triage de catastrophes : photo, texte, voix '
            '→ vérification → protocole → dispatch → alertes</p></div>', unsafe_allow_html=True)
if late or hot:
    items = []
    if late: items.append(f"⏰ <b>{len(late)}</b> validation(s) humaine(s) en retard")
    for h, b in hot.items():
        items.append(f"📈 pic d'activité <b>{HAZ_FR.get(h, h)}</b> ({b['total']} signalements, "
                     f"{b['urgent']} urgents, {b['duplicates']} doublons)")
    st.markdown('<div class="banner">🚨 ' + " &nbsp;·&nbsp; ".join(items) +
                " — voir l'onglet <b>Centre d'alertes</b></div>", unsafe_allow_html=True)

k = st.columns(6)
k[0].metric("Signalements", len(df))
k[1].metric("Urgence ≥ 4", int((df.urgency >= 4).sum()) if len(df) else 0)
k[2].metric("À valider", len(pend))
k[3].metric("En retard (SLA)", len(late))
k[4].metric("Doublons filtrés", int(df.is_dup.sum()) if len(df) else 0)
k[5].metric("Alertes email", len(msgs) if msgs is not None else "—")

t1, t2, t3, t4, t5 = st.tabs(["📡 Flux en direct", "🧑‍⚖️ Validation humaine", "🚨 Centre d'alertes",
                              "📊 Analyse & rapport", "🧪 Nouveau signalement"])

# ---------------------------------------------------------------- 1. flux
with t1:
    if df.empty: st.info("Aucun signalement. Utilisez l'onglet « Nouveau signalement ».")
    else:
        for _, r in df[df.is_dup == 0].head(40).iterrows():
            c = COL[r.urgency]
            st_tag = {"pending_review": "⏳ à valider", "auto": "🤖 auto", "approved": "✅ validé",
                      "rejected": "❌ rejeté"}.get(r.status, r.status)
            n_mail = len(alerts_for(int(r.id), msgs))
            mail_tag = f' · ✉️ {n_mail} alerte(s)' if n_mail else ""
            evidence_tags = []
            if r.image is not None: evidence_tags.append("📷 photo")
            if r.audio is not None:
                evidence_tags.append("🎤 audio")
                evidence_tags.append(transcription_label(r.transcription_status, r.transcription_error))
            evidence_html = f'<br><span class="meta">{" · ".join(evidence_tags)}</span>' if evidence_tags else ""
            st.markdown(f"""<div class="card" style="--c:{c}"><span class="badge">U{r.urgency} · {LAB[r.urgency]}</span>
            <b>{r.team.upper()}</b> {ICON.get(r.hazard, '')} {HAZ_FR.get(r.hazard, r.hazard)}
            <span class="meta">&nbsp;#{r.id} · {r.time:%d/%m %H:%M} · {st_tag}{mail_tag}</span><br>
            {r.intake['summary_fr']}<br>{''.join(f'<span class="tag">{h}</span>' for h in r.intake['visible_hazards'][:5])}
            {evidence_html}</div>""", unsafe_allow_html=True)

# ---------------------------------------------------------------- 2. validation humaine
with t2:
    if not pend: st.success("Rien à valider.")
    for p in pend:
        row = df[df.id == p["id"]]
        if row.empty: continue
        r = row.iloc[0]
        flag = " · ⏰ EN RETARD" if p["late"] else ""
        with st.expander(f"#{r.id} · U{r.urgency} · {r.team} · {r.intake['summary_fr'][:80]}{flag}", expanded=p["late"]):
            st.progress(min(p["age"] / p["limit"], 1.0),
                        text=f"⏱ en attente depuis {p['age']:.0f} min · délai cible U{p['urgency']} : {p['limit']} min"
                             + (" · EN RETARD, la coordination est alertée par email" if p["late"] else ""))
            a, b = st.columns(2)
            if r.image is not None: a.image(r.image, caption="Photo originale jointe", width="stretch")
            if r.audio is not None:
                a.markdown(f"**Audio original** · {r.audio_name or 'fichier audio'}")
                audio_type = mimetypes.guess_type(r.audio_name or "")[0] or "audio/wav"
                a.audio(bytes(r.audio), format=audio_type)
                if r.transcription_status == "failed":
                    a.error(transcription_label(r.transcription_status, r.transcription_error))
                else:
                    a.caption(transcription_label(r.transcription_status, r.transcription_error))
            a.markdown("**Transcription / message du citoyen**")
            a.write(r.raw_text or "(pas de texte transcrit)")
            a.markdown("**Intake**"); a.json(r.intake); a.markdown("**Vérification**"); a.json(r.verif)
            b.markdown("**Actions (avec sources)**")
            if r.protocol["no_protocol_found"]: b.warning("Aucun protocole fiable trouvé : décision humaine.")
            for x in r.protocol["actions"]: b.write(f"• {x['step_fr']}  `{x['source_id']}`")
            b.markdown("**Raisonnement du dispatcher**"); b.write(r.dispatch["reasoning_fr"])
            b.caption(f"Accord des votes : {r.dispatch.get('agreement', 1):.0%}")
            sent = alerts_for(int(r.id), msgs)
            if sent:
                b.markdown("**✉️ Alertes déjà envoyées**")
                for m in sent:
                    n, _ = alert_kind(m["Subject"]); b.write(f"• {n} → {', '.join(x['Address'] for x in m['To'])}")
            hu = b.slider("Urgence réelle (feedback)", 1, 5, int(r.urgency), key=f"hu{r.id}")
            cm = b.text_input("Commentaire", key=f"cm{r.id}")
            ok, ko = b.columns(2)
            if ok.button("✅ Approuver", key=f"ok{r.id}"):
                store.review(int(r.id), "approved", hu, cm); st.cache_data.clear(); st.rerun()
            if ko.button("❌ Rejeter", key=f"ko{r.id}"):
                store.review(int(r.id), "rejected", hu, cm); st.cache_data.clear(); st.rerun()

# ---------------------------------------------------------------- 3. centre d'alertes
with t3:
    st.subheader("État des services")
    sv = services()
    st.markdown("".join(f'<span class="chip" style="--c:{"#2ECC71" if ok else "#FF4B3E"}">● {n} : '
                        f'{"en ligne" if ok else "hors ligne"}</span>' for n, ok in sv.items()), unsafe_allow_html=True)
    if not sv["n8n"]:
        st.warning("n8n est hors ligne. Lancez-le localement avec `n8n start` ou consultez n8n/README.md.")
    elif not MAILPIT_ENABLED:
        st.info("Mailpit est désactivé. Les alertes peuvent être envoyées par le SMTP configuré dans n8n.")

    st.subheader("Alertes actives")
    a1, a2 = st.columns(2)
    with a1:
        st.markdown("**⏰ Validations humaines (délais cibles)**")
        if not pend: st.success("Aucune validation en attente.")
        for p in sorted(pend, key=lambda x: -x["age"]):
            c = "#FF4B3E" if p["late"] else "#2ECC71"
            st.markdown(f'<div class="card" style="--c:{c}"><b>#{p["id"]}</b> · U{p["urgency"]} · {p["team"]} · '
                        f'attente {p["age"]:.0f} / {p["limit"]} min {"· <b>EN RETARD</b>" if p["late"] else ""}<br>'
                        f'<span class="meta">{p["summary"][:90]}</span></div>', unsafe_allow_html=True)
    with a2:
        st.markdown(f"**📈 Activité par danger ({SURGE_MIN} dernières minutes)**")
        if not surge: st.success("Aucune activité récente.")
        for h, b in surge.items():
            st.markdown(f"{ICON.get(h, '')} **{HAZ_FR.get(h, h)}**" + ("  🔴 pic détecté" if h in hot else ""))
            for key, label in (("total", "Signalements"), ("urgent", "Urgents (U≥4)"), ("duplicates", "Doublons")):
                v, t = b[key], SURGE[key]
                st.progress(min(v / t, 1.0), text=f"{label} : {v} / seuil {t}")

    st.subheader("Automatisations n8n")
    demo = st.checkbox("Mode démonstration : ignorer les délais et abaisser les seuils", value=False,
                       help="Utile pour montrer l'alerte sans attendre le délai réel.")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown('<div class="panel"><b>① Entrée & alertes</b><br><span class="meta">À chaque signalement</span><br><br>'
                    'Triage par les 4 agents, puis emails : pré-alerte équipe (U4-U5), alerte grave (U3), validation '
                    'requise, signalement douteux.<br><br>👉 Onglet « Nouveau signalement ».</div>', unsafe_allow_html=True)
    with c2:
        st.markdown('<div class="panel"><b>② Escalade des validations</b><br><span class="meta">Automatique toutes les 5 min</span><br><br>'
                    'Prévient la coordination quand une validation humaine dépasse son délai : U5 5 min, U4 10 min, '
                    'U3 30 min.</div>', unsafe_allow_html=True)
        if st.button("⏰ Contrôler les retards maintenant", width="stretch"):
            run_workflow("crisislens-sla", "Contrôle des retards", demo)
    with c3:
        st.markdown('<div class="panel"><b>③ Détection de pics</b><br><span class="meta">Automatique toutes les 10 min</span><br><br>'
                    'Repère un danger qui concentre beaucoup de signalements, d\'urgences ou de doublons : zone '
                    'probablement très touchée.</div>', unsafe_allow_html=True)
        if st.button("📈 Détecter les pics maintenant", width="stretch"):
            run_workflow("crisislens-surge", "Détection de pics", demo)

    st.subheader("Journal des alertes envoyées")
    msgs_now = mail_list()
    if msgs_now is None: st.error("Boîte mail injoignable (Mailpit).")
    elif not msgs_now: st.info("Aucun email envoyé pour l'instant.")
    else:
        names = [n for _, n, _ in ALERT_TYPES]
        pick = st.multiselect("Filtrer par type", names, default=names)
        rows = []
        for m in msgs_now:
            n, _ = alert_kind(m["Subject"])
            if n in pick or (n == "Autre" and not pick):
                rows.append({"Heure": when(m["Created"]), "Type": n,
                             "Destinataire": ", ".join(x["Address"] for x in m["To"]), "Objet": m["Subject"], "_id": m["ID"]})
        if rows:
            st.dataframe(pd.DataFrame(rows).drop(columns="_id"), width="stretch", hide_index=True)
            st.caption("Contenu des 5 derniers emails :")
            for r_ in rows[:5]:
                with st.expander(f'{r_["Heure"]} · {r_["Type"]} · {r_["Objet"][:80]}'):
                    components.html(mail_html(r_["_id"]) or "<i>Contenu indisponible</i>", height=520, scrolling=True)
        else: st.info("Aucun email pour ces filtres.")
        if st.button("🗑 Vider la boîte mail de démonstration"):
            try: requests.delete(f"{MAILPIT}/api/v1/messages", timeout=5)
            except Exception: pass
            st.cache_data.clear(); st.rerun()

# ---------------------------------------------------------------- 4. analyse
with t4:
    if len(df):
        c1, c2 = st.columns(2)
        c1.plotly_chart(px.histogram(df, x="urgency", color="team", template="plotly_dark",
                                     title="Urgence par équipe"), width="stretch")
        c2.plotly_chart(px.pie(df, names="hazard", template="plotly_dark", title="Types de catastrophe"),
                        width="stretch")
    if st.button("Générer le rapport de situation"):
        try: st.write(requests.get(f"{API}/sitrep", params={"hours": 6}, timeout=300).json()["report"])
        except Exception as e: st.error(f"API injoignable : {e}")
    st.subheader("Feedback humain (étape RLHF : collecte de préférences)")
    m = store.feedback_metrics()
    if m:
        cols = st.columns(4)
        cols[0].metric("Accord humain/IA", f"{m['accord']:.0%}"); cols[1].metric("Erreur abs. moy.", round(m["erreur_abs_moyenne"], 2))
        cols[2].metric("Sous-triage", f"{m['sous_triage']:.0%}"); cols[3].metric("Sur-triage", f"{m['sur_triage']:.0%}")
        if st.button("Exporter les paires de préférences (JSONL)"):
            st.success(f"{store.export_pairs()} paires écrites dans data/preferences.jsonl")
    else: st.caption("Pas encore de feedback : validez des signalements dans l'onglet « Validation humaine ».")

# ---------------------------------------------------------------- 5. nouveau signalement
with t5:
    ex = st.selectbox("Charger un exemple", ["(écrire un message)"] + list(SCENARIOS))
    txt = st.text_area("Message", value=SCENARIOS.get(ex, ""), key=f"txt_{ex}", height=100,
                       placeholder="Ex : L'eau monte dans ma rue, ma voisine âgée est coincée au 1er étage")
    img = st.file_uploader("Photo", type=["jpg", "jpeg", "png"])
    aud = st.file_uploader("Message vocal", type=["ogg", "oga", "mp3", "wav", "m4a"])
    st.caption("Mode : " + ("via n8n → alertes email automatiques" if via_n8n else "direct vers l'API (aucune alerte email)"))
    if st.button("Envoyer au pipeline", type="primary"):
        try:
            with st.spinner("Les 4 agents travaillent…"):
                r = send_report(txt, img, aud, via_n8n)
        except Exception as e:
            st.error(f"Envoi impossible : {e}"); r = None
        if r is not None:
            if not r.ok:
                st.error(f"Erreur {r.status_code} : {r.text[:300]}")
                if via_n8n and r.status_code == 404: st.info("Le workflow ① est-il actif dans n8n ?")
            else:
                j = r.json(); d, i = j["dispatch"], j["intake"]
                st.markdown(f"""<div class="card" style="--c:{COL[d['urgency']]}"><span class="badge">U{d['urgency']} ·
                {LAB[d['urgency']]}</span><b>{d['team'].upper()}</b> · signalement #{j['id']} · statut : {j['status']}<br>
                {i['summary_fr']}</div>""", unsafe_allow_html=True)
                if aud:
                    status = j.get("transcription_status", "unknown")
                    if status == "completed":
                        st.success("✅ Audio enregistré et transcription terminée.")
                    elif status == "failed":
                        st.error(f"Audio enregistré, mais transcription échouée : {j.get('transcription_error') or 'erreur inconnue'}")
                    else:
                        st.info(f"État de transcription : {status}")
                    if j.get("transcript"):
                        st.markdown("**Texte transcrit envoyé au triage**")
                        st.write(j["transcript"])
                if j.get("duplicate"): st.info("Doublon détecté : aucune alerte envoyée, il compte dans la détection de pics.")
                if via_n8n and not j.get("duplicate"):
                    found = []
                    with st.spinner("Recherche des alertes envoyées…"):
                        for _ in range(8):
                            found = alerts_for(j["id"], mail_fetch())
                            if found: break
                            time.sleep(1.5)
                    st.cache_data.clear()
                    if found:
                        st.success(f"✉️ {len(found)} alerte(s) déclenchée(s) pour ce signalement :")
                        for mm in found:
                            n, _ = alert_kind(mm["Subject"])
                            st.write(f"• **{n}** → {', '.join(x['Address'] for x in mm['To'])} : {mm['Subject']}")
                    else:
                        st.info("Aucune alerte email : urgence faible, sous les seuils d'alerte.")
                with st.expander("Détail complet du triage"): st.json(j)
