# Task 1: Knowledge Brain - Sitemap Parsing
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Optional
from datetime import datetime
import httpx
import hashlib
import logging

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class SitemapEntry:
    url: str
    last_modified: Optional[datetime] = None
    changefreq: Optional[str] = None
    priority: Optional[float] = None

    @property
    def content_hash(self) -> str:
        """Generate a hash for change detection."""
        content = f"{self.url}|{self.last_modified.isoformat() if self.last_modified else ''}"
        return hashlib.sha256(content.encode()).hexdigest()[:16]


class SitemapParser:
    """Parse XML sitemaps and extract article URLs."""

    NAMESPACES = {
        "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
        "xhtml": "http://www.w3.org/1999/xhtml",
    }

    def __init__(self, client: Optional[httpx.AsyncClient] = None):
        self.client = client

    async def fetch_sitemap(self, url: str = None) -> str:
        """Fetch sitemap XML content."""
        url = url or settings.sitemap_url
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            response = await client.get(
                url,
                headers={"User-Agent": settings.user_agent},
                follow_redirects=True,
            )
            response.raise_for_status()
            return response.text

    def parse_sitemap(self, xml_content: str) -> list[SitemapEntry]:
        """Parse sitemap XML and return list of entries."""
        entries = []
        try:
            root = ET.fromstring(xml_content)
        except ET.ParseError as e:
            logger.error(f"Failed to parse sitemap XML: {e}")
            return entries

        # Handle both sitemap index and urlset
        for url_elem in root.findall(".//sm:url", self.NAMESPACES):
            loc_elem = url_elem.find("sm:loc", self.NAMESPACES)
            if loc_elem is None or not loc_elem.text:
                continue

            url = loc_elem.text.strip()

            # Filter for support articles only
            if not self._is_article_url(url):
                continue

            lastmod_elem = url_elem.find("sm:lastmod", self.NAMESPACES)
            last_modified = None
            if lastmod_elem is not None and lastmod_elem.text:
                try:
                    last_modified = datetime.fromisoformat(lastmod_elem.text.replace("Z", "+00:00"))
                except ValueError:
                    pass

            changefreq_elem = url_elem.find("sm:changefreq", self.NAMESPACES)
            changefreq = changefreq_elem.text.strip() if changefreq_elem is not None else None

            priority_elem = url_elem.find("sm:priority", self.NAMESPACES)
            priority = float(priority_elem.text) if priority_elem is not None and priority_elem.text else None

            entries.append(SitemapEntry(
                url=url,
                last_modified=last_modified,
                changefreq=changefreq,
                priority=priority,
            ))

        logger.info(f"Parsed {len(entries)} article URLs from sitemap")
        return entries

    def _is_article_url(self, url: str) -> bool:
        """Check if URL is a support article (not category, search, etc.)."""
        # Brilliant Directories article URLs typically contain /support/solutions/articles/
        return "/support/solutions/articles/" in url

    async def get_all_entries(self, url: str = None) -> list[SitemapEntry]:
        """Fetch and parse sitemap, handling sitemap indexes recursively."""
        xml_content = await self.fetch_sitemap(url)
        root = ET.fromstring(xml_content)

        # Check if this is a sitemap index
        sitemap_index = root.findall(".//sm:sitemap", self.NAMESPACES)
        if sitemap_index:
            all_entries = []
            for sitemap_elem in sitemap_index:
                loc_elem = sitemap_elem.find("sm:loc", self.NAMESPACES)
                if loc_elem is not None and loc_elem.text:
                    sub_entries = await self.get_all_entries(loc_elem.text.strip())
                    all_entries.extend(sub_entries)
            return all_entries

        return self.parse_sitemap(xml_content)