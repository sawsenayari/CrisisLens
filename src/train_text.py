# src/train_text.py
import argparse, json, time, torch
from datasets import Dataset
from sklearn.metrics import f1_score, classification_report
from transformers import (AutoTokenizer, AutoModelForSequenceClassification, TrainingArguments,
                          Trainer, DataCollatorWithPadding)
from .data_prep import load_humaid
from .config import MODELS, EVAL

ap = argparse.ArgumentParser()
ap.add_argument("--lora", type=int, default=0, help="rang LoRA (0 = fine-tuning complet)")
ap.add_argument("--epochs", type=int, default=3)
ap.add_argument("--subset", type=int, default=0, help="nb d'exemples d'entraînement (0 = tout)")
ap.add_argument("--batch", type=int, default=32)
a = ap.parse_args()
tag = (f"r{a.lora}" if a.lora else "full") + (f"_sub{a.subset}" if a.subset else "")

d = load_humaid()
labels = sorted(d["train"]["class_label"].unique()); l2i = {l: i for i, l in enumerate(labels)}
n_full = len(d["train"])
print(f"Exemples d'entraînement complets : {n_full} | steps pour 3 époques ≈ {n_full // a.batch * 3}")
if a.subset:
    n = min(a.subset, n_full)
    d["train"] = d["train"].sample(n, random_state=0)
    d["dev"] = d["dev"].sample(min(max(n // 5, 200), len(d["dev"])), random_state=0)
    d["test"] = d["test"].sample(min(max(n // 5, 200), len(d["test"])), random_state=0)

NAME = "cardiffnlp/twitter-roberta-base"
tok = AutoTokenizer.from_pretrained(NAME)

def prep(df):
    ds = Dataset.from_dict({"text": df["tweet_text"].tolist(), "labels": [l2i[x] for x in df["class_label"]]})
    return ds.map(lambda b: tok(b["text"], truncation=True, max_length=96), batched=True, remove_columns=["text"])
tr, va, te = prep(d["train"]), prep(d["dev"]), prep(d["test"])

model = AutoModelForSequenceClassification.from_pretrained(NAME, num_labels=len(labels),
        id2label=dict(enumerate(labels)), label2id=l2i)
if a.lora:                                           # PEFT / LoRA (chapitre 7)
    from peft import LoraConfig, get_peft_model, TaskType
    model = get_peft_model(model, LoraConfig(task_type=TaskType.SEQ_CLS, r=a.lora, lora_alpha=2 * a.lora,
                                             lora_dropout=0.1, target_modules=["query", "value"]))
    model.print_trainable_parameters()
n_train_params = sum(p.numel() for p in model.parameters() if p.requires_grad)

def metrics(p):
    pred = p.predictions.argmax(-1)
    return {"macro_f1": f1_score(p.label_ids, pred, average="macro"), "acc": float((pred == p.label_ids).mean())}

args = TrainingArguments(str(MODELS/f"runs_text_{tag}"), eval_strategy="epoch", save_strategy="epoch",
        learning_rate=2e-5, per_device_train_batch_size=a.batch,
        per_device_eval_batch_size=64, num_train_epochs=a.epochs, load_best_model_at_end=True,
        metric_for_best_model="macro_f1", save_total_limit=1, logging_steps=10, dataloader_num_workers=0,
        fp16=torch.cuda.is_available(), report_to="none")
trainer = Trainer(model=model, args=args, train_dataset=tr, eval_dataset=va, processing_class=tok,
                  data_collator=DataCollatorWithPadding(tok), compute_metrics=metrics)

t0 = time.time()
trainer.train()
el = time.time() - t0
print(f"\n⏱  Temps d'entraînement : {el / 60:.1f} min")
if a.subset:
    per_epoch_full = el / a.epochs * (n_full / len(d["train"]))
    print(f"⏱  Estimation pour les données COMPLÈTES : ≈ {per_epoch_full / 3600:.1f} h par époque "
          f"(≈ {3 * per_epoch_full / 3600:.1f} h pour 3 époques)")

out = trainer.predict(te); pred = out.predictions.argmax(-1)
print(classification_report(out.label_ids, pred, target_names=labels))
rep = classification_report(out.label_ids, pred, target_names=labels, output_dict=True)
json.dump({"model": tag, "trainable_params": n_train_params, "macro_f1": rep["macro avg"]["f1-score"],
           "train_minutes": el / 60, "report": rep}, open(EVAL/f"res_text_{tag}.json", "w"), indent=1)

final = trainer.model.merge_and_unload() if a.lora else trainer.model
final.save_pretrained(MODELS/f"text_clf_{tag}"); tok.save_pretrained(MODELS/f"text_clf_{tag}")
print("Modèle sauvegardé dans", MODELS/f"text_clf_{tag}")