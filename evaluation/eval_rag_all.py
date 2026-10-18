"""Evaluate Recall@k and MRR for each locally available retrieval system."""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import EVAL, MODELS
from src.rag import Retriever


gold = json.loads((EVAL / "rag_gold.json").read_text(encoding="utf-8"))
systems = {}
for name in ("fixed", "structure", "subchunk"):
    folder = MODELS / f"rag_{name}"
    if (folder / "vectors.npy").is_file() and (folder / "chunks.json").is_file():
        systems[f"{name}"] = Retriever(name)

# The advanced hybrid/reranked path uses the structure index plus its local
# cross-encoder. Keep it in the comparison when its dependencies are available.
try:
    from src.rag_advanced import AdvancedRetriever

    if "structure" in systems:
        class OfflineAdvancedRetriever:
            def __init__(self):
                self.retriever = AdvancedRetriever("structure")

            def search(self, query, k):
                return self.retriever.search(query, k, rewrite=False)

        systems["advanced"] = OfflineAdvancedRetriever()
except Exception as exc:
    print(f"advanced: skipped (retriever unavailable: {exc})")


def is_hit(chunk, query):
    text = chunk.get("text", "").casefold()
    return chunk.get("source") == query["source"] and any(word.casefold() in text for word in query["keywords"])


if not systems:
    raise RuntimeError("Aucun index RAG local disponible sous models/rag_*/.")

results = {}
for name, retriever in systems.items():
    recall_hits = {1: 0, 3: 0, 5: 0}
    reciprocal_rank = 0.0
    started = time.perf_counter()
    for query in gold:
        candidates = retriever.search(query["q"], 5)
        hit_positions = [index for index, chunk in enumerate(candidates) if is_hit(chunk, query)]
        for k in recall_hits:
            recall_hits[k] += int(any(position < k for position in hit_positions))
        if hit_positions:
            reciprocal_rank += 1 / (hit_positions[0] + 1)

    count = len(gold)
    result = {f"Recall@{k}": round(value / count, 3) for k, value in recall_hits.items()}
    result["MRR"] = round(reciprocal_rank / count, 3)
    result["seconds_per_query"] = round((time.perf_counter() - started) / count, 2)
    result["queries"] = count
    results[name] = result
    print(f"{name}: {result}")

(EVAL / "res_rag.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"\nSaved metrics to {EVAL / 'res_rag.json'}")
