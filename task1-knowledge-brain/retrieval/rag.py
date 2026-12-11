# Task 1: Knowledge Brain - RAG Question Answering Pipeline
import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Optional
from enum import Enum

from openai import AsyncOpenAI
from sqlalchemy import select

from app.config import settings
from app.database import get_session
from app.models import Article, Escalation, QueryLog, QueryStatus
from retrieval.embeddings import EmbeddingService, SearchResult

logger = logging.getLogger(__name__)


class AnswerStatus(str, Enum):
    ANSWERED = "answered"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    ERROR = "error"


@dataclass
class Source:
    article_id: str
    url: str
    title: str
    relevance: float
    heading: Optional[str] = None
    excerpt: Optional[str] = None


@dataclass
class RAGResponse:
    answer: str
    status: AnswerStatus
    sources: list[Source]
    confidence: float
    needs_human: bool
    escalation_id: Optional[str] = None
    latency_ms: int = 0


class RAGPipeline:
    """Retrieval-Augmented Generation pipeline for answering questions."""

    def __init__(self):
        self.embedder = EmbeddingService()
        self.client = AsyncOpenAI(api_key=settings.anthropic_api_key)
        self.model = settings.claude_model
        self.max_tokens = settings.claude_max_tokens
        self.temperature = settings.claude_temperature

    async def answer(self, question: str, top_k: int = None) -> RAGResponse:
        """Answer a question using RAG."""
        start_time = time.time()

        try:
            # 1. Retrieve relevant chunks
            search_results = await self.embedder.search(
                query=question,
                top_k=top_k or settings.top_k,
            )

            if not search_results:
                return await self._insufficient_evidence(question, start_time, "No relevant content found")

            # 2. Filter and rank results
            filtered_results = self._filter_results(search_results, question)

            if not filtered_results:
                return await self._insufficient_evidence(question, start_time, "No results above threshold")

            # 3. Build context from results
            context = self._build_context(filtered_results)

            # 4. Generate answer
            answer, confidence = await self._generate_answer(question, context, filtered_results)

            # 5. Prepare sources
            sources = self._prepare_sources(filtered_results)

            # 6. Check if escalation needed
            needs_human = confidence < 0.5 or "I don't know" in answer or "insufficient" in answer.lower()
            escalation_id = None

            if needs_human:
                escalation_id = await self._create_escalation(question, context, filtered_results)

            latency_ms = int((time.time() - start_time) * 1000)

            # Log query
            await self._log_query(question, answer, AnswerStatus.ANSWERED if not needs_human else AnswerStatus.INSUFFICIENT_EVIDENCE,
                                confidence, sources, latency_ms)

            return RAGResponse(
                answer=answer,
                status=AnswerStatus.ANSWERED if not needs_human else AnswerStatus.INSUFFICIENT_EVIDENCE,
                sources=sources,
                confidence=confidence,
                needs_human=needs_human,
                escalation_id=escalation_id,
                latency_ms=latency_ms,
            )

        except Exception as e:
            logger.exception("Error in RAG pipeline")
            latency_ms = int((time.time() - start_time) * 1000)
            await self._log_query(question, "", AnswerStatus.ERROR, 0.0, [], latency_ms)
            return RAGResponse(
                answer=f"Error: {str(e)}",
                status=AnswerStatus.ERROR,
                sources=[],
                confidence=0.0,
                needs_human=True,
                latency_ms=latency_ms,
            )

    def _filter_results(self, results: list[SearchResult], question: str) -> list[SearchResult]:
        """Filter and rank search results."""
        # Already sorted by similarity from vector search
        # Apply minimum threshold
        threshold = settings.similarity_threshold
        filtered = [r for r in results if r.similarity >= threshold]

        # Limit to rerank_top_k
        return filtered[:settings.rerank_top_k]

    def _build_context(self, results: list[SearchResult]) -> str:
        """Build context string from search results."""
        context_parts = []
        for i, result in enumerate(results, 1):
            heading = f" ({result.chunk_heading})" if result.chunk_heading else ""
            context_parts.append(
                f"[Source {i}] {result.article_title}{heading}\n"
                f"URL: {result.article_url}\n"
                f"Content: {result.chunk_content[:1500]}\n"
            )
        return "\n---\n".join(context_parts)

    async def _generate_answer(
        self,
        question: str,
        context: str,
        results: list[SearchResult],
    ) -> tuple[str, float]:
        """Generate answer using Claude."""
        system_prompt = """You are a helpful technical support assistant for Brilliant Directories.
Answer questions using ONLY the provided context from the help center articles.
If the context doesn't contain enough information to answer confidently, say so explicitly.
Always cite your sources using [Source X] format.
Be concise but complete. Include specific steps, settings, and values when available."""

        user_prompt = f"""Question: {question}

Context from help center articles:
{context}

Instructions:
1. Answer based ONLY on the provided context
2. Cite sources as [Source X] for each fact
3. If context is insufficient, state: "I don't have enough information to answer this question confidently."
4. Include specific steps, menu paths, setting names, and values when mentioned in sources
5. If multiple sources conflict, mention the discrepancy

Answer:"""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=self.max_tokens,
                temperature=self.temperature,
            )

            answer = response.choices[0].message.content.strip()

            # Estimate confidence based on answer content and source relevance
            avg_relevance = sum(r.similarity for r in results) / len(results)
            confidence = self._estimate_confidence(answer, avg_relevance)

            return answer, confidence

        except Exception as e:
            logger.exception("Claude API error")
            return f"Error generating answer: {str(e)}", 0.0

    def _estimate_confidence(self, answer: str, avg_relevance: float) -> float:
        """Estimate confidence based on answer content and source relevance."""
        base_confidence = avg_relevance

        # Reduce confidence for uncertainty indicators
        uncertainty_phrases = [
            "i don't know", "insufficient", "not enough", "cannot answer",
            "unclear", "not mentioned", "not specified", "may be", "might be",
        ]
        answer_lower = answer.lower()
        for phrase in uncertainty_phrases:
            if phrase in answer_lower:
                base_confidence *= 0.5
                break

        # Boost for specific citations
        if "[source" in answer_lower:
            base_confidence = min(1.0, base_confidence * 1.1)

        return round(base_confidence, 2)

    def _prepare_sources(self, results: list[SearchResult]) -> list[Source]:
        """Convert search results to source citations."""
        sources = []
        for i, result in enumerate(results, 1):
            sources.append(Source(
                article_id=str(result.article_id),
                url=result.article_url,
                title=result.article_title,
                relevance=round(result.similarity, 3),
                heading=result.chunk_heading,
                excerpt=result.chunk_content[:300] + "..." if len(result.chunk_content) > 300 else result.chunk_content,
            ))
        return sources

    async def _create_escalation(
        self,
        question: str,
        context: str,
        results: list[SearchResult],
    ) -> str:
        """Create escalation for human expert."""
        async with get_session() as session:
            escalation = Escalation(
                question=question,
                context={
                    "sources": [
                        {
                            "article_id": str(r.article_id),
                            "url": r.article_url,
                            "title": r.article_title,
                            "relevance": r.similarity,
                        }
                        for r in results
                    ],
                    "retrieved_context": context[:5000],
                },
                status="open",
            )
            session.add(escalation)
            await session.commit()
            await session.refresh(escalation)
            return str(escalation.id)

    async def _insufficient_evidence(
        self,
        question: str,
        start_time: float,
        reason: str,
    ) -> RAGResponse:
        """Handle insufficient evidence case."""
        latency_ms = int((time.time() - start_time) * 1000)
        escalation_id = await self._create_escalation(question, reason, [])
        await self._log_query(question, "", AnswerStatus.INSUFFICIENT_EVIDENCE, 0.0, [], latency_ms)

        return RAGResponse(
            answer="I don't have enough information in the help center to answer this question confidently. "
                   "I've escalated this to a human expert who will provide an answer soon.",
            status=AnswerStatus.INSUFFICIENT_EVIDENCE,
            sources=[],
            confidence=0.0,
            needs_human=True,
            escalation_id=escalation_id,
            latency_ms=latency_ms,
        )

    async def _log_query(
        self,
        question: str,
        answer: str,
        status: AnswerStatus,
        confidence: float,
        sources: list[Source],
        latency_ms: int,
    ):
        """Log query for analytics."""
        async with get_session() as session:
            log = QueryLog(
                question=question,
                answer=answer,
                status=status.value,
                confidence=confidence,
                sources=[s.__dict__ for s in sources],
                latency_ms=latency_ms,
                model_used=settings.claude_model,
            )
            session.add(log)
            await session.commit()

    async def resolve_escalation(self, escalation_id: str, expert_answer: str, expert_sources: list = None) -> bool:
        """Resolve an escalation with expert answer."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(Escalation).where(Escalation.id == escalation_id)
            )
            escalation = result.scalar_one_or_none()
            if not escalation:
                return False

            escalation.status = "answered"
            escalation.expert_answer = expert_answer
            escalation.expert_sources = expert_sources or []
            escalation.answered_at = asyncio.get_event_loop().time()  # placeholder for datetime
            await session.commit()
            return True