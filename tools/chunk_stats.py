# tools/chunk_stats.py
#   python -m tools.chunk_stats                  -> statistiques par PDF
#   python -m tools.chunk_stats nom_du_pdf.pdf   -> liste des titres détectés dans ce PDF
import sys, statistics as st
from src.config import CORPUS
from src.rag import fixed_chunks, structure_chunks

if len(sys.argv) > 1:
    for c in structure_chunks(CORPUS / sys.argv[1])[:50]:
        print(f"p.{c['page']:>3} | {len(c['text']):5d} car. | {c['title'][:70]}")
else:
    for p in sorted(CORPUS.glob("*.pdf")):
        s, f = structure_chunks(p), fixed_chunks(p)
        ls = [len(c["text"]) for c in s] or [0]
        print(f"{p.name[:38]:38s} fixed={len(f):4d} structure={len(s):4d} "
              f"longueur moy.={int(st.mean(ls)):5d} min={min(ls):5d} max={max(ls):5d}")