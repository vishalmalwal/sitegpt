"""CLI ingest: index a site from the terminal.

    python -m scripts.ingest https://example.com --max-pages 30

Run from the project root so the `backend` package imports resolve.
"""
from __future__ import annotations

import argparse

from backend.database import Site, SessionLocal, init_db
from backend.indexer import ingest_site


def main() -> None:
    parser = argparse.ArgumentParser(description="Crawl and index a website.")
    parser.add_argument("url")
    parser.add_argument("--max-pages", type=int, default=None)
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    site = Site(url=args.url, status="crawling")
    db.add(site)
    db.commit()
    site_id = site.id
    db.close()

    print(f"Indexing {args.url} (site_id={site_id}) ...")
    ingest_site(site_id, max_pages=args.max_pages)

    db = SessionLocal()
    site = db.get(Site, site_id)
    print(f"status={site.status}  pages={site.n_pages}  chunks={site.n_chunks}")
    if site.error:
        print("error:", site.error)
    db.close()


if __name__ == "__main__":
    main()
