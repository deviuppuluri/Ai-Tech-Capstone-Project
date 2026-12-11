# Task 1: Knowledge Brain - Database Models
from sqlalchemy import (
    Column, String, Text, Integer, DateTime, Boolean, ForeignKey, Index, UniqueConstraint,
    JSON, ARRAY, Float, Enum as SQLEnum
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from pgvector.sqlalchemy import Vector
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func
from datetime import datetime
from enum import Enum as PyEnum
import uuid


Base = declarative_base()


class IngestionStatus(PyEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class Article(Base):
    __tablename__ = "articles"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    url = Column(String(2048), unique=True, nullable=False, index=True)
    title = Column(String(512), nullable=False)
    category = Column(String(256), nullable=True)  # Section/category from sitemap
    folder = Column(String(256), nullable=True)     # Folder/topic
    content_hash = Column(String(64), nullable=False, index=True)  # SHA256 of content
    last_modified = Column(DateTime(timezone=True), nullable=True)
    scraped_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    is_active = Column(Boolean, default=True, nullable=False, index=True)

    # Relationships
    chunks = relationship("ArticleChunk", back_populates="article", cascade="all, delete-orphan")
    images = relationship("ArticleImage", back_populates="article", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_articles_category_folder", "category", "folder"),
        Index("ix_articles_active_modified", "is_active", "last_modified"),
    )


class ArticleChunk(Base):
    __tablename__ = "article_chunks"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_id = Column(PG_UUID(as_uuid=True), ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    heading = Column(String(512), nullable=True)
    content = Column(Text, nullable=False)
    token_count = Column(Integer, nullable=False)
    embedding = Column(Vector(384), nullable=True)  # pgvector
    char_start = Column(Integer, nullable=True)
    char_end = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    article = relationship("Article", back_populates="chunks")

    __table_args__ = (
        UniqueConstraint("article_id", "chunk_index", name="uq_article_chunk_index"),
        Index("ix_chunks_article_id", "article_id"),
    )


class ArticleImage(Base):
    __tablename__ = "article_images"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    article_id = Column(PG_UUID(as_uuid=True), ForeignKey("articles.id", ondelete="CASCADE"), nullable=False, index=True)
    image_url = Column(String(2048), nullable=False)
    alt_text = Column(String(512), nullable=True)
    caption = Column(Text, nullable=True)
    surrounding_text = Column(Text, nullable=True)  # Text before/after image
    vision_description = Column(Text, nullable=True)  # LLM-generated description
    vision_confidence = Column(Float, nullable=True)
    vision_model = Column(String(128), nullable=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    content_hash = Column(String(64), nullable=True)  # For deduplication

    article = relationship("Article", back_populates="images")

    __table_args__ = (
        Index("ix_images_article_id", "article_id"),
        Index("ix_images_processed", "processed_at"),
    )


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_type = Column(String(64), nullable=False)  # "full", "incremental", "retry"
    status = Column(SQLEnum(IngestionStatus), default=IngestionStatus.PENDING, nullable=False)
    total_pages = Column(Integer, default=0)
    processed_pages = Column(Integer, default=0)
    failed_pages = Column(Integer, default=0)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    error_summary = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_jobs_status_created", "status", "created_at"),
    )


class IngestionPageLog(Base):
    __tablename__ = "ingestion_page_logs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    job_id = Column(PG_UUID(as_uuid=True), ForeignKey("ingestion_jobs.id", ondelete="CASCADE"), nullable=False, index=True)
    url = Column(String(2048), nullable=False)
    status = Column(SQLEnum(IngestionStatus), nullable=False)
    attempts = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)
    content_hash = Column(String(64), nullable=True)
    article_id = Column(PG_UUID(as_uuid=True), ForeignKey("articles.id", ondelete="SET NULL"), nullable=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_page_logs_job_url", "job_id", "url"),
        Index("ix_page_logs_status", "status"),
    )


class Escalation(Base):
    __tablename__ = "escalations"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    question = Column(Text, nullable=False)
    context = Column(JSON, nullable=True)  # Retrieved chunks, confidence, etc.
    status = Column(String(32), default="open", nullable=False)  # open, answered, closed
    expert_answer = Column(Text, nullable=True)
    expert_sources = Column(JSON, nullable=True)  # URLs, notes from expert
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    answered_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_escalations_status", "status"),
    )


class QueryLog(Base):
    __tablename__ = "query_logs"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=True)
    status = Column(String(32), nullable=False)  # answered, insufficient_evidence, error
    confidence = Column(Float, nullable=True)
    sources = Column(JSON, nullable=True)  # List of {article_id, url, title, relevance}
    latency_ms = Column(Integer, nullable=True)
    model_used = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_query_logs_created", "created_at"),
        Index("ix_query_logs_status", "status"),
    )

# ... [Keep all existing imports and classes] ...

# ADD THIS TO THE END OF models.py:
class EscalationStatus(PyEnum):
    OPEN = "open"
    ANSWERED = "answered"
    CLOSED = "closed"
