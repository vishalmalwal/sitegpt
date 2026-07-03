"""API request/response shapes."""
from __future__ import annotations

from pydantic import BaseModel


class IngestRequest(BaseModel):
    url: str
    max_pages: int | None = None


class SiteStatus(BaseModel):
    id: int
    url: str
    title: str
    status: str
    error: str = ""
    n_pages: int = 0
    n_chunks: int = 0


class Citation(BaseModel):
    url: str
    title: str
    snippet: str = ""


class ChatRequest(BaseModel):
    site_id: int
    question: str
    judge: bool = False  # compute a live faithfulness score (adds one LLM call)


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    answered: bool
    confidence: float          # retrieval confidence (top rerank score, 0..1)
    faithfulness: float | None  # grounding score if judge=True
    latency_ms: int


class EvalRequest(BaseModel):
    n_questions: int = 12


class EvalSummary(BaseModel):
    id: int
    site_id: int
    n_questions: int
    accuracy: float
    avg_faithfulness: float
    hallucination_rate: float
    answer_rate: float
    created_at: str
