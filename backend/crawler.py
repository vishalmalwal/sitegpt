"""Same-domain breadth-first crawler that returns clean page text.

The seed (start) URL is fetched explicitly so failures are reported with a real reason
(HTTP 403, timeout, non-HTML, etc.) instead of a vague "no pages found". Follow-on pages
are best-effort: individual failures are skipped silently.
"""
from __future__ import annotations

from collections import deque
from urllib.parse import urldefrag, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .config import settings

SKIP_EXT = (
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".zip",
    ".mp4", ".mp3", ".css", ".js", ".ico", ".xml", ".json",
)
DROP_TAGS = ("script", "style", "nav", "footer", "header", "aside", "form", "noscript")


def _clean(html: str) -> tuple[str, str]:
    """Return (title, visible_text) from raw HTML."""
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(strip=True) if soup.title else ""
    for tag in soup(list(DROP_TAGS)):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = main.get_text(separator="\n", strip=True)
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return title, "\n".join(lines)


def _same_site(a: str, b: str) -> bool:
    return urlparse(a).netloc == urlparse(b).netloc


def _is_html_ok(resp: httpx.Response) -> bool:
    return resp.status_code == 200 and "text/html" in resp.headers.get("content-type", "")


def _absorb(url: str, resp: httpx.Response, pages: list[dict]) -> None:
    title, text = _clean(resp.text)
    if len(text) > 200:  # skip near-empty pages
        pages.append({"url": url, "title": title, "text": text})


def _enqueue_links(base: str, resp: httpx.Response, seen: set, queue: deque, start: str) -> None:
    soup = BeautifulSoup(resp.text, "lxml")
    for a in soup.find_all("a", href=True):
        nxt = urldefrag(urljoin(base, a["href"]))[0]
        if nxt not in seen and _same_site(start, nxt):
            queue.append(nxt)


def crawl(start_url: str, max_pages: int | None = None) -> list[dict]:
    """BFS crawl within the start URL's domain. Returns [{url, title, text}].

    Raises RuntimeError with a specific reason if the START page can't be crawled.
    """
    max_pages = max_pages or settings.crawl_max_pages
    seed = urldefrag(start_url)[0]
    seen: set[str] = set()
    pages: list[dict] = []
    queue: deque[str] = deque()
    headers = {
        "User-Agent": settings.crawl_user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    with httpx.Client(timeout=settings.crawl_timeout, follow_redirects=True, headers=headers) as client:
        # ---- seed page: explicit, with clear diagnostics ----
        try:
            resp = client.get(seed)
        except httpx.HTTPError as exc:
            raise RuntimeError(
                f"Couldn't reach {seed} ({exc.__class__.__name__}). "
                "Check the URL is correct, public, and starts with http(s)://."
            )
        seen.add(seed)

        if resp.status_code == 403:
            raise RuntimeError(
                f"{seed} returned HTTP 403 (blocked). The site refused the crawler. "
                "Some sites (e.g. Wikipedia) reject generic bots — set CRAWL_USER_AGENT "
                "in .env to a descriptive value that includes your contact URL or email."
            )
        if not _is_html_ok(resp):
            ctype = resp.headers.get("content-type", "unknown")
            raise RuntimeError(
                f"{seed} returned HTTP {resp.status_code} (content-type: {ctype}). "
                "This page isn't crawlable HTML — it may need a login or run entirely on JavaScript."
            )

        _absorb(seed, resp, pages)
        _enqueue_links(seed, resp, seen, queue, start_url)

        # ---- remaining pages: best-effort ----
        while queue and len(pages) < max_pages:
            url = queue.popleft()
            if url in seen or url.lower().endswith(SKIP_EXT):
                continue
            seen.add(url)
            try:
                r = client.get(url)
            except httpx.HTTPError:
                continue
            if not _is_html_ok(r):
                continue
            _absorb(url, r, pages)
            _enqueue_links(url, r, seen, queue, start_url)

    return pages
