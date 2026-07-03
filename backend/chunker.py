"""Chunk page text into overlapping, roughly word-bounded passages.

Chunking packs short paragraphs together up to a target word budget and, crucially,
splits any single long block into overlapping word windows so no chunk ends up far
larger than `chunk_size`. Overlap carries context across boundaries so a fact split
between two chunks stays retrievable.
"""
from __future__ import annotations

from .config import settings

MIN_WORDS = 20  # drop chunks smaller than this


def chunk_text(
    text: str,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[str]:
    chunk_size = chunk_size or settings.chunk_size
    overlap = overlap or settings.chunk_overlap
    step = max(1, chunk_size - overlap)

    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    chunks: list[str] = []
    current: list[str] = []  # accumulator of words from short paragraphs

    def flush() -> None:
        if current:
            chunks.append(" ".join(current))
            current.clear()

    for para in paragraphs:
        words = para.split()

        # A single block longer than the budget: window it directly.
        if len(words) > chunk_size:
            flush()
            for i in range(0, len(words), step):
                window = words[i : i + chunk_size]
                if len(window) >= MIN_WORDS:
                    chunks.append(" ".join(window))
            continue

        # Otherwise pack paragraphs together, carrying an overlap tail on cut.
        if current and len(current) + len(words) > chunk_size:
            chunks.append(" ".join(current))
            tail = current[-overlap:] if overlap else []
            current.clear()
            current.extend(tail)
        current.extend(words)

    flush()
    return [c for c in chunks if len(c.split()) >= MIN_WORDS]
