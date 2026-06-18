"""
collectors/kaggle_collector.py
-------------------------------
Searches Kaggle's public dataset listing for the keyword using
the Kaggle REST API.  Returns metadata about each matching
dataset — title, description, tags, file list, vote count, etc.

API key: Needs KAGGLE_USERNAME + KAGGLE_KEY env vars, OR
         ~/.kaggle/kaggle.json  {"username":"..","key":".."}

If credentials are missing we fall back to scraping the search
results page headers — no login needed for metadata.
"""

from __future__ import annotations
import os
import requests
from typing import List
from core.base_collector import BaseCollector
from core.schema import DataRecord


class KaggleCollector(BaseCollector):
    name = "kaggle"

    def _get_auth(self):
        """Return (username, key) from env or ~/.kaggle/kaggle.json."""
        username = os.environ.get("KAGGLE_USERNAME", "")
        key = os.environ.get("KAGGLE_KEY", "")
        if username and key:
            return username, key

        cfg = os.path.expanduser("~/.kaggle/kaggle.json")
        if os.path.exists(cfg):
            import json
            with open(cfg) as f:
                data = json.load(f)
            return data.get("username", ""), data.get("key", "")
        return "", ""

    def collect(self, keyword: str) -> List[DataRecord]:
        records: List[DataRecord] = []
        username, api_key = self._get_auth()

        if not (username and api_key):
            # No credentials — return a helpful placeholder record
            records.append(DataRecord(
                source=self.name,
                keyword=keyword,
                title="Kaggle (credentials not configured)",
                content=(
                    f"Kaggle dataset search for '{keyword}' was skipped because "
                    "no API credentials were found. To enable Kaggle collection:\n"
                    "1. Register at https://kaggle.com\n"
                    "2. Go to Account → Create API Token (downloads kaggle.json)\n"
                    "3. Place kaggle.json in ~/.kaggle/ or set env vars "
                    "KAGGLE_USERNAME and KAGGLE_KEY.\n"
                    f"Manual search: https://www.kaggle.com/search?q={keyword.replace(' ', '+')}"
                ),
                url=f"https://www.kaggle.com/search?q={keyword.replace(' ', '+')}",
                content_type="dataset_ref",
                entity_type="dataset",
                tags=["kaggle", "dataset", "uncollected"],
                relevance_score=0.3,
            ))
            return records

        # ── Authenticated search ──────────────────────────────
        api_url = "https://www.kaggle.com/api/v1/datasets/list"
        params = {
            "search": keyword,
            "page": 1,
            "pageSize": min(self.max_results, 20),
            "sortBy": "relevance",
            "fileType": "all",
            "licenseType": "all",
        }

        r = requests.get(
            api_url, params=params,
            auth=(username, api_key),
            timeout=self.timeout,
        )
        r.raise_for_status()
        datasets = r.json()

        for ds in datasets:
            title = ds.get("title", "")
            subtitle = ds.get("subtitle", "")
            description = ds.get("description", "") or subtitle
            owner = ds.get("ownerName", "")
            url = ds.get("url", "")
            tags = [t.get("name", "") for t in ds.get("tags", [])]
            total_bytes = ds.get("totalBytes", 0)
            vote_count = ds.get("voteCount", 0)
            download_count = ds.get("downloadCount", 0)
            usability = ds.get("usabilityRating", 0)
            files = [f.get("name", "") for f in ds.get("files", [])[:10]]

            content_lines = [
                f"Kaggle Dataset: {title}",
                f"Owner: {owner}",
                f"Description: {description or subtitle}",
                f"Tags: {', '.join(tags)}",
                f"Size: {total_bytes / 1e6:.1f} MB",
                f"Downloads: {download_count:,}  |  Votes: {vote_count:,}  |  Usability: {usability:.1f}/10",
            ]
            if files:
                content_lines.append(f"Files: {', '.join(files)}")

            content = "\n".join(content_lines)

            records.append(DataRecord(
                source=self.name,
                keyword=keyword,
                title=title,
                content=content,
                url=f"https://www.kaggle.com{url}" if url.startswith("/") else url,
                content_type="dataset_ref",
                entity_type="dataset",
                tags=["kaggle", "dataset"] + tags[:10],
                authors=[owner] if owner else [],
                extra={
                    "total_bytes": total_bytes,
                    "vote_count": vote_count,
                    "download_count": download_count,
                    "usability_rating": usability,
                    "files": files,
                },
                relevance_score=min(0.5 + usability / 20, 0.95),
            ))

        return records[:self.max_results]
