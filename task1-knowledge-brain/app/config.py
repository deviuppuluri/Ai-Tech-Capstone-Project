# Task 1: Knowledge Brain - Configuration
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
import os


class Settings(BaseSettings):
    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_workers: int = 1

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@localhost:5432/knowledge_brain",
        description="PostgreSQL connection string with pgvector"
    )

    # Embeddings
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dim: int = 384
    embedding_batch_size: int = 32

    # LLM (Claude)
    anthropic_api_key: str = Field(default="", description="Anthropic API key for Claude")
    claude_model: str = "claude-3-5-haiku-20241022"  # Fast, cost-effective for QA
    claude_max_tokens: int = 4096
    claude_temperature: float = 0.1

    # Vision model for images
    vision_model: str = "claude-3-5-sonnet-20241022"  # Better vision capabilities
    vision_max_tokens: int = 2048

    # Crawler
    sitemap_url: str = "https://support.brilliantdirectories.com/support/sitemap.xml"
    crawl_delay_seconds: float = 1.0
    max_concurrent_requests: int = 3
    request_timeout_seconds: int = 30
    max_retries: int = 3
    user_agent: str = "AI-Tech-Consultant/1.0 (educational research)"

    # Chunking
    chunk_size: int = 512
    chunk_overlap: int = 64
    min_chunk_size: int = 100

    # Retrieval
    top_k: int = 10
    rerank_top_k: int = 5
    similarity_threshold: float = 0.65

    # Scheduler
    daily_ingestion_hour: int = 2  # 2 AM
    daily_ingestion_minute: int = 0

    # Escalation
    escalation_email: Optional[str] = None

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()