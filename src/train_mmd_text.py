
# src/train_mmd_text.py

import argparse
import json
import time

import numpy as np
import torch
from datasets import Dataset
from sklearn.metrics import (
    f1_score,
    accuracy_score,
    classification_report,
    confusion_matrix,
)
from sklearn.model_selection import train_test_split
from transformers import (
    AutoTokenizer,
    AutoModelForSequenceClassification,
    TrainingArguments,
    Trainer,
    DataCollatorWithPadding,
)

from .data_prep import load_mmd
from .config import MODELS, EVAL


# --------------------------------------------------
# 1. Paramètres
# --------------------------------------------------

parser = argparse.ArgumentParser()

parser.add_argument(
    "--task",
    choices=["informative", "humanitarian", "damage"],
    default="informative",
)

parser.add_argument("--subset", type=int, default=1000)
parser.add_argument("--epochs", type=int, default=1)
parser.add_argument("--batch", type=int, default=16)
parser.add_argument("--lr", type=float, default=2e-5)

a = parser.parse_args()

if a.subset < 0 or a.epochs < 1 or a.batch < 1:
    parser.error("subset doit être >= 0, epochs et batch doivent être >= 1.")

LABEL_COL = "label_text" if a.task in ("informative", "humanitarian") else "label"

# Pour éviter d'écraser les anciens résultats
tag = (
    f"mmd_{a.task}_weighted_sub{a.subset}"
    if a.subset > 0
    else f"mmd_{a.task}_weighted"
)


# --------------------------------------------------
# 2. Charger et vérifier CrisisMMD
# --------------------------------------------------

data = load_mmd(a.task)

# Nettoyer les lignes sans texte ni label
for split in ("train", "dev", "test"):
    df = data[split].copy()
    df[LABEL_COL] = df[LABEL_COL].astype("string").str.strip()
    df["tweet_text"] = df["tweet_text"].astype("string").str.strip()

    df = df.dropna(subset=[LABEL_COL, "tweet_text"])
    df = df[
        (df[LABEL_COL] != "")
        & (df["tweet_text"] != "")
    ]

    data[split] = df.reset_index(drop=True)

labels = sorted(data["train"][LABEL_COL].astype(str).unique())

if len(labels) < 2:
    raise ValueError(
        f"Il faut au moins deux classes pour entraîner le modèle. Classes trouvées : {labels}"
    )

label2id = {label: i for i, label in enumerate(labels)}
id2label = {i: label for label, i in label2id.items()}

# Vérifier que validation et test utilisent les mêmes classes
for split in ("dev", "test"):
    unknown = set(data[split][LABEL_COL].astype(str)) - set(labels)
    if unknown:
        raise ValueError(
            f"Labels inconnus dans {split} : {unknown}"
        )

print("\n" + "=" * 55)
print("CRISISLENS - CLASSIFICATION DU TEXTE")
print("=" * 55)
print(f"Tâche : {a.task}")
print(f"Colonne des labels : {LABEL_COL}")
print(f"Classes : {labels}")

for split in ("train", "dev", "test"):
    print(f"\n{split.upper()} : {len(data[split])} exemples")
    print(data[split][LABEL_COL].value_counts().to_string())


# --------------------------------------------------
# 3. Sélection stratifiée des données
# --------------------------------------------------

def stratified_subset(df, n):
    if n <= 0 or n >= len(df):
        return df.reset_index(drop=True)

    counts = df[LABEL_COL].value_counts()

    if counts.min() < 2:
        raise ValueError(
            "Une classe contient moins de deux exemples. "
            "Impossible de créer un sous-ensemble stratifié fiable."
        )

    selected, _ = train_test_split(
        df,
        train_size=n,
        random_state=42,
        stratify=df[LABEL_COL],
    )

    return selected.reset_index(drop=True)


