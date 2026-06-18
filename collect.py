#!/usr/bin/env python3
"""
collect.py  —  Keyword-to-Dataset Pipeline  (CLI entry point)
==============================================================

USAGE
-----
  python collect.py "black hole"
  python collect.py "quantum computing" --sources wikipedia,arxiv,huggingface
  python collect.py "climate change" --max 30 --formats jsonl,csv,parquet
  python collect.py "machine learning" --output my_datasets/ml

OPTIONS
-------
  keyword             Word or phrase to collect data about (required)
  --sources           Comma-separated list of sources to use.
                      Available: wikipedia, wikidata, arxiv, huggingface,
                                 kaggle, dbpedia, openlibrary
                      Default: all sources
  --max               Max records to fetch PER source (default: 20)
  --formats           Output formats: jsonl, csv, parquet (default: jsonl,csv)
  --output            Base path for output files (default: output/<keyword>)
  --workers           Parallel threads (default: 6)
  --threshold         Jaccard dedup threshold 0.0-1.0 (default: 0.85)
  --min-words         Drop records shorter than N words (default: 20)
"""

import argparse
import os
import re
import sys

# Make sure local packages are importable
sys.path.insert(0, os.path.dirname(__file__))

from core.pipeline import Pipeline, ALL_COLLECTORS


def slugify(text: str) -> str:
    """Turn 'Black Hole!' into 'black_hole' for use in filenames."""
    return re.sub(r"[^\w]+", "_", text.lower()).strip("_")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Collect a raw dataset about any keyword from multiple open sources.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("keyword", help="Word or phrase to collect data about")
    parser.add_argument(
        "--sources",
        default=",".join(ALL_COLLECTORS.keys()),
        help="Comma-separated list of sources (default: all)",
    )
    parser.add_argument(
        "--max", type=int, default=20,
        help="Max records per source (default: 20)",
    )
    parser.add_argument(
        "--formats", default="jsonl,csv",
        help="Output formats: jsonl,csv,parquet (default: jsonl,csv)",
    )
    parser.add_argument(
        "--output", default="",
        help="Base output path without extension (default: output/<keyword>)",
    )
    parser.add_argument(
        "--workers", type=int, default=6,
        help="Number of parallel threads (default: 6)",
    )
    parser.add_argument(
        "--threshold", type=float, default=0.85,
        help="Jaccard similarity threshold for near-dedup (default: 0.85)",
    )
    parser.add_argument(
        "--min-words", type=int, default=20,
        help="Minimum word count per record (default: 20)",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    keyword = args.keyword.strip()
    if not keyword:
        print("Error: keyword cannot be empty.")
        sys.exit(1)

    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    formats = [f.strip() for f in args.formats.split(",") if f.strip()]

    output_base = args.output or os.path.join("output", slugify(keyword))

    pipeline = Pipeline(
        sources=sources,
        max_results_per_source=args.max,
        timeout=25,
        workers=args.workers,
        jaccard_threshold=args.threshold,
        min_words=args.min_words,
        formats=formats,
    )

    result = pipeline.run(keyword=keyword, output_base=output_base)

    print("OUTPUT FILES:")
    for fmt, path in result["saved"].items():
        print(f"  [{fmt.upper()}]  {os.path.abspath(path)}")
    print()


if __name__ == "__main__":
    main()
