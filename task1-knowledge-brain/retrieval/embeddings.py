# Task 1: Knowledge Brain - Embeddings & Vector Search
import asyncio
import logging
from typing import Optional
from dataclasses import dataclass

import numpy as np
from sentence_transformers import SentenceTransformer
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.models import ArticleChunk, ArticleImage

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    chunk_id: str
    article_id: str
    article_url: str
    article_title: str
    chunk_content: str
    chunk_heading: Optional[str]
    similarity: float
    category: Optional[str] = None
    folder: Optional[str] = None


class EmbeddingService:
    """Generate embeddings and perform vector search."""

    def __init__(self):
        self.model: Optional[SentenceTransformer] = None
        self._model_lock = asyncio.Lock()

    async def _get_model(self) -> SentenceTransformer:
        """Lazy load the embedding model."""
        if self.model is None:
            async with self._model_lock:
                if self.model is None:
                    logger.info(f"Loading embedding model: {settings.embedding_model}")
                    self.model = SentenceTransformer(settings.embedding_model)
                    logger.info("Embedding model loaded")
        return self.model

    async def generate_embeddings(self, texts: list[str]) -> np.ndarray:
        """Generate embeddings for a list of texts."""
        model = await self._get_model()
        # Run in thread pool to avoid blocking
        loop = asyncio.get_event_loop()
        embeddings = await loop.run_in_executor(
            None,
            lambda: model.encode(texts, batch_size=settings.embedding_batch_size, show_progress_bar=False)
        )
        return embeddings

    async def embed_chunks(self, chunk_ids: list[str]) -> int:
        """Generate and store embeddings for chunks without them."""
        async with get_session() as session:
            # Get chunks without embeddings
            result = await session.execute(
                select(ArticleChunk)
                .where(ArticleChunk.id.in_(chunk_ids))
                .where(ArticleChunk.embedding.is_(None))
            )
            chunks = list(result.scalars().all())

            if not chunks:
                return 0

            texts = [c.content for c in chunks]
            embeddings = await self.generate_embeddings(texts)

            # Update chunks
            for chunk, embedding in zip(chunks, embeddings):
                chunk.embedding = embedding.tolist()

            await session.commit()
            logger.info(f"Generated embeddings for {len(chunks)} chunks")
            return len(chunks)

    async def search(
        self,
        query: str,
        top_k: int = None,
        similarity_threshold: float = None,
        category: Optional[str] = None,
        folder: Optional[str] = None,
    ) -> list[SearchResult]:
        """Semantic vector search with optional filters."""
        top_k = top_k or settings.top_k
        similarity_threshold = similarity_threshold or settings.similarity_threshold

        # Generate query embedding
        query_embedding = (await self.generate_embeddings([query]))[0]

        async with get_session() as session:
            # Build query with filters
            sql = """
                SELECT
                    ac.id as chunk_id,
                    ac.article_id,
                    a.url as article_url,
                    a.title as article_title,
                    ac.content as chunk_content,
                    ac.heading as chunk_heading,
                    a.category,
                    a.folder,
                    1 - (ac.embedding <=> :query_embedding) as similarity
                FROM article_chunks ac
                JOIN articles a ON a.id = ac.article_id
                WHERE a.is_active = true
                AND ac.embedding IS NOT NULL
            """
            params = {"query_embedding": query_embedding.tolist(), "top_k": top_k}

            if category:
                sql += " AND a.category = :category"
                params["category"] = category
            if folder:
                sql += " AND a.folder = :folder"
                params["folder"] = folder

            sql += """
                AND 1 - (ac.embedding <=> :query_embedding) >= :threshold
                ORDER BY ac.embedding <=> :query_embedding
                LIMIT :top_k
            """
            params["threshold"] = similarity_threshold

            result = await session.execute(text(sql), params)
            rows = result.fetchall()

            return [
                SearchResult(
                    chunk_id=str(row.chunk_id),
                    article_id=str(row.article_id),
                    article_url=row.article_url,
                    article_title=row.article_title,
                    chunk_content=row.chunk_content,
                    chunk_heading=row.chunk_heading,
                    similarity=float(row.similarity),
                    category=row.category,
                    folder=row.folder,
                )
                for row in rows
            ]

    async def hybrid_search(
        self,
        query: str,
        top_k: int = None,
        keyword_weight: float = 0.3,
    ) -> list[SearchResult]:
        """Hybrid search: combine vector similarity with keyword matching."""
        # For now, use vector search with a lower threshold to get more candidates
        # In production, add full-text search (tsvector) and combine scores
        return await self.search(query, top_k=top_k or settings.top_k, similarity_threshold=0.5)


class ImageEmbeddingService:
    """Generate embeddings for images using vision model descriptions."""

    def __init__(self):
        self.text_embedder = EmbeddingService()

    async def embed_image_descriptions(self, image_ids: list[str]) -> int:
        """Generate embeddings for image vision descriptions."""
        async with get_session() as session:
            result = await session.execute(
                select(ArticleImage)
                .where(ArticleImage.id.in_(image_ids))
                .where(ArticleImage.vision_description.is_not(None))
                .where(ArticleImage.vision_embedding.is_(None))
            )
            images = list(result.scalars().all())

            if not images:
                return 0

            texts = [img.vision_description for img in images]
            embeddings = await self.text_embedder.generate_embeddings(texts)

            # Note: Would need to add vision_embedding column to ArticleImage model
            # For now, we skip this and use text embeddings of descriptions
            logger.info(f"Would generate embeddings for {len(images)} image descriptions")
            return len(images)