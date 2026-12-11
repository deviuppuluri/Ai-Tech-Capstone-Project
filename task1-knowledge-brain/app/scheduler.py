# Task 1: Knowledge Brain - Daily Ingestion Scheduler
import logging
from datetime import datetime
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import settings
from ingestion.crawler import PoliteCrawler

logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


async def daily_ingestion_job():
    """Daily incremental ingestion job."""
    logger.info("Starting scheduled daily ingestion")

    # Create a new ingestion job
    from app.database import get_session
    from app.models import IngestionJob, IngestionStatus
    import uuid

    async with get_session() as session:
        job = IngestionJob(
            job_type="scheduled_daily",
            status=IngestionStatus.PENDING,
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
        job_id = str(job.id)

    try:
        async with PoliteCrawler(job_id) as crawler:
            result = await crawler.crawl_incremental()
            logger.info(f"Daily ingestion completed: {result}")
    except Exception as e:
        logger.exception("Daily ingestion failed")
        # Job status updated in crawler


def start_scheduler():
    """Start the background scheduler."""
    # Schedule daily ingestion
    scheduler.add_job(
        daily_ingestion_job,
        CronTrigger(hour=settings.daily_ingestion_hour, minute=settings.daily_ingestion_minute),
        id="daily_ingestion",
        name="Daily Incremental Ingestion",
        replace_existing=True,
    )

    scheduler.start()
    logger.info(f"Scheduler started. Daily ingestion at {settings.daily_ingestion_hour:02d}:{settings.daily_ingestion_minute:02d}")


def stop_scheduler():
    """Stop the background scheduler."""
    scheduler.shutdown()
    logger.info("Scheduler stopped")


# For manual triggering
async def trigger_ingestion(job_type: str = "incremental"):
    """Manually trigger an ingestion job."""
    from app.database import get_session
    from app.models import IngestionJob, IngestionStatus
    import uuid

    async with get_session() as session:
        job = IngestionJob(
            job_type=job_type,
            status=IngestionStatus.PENDING,
        )
        session.add(job)
        await session.commit()
        await session.refresh(job)
        job_id = str(job.id)

    async with PoliteCrawler(job_id) as crawler:
        if job_type == "full":
            # Full crawl would need different logic
            result = await crawler.crawl_incremental()
        else:
            result = await crawler.crawl_incremental()

    return result