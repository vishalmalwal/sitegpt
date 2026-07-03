"""SQLite persistence via SQLAlchemy. One file DB keeps the stack dependency-free."""
from __future__ import annotations

import datetime as dt
import os

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Integer, LargeBinary,
    String, Text, create_engine,
)
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker

from .config import settings

os.makedirs(os.path.dirname(settings.db_path) or ".", exist_ok=True)
engine = create_engine(
    f"sqlite:///{settings.db_path}",
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def now() -> dt.datetime:
    return dt.datetime.utcnow()


class Base(DeclarativeBase):
    pass


class Site(Base):
    __tablename__ = "sites"
    id = Column(Integer, primary_key=True)
    url = Column(String, nullable=False)
    title = Column(String, default="")
    # crawling -> indexing -> ready | failed
    status = Column(String, default="crawling")
    error = Column(Text, default="")
    n_pages = Column(Integer, default=0)
    n_chunks = Column(Integer, default=0)
    created_at = Column(DateTime, default=now)

    chunks = relationship("Chunk", back_populates="site", cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    site_id = Column(Integer, ForeignKey("sites.id"), index=True)
    url = Column(String)
    title = Column(String, default="")
    content = Column(Text)


class Chunk(Base):
    __tablename__ = "chunks"
    id = Column(Integer, primary_key=True)
    site_id = Column(Integer, ForeignKey("sites.id"), index=True)
    document_id = Column(Integer, ForeignKey("documents.id"))
    source_url = Column(String)
    source_title = Column(String, default="")
    content = Column(Text)
    # float32 embedding stored as raw bytes; decoded with numpy.frombuffer
    embedding = Column(LargeBinary)

    site = relationship("Site", back_populates="chunks")


class QueryLog(Base):
    __tablename__ = "query_logs"
    id = Column(Integer, primary_key=True)
    site_id = Column(Integer, ForeignKey("sites.id"), index=True)
    question = Column(Text)
    answer = Column(Text)
    citations = Column(Text, default="[]")      # JSON list of {url, title}
    retrieved_ids = Column(Text, default="[]")   # JSON list of chunk ids
    answered = Column(Boolean, default=True)     # False when model declined
    faithfulness = Column(Float, default=None)   # 0..1, grounding score (LLM judge)
    top_score = Column(Float, default=0.0)       # best rerank score (retrieval confidence)
    latency_ms = Column(Integer, default=0)
    created_at = Column(DateTime, default=now, index=True)


class EvalRun(Base):
    __tablename__ = "eval_runs"
    id = Column(Integer, primary_key=True)
    site_id = Column(Integer, ForeignKey("sites.id"), index=True)
    n_questions = Column(Integer, default=0)
    accuracy = Column(Float, default=0.0)           # answers matching reference
    avg_faithfulness = Column(Float, default=0.0)    # grounding in retrieved context
    hallucination_rate = Column(Float, default=0.0)  # share of answers below grounding threshold
    answer_rate = Column(Float, default=0.0)         # share the bot attempted to answer
    results = Column(Text, default="[]")             # JSON per-question detail
    created_at = Column(DateTime, default=now, index=True)


def init_db() -> None:
    Base.metadata.create_all(engine)
