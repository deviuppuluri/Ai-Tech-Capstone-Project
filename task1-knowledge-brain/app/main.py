# Task 1: Knowledge Brain - FastAPI Application
from contextlib import asynccontextmanager
from datetime import datetime
import logging
import uuid
import os

from fastapi import FastAPI, HTTPException, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.config import settings
from app.database import init_db, close_db, get_db_session
from app.models import (
    Article, ArticleChunk, IngestionJob, IngestionPageLog,
    IngestionStatus, Escalation, EscalationStatus, QueryLog
)
from app.schemas import (
    QueryRequest, QueryResponse, SourceResponse,
    IngestionRunRequest, IngestionRunResponse, IngestionStatusResponse, IngestionSummaryResponse,
    EscalationCreateRequest, EscalationCreateResponse, EscalationResolveRequest, EscalationResponse,
    HealthResponse, AnswerStatus,
)
from retrieval.rag import RAGPipeline
from ingestion.crawler import PoliteCrawler
from ingestion.sitemap import SitemapParser

# FIX: Ensure logging level is a valid string
log_level_str = str(settings.log_level).upper()
logging.basicConfig(
    level=getattr(logging, log_level_str, logging.INFO),
    format='{"time": "%(asctime)s", "level": "%(levelname)s", "logger": "%(name)s", "message": "%(message)s"}',
)
logger = logging.getLogger(__name__)

# Global RAG pipeline
rag_pipeline = RAGPipeline()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    # Startup
    logger.info("Starting Knowledge Brain API")
    await init_db()
    logger.info("Database initialized")

    yield

    # Shutdown
    logger.info("Shutting down Knowledge Brain API")
    await close_db()


