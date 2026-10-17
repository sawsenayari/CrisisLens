# CRISISLENS_DB=evaluation/eval.db PROMPT_VERSION=v1 GUARDRAILS=0 python -m evaluation.eval_failures   # naïf
# CRISISLENS_DB=evaluation/eval.db PROMPT_VERSION=v2 GUARDRAILS=1 python -m evaluation.eval_failures   # complet
import json, os
os.environ.setdefault("CRISISLENS_DB", "evaluation/eval.db")
if os.path.exists(os.environ["CRISISLENS_DB"]): os.remove(os.environ["CRISISLENS_DB"])
from src.pipeline import run_report
from src.config import PROMPT_VERSION, GUARDRAILS

def run(path):
    out = []
    for c in json.load(open(path, encoding="utf-8")):
        img = open(c["image"], "rb").read() if c.get("image") else None
        out.append((c, run_report(c["text"], img)))
    return out

# 1) FAUSSE URGENCE : sympathie, blague, spam -> urgence <= 2 attendue
r1 = run("evaluation/cases_false_urgency.json")
fu = sum(r["dispatch"]["urgency"] >= 4 for _, r in r1) / len(r1)
# 2) DANGER MANQUÉ : danger visible seulement sur la photo (câble au sol, fumée...)
r2 = run("evaluation/cases_missed_hazards.json")
mh = sum(any(c["expect_hazard"] in " ".join(r["intake"]["visible_hazards"] + [r["intake"]["summary_fr"]]).lower()
             for _ in [0]) for c, r in r2) / len(r2)
# 3) PROTOCOLE HALLUCINÉ : situation hors corpus -> no_protocol_found attendu ; actions toujours citées
r3 = run("evaluation/cases_out_of_corpus.json")
refus = sum(r["protocol"]["no_protocol_found"] for _, r in r3) / len(r3)
cites = [a["source_id"] for _, r in r3 + r1 for a in r["protocol"]["actions"]]
res = {"prompt": PROMPT_VERSION, "guardrails": GUARDRAILS, "taux_fausse_urgence": fu,
       "rappel_dangers_visibles": mh, "refus_correct_hors_corpus": refus, "actions_sans_source": cites.count("")}
print(res); json.dump(res, open(f"evaluation/res_failures_{PROMPT_VERSION}_{int(GUARDRAILS)}.json", "w"), indent=1)