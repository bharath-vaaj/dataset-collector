"""
collectors/openlibrary_collector.py
------------------------------------
Searches Open Library for books related to the keyword.
Returns title, authors, subjects, description, and publish info.

API: https://openlibrary.org/dev/docs/api  (no key required)
"""

from __future__ import annotations
import requests
from typing import List
from core.base_collector import BaseCollector
from core.schema import DataRecord

OL_SEARCH = "https://openlibrary.org/search.json"
OL_WORKS  = "https://openlibrary.org"


class OpenLibraryCollector(BaseCollector):
    name = "openlibrary"

    def collect(self, keyword: str) -> List[DataRecord]:
        records: List[DataRecord] = []

        params = {
            "q": keyword,
            "limit": min(self.max_results, 20),
            "fields": (
                "key,title,author_name,first_publish_year,subject,"
                "publisher,number_of_pages_median,edition_count,"
                "description,ia,ratings_average,ratings_count"
            ),
        }

        r = requests.get(OL_SEARCH, params=params, timeout=self.timeout)
        r.raise_for_status()
        docs = r.json().get("docs", [])

        for doc in docs:
            title = doc.get("title", "")
            authors = doc.get("author_name", [])
            subjects = doc.get("subject", [])[:20]
            year = doc.get("first_publish_year", "")
            publishers = doc.get("publisher", [])[:3]
            pages = doc.get("number_of_pages_median", "")
            editions = doc.get("edition_count", "")
            ratings_avg = doc.get("ratings_average", "")
            ratings_count = doc.get("ratings_count", "")
            ol_key = doc.get("key", "")

            if not title:
                continue

            content_lines = [
                f"Book: {title}",
                f"Authors: {', '.join(authors) if authors else 'Unknown'}",
            ]
            if year:
                content_lines.append(f"First Published: {year}")
            if publishers:
                content_lines.append(f"Publishers: {', '.join(publishers)}")
            if pages:
                content_lines.append(f"Pages: {pages}")
            if editions:
                content_lines.append(f"Editions: {editions}")
            if ratings_avg and ratings_count:
                content_lines.append(
                    f"Rating: {ratings_avg:.1f}/5 ({ratings_count} ratings)"
                )
            if subjects:
                content_lines.append(f"Subjects: {', '.join(subjects[:15])}")

            content = "\n".join(content_lines)

            # Relevance: boost by rating and edition count
            score = 0.65
            if ratings_avg and float(ratings_avg) >= 4.0:
                score += 0.10
            if editions and int(editions) >= 10:
                score += 0.05

            records.append(DataRecord(
                source=self.name,
                keyword=keyword,
                title=title,
                content=content,
                url=f"https://openlibrary.org{ol_key}" if ol_key else "",
                date_published=str(year) if year else None,
                content_type="text",
                entity_type="book",
                tags=["book", "openlibrary"] + subjects[:8],
                authors=authors[:10],
                categories=subjects[:10],
                extra={
                    "ol_key": ol_key,
                    "editions": editions,
                    "pages": pages,
                    "ratings_avg": ratings_avg,
                    "ratings_count": ratings_count,
                    "publishers": publishers,
                },
                relevance_score=min(score, 0.95),
            ))

        return records[:self.max_results]
