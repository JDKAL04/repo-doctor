"""Search the guides by keyword and by meaning, and merge the two rankings."""
import hashlib
import json
import re
from functools import cache
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding
from rank_bm25 import BM25Okapi

GUIDES = Path(__file__).resolve().parent.parent / "guides"
EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
MODEL_FOLDER = GUIDES.parent / "model"  # filled by build.py for the website; elsewhere it is downloaded once
RRF_K = 60   # standard constant for merging two rankings by position


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def full_text(p: dict) -> str:
    return f"{p['title']} > {p['section']}\n{p['text']}"


@cache
def passages() -> list[dict]:
    with open(GUIDES / "passages.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f]


@cache
def _bm25() -> BM25Okapi:
    return BM25Okapi([_words(full_text(p)) for p in passages()])


@cache
def _embedder() -> TextEmbedding:
    folder = str(MODEL_FOLDER) if MODEL_FOLDER.exists() else None
    return TextEmbedding(EMBEDDING_MODEL, specific_model_path=folder)


@cache
def _vectors() -> np.ndarray:
    """Passage vectors, saved next to the guides and rebuilt when the guides or the model change."""
    texts = [full_text(p) for p in passages()]
    key = hashlib.sha256("\0".join([EMBEDDING_MODEL, *texts]).encode()).hexdigest()
    saved = GUIDES / "vectors.npz"
    if saved.exists():
        with np.load(saved) as data:
            if str(data["key"]) == key:
                return data["vectors"]
    vectors = np.array(list(_embedder().embed(texts)), dtype=np.float32)
    try:
        np.savez(saved, key=key, vectors=vectors)
    except OSError:
        pass  # read-only disk on a server: keep them in memory
    return vectors


def by_keyword(query: str) -> list[int]:
    return np.argsort(-_bm25().get_scores(_words(query)), kind="stable").tolist()


def by_meaning(query: str) -> list[int]:
    vector = next(iter(_embedder().query_embed(query)))
    return np.argsort(-(_vectors() @ vector), kind="stable").tolist()


def merged(query: str) -> list[int]:
    """Reciprocal rank fusion: uses positions, because the two kinds of score can't be compared."""
    score = np.zeros(len(passages()))
    for ranking in (by_keyword(query), by_meaning(query)):
        score[ranking] += 1 / (RRF_K + 1 + np.arange(len(ranking)))
    return np.argsort(-score, kind="stable").tolist()


def search(query: str, k: int = 4) -> list[dict]:
    return [passages()[i] for i in merged(query)[:k]]
