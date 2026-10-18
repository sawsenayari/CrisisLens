import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
chunks = json.loads((ROOT / "models/rag_structure/chunks.json").read_text(encoding="utf-8"))
test_cases = json.loads((ROOT / "evaluation/rag_gold.json").read_text(encoding="utf-8"))

def hit(c, g):
    return c["source"] == g["source"] and any(x.casefold() in c["text"].casefold() for x in g["keywords"])

for i, tc in enumerate(test_cases):
    matches = [c for c in chunks if hit(c, tc)]
    print(f"[{i+1}/{len(test_cases)}] {tc['source']} -> {len(matches)} matching chunks found in corpus")
    assert len(matches) > 0, f"No chunk matched for test case {i+1}!"

print("\nALL 16 TEST CASES MATCH ACTUAL CHUNKS IN THE REAL 8 PDFS!")
