"""RAG answer generation: retrieve -> prompt with numbered sources -> grounded answer.

The system prompt forces the model to answer only from the provided context and to
decline when the context is insufficient. Declining is a feature: an honest "I don't
know" is what keeps hallucination rate down, and we log it as answered=False.
"""
from __future__ import annotations

import time

from sqlalchemy.orm import Session

from . import llm, retrieval

ANSWER_SYSTEM = """You are a support assistant for one specific website. \
Answer ONLY using the numbered SOURCES provided. Follow these rules:
- If the sources do not contain the answer, reply exactly: "I don't have information about that in our documentation."
- Never invent facts, names, dates, URLs, prices, or policies that are not in the sources.
- When listing or naming items (people, dates, prices, steps), include ONLY items that \
appear verbatim in the sources. Copy names, numbers and dates exactly. Do not add, guess, \
reorder, or complete a list from your own knowledge. If the sources show a partial list, \
give exactly what is shown and nothing more.
- The user may phrase things differently from the sources (e.g. "before 1600" vs a \
"Pre-1600" heading, or "cost" vs "price"). Treat clearly equivalent wording as a match \
and use the relevant source rather than declining.
- Be concise and direct. Cite sources inline as [1], [2] where you use them.
- Do not mention "sources" or "context" as concepts; just answer naturally with the citations."""

JUDGE_SYSTEM = """You are a strict grader measuring whether an ANSWER is fully \
supported by the CONTEXT. Return JSON: {"faithfulness": <0..1>, "reason": "<short>"}.
faithfulness = fraction of the answer's factual claims that are directly supported by \
the context. A refusal like "I don't have information about that" is fully faithful \
(1.0). Unsupported specifics lower the score."""

DECLINE_MARKER = "i don't have information about that"


def _format_sources(passages: list[dict]) -> str:
    blocks = []
    for i, p in enumerate(passages, 1):
        blocks.append(f"[{i}] ({p['title'] or p['url']})\n{p['content']}")
    return "\n\n".join(blocks)


def answer_question(db: Session, site_id: int, question: str, judge: bool = False) -> dict:
    t0 = time.time()
    passages = retrieval.retrieve(db, site_id, question)

    if not passages:
        return {
            "answer": "I don't have information about that in our documentation.",
            "citations": [], "answered": False, "confidence": 0.0,
            "faithfulness": 1.0 if judge else None,
            "retrieved_ids": [], "latency_ms": int((time.time() - t0) * 1000),
        }

    context = _format_sources(passages)
    answer = llm.chat(
        ANSWER_SYSTEM,
        f"SOURCES:\n{context}\n\nQUESTION: {question}",
        max_tokens=600,
    )

    answered = DECLINE_MARKER not in answer.lower()
    # dedupe citations by URL, keep source order
    citations, seen = [], set()
    for p in passages:
        if p["url"] not in seen:
            seen.add(p["url"])
            citations.append(
                {"url": p["url"], "title": p["title"],
                 "snippet": p["content"][:160] + "..."}
            )

    faithfulness = None
    if judge:
        faithfulness = _judge_faithfulness(context, answer)

    return {
        "answer": answer,
        "citations": citations if answered else [],
        "answered": answered,
        "confidence": passages[0]["rerank_score"],
        "faithfulness": faithfulness,
        "retrieved_ids": [p["id"] for p in passages],
        "latency_ms": int((time.time() - t0) * 1000),
    }


def _judge_faithfulness(context: str, answer: str) -> float:
    try:
        result = llm.chat_json(
            JUDGE_SYSTEM, f"CONTEXT:\n{context}\n\nANSWER:\n{answer}", max_tokens=300
        )
        return max(0.0, min(1.0, float(result.get("faithfulness", 0.0))))
    except Exception:  # noqa: BLE001 - judging must never break a chat reply
        return None