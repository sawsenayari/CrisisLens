# src/train_image.py
import numpy as np, torch
from PIL import Image
from sklearn.metrics import f1_score, classification_report
from sklearn.utils.class_weight import compute_class_weight
from transformers import AutoImageProcessor, AutoModelForImageClassification, TrainingArguments, Trainer
from .data_prep import load_mmd
from .config import MODELS

d = load_mmd(task="damage")
labels = sorted(d["train"]["label"].unique()); l2i = {l: i for i, l in enumerate(labels)}
NAME = "google/vit-base-patch16-224-in21k"
proc = AutoImageProcessor.from_pretrained(NAME)

class DS(torch.utils.data.Dataset):
    def __init__(self, df): self.df = df.reset_index(drop=True)
    def __len__(self): return len(self.df)
    def __getitem__(self, i):
        r = self.df.iloc[i]
        img = Image.open(r["path"]).convert("RGB")
        x = proc(img, return_tensors="pt")["pixel_values"][0]
        return {"pixel_values": x, "labels": l2i[r["label"]]}

w = compute_class_weight("balanced", classes=np.arange(len(labels)),
                         y=d["train"]["label"].map(l2i))
W = torch.tensor(w, dtype=torch.float)

class WTrainer(Trainer):                       # perte pondérée (déséquilibre des classes)
    def compute_loss(self, model, inputs, return_outputs=False, **kw):
        y = inputs.pop("labels"); out = model(**inputs)
        loss = torch.nn.functional.cross_entropy(out.logits, y, weight=W.to(out.logits.device))
        return (loss, out) if return_outputs else loss

model = AutoModelForImageClassification.from_pretrained(NAME, num_labels=len(labels),
        id2label=dict(enumerate(labels)), label2id=l2i)
args = TrainingArguments(str(MODELS/"image_clf"), eval_strategy="epoch", save_strategy="epoch",
        learning_rate=3e-5, per_device_train_batch_size=32, num_train_epochs=5,
        load_best_model_at_end=True, metric_for_best_model="macro_f1",
        remove_unused_columns=False, fp16=torch.cuda.is_available())
metrics = lambda p: {"macro_f1": f1_score(p.label_ids, p.predictions.argmax(-1), average="macro")}
t = WTrainer(model=model, args=args, train_dataset=DS(d["train"]), eval_dataset=DS(d["dev"]),
             compute_metrics=metrics)
t.train(); t.save_model(str(MODELS/"image_clf")); proc.save_pretrained(str(MODELS/"image_clf"))

out = t.predict(DS(d["test"]))
print(classification_report(out.label_ids, out.predictions.argmax(-1), target_names=labels))