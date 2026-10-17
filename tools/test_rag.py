# tools/test_rag.py   —   python -m tools.test_rag
from src.rag import Retriever
q = "L'eau monte dans ma rue, que faire ?"
for name in ["fixed", "structure", "subchunk"]:
    print(f"\n=== {name} ===")
    for c in Retriever(name).search(q, 3):
        print(f"{c['score']:.2f} | {c['source']} p.{c.get('page', '?')} | {c.get('title', '')[:50]}")
        print("   ", c["text"][:160].replace("\n", " "))