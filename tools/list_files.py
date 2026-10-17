import sys
from collections import Counter
from pathlib import Path
root = Path(sys.argv[1] if len(sys.argv) > 1 else "data")
files = [p for p in root.rglob("*") if p.is_file()]
print(len(files), "fichiers dans", root)
print("types :", Counter(p.suffix.lower() for p in files).most_common())
for p in sorted(files)[:40]:
    print(" ", p.relative_to(root), "|", round(p.stat().st_size / 1e6, 2), "Mo")