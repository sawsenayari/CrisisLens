
import numpy as np, torch
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from transformers import CLIPModel, CLIPProcessor
from .data_prep import load_mmd

dev = "cuda" if torch.cuda.is_available() else "cpu"
clip = CLIPModel.from_pretrained("openai/clip-vit-base-patch32").to(dev).eval()
proc = CLIPProcessor.from_pretrained("openai/clip-vit-base-patch32")

@torch.no_grad()
def embed(df, bs=64):
    T, I = [], []
    for i in range(0, len(df), bs):
        b = df.iloc[i:i+bs]
        x = proc(text=b["tweet_text"].tolist(), images=[Image.open(p).convert("RGB") for p in b["path"]],
                 return_tensors="pt", padding=True, truncation=True, max_length=77).to(dev)
        T.append(clip.get_text_features(input_ids=x.input_ids, attention_mask=x.attention_mask).cpu())
        I.append(clip.get_image_features(pixel_values=x.pixel_values).cpu())
    n = lambda z: torch.nn.functional.normalize(torch.cat(z), dim=-1).numpy()
    return n(T), n(I)

d = load_mmd(task="humanitarian")
Ttr, Itr = embed(d["train"]); Tte, Ite = embed(d["test"])
ytr, yte = d["train"]["label_text"].values, d["test"]["label_text"].values

for name, Xtr, Xte in [("texte seul", Ttr, Tte), ("image seule", Itr, Ite),
                       ("fusion (concat)", np.hstack([Ttr, Itr]), np.hstack([Tte, Ite]))]:
    clf = LogisticRegression(max_iter=2000, class_weight="balanced").fit(Xtr, ytr)
    print(f"{name:18s} macro-F1 = {f1_score(yte, clf.predict(Xte), average='macro'):.3f}")
