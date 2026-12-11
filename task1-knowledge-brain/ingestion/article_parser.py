# Task 1: Knowledge Brain - Article Parsing
from bs4 import BeautifulSoup
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin
import hashlib
import re
import logging

logger = logging.getLogger(__name__)


@dataclass
class ParsedArticle:
    url: str
    title: str
    category: Optional[str] = None
    folder: Optional[str] = None
    content: str = ""
    headings: list[dict] = field(default_factory=list)  # {level, text, id}
    images: list[dict] = field(default_factory=list)    # {url, alt, caption, surrounding_text}
    tables: list[str] = field(default_factory=list)
    lists: list[str] = field(default_factory=list)
    content_hash: str = ""
    meta_description: Optional[str] = None

    def __post_init__(self):
        if not self.content_hash and self.content:
            self.content_hash = hashlib.sha256(self.content.encode()).hexdigest()


class ArticleParser:
    """Parse HTML articles from Brilliant Directories help center."""

    def __init__(self, base_url: str = "https://support.brilliantdirectories.com"):
        self.base_url = base_url

    def parse(self, html: str, url: str) -> ParsedArticle:
        """Parse article HTML and extract structured content."""
        soup = BeautifulSoup(html, "lxml")

        # Remove unwanted elements
        self._remove_noise(soup)

        # Extract title
        title = self._extract_title(soup)

        # Extract category/folder from breadcrumbs
        category, folder = self._extract_hierarchy(soup)

        # Extract main content
        content, headings = self._extract_content(soup)

        # Extract images with context
        images = self._extract_images(soup, url)

        # Extract tables
        tables = self._extract_tables(soup)

        # Extract lists
        lists = self._extract_lists(soup)

        # Meta description
        meta_desc = self._extract_meta_description(soup)

        article = ParsedArticle(
            url=url,
            title=title,
            category=category,
            folder=folder,
            content=content,
            headings=headings,
            images=images,
            tables=tables,
            lists=lists,
            meta_description=meta_desc,
        )

        logger.debug(f"Parsed article: {title} ({len(content)} chars, {len(images)} images)")
        return article

    def _remove_noise(self, soup: BeautifulSoup) -> None:
        """Remove navigation, footer, ads, scripts, etc."""
        # Common noise selectors for Brilliant Directories
        noise_selectors = [
            "header", "footer", "nav", "aside",
            ".header", ".footer", ".navigation", ".nav", ".sidebar",
            ".breadcrumbs", ".breadcrumb", ".search", ".search-form",
            ".social", ".share", ".tags", ".related", ".comments",
            "script", "style", "noscript", "iframe",
            "[class*='ad-']", "[class*='banner']", "[id*='ad-']",
            ".article-meta", ".article-header", ".article-footer",
        ]
        for selector in noise_selectors:
            for elem in soup.select(selector):
                elem.decompose()

    def _extract_title(self, soup: BeautifulSoup) -> str:
        """Extract article title."""
        # Try multiple selectors
        selectors = [
            "h1.article-title",
            "h1.title",
            ".article-header h1",
            "main h1",
            "h1",
            "title",
        ]
        for selector in selectors:
            elem = soup.select_one(selector)
            if elem and elem.get_text(strip=True):
                return elem.get_text(strip=True)
        return "Untitled"

    def _extract_hierarchy(self, soup: BeautifulSoup) -> tuple[Optional[str], Optional[str]]:
        """Extract category and folder from breadcrumbs."""
        category = None
        folder = None

        # Brilliant Directories breadcrumbs
        breadcrumbs = soup.select(".breadcrumbs a, .breadcrumb a, nav[aria-label='breadcrumb'] a")
        texts = [b.get_text(strip=True) for b in breadcrumbs if b.get_text(strip=True)]

        # Typical structure: Home > Category > Folder > Article
        if len(texts) >= 3:
            category = texts[-3]  # Category
            folder = texts[-2]    # Folder
        elif len(texts) == 2:
            category = texts[0]
            folder = texts[1]

        return category, folder

    def _extract_content(self, soup: BeautifulSoup) -> tuple[str, list[dict]]:
        """Extract main article content with heading structure."""
        # Find main content area
        content_selectors = [
            ".article-body",
            ".article-content",
            ".solution-content",
            ".content-body",
            "main article",
            "article",
            ".content",
            "#content",
        ]

        main_content = None
        for selector in content_selectors:
            main_content = soup.select_one(selector)
            if main_content:
                break

        if not main_content:
            main_content = soup.body or soup

        # Extract headings with hierarchy
        headings = []
        for i, heading in enumerate(main_content.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])):
            headings.append({
                "level": int(heading.name[1]),
                "text": heading.get_text(strip=True),
                "id": heading.get("id", f"heading-{i}"),
            })

        # Get text content
        text = main_content.get_text(separator="\n", strip=True)

        # Clean up excessive whitespace
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]+", " ", text)

        return text, headings

    def _extract_images(self, soup: BeautifulSoup, base_url: str) -> list[dict]:
        """Extract images with surrounding context."""
        images = []

        for img in soup.find_all("img"):
            src = img.get("src") or img.get("data-src") or img.get("data-lazy-src")
            if not src:
                continue

            # Make absolute URL
            src = urljoin(base_url, src)

            # Skip tiny images (likely icons, tracking pixels)
            width = img.get("width")
            height = img.get("height")
            if width and height:
                try:
                    if int(width) < 50 or int(height) < 50:
                        continue
                except ValueError:
                    pass

            # Get alt text
            alt = img.get("alt", "").strip()

            # Get caption (from figcaption or nearby)
            caption = None
            parent = img.parent
            if parent and parent.name == "figure":
                figcaption = parent.find("figcaption")
                if figcaption:
                    caption = figcaption.get_text(strip=True)

            # Get surrounding text (previous and next siblings)
            surrounding = []
            for sibling in img.previous_siblings:
                if sibling.name in ["p", "div", "span"] and sibling.get_text(strip=True):
                    surrounding.append(sibling.get_text(strip=True))
                    break
            for sibling in img.next_siblings:
                if sibling.name in ["p", "div", "span"] and sibling.get_text(strip=True):
                    surrounding.append(sibling.get_text(strip=True))
                    break

            images.append({
                "url": src,
                "alt": alt,
                "caption": caption,
                "surrounding_text": " ".join(surrounding) if surrounding else None,
                "width": int(width) if width and width.isdigit() else None,
                "height": int(height) if height and height.isdigit() else None,
            })

        return images

    def _extract_tables(self, soup: BeautifulSoup) -> list[str]:
        """Extract table content as text."""
        tables = []
        for table in soup.find_all("table"):
            rows = []
            for tr in table.find_all("tr"):
                cells = [td.get_text(strip=True) for td in tr.find_all(["td", "th"])]
                if cells:
                    rows.append(" | ".join(cells))
            if rows:
                tables.append("\n".join(rows))
        return tables

    def _extract_lists(self, soup: BeautifulSoup) -> list[str]:
        """Extract list content."""
        lists = []
        for list_elem in soup.find_all(["ul", "ol"]):
            items = [li.get_text(strip=True) for li in list_elem.find_all("li")]
            if items:
                lists.append("\n".join(f"- {item}" for item in items))
        return lists

    def _extract_meta_description(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract meta description."""
        meta = soup.find("meta", attrs={"name": "description"}) or \
               soup.find("meta", attrs={"property": "og:description"})
        return meta.get("content", "").strip() if meta else None