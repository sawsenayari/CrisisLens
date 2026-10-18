import json
from pathlib import Path

chunks = json.load(open('models/rag_structure/chunks.json', encoding='utf-8'))
by_source = {}
for c in chunks:
    by_source.setdefault(c['source'], []).append(c)

print(f"Total sources: {len(by_source)}")
for s, clist in by_source.items():
    print(f"\n--- SOURCE: {s} ({len(clist)} chunks) ---")
    # print 3 diverse chunks with titles and first 150 chars
    for i, c in enumerate(clist[:3]):
        title = c.get('title', '')
        txt = c['text'].replace('\n', ' ')[:140]
        print(f"Chunk {i} [p.{c.get('page')}]: Title='{title}' | Text='{txt}'")
