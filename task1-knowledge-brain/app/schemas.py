# Task 1: Knowledge Brain - API Schemas
from pydantic import BaseModel, Field, HttpUrl
from typing import Optional, List
from datetime import datetime
from enum import Enum
import uuid


class AnswerStatus(str, Enum):
    ANSWERED = "answered"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    ERROR = "error"


class IngestionStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class EscalationStatus(str, Enum):
    OPEN = "open"
    ANSWERED = "answered"
    CLOSED = "closed"


# Query API
class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000, description="User question")
    top_k: Optional[int] = Field(None, ge=1, le=20, description="Number of results to retrieve")
    category: Optional[str] = Field(None, description="Filter by category")
    folder: Optional[str] = Field(None, description="Filter by folder")


class SourceResponse(BaseModel):
    article_id: uuid.UUID
    url: HttpUrl
    title: str
    relevance: float = Field(..., ge=0.0, le=1.0)
    heading: Optional[str] = None
    excerpt: Optional[str] = None


class QueryResponse(BaseModel):
    answer: str
    status: AnswerStatus
    sources: List[SourceResponse] = []
    confidence: float = Field(..., ge=0.0, le=1.0)
    needs_human: bool
    escalation_id: Optional[uuid.UUID] = None
    latency_ms: int


# Ingestion API
class IngestionRunRequest(BaseModel):
    job_type: str = Field(default="incremental", pattern="^(full|incremental|retry)$")
    force: bool = Field(default=False, description="Force re-processing of unchanged pages")


class IngestionRunResponse(BaseModel):
    job_id: uuid.UUID
    status: IngestionStatus
    message: str


class IngestionStatusResponse(BaseModel):
    job_id: uuid.UUID
    job_type: str
    status: IngestionStatus
    total_pages: int
    processed_pages: int
    failed_pages: int
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_summary: Optional[dict] = None


class IngestionSummaryResponse(BaseModel):
    total: int
    success: int
    failed: int
    skipped_unchanged: int
    skipped_removed: int
    errors: List[str] = []


# Escalation API
class EscalationCreateRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    context: Optional[dict] = None


class EscalationCreateResponse(BaseModel):
    escalation_id: uuid.UUID
    status: EscalationStatus
    message: str


class EscalationResolveRequest(BaseModel):
    expert_answer: str = Field(..., min_length=1)
    expert_sources: Optional[List[dict]] = None


class EscalationResponse(BaseModel):
    id: uuid.UUID
    question: str
    context: Optional[dict]
    status: EscalationStatus
    expert_answer: Optional[str]
    expert_sources: Optional[List[dict]]
    created_at: datetime
    answered_at: Optional[datetime]
    resolved_at: Optional[datetime]


# Health
class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    timestamp: datetime