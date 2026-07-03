"""Lazy-loaded local models: a bi-encoder for embeddings, a cross-encoder for reranking.

Models download from HuggingFace on first use, then run fully offline. Kept behind
getters so importing the module never blocks on a model load.
"""
from __future__ import annotations

import numpy as np

from .config import settings

_embedder = None
_reranker = None


def _get_embedder():
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer

        _embedder = SentenceTransformer(settings.embed_model)
    return _embedder


def _get_reranker():
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder

        _reranker = CrossEncoder(settings.rerank_model)
    return _reranker


def embed(texts: list[str]) -> np.ndarray:
    """Return L2-normalized float32 embeddings, shape (n, dim)."""
    vecs = _get_embedder().encode(
        texts, normalize_embeddings=True, convert_to_numpy=True
    )
    return vecs.astype(np.float32)


def embed_one(text: str) -> np.ndarray:
    return embed([text])[0]


def rerank(query: str, passages: list[str]) -> list[float]:
    """Relevance score per passage from the cross-encoder (higher = better)."""
    if not passages:
        return []
    pairs = [(query, p) for p in passages]
    scores = _get_reranker().predict(pairs)
    return [float(s) for s in scores]
