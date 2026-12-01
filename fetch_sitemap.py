"""Download aman.ai's sitemap to sitemap.xml.

Usage:
  .venv/Scripts/python fetch_sitemap.py
"""

import requests

SITEMAP_URL = "https://aman.ai/sitemap.xml"

response = requests.get(SITEMAP_URL, timeout=30)
response.raise_for_status()
with open("sitemap.xml", "wb") as f:
    f.write(response.content)
print(f"Saved {len(response.content)} bytes from {SITEMAP_URL}")
