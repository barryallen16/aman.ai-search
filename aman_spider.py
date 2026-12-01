"""Scrapy spider for aman.ai.

Crawls every URL listed in aman-ai-links.txt and splits each page into
sections (one per h2-h6 heading). Every section becomes one document with:

  - url          : page URL + "#anchor" so a UI can deep-link to the exact section
  - page_url     : the page URL itself
  - title        : page <h1> title
  - section_title: the heading text ("Introduction" for pre-heading content)
  - level        : "h2" ... "h6" / "intro"
  - section_path : breadcrumb of ancestor headings, e.g. ["Gradient Ascent", "PCA"]
  - content      : the section's text (TOC excluded, every text node once)

Usage:
  .venv/Scripts/python -m scrapy runspider aman_spider.py -O aman-ai-sections.jsonl

Note: -O overwrites the output file; lowercase -o appends.
"""

import hashlib
import posixpath
import re
from urllib.parse import unquote, urlparse

import scrapy

LINKS_FILE = "aman-ai-links.txt"

NON_HTML_EXTENSIONS = {
    ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp",
    ".zip", ".gz", ".mp4", ".mp3", ".woff", ".woff2", ".ico",
}

SKIP_URL_RE = re.compile(
    r"(%20| )copy|/404|404-|holditfornow|fulfillment-policy|\.bak\.html"
    r"|/index1\.html$|^https://aman\.ai/privacy(-policy)?\.htm$|_old/?$",
    re.IGNORECASE,
)

HEADING_TAGS = {"h2", "h3", "h4", "h5", "h6"}
MAX_CHUNK_CHARS = 4000


def load_urls(path: str) -> list[str]:
    urls = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            url = line.strip()
            if url:
                urls.append(url)
    return urls


def is_non_html(url: str) -> bool:
    path = unquote(urlparse(url).path).lower()
    return posixpath.splitext(path)[1] in NON_HTML_EXTENSIONS


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def chunk_text(text: str, limit: int = MAX_CHUNK_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    chunks = []
    start = 0
    while start < len(text):
        end = start + limit
        if end < len(text):
            split_at = text.rfind(" ", start + limit // 2, end)
            if split_at != -1:
                end = split_at
        chunks.append(text[start:end].strip())
        start = end + 1
    return [c for c in chunks if c]


def heading_level(tag: str) -> int:
    return int(tag[1])


def walk_text(el):
    """Yield ("heading", element) and ("text", string) events in document order.

    Heading subtrees are yielded once as a heading event, so heading text is
    never added to the section body. Every other text node is yielded exactly
    once, which is what the old clean_text() got wrong.
    """
    for child in el:
        tag = child.tag
        if tag in HEADING_TAGS:
            yield ("heading", child)
        elif tag not in ("script", "style"):
            if child.text:
                yield ("text", child.text)
            yield from walk_text(child)
        if child.tail:
            yield ("text", child.tail)


def split_sections(root):
    """Return [(heading | None, path, text)] for the container, in document order."""
    sections = []
    stack = []
    heading, path, chunks = None, [], []

    for kind, value in walk_text(root):
        if kind == "heading":
            sections.append((heading, path, chunks))
            heading = value
            level = heading_level(value.tag)
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, " ".join(value.itertext()).strip()))
            path = [t for _, t in stack]
            chunks = []
        else:
            chunks.append(value)

    sections.append((heading, path, chunks))
    return [
        (h, p, re.sub(r"\s+", " ", " ".join(c)).strip())
        for h, p, c in sections
    ]


class AmanAISpider(scrapy.Spider):
    name = "aman_ai"

    custom_settings = {
        "ROBOTSTXT_OBEY": False,
        "CONCURRENT_REQUESTS": 8,
        "DOWNLOAD_DELAY": 0.5,
        "USER_AGENT": "aman-ai-search-indexer/1.0 (personal research index)",
        "RETRY_TIMES": 3,
        "LOG_LEVEL": "INFO",
        "FEED_EXPORT_ENCODING": "utf-8",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.seen_urls = set()

    async def start(self):
        for url in load_urls(LINKS_FILE):
            if is_non_html(url):
                self.logger.warning("Skipping non-HTML: %s", url)
                continue
            if SKIP_URL_RE.search(url):
                self.logger.info("Skipping non-content page: %s", url)
                continue
            yield scrapy.Request(url, callback=self.parse_page, errback=self.handle_error)

    def handle_error(self, failure):
        self.logger.error("Failed %s: %s", failure.request.url, repr(failure.value))

    def parse_page(self, response):
        sel = response.selector

        h1 = (
            sel.xpath('//header[contains(@class,"post-header")]//h1/text()').get()
            or sel.xpath("//h1/text()").get()
            or sel.xpath("//title/text()").get()
            or response.url
        )
        title = " ".join(h1.split())

        content = sel.xpath('//article[contains(@class,"post-content")]')
        if not content:
            content = sel.xpath('//div[contains(@class,"post")]')
        if not content:
            content = sel.xpath("//body")
        root = content[0].root

        for toc in root.xpath('.//ul[@id="markdown-toc"]'):
            toc.getparent().remove(toc)

        anchor_counts = {}
        for heading, path, text in split_sections(root):
            if not text:
                continue
            if heading is None:
                section_title = "Introduction"
                level = "intro"
                anchor = None
            else:
                section_title = " ".join(heading.itertext()).strip()
                level = heading.tag
                base_anchor = heading.get("id") or slugify(section_title)
                count = anchor_counts.get(base_anchor, 0)
                anchor_counts[base_anchor] = count + 1
                anchor = f"{base_anchor}-{count}" if count else base_anchor

            page_url = response.url
            url = f"{page_url}#{anchor}" if anchor else page_url
            if url in self.seen_urls:
                continue
            self.seen_urls.add(url)

            for idx, chunk in enumerate(chunk_text(text)):
                doc_key = url if idx == 0 else f"{url}#{idx}"
                yield {
                    "id": hashlib.md5(doc_key.encode("utf-8")).hexdigest(),
                    "url": url,
                    "page_url": page_url,
                    "title": title,
                    "section_title": section_title,
                    "level": level,
                    "section_path": path,
                    "content": chunk,
                }
