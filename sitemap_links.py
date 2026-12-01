"""Turn sitemap.xml into the crawl list aman-ai-links.txt.

Drops non-HTML files (PDFs and friends), legal boilerplate, duplicate "copy"
pages and redirect stubs, keeps the rest in sitemap order, de-duplicated.

Usage:
  .venv/Scripts/python sitemap_links.py
"""

import re

from aman_spider import SKIP_URL_RE, is_non_html

LINKS_FILE = "aman-ai-links.txt"

with open("sitemap.xml", encoding="utf-8") as f:
    urls = [m.strip() for m in re.findall(r"<loc>(.*?)</loc>", f.read(), re.S)]

keep = []
seen = set()
for url in urls:
    if not url or url in seen or is_non_html(url) or SKIP_URL_RE.search(url):
        continue
    seen.add(url)
    keep.append(url)

with open(LINKS_FILE, "w", encoding="utf-8") as f:
    f.write("\n".join(keep) + "\n")

print(f"Wrote {len(keep)} links to {LINKS_FILE} (skipped {len(urls) - len(keep)})")
