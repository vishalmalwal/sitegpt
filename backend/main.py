"""FastAPI application: ingest, chat, analytics, evals + static widget/dashboard."""
from __future__ import annotations

import json
import os

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from . import analytics, evals, indexer, rag
from .config import settings
from .database import Chunk, Document, EvalRun, QueryLog, SessionLocal, Site, init_db
from .schemas import (
    ChatRequest, ChatResponse, EvalRequest, EvalSummary,
    IngestRequest, SiteStatus,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

app = FastAPI(title="Website-to-Chatbot Platform")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins_list,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ----------------------------- ingest -----------------------------
@app.post("/api/sites", response_model=SiteStatus)
def create_site(req: IngestRequest, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    if not req.url.startswith(("http://", "https://")):
        raise HTTPException(400, "URL must start with http:// or https://")
    site = Site(url=req.url, status="crawling")
    db.add(site)
    db.commit()
    tasks.add_task(indexer.ingest_site, site.id, req.max_pages)
    return _site_status(site)


@app.get("/api/sites", response_model=list[SiteStatus])
def list_sites(db: Session = Depends(get_db)):
    return [_site_status(s) for s in db.query(Site).order_by(Site.created_at.desc()).all()]


@app.get("/api/sites/{site_id}", response_model=SiteStatus)
def get_site(site_id: int, db: Session = Depends(get_db)):
    site = db.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site not found")
    return _site_status(site)


@app.delete("/api/sites/{site_id}")
def delete_site(site_id: int, db: Session = Depends(get_db)):
    """Delete a site and everything derived from it: chunks, documents, logs, evals."""
    site = db.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site not found")
    db.query(Chunk).filter(Chunk.site_id == site_id).delete(synchronize_session=False)
    db.query(Document).filter(Document.site_id == site_id).delete(synchronize_session=False)
    db.query(QueryLog).filter(QueryLog.site_id == site_id).delete(synchronize_session=False)
    db.query(EvalRun).filter(EvalRun.site_id == site_id).delete(synchronize_session=False)
    db.delete(site)
    db.commit()
    return {"deleted": True, "id": site_id}


# ----------------------------- chat -----------------------------
@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest, db: Session = Depends(get_db)):
    site = db.get(Site, req.site_id)
    if not site:
        raise HTTPException(404, "Site not found")
    if site.status != "ready":
        raise HTTPException(409, f"Site is not ready (status: {site.status})")

    result = rag.answer_question(db, req.site_id, req.question, judge=req.judge)

    db.add(QueryLog(
        site_id=req.site_id,
        question=req.question,
        answer=result["answer"],
        citations=json.dumps(result["citations"]),
        retrieved_ids=json.dumps(result["retrieved_ids"]),
        answered=result["answered"],
        faithfulness=result["faithfulness"],
        top_score=result["confidence"],
        latency_ms=result["latency_ms"],
    ))
    db.commit()

    return ChatResponse(
        answer=result["answer"],
        citations=result["citations"],
        answered=result["answered"],
        confidence=result["confidence"],
        faithfulness=result["faithfulness"],
        latency_ms=result["latency_ms"],
    )


# --------------------------- analytics ---------------------------
@app.get("/api/analytics/{site_id}")
def get_analytics(site_id: int, db: Session = Depends(get_db)):
    site = db.get(Site, site_id)
    if not site:
        raise HTTPException(404, "Site not found")
    data = analytics.overview(db, site_id)
    data["site"] = _site_status(site).model_dump()
    return data


# ----------------------------- evals -----------------------------
@app.post("/api/evals/{site_id}/run", response_model=EvalSummary)
def run_eval(site_id: int, req: EvalRequest, db: Session = Depends(get_db)):
    site = db.get(Site, site_id)
    if not site or site.status != "ready":
        raise HTTPException(409, "Site is not ready for evaluation")
    run = evals.run_eval(db, site_id, req.n_questions)
    return _eval_summary(run)


@app.get("/api/evals/{site_id}", response_model=list[EvalSummary])
def list_evals(site_id: int, db: Session = Depends(get_db)):
    runs = (
        db.query(EvalRun)
        .filter(EvalRun.site_id == site_id)
        .order_by(EvalRun.created_at.desc())
        .all()
    )
    return [_eval_summary(r) for r in runs]


@app.get("/api/evals/{site_id}/latest")
def latest_eval(site_id: int, db: Session = Depends(get_db)):
    run = (
        db.query(EvalRun)
        .filter(EvalRun.site_id == site_id)
        .order_by(EvalRun.created_at.desc())
        .first()
    )
    if not run:
        return {"exists": False}
    return {"exists": True, **_eval_summary(run).model_dump(), "results": json.loads(run.results)}


# --------------------------- serializers ---------------------------
def _site_status(site: Site) -> SiteStatus:
    return SiteStatus(
        id=site.id, url=site.url, title=site.title or "", status=site.status,
        error=site.error or "", n_pages=site.n_pages, n_chunks=site.n_chunks,
    )


def _eval_summary(run: EvalRun) -> EvalSummary:
    return EvalSummary(
        id=run.id, site_id=run.site_id, n_questions=run.n_questions,
        accuracy=run.accuracy, avg_faithfulness=run.avg_faithfulness,
        hallucination_rate=run.hallucination_rate, answer_rate=run.answer_rate,
        created_at=run.created_at.isoformat(),
    )


# --------------------------- static assets ---------------------------
@app.get("/widget.js")
def widget_js():
    return FileResponse(os.path.join(ROOT, "widget", "widget.js"), media_type="application/javascript")


# Multi-page dashboard (index.html, dashboard.html, playground.html, evals.html, install.html,
# app.css, shell.js). Mounted LAST so /api/* and /widget.js above take precedence.
app.mount("/", StaticFiles(directory=os.path.join(ROOT, "dashboard"), html=True), name="app")