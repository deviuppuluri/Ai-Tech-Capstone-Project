# Task 3: Meeting to Scope - Knowledge Brain Client
import asyncio
import logging
from typing import Optional, Dict, Any, List
from dataclasses import dataclass
import httpx

from app.models import ImplementationType, Requirement

logger = logging.getLogger(__name__)


@dataclass
class KnowledgeCheckResult:
    """Result from Knowledge Brain query."""
    is_supported: bool
    feature_name: Optional[str]
    feature_url: Optional[str]
    confidence: float
    answer: str
    sources: List[Dict[str, Any]]


class KnowledgeBrainClient:
    """Client for querying the Knowledge Brain API."""

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url.rstrip('/')
        self._client: Optional[httpx.AsyncClient] = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=30.0,
                headers={"Content-Type": "application/json"},
            )
        return self._client

    async def close(self):
        if self._client:
            await self._client.aclose()
            self._client = None

    async def query(self, question: str) -> KnowledgeCheckResult:
        """Query Knowledge Brain for a feature or question."""
        try:
            client = await self._get_client()
            response = await client.post(
                f"{self.base_url}/query",
                json={"question": question, "top_k": 3},
            )
            response.raise_for_status()
            data = response.json()

            if data.get("status") == "answered" and data.get("confidence", 0) > 0.7:
                # Check if answer is about an existing feature
                answer = data.get("answer", "").lower()
                sources = data.get("sources", [])

                # Extract feature name from answer
                feature_name = None
                for source in sources:
                    if source.get("title"):
                        feature_name = source["title"]
                        break

                return KnowledgeCheckResult(
                    is_supported=True,
                    feature_name=feature_name,
                    feature_url=sources[0].get("url") if sources else None,
                    confidence=data.get("confidence", 0),
                    answer=data.get("answer", ""),
                    sources=sources,
                )
            else:
                return KnowledgeCheckResult(
                    is_supported=False,
                    feature_name=None,
                    feature_url=None,
                    confidence=data.get("confidence", 0),
                    answer=data.get("answer", "No supporting evidence found"),
                    sources=data.get("sources", []),
                )

        except Exception as e:
            logger.error(f"Knowledge Brain query failed: {e}")
            return KnowledgeCheckResult(
                is_supported=False,
                feature_name=None,
                feature_url=None,
                confidence=0,
                answer=f"Error querying knowledge base: {str(e)}",
                sources=[],
            )

    async def check_feature(self, feature_description: str) -> KnowledgeCheckResult:
        """Check if a feature exists in the product."""
        question = f"Does Brilliant Directories have a feature or setting for: {feature_description}?"
        return await self.query(question)


# Singleton client
_client: Optional[KnowledgeBrainClient] = None


def get_knowledge_client(base_url: str = "http://localhost:8000") -> KnowledgeBrainClient:
    global _client
    if _client is None:
        _client = KnowledgeBrainClient(base_url)
    return _client