app = FastAPI(
    title="Knowledge Brain API",
    description="RAG-based knowledge system for Brilliant Directories help center",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS for downstream tasks
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Health check
@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(
        status="healthy",
        version="1.0.0",
        database="connected",
        timestamp=datetime.utcnow(),
    )


# Query endpoint - main RAG interface
@app.post("/query", response_model=QueryResponse)
async def query_knowledge(request: QueryRequest):
    """Answer a question using the knowledge base."""
    response = await rag_pipeline.answer(request.question, request.top_k)

    return QueryResponse(
        answer=response.answer,
        status=AnswerStatus(response.status.value),
        sources=[
            SourceResponse(
                article_id=uuid.UUID(s.article_id),
                url=s.url,
                title=s.title,
                relevance=s.relevance,
                heading=s.heading,
                excerpt=s.excerpt,
            )
            for s in response.sources
        ],
        confidence=response.confidence,
        needs_human=response.needs_human,
        escalation_id=uuid.UUID(response.escalation_id) if response.escalation_id else None,
        latency_ms=response.latency_ms,
    )


# Ingestion endpoints
@app.post("/ingestion/run", response_model=IngestionRunResponse)
async def run_ingestion(request: IngestionRunRequest, background_tasks: BackgroundTasks):
    """Start an ingestion job."""
    async with get_db_session() as session:
        job = IngestionJob(
            job_type=request.job_type,
            status=IngestionStatus.PENDING,
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)

    # Run in background
    background_tasks.add_task(run_ingestion_job, str(job.id), request.job_type)

    return IngestionRunResponse(
        job_id=job.id,
        status=IngestionStatus.PENDING,
        message=f"{request.job_type.capitalize()} ingestion started",
    )


async def run_ingestion_job(job_id: str, job_type: str):
    """Background task to run ingestion."""
    try:
        async with PoliteCrawler(job_id) as crawler:
            if job_type == "full":
                result = await crawler.crawl_incremental()
            else:
                result = await crawler.crawl_incremental()
            logger.info(f"Ingestion job {job_id} completed: {result}")
    except Exception as e:
        logger.exception(f"Ingestion job {job_id} failed")
        # Update job status to failed
        async with get_db_session() as session:
            result = await session.execute(
                select(IngestionJob).where(IngestionJob.id == uuid.UUID(job_id))
            )
            job = result.scalar_one_or_none()
            if job:
                job.status = IngestionStatus.FAILED
                job.error_summary = {"error": str(e)}
                job.completed_at = datetime.utcnow()
                await session.commit()


@app.get("/ingestion/status/{job_id}", response_model=IngestionStatusResponse)
async def get_ingestion_status(job_id: uuid.UUID):
    """Get ingestion job status."""
    async with get_db_session() as session:
        result = await session.execute(
            select(IngestionJob).where(IngestionJob.id == job_id)
        )
        job = result.scalar_one_or_none()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        return IngestionStatusResponse(
            job_id=job.id,
            job_type=job.job_type,
            status=IngestionStatus(job.status.value),
            total_pages=job.total_pages,
            processed_pages=job.processed_pages,
            failed_pages=job.failed_pages,
            started_at=job.started_at,
            completed_at=job.completed_at,
            error_summary=job.error_summary,
        )


@app.get("/ingestion/summary", response_model=IngestionSummaryResponse)
async def get_ingestion_summary():
    """Get summary of latest ingestion job."""
    async with get_db_session() as session:
        result = await session.execute(
            select(IngestionJob)
            .order_by(IngestionJob.created_at.desc())
            .limit(1)
        )
        job = result.scalar_one_or_none()
        if not job:
            return IngestionSummaryResponse(
                total=0, success=0, failed=0, skipped_unchanged=0, skipped_removed=0, errors=[]
            )

        # Get page logs for this job
        logs_result = await session.execute(
            select(IngestionPageLog).where(IngestionPageLog.job_id == job.id)
        )
        logs = list(logs_result.scalars().all())

        return IngestionSummaryResponse(
            total=len(logs),
            success=sum(1 for l in logs if l.status == IngestionStatus.COMPLETED),
            failed=sum(1 for l in logs if l.status in (IngestionStatus.FAILED,)),
            skipped_unchanged=sum(1 for l in logs if l.status == IngestionStatus.SKIPPED),
            skipped_removed=0,
            errors=[l.last_error for l in logs if l.last_error],
        )


# Escalation endpoints
@app.post("/escalations", response_model=EscalationCreateResponse)
async def create_escalation(request: EscalationCreateRequest):
    """Create a new escalation for human expert."""
    async with get_db_session() as session:
        escalation = Escalation(
            question=request.question,
            context=request.context,
            status=EscalationStatus.OPEN,
        )
        session.add(escalation)
        await session.commit()
        await session.refresh(escalation)

    return EscalationCreateResponse(
        escalation_id=escalation.id,
        status=EscalationStatus.OPEN,
        message="Escalation created. A human expert will review.",
    )


@app.get("/escalations/{escalation_id}", response_model=EscalationResponse)
async def get_escalation(escalation_id: uuid.UUID):
    """Get escalation details."""
    async with get_db_session() as session:
        result = await session.execute(
            select(Escalation).where(Escalation.id == escalation_id)
        )
        escalation = result.scalar_one_or_none()
        if not escalation:
            raise HTTPException(status_code=404, detail="Escalation not found")

        return EscalationResponse(
            id=escalation.id,
            question=escalation.question,
            context=escalation.context,
            status=EscalationStatus(escalation.status),
            expert_answer=escalation.expert_answer,
            expert_sources=escalation.expert_sources,
            created_at=escalation.created_at,
            answered_at=escalation.answered_at,
            resolved_at=escalation.resolved_at,
        )


@app.post("/escalations/{escalation_id}/resolve", response_model=EscalationResponse)
async def resolve_escalation(escalation_id: uuid.UUID, request: EscalationResolveRequest):
    """Resolve escalation with expert answer."""
    from retrieval.rag import rag_pipeline
    success = await rag_pipeline.resolve_escalation(
        str(escalation_id),
        request.expert_answer,
        request.expert_sources,
    )
    if not success:
        raise HTTPException(status_code=404, detail="Escalation not found")

    return await get_escalation(escalation_id)


@app.get("/escalations", response_model=list[EscalationResponse])
async def list_escalations(status: Optional[str] = None, limit: int = 50):
    """List escalations."""
    async with get_db_session() as session:
        query = select(Escalation).order_by(Escalation.created_at.desc()).limit(limit)
        if status:
            query = query.where(Escalation.status == status)
        result = await session.execute(query)
        escalations = list(result.scalars().all())

        return [
            EscalationResponse(
                id=e.id,
                question=e.question,
                context=e.context,
                status=EscalationStatus(e.status),
                expert_answer=e.expert_answer,
                expert_sources=e.expert_sources,
                created_at=e.created_at,
                answered_at=e.answered_at,
                resolved_at=e.resolved_at,
            )
            for e in escalations
        ]


# Stats endpoint
@app.get("/stats")
async def get_stats():
    """Get knowledge base statistics."""
    async with get_db_session() as session:
        articles_count = await session.execute(select(func.count(Article.id)).where(Article.is_active == True))
        chunks_count = await session.execute(select(func.count(ArticleChunk.id)))
        images_count = await session.execute(select(func.count(ArticleImage.id)))
        escalations_open = await session.execute(
            select(func.count(Escalation.id)).where(Escalation.status == EscalationStatus.OPEN)
        )
        queries_today = await session.execute(
            select(func.count(QueryLog.id)).where(QueryLog.created_at >= datetime.utcnow().date())
        )

        return {
            "articles": articles_count.scalar(),
            "chunks": chunks_count.scalar(),
            "images": images_count.scalar(),
            "open_escalations": escalations_open.scalar(),
            "queries_today": queries_today.scalar(),
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        workers=settings.api_workers,
        reload=False,
    )