if a.subset > 0:
    data["train"] = stratified_subset(data["train"], a.subset)

    # Validation et test restent séparés du train.
    eval_n = min(max(a.subset // 5, 200), len(data["dev"]))
    test_n = min(max(a.subset // 5, 200), len(data["test"]))

    data["dev"] = stratified_subset(data["dev"], eval_n)
    data["test"] = stratified_subset(data["test"], test_n)

print("\nDonnées réellement utilisées :")
for split in ("train", "dev", "test"):
    print(f"{split}: {len(data[split])}")


# --------------------------------------------------
# 4. Créer les jeux de données tokenisés
# --------------------------------------------------

NAME = "cardiffnlp/twitter-roberta-base"

tokenizer = AutoTokenizer.from_pretrained(NAME)


def prepare(df):
    texts = df["tweet_text"].astype(str).tolist()
    targets = [
        label2id[str(label)]
        for label in df[LABEL_COL]
    ]

    ds = Dataset.from_dict({
        "text": texts,
        "labels": targets,
    })

    return ds.map(
        lambda batch: tokenizer(
            batch["text"],
            truncation=True,
            max_length=128,
        ),
        batched=True,
        remove_columns=["text"],
    )


train_ds = prepare(data["train"])
dev_ds = prepare(data["dev"])
test_ds = prepare(data["test"])


# --------------------------------------------------
# 5. Calculer les poids des classes
# --------------------------------------------------

counts = data["train"][LABEL_COL].astype(str).value_counts()

# Poids inversement proportionnels à la fréquence
weights = [
    len(data["train"]) / (len(labels) * counts[label])
    for label in labels
]

class_weights = torch.tensor(weights, dtype=torch.float)

print("\nPoids des classes :")
for label, weight in zip(labels, weights):
    print(f"  {label}: {weight:.3f}")


# --------------------------------------------------
# 6. Charger le modèle
# --------------------------------------------------

model = AutoModelForSequenceClassification.from_pretrained(
    NAME,
    num_labels=len(labels),
    id2label=id2label,
    label2id=label2id,
)

# Recommandé pour limiter l'utilisation de mémoire
model.config.use_cache = False


# --------------------------------------------------
# 7. Métriques d'évaluation
# --------------------------------------------------

def compute_metrics(prediction):
    logits = prediction.predictions
    if isinstance(logits, tuple):
        logits = logits[0]

    predictions = np.argmax(logits, axis=-1)
    references = prediction.label_ids

    return {
        "macro_f1": f1_score(
            references,
            predictions,
            average="macro",
            zero_division=0,
        ),
        "accuracy": accuracy_score(references, predictions),
    }


# --------------------------------------------------
# 8. Entraîneur avec perte pondérée
# --------------------------------------------------

class WeightedTrainer(Trainer):

    def compute_loss(
        self,
        model,
        inputs,
        return_outputs=False,
        num_items_in_batch=None,
    ):
        labels_batch = inputs.pop("labels")
        outputs = model(**inputs)

        loss = torch.nn.functional.cross_entropy(
            outputs.logits,
            labels_batch,
            weight=class_weights.to(outputs.logits.device),
        )

        return (loss, outputs) if return_outputs else loss


# --------------------------------------------------
# 9. Configuration de l'entraînement
# --------------------------------------------------

args = TrainingArguments(
    output_dir=str(MODELS / f"runs_{tag}"),
    eval_strategy="epoch",
    save_strategy="epoch",
    learning_rate=a.lr,
    per_device_train_batch_size=a.batch,
    per_device_eval_batch_size=16,
    num_train_epochs=a.epochs,
    weight_decay=0.01,
    load_best_model_at_end=True,
    metric_for_best_model="macro_f1",
    greater_is_better=True,
    save_total_limit=1,
    logging_steps=10,
    dataloader_num_workers=0,
    fp16=torch.cuda.is_available(),
    report_to="none",
    seed=42,
    data_seed=42,
)

trainer = WeightedTrainer(
    model=model,
    args=args,
    train_dataset=train_ds,
    eval_dataset=dev_ds,
    processing_class=tokenizer,
    data_collator=DataCollatorWithPadding(tokenizer),
    compute_metrics=compute_metrics,
)


# --------------------------------------------------
# 10. Entraîner
# --------------------------------------------------

print("\nDébut de l'entraînement...")

start = time.time()
trainer.train()
elapsed = (time.time() - start) / 60

print(f"\nTemps d'entraînement : {elapsed:.1f} minutes")


# --------------------------------------------------
# 11. Évaluer sur le test
# --------------------------------------------------

result = trainer.predict(test_ds)

logits = result.predictions
if isinstance(logits, tuple):
    logits = logits[0]

predictions = np.argmax(logits, axis=-1)
references = result.label_ids

print("\nRapport de classification :")

report_text = classification_report(
    references,
    predictions,
    labels=list(range(len(labels))),
    target_names=labels,
    zero_division=0,
)

print(report_text)

print("\nMatrice de confusion :")
print("Lignes = vraies classes ; colonnes = classes prédites")
print(confusion_matrix(
    references,
    predictions,
    labels=list(range(len(labels))),
))

print("\nRépartition des prédictions :")
for label, count in zip(
    labels,
    np.bincount(predictions, minlength=len(labels)),
):
    print(f"  {label}: {count}/{len(predictions)}")

unique_predictions = np.unique(predictions)

if len(unique_predictions) == 1:
    print(
        "\nATTENTION : le modèle prédit toujours la même classe. "
        "Ne considère pas ce résultat comme satisfaisant."
    )
else:
    print("\nLe modèle prédit plusieurs classes.")


# --------------------------------------------------
# 12. Sauvegarder le rapport
# --------------------------------------------------

report = classification_report(
    references,
    predictions,
    labels=list(range(len(labels))),
    target_names=labels,
    output_dict=True,
    zero_division=0,
)

EVAL.mkdir(parents=True, exist_ok=True)

with open(
    EVAL / f"res_{tag}.json",
    "w",
    encoding="utf-8",
) as f:
    json.dump(
        {
            "task": a.task,
            "model": tag,
            "labels": labels,
            "train_minutes": elapsed,
            "macro_f1": f1_score(
                references,
                predictions,
                average="macro",
                zero_division=0,
            ),
            "accuracy": accuracy_score(references, predictions),
            "report": report,
            "confusion_matrix": confusion_matrix(
                references,
                predictions,
                labels=list(range(len(labels))),
            ).tolist(),
            "prediction_counts": {
                labels[i]: int(count)
                for i, count in enumerate(
                    np.bincount(predictions, minlength=len(labels))
                )
            },
        },
        f,
        ensure_ascii=False,
        indent=2,
    )


# --------------------------------------------------
# 13. Sauvegarder le modèle
# --------------------------------------------------

output_dir = MODELS / f"text_{tag}"

trainer.save_model(str(output_dir))
tokenizer.save_pretrained(str(output_dir))

print(f"\nModèle sauvegardé dans : {output_dir}")
print(f"Rapport sauvegardé dans : {EVAL / f'res_{tag}.json'}")
