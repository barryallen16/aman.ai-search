# aman.ai section search

Full-text search over every section of [Aman's AI Journal](https://aman.ai), powered by [Meilisearch](https://www.meilisearch.com/), with a single-file static frontend in [index.html](index.html).

The crawler visits each URL in `aman-ai-links.txt` and splits every page into heading sections.
Each section becomes its own searchable document whose URL includes the anchor, so a result for "saliency maps" links straight to `https://aman.ai/cs231n/visualization/#saliency-maps--grabcut-segmentation-without-supervision`.

## How it works

```
fetch_sitemap.py -> sitemap.xml -> sitemap_links.py -> aman-ai-links.txt
                                                            |
                                                            v
index.html <- Meilisearch index "aman-ai" <- index_meilisearch.py <- aman-ai-sections.jsonl <- aman_spider.py
```

- `fetch_sitemap.py` downloads `https://aman.ai/sitemap.xml` to `sitemap.xml`.
- `sitemap_links.py` filters out non-HTML files, legal pages, redirects, and `_old` archive pages, then writes `aman-ai-links.txt`.
- `aman_spider.py` crawls every link in `aman-ai-links.txt`, splits pages into `h2`-`h6` and intro sections, chunks sections over 4,000 characters, and writes `aman-ai-sections.jsonl` (26,563 sections across 481 pages).
- `index_meilisearch.py` uploads `aman-ai-sections.jsonl` to the `aman-ai` Meilisearch index and creates or reuses a search-only API key scoped to that index.
- `index.html` is the static search UI (HTML, Tailwind CDN, plain JavaScript).

## Re-running the crawl

```bash
uv venv
uv pip install --python .venv/Scripts/python.exe scrapy meilisearch requests
.venv/Scripts/python.exe fetch_sitemap.py
.venv/Scripts/python.exe sitemap_links.py
.venv/Scripts/python.exe -m scrapy runspider aman_spider.py -O aman-ai-sections.jsonl
```

Use uppercase `-O` so Scrapy overwrites `aman-ai-sections.jsonl` instead of appending.

## Indexing into Meilisearch

Pass an API key that can update settings, write documents, and create keys:

```bash
MEILISEARCH_URL=https://adhi.isroot.in \
MEILISEARCH_KEY=your_master_key \
.venv/Scripts/python.exe index_meilisearch.py
```

Defaults are index `aman-ai` and host `https://adhi.isroot.in`.
Override them with `MEILISEARCH_INDEX`, `MEILISEARCH_URL`, and `MEILISEARCH_KEY`.

The script sets searchable attributes (`section_title`, `title`, `section_path`, `content`) and filterable attributes (`page_url`, `level`), clears and reloads only the `aman-ai` index, and prints a search-only key scoped to `aman-ai`.

## Configuring the frontend

1. Open `index.html` and set `MEILI_KEY` to the search-only key printed by `index_meilisearch.py`.
2. Serve `index.html` from any static host such as GitHub Pages.

The search key is scoped to search on `aman-ai` only, so it is safe to ship in public HTML.

## Usage

Type to search as you type.
Results show the section title, page title, parent heading breadcrumb, and a highlighted snippet.
`Ctrl+K` (or `Cmd+K` on macOS) focuses the search box, and `Esc` blurs it.

## Search API example

```bash
curl -H "Authorization: Bearer <search-key>" \
  "https://adhi.isroot.in/indexes/aman-ai/search?q=saliency"
```

Each hit's `url` field links straight to the section anchor.
