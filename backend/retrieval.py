"""Hybrid retrieval: BM25 (sparse) + embeddings (dense), fused, then reranked.

Pipeline per query:
  1. Dense search  -> top_k candidates by cosine similarity.
  2. BM25 search   -> top_k candidates by keyword overlap.
  3. Fuse the two normalized score sets (alpha weights dense vs sparse).
  4. Cross-encoder rerank the fused shortlist and keep top_n.

BM25 is rebuilt per query from the site's chunks. Cache it per site for higher
traffic; for typical support volumes the rebuild is negligible.
"""
from __future__ import annotations

import re

import numpy as np
from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from . import embeddings, vectorstore
from .config import settings
from .database import Chunk

_TOKEN = re.compile(r"[a-z0-9]+")


def _tok(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def _normalize(scores: dict[int, float]) -> dict[int, float]:
    if not scores:
        return {}
    vals = list(scores.values())
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-9:
        return {k: 1.0 for k in scores}
    return {k: (v - lo) / (hi - lo) for k, v in scores.items()}


def _bm25_search(db: Session, site_id: int, query: str, top_k: int) -> dict[int, float]:
    rows = db.query(Chunk.id, Chunk.content).filter(Chunk.site_id == site_id).all()
    if not rows:
        return {}
    ids = [r[0] for r in rows]
    corpus = [_tok(r[1]) for r in rows]
    bm25 = BM25Okapi(corpus)
    scores = bm25.get_scores(_tok(query))
    order = np.argsort(-scores)[:top_k]
    return {ids[i]: float(scores[i]) for i in order}


def retrieve(db: Session, site_id: int, query: str) -> list[dict]:
    """Return final passages: [{id, content, url, title, rerank_score}] sorted best-first."""
    alpha = settings.hybrid_alpha
    top_k = settings.retrieve_top_k

    qvec = embeddings.embed_one(query)
    dense = _normalize(vectorstore.dense_search(db, site_id, qvec, top_k))
    sparse = _normalize(_bm25_search(db, site_id, query, top_k))

    fused: dict[int, float] = {}
    for cid in set(dense) | set(sparse):
        fused[cid] = alpha * dense.get(cid, 0.0) + (1 - alpha) * sparse.get(cid, 0.0)

    shortlist = sorted(fused, key=fused.get, reverse=True)[:top_k]
    if not shortlist:
        return []

    chunks = {c.id: c for c in db.query(Chunk).filter(Chunk.id.in_(shortlist)).all()}
    ordered = [chunks[c] for c in shortlist if c in chunks]
    scores = embeddings.rerank(query, [c.content for c in ordered])

    ranked = sorted(zip(ordered, scores), key=lambda x: x[1], reverse=True)
    out = []
    for chunk, score in ranked[: settings.rerank_top_n]:
        out.append(
            {
                "id": chunk.id,
                "content": chunk.content,
                "url": chunk.source_url,
                "title": chunk.source_title,
                "rerank_score": float(score),
            }
        )
    return out
