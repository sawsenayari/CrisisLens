# src/rag_advanced.py : Advanced RAG (réécriture, HyDE, hybride BM25+dense, rerank) + Corrective RAG
import re
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder
from .config import RERANKER, LITE
from .rag import Retriever
from .llm import call_json
from .schemas import Rewrite, Grades
from .prompts import REWRITE_SYS, GRADE_SYS

def rrf(rank_lists, k=60):                                  # Reciprocal Rank Fusion
    sc = {}
    for rl in rank_lists:
        for r, cid in enumerate(rl): sc[cid] = sc.get(cid, 0) + 1 / (k + r + 1)
    return sorted(sc, key=sc.get, reverse=True)

def edge_reorder(chunks):                                   # "lost in the middle" : meilleurs extraits aux bords
    out, l, r = [None] * len(chunks), 0, len(chunks) - 1
    for i, c in enumerate(chunks):
        if i % 2 == 0: out[l] = c; l += 1
        else: out[r] = c; r -= 1
    return out

class AdvancedRetriever:
    def __init__(self, name="structure"):
        self.dense = Retriever(name)
        self.by_id = {c["id"]: c for c in self.dense.chunks}
        self.tok = lambda t: re.findall(r"\w+", t.lower())
        self.bm25 = BM25Okapi([self.tok(c["text"]) for c in self.dense.chunks])
        self.rerank = CrossEncoder(RERANKER)
        self.last_rewrite = None

    def search(self, question, k=5, hazard=None, rewrite=True, max_per_doc=2):
        queries, q_en = [question], question
        self.last_rewrite = None
        if rewrite and not LITE:                            # pré-retrieval : réécriture + expansion + HyDE
            try:
                rw = call_json(REWRITE_SYS, f"Requête : {question}", Rewrite)
                self.last_rewrite = rw
                queries += rw.queries_en + ([rw.hypothetical_passage] if rw.hypothetical_passage else [])
                q_en = rw.queries_en[0] if rw.queries_en else question
            except Exception as e:
                print(f"[rag_advanced] réécriture ignorée : {str(e)[:200]}")
        dense, bm = [], []
        for q in queries:
            dense.append([c["id"] for c in self.dense.search(q, 15)])
            sc = self.bm25.get_scores(self.tok(q))
            bm.append([self.dense.chunks[i]["id"] for i in sc.argsort()[::-1][:15]])
        cands = [self.by_id[i] for i in rrf(dense + bm)[:20]]
        if hazard and hazard not in ("unknown", "other"):   # filtre métadonnées : danger identique en priorité
            tagged = [c for c in cands if c.get("hazard") == hazard]
            if len(tagged) >= 3:
                cands = tagged + [c for c in cands if c.get("hazard") == "general"][:5]
        scores = self.rerank.predict([(q_en, c["text"][:1500]) for c in cands])    # post-retrieval : rerank
        ranked = [{**c, "score": float(s)} for c, s in sorted(zip(cands, scores), key=lambda x: -x[1])]
        out, per = [], {}
        for c in ranked:                                    # diversité : au plus max_per_doc passages par document
            if per.get(c["source"], 0) >= max_per_doc: continue
            per[c["source"]] = per.get(c["source"], 0) + 1
            out.append(c)
            if len(out) == k: break
        return out

def corrective(situation, chunks):
    """Corrective RAG : on note chaque extrait avant de générer. Pas de repli web (sécurité > couverture)."""
    if not chunks: return [], "incorrect"
    ctx = "\n".join(f"[{i}] {c['text'][:700]}" for i, c in enumerate(chunks))
    g = call_json(GRADE_SYS, f"Situation : {situation}\nEXTRAITS :\n{ctx}", Grades).grades
    keep = [c for c, x in zip(chunks, g) if x == "correct"]
    amb = [c for c, x in zip(chunks, g) if x == "ambiguous"]
    if keep: return keep, "correct"
    if amb: return amb, "ambiguous"
    return [], "incorrect"