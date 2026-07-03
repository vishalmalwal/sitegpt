"""Dense retrieval over per-site chunk embeddings.

Embeddings live as raw float32 bytes in SQLite. For a single website (hundreds to
low-thousands of chunks) an in-memory numpy matmul is faster than standing up an
external vector DB and keeps the whole stack to one file. Swap this module for
FAISS/pgvector when a tenant outgrows it.
"""
from __future__ import annotations

import numpy as np
from sqlalchemy.orm import Session

from .database import Chunk


def load_matrix(db: Session, site_id: int) -> tuple[list[int], np.ndarray]:
    """Return (chunk_ids, matrix[n, dim]) for a site."""
    rows = (
        db.query(Chunk.id, Chunk.embedding)
        .filter(Chunk.site_id == site_id, Chunk.embedding.isnot(None))
        .all()
    )
    ids = [r[0] for r in rows]
    if not ids:
        return [], np.zeros((0, 0), dtype=np.float32)
    mat = np.vstack([np.frombuffer(r[1], dtype=np.float32) for r in rows])
    return ids, mat


def dense_search(
    db: Session, site_id: int, query_vec: np.ndarray, top_k: int
) -> dict[int, float]:
    """Cosine similarity search. Returns {chunk_id: score} for the top_k matches."""
    ids, mat = load_matrix(db, site_id)
    if not ids:
        return {}
    sims = mat @ query_vec  # both sides are L2-normalized -> cosine
    top = np.argsort(-sims)[:top_k]
    return {ids[i]: float(sims[i]) for i in top}
