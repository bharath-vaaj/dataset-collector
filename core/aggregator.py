"""
core/aggregator.py
-------------------
Takes raw lists of DataRecord from multiple collectors and:

  1. DEDUPLICATES by exact content hash (SHA-256).
  2. NEAR-DEDUPLICATES using token-level Jaccard similarity
     (fast, no model needed).  Drops records that are >85%
     similar to an already-kept record.
  3. SORTS by relevance_score descending so the best entries
     come first in the output file.
  4. LOGS a summary table of how many records came from each source.
"""

from __future__ import annotations
from typing import List, Dict, Set
from collections import defaultdict
from core.schema import DataRecord


def _token_set(text: str) -> set:
    """Lowercase word tokens, ignore punctuation."""
    import re
    return set(re.sub(r"[^\w\s]", "", text.lower()).split())


def _jaccard(a: set, b: set) -> float:
    if not a and not b:
        return 1.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


class Aggregator:
    def __init__(self, jaccard_threshold: float = 0.85, min_words: int = 20):
        self.jaccard_threshold = jaccard_threshold
        self.min_words = min_words

    def run(self, all_records: List[DataRecord]) -> List[DataRecord]:
        # ── 1. Filter too-short records ──────────────────────
        records = [r for r in all_records if r.word_count >= self.min_words]

        # ── 2. Exact-hash dedup ───────────────────────────────
        seen_hashes: Set[str] = set()
        unique: List[DataRecord] = []
        for rec in records:
            if rec.content_hash not in seen_hashes:
                seen_hashes.add(rec.content_hash)
                unique.append(rec)

        # ── 3. Near-dedup via Jaccard ─────────────────────────
        kept: List[DataRecord] = []
        kept_tokens: List[set] = []

        # Sort by relevance first so higher-quality records survive
        unique.sort(key=lambda r: r.relevance_score, reverse=True)

        for rec in unique:
            tok = _token_set(rec.content)
            is_dup = False
            for existing_tok in kept_tokens:
                if _jaccard(tok, existing_tok) >= self.jaccard_threshold:
                    is_dup = True
                    break
            if not is_dup:
                kept.append(rec)
                kept_tokens.append(tok)

        # ── 4. Final sort: relevance desc ─────────────────────
        kept.sort(key=lambda r: r.relevance_score, reverse=True)

        return kept

    @staticmethod
    def summary(raw: List[DataRecord], final: List[DataRecord]) -> str:
        """Return a formatted summary of collection results."""
        by_source: Dict[str, int] = defaultdict(int)
        for r in raw:
            by_source[r.source] += 1

        final_by_source: Dict[str, int] = defaultdict(int)
        for r in final:
            final_by_source[r.source] += 1

        lines = [
            "",
            "┌─────────────────────────────────────────────────────┐",
            "│              COLLECTION SUMMARY                     │",
            "├──────────────────┬─────────────┬────────────────────┤",
            "│ Source           │ Raw Records │ After Dedup        │",
            "├──────────────────┼─────────────┼────────────────────┤",
        ]
        for src in sorted(by_source):
            raw_n = by_source[src]
            final_n = final_by_source.get(src, 0)
            lines.append(f"│ {src:<16} │ {raw_n:>11} │ {final_n:>18} │")

        lines += [
            "├──────────────────┼─────────────┼────────────────────┤",
            f"│ {'TOTAL':<16} │ {len(raw):>11} │ {len(final):>18} │",
            "└──────────────────┴─────────────┴────────────────────┘",
        ]
        return "\n".join(lines)
