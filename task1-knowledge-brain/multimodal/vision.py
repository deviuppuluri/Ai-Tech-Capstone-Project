# Task 1: Knowledge Brain - Multimodal Image Understanding
import asyncio
import base64
import logging
from dataclasses import dataclass
from typing import Optional
from io import BytesIO

import httpx
from PIL import Image
from openai import AsyncOpenAI

from app.config import settings
from app.database import get_session
from app.models import ArticleImage

logger = logging.getLogger(__name__)


@dataclass
class VisionResult:
    description: str
    confidence: float
    details: dict  # UI elements, text, steps, etc.


class VisionProcessor:
    """Process screenshots using vision-capable LLM."""

    def __init__(self):
        self.client = AsyncOpenAI(api_key=settings.anthropic_api_key)
        self.model = settings.vision_model
        self.max_tokens = settings.vision_max_tokens

    async def process_image(self, image_url: str, context: str = "") -> VisionResult:
        """Download and analyze an image."""
        try:
            # Download image
            image_data = await self._download_image(image_url)
            if not image_data:
                return VisionResult(
                    description="Failed to download image",
                    confidence=0.0,
                    details={"error": "download_failed"},
                )

            # Analyze with vision model
            result = await self._analyze_image(image_data, context)
            return result

        except Exception as e:
            logger.exception(f"Error processing image {image_url}")
            return VisionResult(
                description=f"Error: {str(e)}",
                confidence=0.0,
                details={"error": str(e)},
            )

    async def _download_image(self, url: str) -> Optional[bytes]:
        """Download image with size validation."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(url, follow_redirects=True)
            response.raise_for_status()

            # Check content type
            content_type = response.headers.get("content-type", "")
            if not content_type.startswith("image/"):
                logger.warning(f"URL {url} is not an image: {content_type}")
                return None

            # Check size (max 10MB)
            content = response.content
            if len(content) > 10 * 1024 * 1024:
                logger.warning(f"Image too large: {len(content)} bytes")
                return None

            return content

    async def _analyze_image(self, image_data: bytes, context: str) -> VisionResult:
        """Analyze image using vision model."""
        # Convert to base64
        base64_image = base64.b64encode(image_data).decode("utf-8")

        prompt = f"""Analyze this screenshot from a software help article.
Context from article: {context}

Extract the following:
1. What UI elements are visible (buttons, menus, fields, labels)?
2. What text is readable in the image?
3. What steps or workflow does this screenshot illustrate?
4. Are there any settings, configuration values, or important numbers visible?
5. What is the overall purpose of this screenshot?

Provide a concise but detailed description that would help someone answer questions about the product without seeing the image. Focus on actionable information."""

        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/png;base64,{base64_image}",
                                    "detail": "high",
                                },
                            },
                        ],
                    }
                ],
                max_tokens=self.max_tokens,
                temperature=0.1,
            )

            description = response.choices[0].message.content.strip()

            # Extract structured details (simple heuristic)
            details = self._extract_details(description)

            return VisionResult(
                description=description,
                confidence=0.85,  # Would calibrate in production
                details=details,
            )

        except Exception as e:
            logger.exception("Vision API error")
            return VisionResult(
                description=f"Vision analysis failed: {str(e)}",
                confidence=0.0,
                details={"error": str(e)},
            )

    def _extract_details(self, description: str) -> dict:
        """Extract structured details from description."""
        details = {
            "ui_elements": [],
            "visible_text": [],
            "steps": [],
            "settings": [],
            "purpose": "",
        }

        # Simple keyword extraction (in production, use structured output)
        desc_lower = description.lower()

        # UI elements
        ui_keywords = ["button", "menu", "field", "dropdown", "checkbox", "tab", "link", "icon", "form", "dialog", "modal"]
        details["ui_elements"] = [kw for kw in ui_keywords if kw in desc_lower]

        # Steps (look for numbered items or "step")
        import re
        steps = re.findall(r'(?:step\s*\d+[.:]\s*|^\d+[.:]\s*)(.+?)(?=\n\d+[.:]|\n\n|$)', description, re.MULTILINE | re.IGNORECASE)
        details["steps"] = [s.strip() for s in steps if s.strip()]

        return details


class BatchVisionProcessor:
    """Process multiple images with rate limiting."""

    def __init__(self, max_concurrent: int = 2):
        self.processor = VisionProcessor()
        self.semaphore = asyncio.Semaphore(max_concurrent)

    async def process_images(self, image_ids: list[str]) -> dict:
        """Process multiple images concurrently."""
        async with get_session() as session:
            from sqlalchemy import select
            result = await session.execute(
                select(ArticleImage).where(ArticleImage.id.in_(image_ids))
            )
            images = list(result.scalars().all())

        async def process_one(img: ArticleImage):
            async with self.semaphore:
                context = f"Article: {img.article_id}. Surrounding text: {img.surrounding_text or ''}"
                result = await self.processor.process_image(img.image_url, context)
                return img.id, result

        tasks = [process_one(img) for img in images]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Update database
        updated = 0
        errors = 0
        async with get_session() as session:
            for image_id, result in results:
                if isinstance(result, Exception):
                    logger.error(f"Failed to process image {image_id}: {result}")
                    errors += 1
                    continue

                from sqlalchemy import select
                stmt = select(ArticleImage).where(ArticleImage.id == image_id)
                img_result = await session.execute(stmt)
                img = img_result.scalar_one_or_none()
                if img:
                    img.vision_description = result.description
                    img.vision_confidence = result.confidence
                    img.vision_model = self.processor.model
                    img.processed_at = asyncio.get_event_loop().time()  # placeholder
                    updated += 1

            await session.commit()

        return {"processed": updated, "errors": errors}