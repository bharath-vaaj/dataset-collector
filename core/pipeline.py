"""
core/pipeline.py
-----------------
Orchestrates the entire collection run:

  1.  Resolves which collectors to run (all or a subset).
  2.  Runs them in PARALLEL using ThreadPoolExecutor so network
      I/O from different sources overlaps — much faster than serial.
  3.  Feeds raw results into the Aggregator.
  4.  Saves output via formatters.
  5.  Prints a pretty progress + summary to stdout.
"""

from __future__ import annotations
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional
from core.schema import DataRecord
from core.aggregator import Aggregator
from core.formatters import save

# ── Register all collectors ───────────────────────────────────────────
from collectors.wikipedia_collector import WikipediaCollector
from collectors.wikidata_collector import WikidataCollector
from collectors.arxiv_collector import ArxivCollector
from collectors.huggingface_collector import HuggingFaceCollector
from collectors.kaggle_collector import KaggleCollector
from collectors.dbpedia_collector import DBpediaCollector
from collectors.openlibrary_collector import OpenLibraryCollector

ALL_COLLECTORS = {
    "wikipedia":   WikipediaCollector,
    "wikidata":    WikidataCollector,
    "arxiv":       ArxivCollector,
    "huggingface": HuggingFaceCollector,
    "kaggle":      KaggleCollector,
    "dbpedia":     DBpediaCollector,
    "openlibrary": OpenLibraryCollector,
}


class Pipeline:
    def __init__(
        self,
        sources: Optional[List[str]] = None,
        max_results_per_source: int = 20,
        timeout: int = 20,
        workers: int = 6,
        jaccard_threshold: float = 0.85,
        min_words: int = 20,
        formats: Optional[List[str]] = None,
    ):
        self.sources = sources or list(ALL_COLLECTORS.keys())
        self.max_results = max_results_per_source
        self.timeout = timeout
        self.workers = workers
        self.formats = formats or ["jsonl", "csv"]
        self.aggregator = Aggregator(
            jaccard_threshold=jaccard_threshold,
            min_words=min_words,
        )

    def _build_collectors(self):
        collectors = []
        for name in self.sources:
            cls = ALL_COLLECTORS.get(name)
            if cls is None:
                print(f"  [WARN] Unknown source '{name}' — skipping.")
                continue
            collectors.append(cls(
                max_results=self.max_results,
                timeout=self.timeout,
            ))
        return collectors

    def run(self, keyword: str, output_base: str) -> dict:
        """
        Full pipeline run for *keyword*.
        Returns a result dict with paths, counts, timing info.
        """
        print(f"\n{'═'*55}")
        print(f"  KEYWORD  : {keyword!r}")
        print(f"  SOURCES  : {', '.join(self.sources)}")
        print(f"  FORMATS  : {', '.join(self.formats)}")
        print(f"{'═'*55}")

        collectors = self._build_collectors()
        all_records: List[DataRecord] = []
        t0 = time.time()

        # ── Parallel collection ───────────────────────────────
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = {
                pool.submit(c.safe_collect, keyword): c.name
                for c in collectors
            }
            for future in as_completed(futures):
                src_name = futures[future]
                try:
                    records = future.result()
                    count = len(records)
                    all_records.extend(records)
                    status = "✓" if count > 0 else "○"
                    print(f"  {status}  {src_name:<16}  {count:>3} records")
                except Exception as exc:
                    print(f"  ✗  {src_name:<16}  ERROR: {exc}")

        collection_time = time.time() - t0
        print(f"\n  Collected {len(all_records)} raw records in {collection_time:.1f}s")

        # ── Deduplicate + sort ────────────────────────────────
        print("  Deduplicating…")
        t1 = time.time()
        final_records = self.aggregator.run(all_records)
        dedup_time = time.time() - t1

        print(f"  Final record count: {len(final_records)} "
              f"({len(all_records) - len(final_records)} duplicates removed, "
              f"{dedup_time:.1f}s)")

        # ── Summary table ─────────────────────────────────────
        print(Aggregator.summary(all_records, final_records))

        # ── Save outputs ──────────────────────────────────────
        print(f"\n  Saving to {output_base}.*")
        saved_paths = save(final_records, output_base, self.formats)
        for fmt, path in saved_paths.items():
            try:
                size_kb = __import__("os").path.getsize(path) / 1024
                print(f"  ✓  {fmt:<10}  {path}  ({size_kb:.1f} KB)")
            except FileNotFoundError:
                print(f"  ○  {fmt:<10}  {path}  (empty — no records)")

        total_time = time.time() - t0
        print(f"\n  Done in {total_time:.1f}s total\n")

        return {
            "keyword": keyword,
            "raw_count": len(all_records),
            "final_count": len(final_records),
            "saved": saved_paths,
            "timing": {
                "collection_s": round(collection_time, 2),
                "dedup_s": round(dedup_time, 2),
                "total_s": round(total_time, 2),
            },
        }
