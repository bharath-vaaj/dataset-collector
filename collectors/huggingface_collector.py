"""
collectors/huggingface_collector.py
------------------------------------
Searches HuggingFace Hub for datasets whose name, description,
or tags match the keyword.  Returns dataset cards, download links,
paper references, and tag metadata.

API: HuggingFace Hub REST  https://huggingface.co/docs/hub/api
No key required for public datasets.
"""

from __future__ import annotations
import requests
from typing import List
from core.base_collector import BaseCollector
from core.schema import DataRecord

HF_API = "https://huggingface.co/api/datasets"


class HuggingFaceCollector(BaseCollector):
    name = "huggingface"

    def collect(self, keyword: str) -> List[DataRecord]:
        records: List[DataRecord] = []

        params = {
            "search": keyword,
            "limit": min(self.max_results, 30),
            "full": "true",       # include cardData and tags
        }

        r = requests.get(HF_API, params=params, timeout=self.timeout)
        r.raise_for_status()
        datasets = r.json()

        for ds in datasets:
            ds_id = ds.get("id", "")
            author = ds.get("author", "")
            tags = ds.get("tags", [])
            downloads = ds.get("downloads", 0)
            likes = ds.get("likes", 0)
            card_data = ds.get("cardData", {}) or {}

            # Pull description from card or construct from tags
            description = card_data.get("pretty_name", "") or ds_id
            language_tags = [t for t in tags if t.startswith("language:")]
            task_tags = [t for t in tags if t.startswith("task_categories:")]
            size_tags = [t for t in tags if t.startswith("size_categories:")]

            # Build rich content block
            content_lines = [
                f"HuggingFace Dataset: {ds_id}",
                f"Author/Org: {author}",
                f"Description: {description}",
                f"Downloads: {downloads:,}  |  Likes: {likes}",
            ]
            if language_tags:
                content_lines.append(f"Languages: {', '.join(t.replace('language:', '') for t in language_tags)}")
            if task_tags:
                content_lines.append(f"Tasks: {', '.join(t.replace('task_categories:', '') for t in task_tags)}")
            if size_tags:
                content_lines.append(f"Size: {', '.join(t.replace('size_categories:', '') for t in size_tags)}")

            # Dataset card readme excerpt
            readme = card_data.get("readme", "") or ""
            if readme and len(readme) > 100:
                content_lines.append(f"\nDataset Card:\n{readme[:1000]}")

            content = "\n".join(content_lines)

            # Relevance: boost popular datasets
            score = 0.75
            if downloads > 10000:
                score = 0.90
            elif downloads > 1000:
                score = 0.82

            records.append(DataRecord(
                source=self.name,
                keyword=keyword,
                title=ds_id,
                content=content,
                url=f"https://huggingface.co/datasets/{ds_id}",
                content_type="dataset_ref",
                entity_type="dataset",
                tags=["huggingface", "dataset"] + [
                    t for t in tags
                    if not t.startswith("region:") and len(t) < 50
                ][:15],
                authors=[author] if author else [],
                extra={
                    "dataset_id": ds_id,
                    "downloads": downloads,
                    "likes": likes,
                    "all_tags": tags,
                    "card_data": card_data,
                },
                relevance_score=score,
            ))

        return records[:self.max_results]
