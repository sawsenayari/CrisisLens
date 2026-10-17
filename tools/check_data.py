from src.data_prep import load_humaid, HUMAID_DIR
print("Dossier :", HUMAID_DIR)
d = load_humaid()
for k, v in d.items(): print(k, len(v))
print(d["train"]["class_label"].value_counts())
print(d["train"][["tweet_text", "class_label"]].head(3).to_string())