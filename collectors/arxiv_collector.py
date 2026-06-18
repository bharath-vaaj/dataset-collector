"""
collectors/arxiv_collector.py
------------------------------
Searches ArXiv for papers whose title/abstract match the keyword.
Returns full abstracts, author lists, categories, and DOI links.

API: ArXiv public API  https://arxiv.org/help/api
No key required. Rate limit: ~3 req/sec — we stay well under.
"""

from __future__ import annotations
import requests
import xml.etree.ElementTree as ET
from typing import List
from core.base_collector import BaseCollector
from core.schema import DataRecord

ARXIV_URL = "http://export.arxiv.org/api/query"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "arxiv": "http://arxiv.org/schemas/atom",
}


class ArxivCollector(BaseCollector):
    name = "arxiv"

    def collect(self, keyword: str) -> List[DataRecord]:
        records: List[DataRecord] = []

        params = {
            "search_query": f"all:{keyword}",
            "start": 0,
            "max_results": min(self.max_results, 25),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }

        r = requests.get(ARXIV_URL, params=params, timeout=self.timeout)
        r.raise_for_status()

        root = ET.fromstring(r.text)
        entries = root.findall("atom:entry", NS)

        for entry in entries:
            title_el = entry.find("atom:title", NS)
            summary_el = entry.find("atom:summary", NS)
            id_el = entry.find("atom:id", NS)
            published_el = entry.find("atom:published", NS)
            updated_el = entry.find("atom:updated", NS)
            doi_el = entry.find("arxiv:doi", NS)
            comment_el = entry.find("arxiv:comment", NS)

            title = title_el.text.strip() if title_el is not None else ""
            abstract = summary_el.text.strip() if summary_el is not None else ""
            arxiv_id = id_el.text.strip() if id_el is not None else ""
            published = published_el.text[:10] if published_el is not None else ""

            if not abstract or len(abstract) < 80:
                continue

            authors = [
                a.find("atom:name", NS).text
                for a in entry.findall("atom:author", NS)
                if a.find("atom:name", NS) is not None
            ]

            categories = [
                c.get("term", "")
                for c in entry.findall("atom:category", NS)
            ]

            # Combine title + abstract as content for richer text
            content = f"Title: {title}\n\nAbstract:\n{abstract}"
            if comment_el is not None and comment_el.text:
                content += f"\n\nComment: {comment_el.text.strip()}"

            records.append(DataRecord(
                source=self.name,
                keyword=keyword,
                title=title,
                content=content,
                url=arxiv_id,
                date_published=published,
                content_type="abstract",
                entity_type="paper",
                tags=["arxiv", "research", "paper"] + categories[:5],
                authors=authors,
                categories=categories,
                extra={
                    "arxiv_id": arxiv_id,
                    "doi": doi_el.text if doi_el is not None else "",
                    "updated": updated_el.text[:10] if updated_el is not None else "",
                },
                relevance_score=0.85,
            ))

        return records[:self.max_results]
