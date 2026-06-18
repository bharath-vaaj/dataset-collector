"""
collectors/wikipedia_collector.py
----------------------------------
Pulls the main article, its summary, all internal wiki-links,
and linked article summaries for the given keyword.

API used: MediaWiki REST API (no key required)
Docs: https://en.wikipedia.org/api/rest_v1/
"""

from __future__ import annotations
import requests
from typing import List
from core.base_collector import BaseCollector
from core.schema import DataRecord


WIKI_API = "https://en.wikipedia.org/api/rest_v1"
WIKI_SEARCH = "https://en.wikipedia.org/w/api.php"


class WikipediaCollector(BaseCollector):
    name = "wikipedia"

    def collect(self, keyword: str) -> List[DataRecord]:
        records: List[DataRecord] = []

        # ── Step 1: search for the best matching page title ──
        search_params = {
            "action": "query",
            "list": "search",
            "srsearch": keyword,
            "srlimit": min(self.max_results, 10),
            "format": "json",
        }
        search_resp = requests.get(
            WIKI_SEARCH, params=search_params, timeout=self.timeout
        )
        search_resp.raise_for_status()
        hits = search_resp.json().get("query", {}).get("search", [])

        for hit in hits:
            title = hit["title"]

            # ── Step 2: fetch full page summary via REST ──
            summary_url = f"{WIKI_API}/page/summary/{requests.utils.quote(title)}"
            try:
                s = requests.get(summary_url, timeout=self.timeout)
                if s.status_code != 200:
                    continue
                data = s.json()
            except Exception:
                continue

            extract = data.get("extract", "")
            if not extract or len(extract) < 50:
                continue

            records.append(DataRecord(
                source=self.name,
                keyword=keyword,
                title=data.get("title", title),
                content=extract,
                url=data.get("content_urls", {}).get("desktop", {}).get("page", ""),
                content_type="text",
                entity_type="article",
                tags=["wikipedia", "encyclopedia"],
                extra={
                    "page_id": data.get("pageid"),
                    "description": data.get("description", ""),
                    "thumbnail": data.get("thumbnail", {}).get("source", ""),
                },
                relevance_score=0.95 if title.lower() == keyword.lower() else 0.75,
            ))

            # ── Step 3: fetch full article wikitext sections ──
            sections_url = f"{WIKI_API}/page/mobile-sections/{requests.utils.quote(title)}"
            try:
                sec_resp = requests.get(sections_url, timeout=self.timeout)
                if sec_resp.status_code == 200:
                    sec_data = sec_resp.json()
                    remaining = sec_data.get("remaining", {}).get("sections", [])
                    for section in remaining[:5]:   # first 5 non-lead sections
                        sec_text = section.get("text", "")
                        # strip HTML tags naively
                        import re
                        sec_text = re.sub(r"<[^>]+>", " ", sec_text).strip()
                        if len(sec_text) < 100:
                            continue
                        records.append(DataRecord(
                            source=self.name,
                            keyword=keyword,
                            title=f"{title} — {section.get('line', 'Section')}",
                            content=sec_text,
                            url=data.get("content_urls", {}).get("desktop", {}).get("page", ""),
                            content_type="text",
                            entity_type="article_section",
                            tags=["wikipedia", "section"],
                            extra={"parent_title": title},
                            relevance_score=0.65,
                        ))
            except Exception:
                pass

            if len(records) >= self.max_results:
                break

        return records[:self.max_results]
