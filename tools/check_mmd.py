import os
from src.data_prep import load_mmd, MMD_DIR
print("Dossier :", MMD_DIR)
d = load_mmd("damage")
for k, v in d.items(): print(k, len(v))
print(d["train"]["label"].value_counts())
print("image existe :", os.path.exists(d["train"]["path"].iloc[0]), "|", d["train"]["path"].iloc[0])