"""Ingestion pipeline: crawl a site, chunk pages, embed chunks, persist everything.

Runs as a background job so the ingest API returns immediately. Site.status moves
crawling -> indexing -> ready (or failed with an error message).
"""
from __future__ import annotations

from . import chunker, crawler, embeddings
from .database import Chunk, Document, SessionLocal, Site


def ingest_site(site_id: int, max_pages: int | None = None) -> None:
    db = SessionLocal()
    try:
        site = db.get(Site, site_id)
        if site is None:
            return

        pages = crawler.crawl(site.url, max_pages=max_pages)
        if not pages:
            site.status = "failed"
            site.error = "No readable pages found at that URL."
            db.commit()
            return

        site.title = pages[0]["title"] or site.url
        site.n_pages = len(pages)
        site.status = "indexing"
        db.commit()

        all_chunks: list[Chunk] = []
        for page in pages:
            doc = Document(
                site_id=site.id, url=page["url"],
                title=page["title"], content=page["text"],
            )
            db.add(doc)
            db.flush()  # get doc.id
            for text in chunker.chunk_text(page["text"]):
                all_chunks.append(
                    Chunk(
                        site_id=site.id, document_id=doc.id,
                        source_url=page["url"], source_title=page["title"],
                        content=text,
                    )
                )

        # embed in batches, store vectors as raw float32 bytes
        texts = [c.content for c in all_chunks]
        for start in range(0, len(texts), 64):
            batch = texts[start : start + 64]
            vecs = embeddings.embed(batch)
            for chunk, vec in zip(all_chunks[start : start + 64], vecs):
                chunk.embedding = vec.tobytes()

        db.add_all(all_chunks)
        site.n_chunks = len(all_chunks)
        site.status = "ready"
        db.commit()
    except Exception as exc:  # noqa: BLE001 - surface any failure to the dashboard
        db.rollback()
        site = db.get(Site, site_id)
        if site:
            site.status = "failed"
            site.error = str(exc)[:500]
            db.commit()
    finally:
        db.close()
