"""Eval harness. This is the piece that turns a demo into a measurable system.

Two-stage, reference-based evaluation:
  1. GENERATE: sample real chunks from the indexed site and ask the LLM to write a
     natural user question + a reference answer grounded in that chunk. This yields
     a gold set specific to the customer's own content (no manual labeling).
  2. GRADE: run each question through the live RAG pipeline, then LLM-judge two axes:
       - correctness: does the bot's answer match the reference?  -> accuracy
       - faithfulness: is every claim supported by what was retrieved? -> hallucination

Hallucination rate = share of answered questions whose faithfulness falls below a
threshold. Answer rate = share the bot chose to answer at all. Together these are the
numbers that justify a monthly QA retainer.
"""
from __future__ import annotations

import json
import random

from sqlalchemy.orm import Session

from . import llm, rag
from .database import Chunk, EvalRun

HALLUCINATION_THRESHOLD = 0.7  # faithfulness below this counts as a hallucination

GEN_SYSTEM = """You write evaluation questions for a website's support bot. Given a \
passage, produce ONE realistic question a visitor might ask that the passage answers, \
plus a short reference answer drawn only from the passage. \
Return JSON: {"question": "...", "reference": "..."}. \
Avoid questions that quote the passage verbatim; phrase them as a real user would."""

GRADE_SYSTEM = """You grade a support bot answer against a reference answer and the \
context it retrieved. Return JSON:
{"correct": true|false, "faithfulness": <0..1>, "reason": "<short>"}
- correct: does the bot answer convey the same key facts as the reference?
- faithfulness: fraction of the bot answer's claims supported by the context (a \
refusal is 1.0)."""


def generate_eval_set(db: Session, site_id: int, n: int) -> list[dict]:
    chunks = db.query(Chunk).filter(Chunk.site_id == site_id).all()
    if not chunks:
        return []
    sample = random.sample(chunks, min(n, len(chunks)))
    eval_set = []
    for chunk in sample:
        try:
            item = llm.chat_json(GEN_SYSTEM, f"PASSAGE:\n{chunk.content}", max_tokens=400)
            q, ref = item.get("question", "").strip(), item.get("reference", "").strip()
            if q and ref:
                eval_set.append({"question": q, "reference": ref, "source_chunk": chunk.id})
        except Exception:  # noqa: BLE001 - skip a bad generation, keep the run going
            continue
    return eval_set


def run_eval(db: Session, site_id: int, n: int) -> EvalRun:
    eval_set = generate_eval_set(db, site_id, n)
    results: list[dict] = []

    for item in eval_set:
        out = rag.answer_question(db, site_id, item["question"], judge=False)
        context = "\n\n".join(
            c.content for c in db.query(Chunk).filter(Chunk.id.in_(out["retrieved_ids"])).all()
        )
        grade = _grade(item["reference"], out["answer"], context)
        results.append(
            {
                "question": item["question"],
                "reference": item["reference"],
                "answer": out["answer"],
                "answered": out["answered"],
                "correct": grade["correct"],
                "faithfulness": grade["faithfulness"],
                "reason": grade["reason"],
            }
        )

    run = _aggregate(site_id, results)
    db.add(run)
    db.commit()
    return run


def _grade(reference: str, answer: str, context: str) -> dict:
    try:
        g = llm.chat_json(
            GRADE_SYSTEM,
            f"CONTEXT:\n{context}\n\nREFERENCE:\n{reference}\n\nBOT ANSWER:\n{answer}",
            max_tokens=300,
        )
        return {
            "correct": bool(g.get("correct", False)),
            "faithfulness": max(0.0, min(1.0, float(g.get("faithfulness", 0.0)))),
            "reason": str(g.get("reason", ""))[:200],
        }
    except Exception:  # noqa: BLE001
        return {"correct": False, "faithfulness": 0.0, "reason": "grading failed"}


def _aggregate(site_id: int, results: list[dict]) -> EvalRun:
    n = len(results)
    if n == 0:
        return EvalRun(site_id=site_id, n_questions=0, results="[]")

    answered = [r for r in results if r["answered"]]
    accuracy = sum(r["correct"] for r in results) / n
    avg_faith = sum(r["faithfulness"] for r in results) / n
    hallucinated = sum(
        1 for r in answered if r["faithfulness"] < HALLUCINATION_THRESHOLD
    )
    halluc_rate = (hallucinated / len(answered)) if answered else 0.0

    return EvalRun(
        site_id=site_id,
        n_questions=n,
        accuracy=round(accuracy, 4),
        avg_faithfulness=round(avg_faith, 4),
        hallucination_rate=round(halluc_rate, 4),
        answer_rate=round(len(answered) / n, 4),
        results=json.dumps(results),
    )
