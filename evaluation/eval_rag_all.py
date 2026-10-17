
import json, time
from src.rag import Retriever
from src.rag_advanced import AdvancedRetriever

gold = json.load(open("evaluation/rag_gold.json", encoding="utf-8"))
systems = {"1_fixed": Retriever("fixed"), "2_structure": Retriever("structure"),
           "3_subchunk": Retriever("subchunk"), "4_query_indexing": Retriever("queryidx"),
           "5_summary": Retriever("summary"), "6_advanced": AdvancedRetriever("structure")}
hit = lambda c, g: c["source"] == g["source"] and any(x.lower() in c["text"].lower() for x in g["keywords"])
res = {}
for name, R in systems.items():
    rk, rr, t0 = {1: 0, 3: 0, 5: 0}, 0.0, time.time()
    for g in gold:
        ok = [hit(c, g) for c in R.search(g["q"], 5)]
        for k in rk: rk[k] += any(ok[:k])
        rr += next((1 / (i + 1) for i, o in enumerate(ok) if o), 0)
    n = len(gold)
    res[name] = {**{f"R@{k}": round(v / n, 3) for k, v in rk.items()}, "MRR": round(rr / n, 3),
                 "s/requête": round((time.time() - t0) / n, 2)}
    print(name, res[name])
json.dump(res, open("evaluation/res_rag.json", "w"), indent=1)