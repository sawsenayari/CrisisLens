
import os
import re
import csv
from pathlib import Path

import pandas as pd

from .config import ROOT, DATA


def _dir(env, default):
    p = Path(os.getenv(env, default))
    return p if p.is_absolute() else ROOT / p


HUMAID_DIR = _dir("HUMAID_DIR", DATA / "humaid")
MMD_DIR = _dir("CRISISMMD_DIR", DATA / "crisismmd")

EXT = {".tsv", ".csv", ".json", ".jsonl", ".parquet"}


def _tsv(path):
    return pd.read_csv(
        path,
        sep="\t",
        quoting=csv.QUOTE_NONE,
        on_bad_lines="skip",
        encoding="utf-8",
        encoding_errors="replace",
    )


def _read(path):
    suffix = path.suffix.lower()

    if suffix == ".tsv":
        return _tsv(path)

    if suffix == ".csv":
        return pd.read_csv(
            path,
            on_bad_lines="skip",
            encoding="utf-8",
            encoding_errors="replace",
        )

    if suffix == ".parquet":
        return pd.read_parquet(path)

    try:
        return pd.read_json(path, lines=True)
    except ValueError:
        return pd.read_json(path)


def _split_of(name):
    n = name.lower()

    if re.search(r"(^|[-_.])train", n):
        return "train"

    if re.search(r"(^|[-_.])(dev|val|valid|validation)", n):
        return "dev"

    if re.search(r"(^|[-_.])test", n):
        return "test"

    return None


TEXT_COLS = ["tweet_text", "text", "tweet", "content"]
LABEL_COLS = ["class_label", "label", "class", "category", "labels"]


def _norm(df):
    cols = {str(c).lower(): c for c in df.columns}

    text_col = next(
        (cols[c] for c in TEXT_COLS if c in cols),
        None,
    )

    label_col = next(
        (cols[c] for c in LABEL_COLS if c in cols),
        None,
    )

    if text_col is None or label_col is None:
        raise ValueError(
            "Colonnes texte/label introuvables. "
            f"Colonnes présentes : {list(df.columns)}"
        )

    df = df.rename(
        columns={
            text_col: "tweet_text",
            label_col: "class_label",
        }
    )

    df = df.dropna(subset=["tweet_text", "class_label"]).copy()
    df["class_label"] = df["class_label"].astype(str)

    return df


def load_humaid():
    files = [
        p
        for p in HUMAID_DIR.rglob("*")
        if p.is_file()
        and p.suffix.lower() in EXT
        and _split_of(p.name)
    ]

    if not files:
        raise FileNotFoundError(
            f"Aucun fichier train/dev/test trouvé dans {HUMAID_DIR}. "
            "Vérifie le dossier HumAID."
        )

    # Si les fichiers globaux "all" existent, les utiliser en priorité.
    all_files = [
        p for p in files
        if p.name.lower().startswith("all")
    ]

    files = all_files or files

    parts = {
        "train": [],
        "dev": [],
        "test": [],
    }

    for p in files:
        split = _split_of(p.name)

        if split is None:
            continue

        df = _norm(_read(p))
        df["event"] = p.stem
        parts[split].append(df)

    out = {
        split: pd.concat(frames, ignore_index=True)
        for split, frames in parts.items()
        if frames
    }

    for split in ("train", "dev", "test"):
        if split not in out:
            raise ValueError(
                f"Il manque la partie '{split}' dans {HUMAID_DIR}"
            )

    return out


def _mmd_images():
    idx = {}

    if not MMD_DIR.exists():
        raise FileNotFoundError(
            f"Dossier CrisisMMD introuvable : {MMD_DIR}"
        )

    for p in MMD_DIR.rglob("*"):
        if (
            p.is_file()
            and not p.name.startswith("._")
            and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
        ):
            # Conserver un chemin par nom d'image.
            idx.setdefault(p.name, str(p))

    return idx


def load_mmd(task="damage"):
    """Charge CrisisMMD pour damage, humanitarian ou informative."""

    if task not in ("damage", "humanitarian", "informative"):
        raise ValueError(
            f"Tâche inconnue : {task}. "
            "Valeurs possibles : damage, humanitarian, informative."
        )

    # CrisisMMD utilise des colonnes de labels différentes selon la tâche.
    label_col = "label" if task == "damage" else "label_text"

    idx = _mmd_images()

    if not idx:
        raise FileNotFoundError(
            f"Aucune image trouvée dans {MMD_DIR}"
        )

    out = {}

    for split in ("train", "dev", "test"):
        pattern = f"task_{task}_text_img_{split}.tsv"
        files = sorted(MMD_DIR.rglob(pattern))

        if not files:
            raise FileNotFoundError(
                f"Fichier {pattern} introuvable dans {MMD_DIR}"
            )

        # Préférer un fichier "agreed" s'il existe.
        file_path = next(
            (
                p for p in files
                if "agreed" in str(p).lower()
            ),
            files[0],
        )

        df = _tsv(file_path)

        required_cols = {"image", "tweet_text", label_col}
        missing = required_cols.difference(df.columns)

        if missing:
            raise ValueError(
                f"Colonnes manquantes dans {file_path.name} : "
                f"{sorted(missing)}. "
                f"Colonnes disponibles : {list(df.columns)}"
            )

        # Relier chaque ligne au fichier image correspondant.
        df["path"] = df["image"].apply(
            lambda value: idx.get(
                str(value).replace("\\", "/").split("/")[-1]
            )
        )

        initial_count = len(df)

        df = df.dropna(
            subset=["path", label_col, "tweet_text"]
        ).copy()

        # Éliminer les éventuels labels vides.
        df = df[
            df[label_col].astype(str).str.strip().ne("")
        ].copy()

        print(
            f"[CrisisMMD {task}/{split}] "
            f"{file_path.name} : "
            f"{len(df)}/{initial_count} lignes utilisables"
        )

        out[split] = df.reset_index(drop=True)

    return out
