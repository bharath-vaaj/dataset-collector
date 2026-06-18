"""
core/schema.py
--------------
Defines the universal DataRecord that every collector produces.
Every field is optional except source, keyword, and content so
collectors don't have to pad missing data with fake values.
"""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional
import hashlib
import json


@dataclass
class DataRecord:
    # ── Identity ──────────────────────────────────────────────
    source: str                         # "wikipedia", "arxiv", etc.
    keyword: str                        # the original search term
    content: str                        # main text body

    # ── Metadata ──────────────────────────────────────────────
    title: str = ""
    url: str = ""
    language: str = "en"
    date_published: Optional[str] = None
    date_collected: str = field(
        default_factory=lambda: datetime.utcnow().isoformat()
    )

    # ── Classification ────────────────────────────────────────
    content_type: str = "text"          # text | abstract | dataset_ref | structured
    tags: list[str] = field(default_factory=list)
    entity_type: str = ""               # article | paper | dataset | fact | book

    # ── Structured extras ─────────────────────────────────────
    authors: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    related_entities: list[str] = field(default_factory=list)
    extra: dict = field(default_factory=dict)   # source-specific overflow

    # ── Quality signals ───────────────────────────────────────
    relevance_score: float = 1.0        # 0.0 – 1.0
    word_count: int = 0
    content_hash: str = ""              # SHA-256 for dedup

    def __post_init__(self):
        self.word_count = len(self.content.split())
        self.content_hash = hashlib.sha256(
            self.content.encode("utf-8", errors="replace")
        ).hexdigest()

    def to_dict(self) -> dict:
        return asdict(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)
