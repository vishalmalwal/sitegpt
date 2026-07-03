"""Aggregate the query log into the numbers the dashboard shows.

Everything here reads QueryLog only — the analytics layer is decoupled from
retrieval so you can add metrics without touching the RAG path.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter

from sqlalchemy import func
from sqlalchemy.orm import Session

from .database import QueryLog


def overview(db: Session, site_id: int) -> dict:
    logs = (
        db.query(QueryLog)
        .filter(QueryLog.site_id == site_id)
        .order_by(QueryLog.created_at.desc())
        .all()
    )
    total = len(logs)
    if total == 0:
        return _empty()

    answered = [l for l in logs if l.answered]
    judged = [l for l in logs if l.faithfulness is not None]
    hallucinated = [l for l in judged if l.faithfulness < 0.7]

    return {
        "total_queries": total,
        "answer_rate": round(len(answered) / total, 3),
        "deflection_rate": round((total - len(answered)) / total, 3),
        "avg_confidence": round(sum(l.top_score for l in logs) / total, 3),
        "avg_latency_ms": int(sum(l.latency_ms for l in logs) / total),
        "avg_faithfulness": (
            round(sum(l.faithfulness for l in judged) / len(judged), 3) if judged else None
        ),
        "hallucination_rate": (
            round(len(hallucinated) / len(judged), 3) if judged else None
        ),
        "top_questions": _top_questions(logs),
        "unanswered": _unanswered(logs),
        "volume_by_day": _volume_by_day(logs),
        "recent": _recent(logs),
    }


def _top_questions(logs, k: int = 8) -> list[dict]:
    counter = Counter(l.question.strip().lower() for l in logs)
    display = {l.question.strip().lower(): l.question.strip() for l in logs}
    return [{"question": display[q], "count": c} for q, c in counter.most_common(k)]


def _unanswered(logs, k: int = 10) -> list[dict]:
    seen, out = set(), []
    for l in logs:  # logs are newest-first
        if not l.answered and l.question.lower() not in seen:
            seen.add(l.question.lower())
            out.append({"question": l.question, "at": l.created_at.isoformat()})
        if len(out) >= k:
            break
    return out


def _volume_by_day(logs) -> list[dict]:
    days = {(dt.date.today() - dt.timedelta(days=i)).isoformat(): 0 for i in range(13, -1, -1)}
    for l in logs:
        key = l.created_at.date().isoformat()
        if key in days:
            days[key] += 1
    return [{"date": d, "count": c} for d, c in days.items()]


def _recent(logs, k: int = 15) -> list[dict]:
    return [
        {
            "question": l.question,
            "answered": l.answered,
            "faithfulness": l.faithfulness,
            "confidence": round(l.top_score, 3),
            "latency_ms": l.latency_ms,
            "at": l.created_at.isoformat(),
        }
        for l in logs[:k]
    ]


def _empty() -> dict:
    return {
        "total_queries": 0, "answer_rate": 0, "deflection_rate": 0,
        "avg_confidence": 0, "avg_latency_ms": 0, "avg_faithfulness": None,
        "hallucination_rate": None, "top_questions": [], "unanswered": [],
        "volume_by_day": [], "recent": [],
    }
