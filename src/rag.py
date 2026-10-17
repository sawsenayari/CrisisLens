# src/rag.py
# python -m src.rag build fixed structure subchunk
# python -m src.rag build queryidx summary     (avec LLM : voir Ollama)
import json, re, statistics, sys
try:
    import pymupdf as fitz          # nouveau nom du module (supprime le warning)
except ImportError:
    import fitz
import numpy as np
from sentence_transformers import SentenceTransformer
from .config import CORPUS, MODELS, EMB_MODEL

_m = None
def embed(texts, kind="passage"):
    global _m
    _m = _m or SentenceTransformer(EMB_MODEL)
    return _m.encode([f"{kind}: {t}" for t in texts], normalize_embeddings=True, batch_size=32,
                     show_progress_bar=False).astype("float32")

def hazard_of(name):
    n = name.lower()
    for k, v in (("wildfire", "fire"), ("incend", "fire"), ("fire", "fire"), ("flood", "flood"), ("inond", "flood"),
                 ("quake", "earthquake"), ("seisme", "earthquake"), ("séisme", "earthquake"),
                 ("tremblement", "earthquake"), ("storm", "storm"), ("hurricane", "storm"),
                 ("ouragan", "storm"), ("tempete", "storm"), ("tempête", "storm")):
        if k in n: return v
    return "general"

def fixed_chunks(pdf, size=800, overlap=120):                       # stratégie A : taille fixe (coupe aux mots)
    out, hz = [], hazard_of(pdf.name)
    for pno, page in enumerate(fitz.open(pdf), 1):
        t = re.sub(r"\s+", " ", page.get_text()).strip()
        s, i = 0, 0
        while s < len(t):
            e = min(s + size, len(t))
            if e < len(t):
                sp = t.rfind(" ", s + size // 2, e)
                e = sp if sp != -1 else e
            piece = t[s:e].strip()
            if len(piece) > 80:
                out.append({"id": f"{pdf.stem}#F{pno}.{i}", "source": pdf.name, "page": pno, "title": "",
                            "hazard": hz, "text": piece})
                i += 1
            if e >= len(t): break
            sp = t.find(" ", e - overlap)
            s = sp + 1 if 0 <= sp < e else e
    return out

def structure_chunks(pdf, max_chars=1500, min_chars=300):          # stratégie B : structure (titres)
    doc = fitz.open(pdf); n_pages = len(doc); raw = []
    for pno, page in enumerate(doc, 1):
        for b in page.get_text("dict")["blocks"]:
            if b.get("type", 0) != 0: continue                      # on ignore les images
            spans = [s for l in b.get("lines", []) for s in l["spans"] if s["text"].strip()]
            if not spans: continue
            text = re.sub(r"\s+", " ", " ".join(s["text"] for s in spans)).strip()
            bold = all((s["flags"] & 16) or "bold" in s["font"].lower() for s in spans)
            raw.append((pno, text, max(s["size"] for s in spans), bold, len(b["lines"])))
    if not raw: return []
    pg = {}
    for r in raw: pg.setdefault(r[1], set()).add(r[0])             # en-têtes/pieds de page : même texte sur >30% des pages
    raw = [r for r in raw if not (len(pg[r[1]]) >= max(5, 0.3 * n_pages) and len(r[1]) < 80)
           and not re.fullmatch(r"[\d\sivxlcIVXLC.\-–]+", r[1])]
    if not raw: return []
    body = statistics.median(r[2] for r in raw)

    def is_head(text, size, bold, nl):
        if not (3 <= len(text) <= 100 and nl <= 2): return False
        if not (bold or size > body * 1.15): return False         # TOUT le bloc en gras, ou police plus grande
        if text.endswith((".", ",", ";")): return False           # c'est une phrase, pas un titre
        return text[0].isupper() or text[0].isdigit()

    secs, title, buf, p0, fresh = [], "Introduction", [], raw[0][0], False
    def flush():
        txt = " ".join(buf).strip()
        if txt: secs.append((title, p0, txt))
        buf.clear()
    for pno, text, size, bold, nl in raw:
        if is_head(text, size, bold, nl):
            if buf: flush(); title, p0, fresh = text, pno, True
            elif fresh: title = f"{title} {text}"                  # titres consécutifs : on les regroupe
            else: title, p0, fresh = text, pno, True
        else:
            buf.append(text); fresh = False
            if sum(map(len, buf)) > max_chars: flush()            # section trop longue : on coupe, même titre
    flush()
    merged = []
    for t, p, txt in secs:                                         # sections trop courtes : fusion avec la suivante
        if merged and len(merged[-1][2]) < min_chars:
            pt, pp, ptxt = merged.pop(); t, p, txt = pt, pp, ptxt + " " + txt
        merged.append((t, p, txt))
    hz = hazard_of(pdf.name)
    return [{"id": f"{pdf.stem}#S{i}", "source": pdf.name, "page": p, "title": t, "hazard": hz,
             "text": f"{t}. {txt}"} for i, (t, p, txt) in enumerate(merged) if len(txt) > 80]

def _save(name, items):          # items = [(texte_indexé, chunk_parent)] : on indexe X mais on renvoie le parent
    X = embed([t for t, _ in items])
    d = MODELS/f"rag_{name}"; d.mkdir(parents=True, exist_ok=True)
    np.save(d/"vectors.npy", X)
    json.dump([c for _, c in items], open(d/"chunks.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(f"{name}: {len(items)} vecteurs")

def build(name):
    pdfs = sorted(CORPUS.glob("*.pdf"))
    assert pdfs, "Aucun PDF dans corpus/"
    print(f"[{name}] {len(pdfs)} PDF trouvés")
    if name == "fixed":
        _save(name, [(c["text"], c) for p in pdfs for c in fixed_chunks(p)]); return
    P = [c for p in pdfs for c in structure_chunks(p)]
    if name == "structure":
        _save(name, [(c["text"], c) for c in P])
    elif name == "subchunk":                                         # sous-chunks précis -> parent complet
        _save(name, [(c["text"][s:s + 300], c) for c in P for s in range(0, len(c["text"]), 250)])
    elif name == "queryidx":                                         # questions hypothétiques -> chunk
        from .llm import call_text
        items = []
        for c in P:
            qs = call_text("Écris 3 questions qu'un citoyen en urgence pourrait poser et auxquelles ce texte répond. "
                           f"Une par ligne, sans numéro.\n\n{c['text'][:1500]}", temperature=0.0)
            items += [(q.strip("-•0123456789. ").strip(), c) for q in qs.splitlines() if len(q.strip()) > 8]
        _save(name, items)
    elif name == "summary":                                          # résumé de section -> section complète
        from .llm import call_text
        _save(name, [(call_text(f"Résume en 2 phrases :\n{c['text'][:1800]}"), c) for c in P])
    else:
        print("Stratégie inconnue :", name)

class Retriever:
    """Interface unique pour toutes les stratégies : renvoie des chunks PARENTS dédupliqués."""
    def __init__(self, name="structure"):
        d = MODELS/f"rag_{name}"
        self.X = np.load(d/"vectors.npy")
        self.chunks = json.load(open(d/"chunks.json", encoding="utf-8"))
    def search(self, q, k=5):
        sims = self.X @ embed([q], "query")[0]          # vecteurs normalisés : produit scalaire = cosinus
        seen, out = set(), []
        for j in np.argsort(-sims)[: k * 4]:
            c = self.chunks[int(j)]
            if c["id"] in seen: continue
            seen.add(c["id"]); out.append({**c, "score": float(sims[j])})
            if len(out) == k: break
        return out

if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[1] == "build":
    for n in sys.argv[2:]: build(n)