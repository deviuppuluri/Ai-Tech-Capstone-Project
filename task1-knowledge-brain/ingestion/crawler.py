# Task 1: Knowledge Brain - Polite, Resumable Crawler
import asyncio
import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from enum import Enum

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from app.config import settings
from app.database import get_session
from app.models import Article, ArticleChunk, ArticleImage, IngestionJob, IngestionPageLog, IngestionStatus
from ingestion.sitemap import SitemapParser, SitemapEntry
from ingestion.article_parser import ArticleParser, ParsedArticle

logger = logging.getLogger(__name__)


class CrawlResult(Enum):
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED_UNCHANGED = "skipped_unchanged"
    SKIPPED_REMOVED = "skipped_removed"
    ERROR = "error"


@dataclass
class PageResult:
    url: str
    result: CrawlResult
    article_id: Optional[str] = None
    content_hash: Optional[str] = None
    error: Optional[str] = None
    chunks_count: int = 0
    images_count: int = 0


class PoliteCrawler:
    """Resumable, rate-limited crawler with checkpointing."""

    def __init__(self, job_id: str):
        self.job_id = job_id
        self.sitemap_parser = SitemapParser()
        self.article_parser = ArticleParser()
        self.semaphore = asyncio.Semaphore(settings.max_concurrent_requests)
        self.client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self):
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(settings.request_timeout_seconds),
            headers={"User-Agent": settings.user_agent},
            follow_redirects=True,
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.aclose()

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError, httpx.HTTPStatusError)),
        reraise=True,
    )
    async def _fetch_page(self, url: str) -> str:
        """Fetch a single page with retries."""
        async with self.semaphore:
            # Rate limiting delay
            await asyncio.sleep(settings.crawl_delay_seconds)

            response = await self.client.get(url)
            response.raise_for_status()
            return response.text

    async def crawl_incremental(self) -> dict:
        """Run incremental crawl: check sitemap, process only changed/new pages."""
        logger.info(f"Starting incremental crawl for job {self.job_id}")

        # Get all current sitemap entries
        entries = await self.sitemap_parser.get_all_entries()
        logger.info(f"Found {len(entries)} articles in sitemap")

        # Get existing articles from DB
        existing_articles = await self._get_existing_articles()
        existing_urls = {a.url: a for a in existing_articles}

        # Classify entries
        new_entries = []
        changed_entries = []
        unchanged_entries = []
        removed_urls = set(existing_urls.keys()) - {e.url for e in entries}

        for entry in entries:
            existing = existing_urls.get(entry.url)
            if not existing:
                new_entries.append(entry)
            elif existing.content_hash != entry.content_hash:
                changed_entries.append(entry)
            else:
                unchanged_entries.append(entry)

        logger.info(f"Classification: {len(new_entries)} new, {len(changed_entries)} changed, "
                   f"{len(unchanged_entries)} unchanged, {len(removed_urls)} removed")

        # Update job totals
        await self._update_job_totals(len(new_entries) + len(changed_entries) + len(removed_urls))

        # Process new and changed
        results = []
        for entry in new_entries + changed_entries:
            result = await self._process_page(entry, is_new=entry in new_entries)
            results.append(result)
            await self._log_page_result(entry, result)
            await self._increment_processed()

        # Mark removed articles as inactive
        for url in removed_urls:
            await self._mark_removed(url)
            results.append(PageResult(url=url, result=CrawlResult.SKIPPED_REMOVED))

        # Update job status
        await self._complete_job(results)

        return self._summarize_results(results)

    async def _get_existing_articles(self) -> list[Article]:
        """Get all active articles from database."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(Article).where(Article.is_active == True)
            )
            return list(result.scalars().all())

    async def _process_page(self, entry: SitemapEntry, is_new: bool) -> PageResult:
        """Process a single page: fetch, parse, store."""
        try:
            # Fetch HTML
            html = await self._fetch_page(entry.url)

            # Parse article
            parsed = self.article_parser.parse(html, entry.url)

            # Verify content hash matches
            if parsed.content_hash != entry.content_hash:
                logger.warning(f"Content hash mismatch for {entry.url}: "
                             f"sitemap={entry.content_hash[:8]} parsed={parsed.content_hash[:8]}")

            # Store in database
            article_id = await self._store_article(parsed, entry, is_new)

            # Process images (async, don't block)
            images_count = await self._process_images(article_id, parsed.images, entry.url)

            return PageResult(
                url=entry.url,
                result=CrawlResult.SUCCESS,
                article_id=str(article_id),
                content_hash=parsed.content_hash,
                chunks_count=len(parsed.content) // settings.chunk_size + 1,
                images_count=images_count,
            )

        except httpx.HTTPStatusError as e:
            if e.response.status_code == 404:
                return PageResult(url=entry.url, result=CrawlResult.SKIPPED_REMOVED,
                                error=f"HTTP 404: {e}")
            return PageResult(url=entry.url, result=CrawlResult.FAILED,
                            error=f"HTTP {e.response.status_code}: {e}")
        except Exception as e:
            logger.exception(f"Error processing {entry.url}")
            return PageResult(url=entry.url, result=CrawlResult.ERROR, error=str(e))

    async def _store_article(self, parsed: ParsedArticle, entry: SitemapEntry, is_new: bool):
        """Store or update article with chunks."""
        from sqlalchemy import select
        from sqlalchemy.dialects.postgresql import insert as pg_insert
        import uuid

        async with get_session() as session:
            if is_new:
                # Create new article
                article = Article(
                    url=parsed.url,
                    title=parsed.title,
                    category=parsed.category,
                    folder=parsed.folder,
                    content_hash=parsed.content_hash,
                    last_modified=entry.last_modified,
                )
                session.add(article)
                await session.flush()
                article_id = article.id
            else:
                # Update existing
                result = await session.execute(
                    select(Article).where(Article.url == parsed.url)
                )
                article = result.scalar_one()
                article.title = parsed.title
                article.category = parsed.category
                article.folder = parsed.folder
                article.content_hash = parsed.content_hash
                article.last_modified = entry.last_modified
                article.updated_at = datetime.utcnow()
                article_id = article.id

                # Delete old chunks and images
                from sqlalchemy import delete
                await session.execute(delete(ArticleChunk).where(ArticleChunk.article_id == article_id))
                await session.execute(delete(ArticleImage).where(ArticleImage.article_id == article_id))

            # Create chunks
            chunks = self._create_chunks(parsed, article_id)
            session.add_all(chunks)

            await session.commit()
            return article_id

    def _create_chunks(self, parsed: ParsedArticle, article_id: str) -> list[ArticleChunk]:
        """Split article content into chunks."""
        chunks = []
        content = parsed.content
        chunk_size = settings.chunk_size
        overlap = settings.chunk_overlap

        # Split by headings first, then by size
        sections = self._split_by_headings(parsed)

        chunk_index = 0
        for section in sections:
            section_text = section["content"]
            heading = section["heading"]

            # Split section into chunks
            start = 0
            while start < len(section_text):
                end = min(start + chunk_size, len(section_text))

                # Try to break at sentence boundary
                if end < len(section_text):
                    # Look for sentence end within last 100 chars
                    search_start = max(start, end - 100)
                    sentence_end = section_text.rfind(". ", search_start, end)
                    if sentence_end > start:
                        end = sentence_end + 1

                chunk_text = section_text[start:end].strip()
                if len(chunk_text) >= settings.min_chunk_size:
                    chunks.append(ArticleChunk(
                        article_id=article_id,
                        chunk_index=chunk_index,
                        heading=heading,
                        content=chunk_text,
                        token_count=len(chunk_text) // 4,  # Rough estimate
                        char_start=start,
                        char_end=end,
                    ))
                    chunk_index += 1

                start = end - overlap

        return chunks

    def _split_by_headings(self, parsed: ParsedArticle) -> list[dict]:
        """Split content by heading structure."""
        sections = []
        current_heading = "Introduction"
        current_content = []

        lines = parsed.content.split("\n")
        heading_texts = {h["text"]: h["level"] for h in parsed.headings}

        for line in lines:
            stripped = line.strip()
            if stripped in heading_texts:
                # Save previous section
                if current_content:
                    sections.append({
                        "heading": current_heading,
                        "content": "\n".join(current_content),
                    })
                current_heading = stripped
                current_content = []
            else:
                current_content.append(line)

        # Add final section
        if current_content:
            sections.append({
                "heading": current_heading,
                "content": "\n".join(current_content),
            })

        return sections if sections else [{"heading": "Full Article", "content": parsed.content}]

    async def _process_images(self, article_id: str, images: list[dict], base_url: str) -> int:
        """Download and process images (placeholder for vision processing)."""
        # For now, just store image metadata
        # Vision processing happens separately in multimodal module
        stored = 0
        async with get_session() as session:
            for img_data in images:
                image = ArticleImage(
                    article_id=article_id,
                    image_url=img_data["url"],
                    alt_text=img_data.get("alt"),
                    caption=img_data.get("caption"),
                    surrounding_text=img_data.get("surrounding_text"),
                    width=img_data.get("width"),
                    height=img_data.get("height"),
                )
                session.add(image)
                stored += 1
            await session.commit()
        return stored

    async def _log_page_result(self, entry: SitemapEntry, result: PageResult):
        """Log page processing result."""
        async with get_session() as session:
            log = IngestionPageLog(
                job_id=self.job_id,
                url=entry.url,
                status=IngestionStatus(result.result.value),
                attempts=1,
                last_error=result.error,
                content_hash=entry.content_hash,
                article_id=result.article_id,
                processed_at=datetime.utcnow() if result.result == CrawlResult.SUCCESS else None,
            )
            session.add(log)
            await session.commit()

    async def _update_job_totals(self, total: int):
        """Update job total pages."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(IngestionJob).where(IngestionJob.id == self.job_id)
            )
            job = result.scalar_one()
            job.total_pages = total
            job.started_at = datetime.utcnow()
            job.status = IngestionStatus.PROCESSING
            await session.commit()

    async def _increment_processed(self):
        """Increment processed pages counter."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(IngestionJob).where(IngestionJob.id == self.job_id)
            )
            job = result.scalar_one()
            job.processed_pages += 1
            await session.commit()

    async def _mark_removed(self, url: str):
        """Mark article as removed/inactive."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(Article).where(Article.url == url)
            )
            article = result.scalar_one_or_none()
            if article:
                article.is_active = False
                article.updated_at = datetime.utcnow()
                await session.commit()

    async def _complete_job(self, results: list[PageResult]):
        """Mark job as completed."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(IngestionJob).where(IngestionJob.id == self.job_id)
            )
            job = result.scalar_one()
            job.completed_at = datetime.utcnow()
            job.status = IngestionStatus.COMPLETED
            job.failed_pages = sum(1 for r in results if r.result in (CrawlResult.FAILED, CrawlResult.ERROR))
            await session.commit()

    def _summarize_results(self, results: list[PageResult]) -> dict:
        """Summarize crawl results."""
        return {
            "total": len(results),
            "success": sum(1 for r in results if r.result == CrawlResult.SUCCESS),
            "failed": sum(1 for r in results if r.result in (CrawlResult.FAILED, CrawlResult.ERROR)),
            "skipped_unchanged": sum(1 for r in results if r.result == CrawlResult.SKIPPED_UNCHANGED),
            "skipped_removed": sum(1 for r in results if r.result == CrawlResult.SKIPPED_REMOVED),
            "errors": [r.error for r in results if r.error],
        }