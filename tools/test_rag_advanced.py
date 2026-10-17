# tools/test_rag_advanced.py
#   python -m tools.test_rag_advanced ["question"] [--corrective]
import sys
from src.rag import Retriever
from src.rag_advanced import AdvancedRetriever, corrective

args = [a for a in sys.argv[1:] if not a.startswith("--")]
q = args[0] if args else "L'eau monte dans ma rue, que faire ?"
HAZARD = "flood"        # changez selon la question : fire, earthquake, storm

def show(title, res):
    print(f"\n=== {title} ===")
    for c in res:
        print(f"{c['score']:.2f} | {c['source'][:34]} p.{c.get('page', '?')} | {c.get('hazard')} | {c.get('title', '')[:40]}")
        print("     ", c["text"][:140].replace("\n", " "))

print("Question :", q)
show("NAÏF (structure, similarité seule)", Retriever("structure").search(q, 4))
R = AdvancedRetriever("structure")
show("ADVANCED sans réécriture (hybride + rerank)", R.search(q, k=4, hazard=HAZARD, rewrite=False))
res = R.search(q, k=4, hazard=HAZARD, rewrite=True)
if R.last_rewrite:
    print("\nReformulations :", R.last_rewrite.queries_en)
    print("Passage hypothétique :", R.last_rewrite.hypothetical_passage[:200])
show("ADVANCED complet (réécriture + HyDE + hybride + rerank)", res)
if "--corrective" in sys.argv:
    keep, verdict = corrective(q, res)
    print(f"\nCorrective RAG : verdict={verdict} | {len(keep)} extrait(s) retenu(s)")
    for c in keep: print("   retenu :", c["source"][:34], "|", c.get("title", "")[:50])