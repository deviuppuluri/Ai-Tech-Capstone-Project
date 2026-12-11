# Task 1: Knowledge Brain - Database Connection
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.pool import NullPool
from contextlib import asynccontextmanager
from typing import AsyncGenerator
import logging
import ssl

from app.config import settings
from app.models import Base

logger = logging.getLogger(__name__)

# Clean URL: strip sslmode if present
db_url = settings.database_url
if db_url and db_url.startswith("postgresql://") and "+asyncpg" not in db_url:
    db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)

if "?sslmode=" in db_url:
    db_url = db_url.split("?sslmode=")[0]

# Configure SSL for asyncpg
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

# Create async engine
engine = create_async_engine(
    db_url,
    echo=settings.log_level == "DEBUG",
    poolclass=NullPool,
    connect_args={
        "server_settings": {"application_name": "knowledge_brain"},
        "ssl": ssl_context  # Pass SSL context here instead of via URL
    },
)

# Session factory
async_session_maker = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)

async def init_db() -> None:
    """Initialize database tables and pgvector extension."""
    async with engine.begin() as conn:
        # Enable pgvector extension
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        # Create tables
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database initialized successfully")

# Import text here to avoid circular imports
from sqlalchemy import text

async def close_db() -> None:
    """Close database connections."""
    await engine.dispose()
    logger.info("Database connections closed")

@asynccontextmanager
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()

async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with get_session() as session:
        yield session
