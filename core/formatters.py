"""
core/formatters.py
-------------------
Saves the final list of DataRecord objects to disk in one or more
of three formats:

  • JSONL   — one JSON object per line, easiest to stream/load
  • CSV     — flat spreadsheet, great for quick inspection
  • Parquet — columnar binary, best for large datasets + pandas/spark

Each function returns the path it wrote to.
"""

from __future__ import annotations
import json
import csv
import os
from typing import List
from core.schema import DataRecord


# ── JSONL ─────────────────────────────────────────────────────────────


def save_jsonl(records: List[DataRecord], path: str) -> str:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(rec.to_json() + "\n")
    return path


# ── CSV ───────────────────────────────────────────────────────────────

# CSV can't hold nested lists/dicts natively — we JSON-encode them
_LIST_FIELDS = {"tags", "authors", "categories", "related_entities"}
_DICT_FIELDS = {"extra"}


def save_csv(records: List[DataRecord], path: str) -> str:
    if not records:
        return path
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fieldnames = list(records[0].to_dict().keys())

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for rec in records:
            row = rec.to_dict()
            for field in _LIST_FIELDS | _DICT_FIELDS:
                if field in row:
                    row[field] = json.dumps(row[field], ensure_ascii=False)
            writer.writerow(row)
    return path


# ── Parquet ───────────────────────────────────────────────────────────


def save_parquet(records: List[DataRecord], path: str) -> str:
    try:
        import pandas as pd
    except ImportError:
        raise RuntimeError("pandas is required for Parquet output: pip install pandas pyarrow")

    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    rows = []
    for rec in records:
        row = rec.to_dict()
        # Parquet supports lists natively but not dicts-inside-lists
        # Encode nested dicts as JSON strings
        row["extra"] = json.dumps(row["extra"], ensure_ascii=False)
        rows.append(row)

    df = pd.DataFrame(rows)
    df.to_parquet(path, index=False, engine="pyarrow")
    return path


# ── Dispatcher ────────────────────────────────────────────────────────


def save(records: List[DataRecord], base_path: str, formats: List[str]) -> dict[str, str]:
    """
    Save records in all requested formats.
    base_path should NOT have an extension — we add it.
    Returns {format: filepath} dict.
    """
    saved = {}
    dispatch = {
        "jsonl": (save_jsonl, ".jsonl"),
        "csv":   (save_csv,   ".csv"),
        "parquet": (save_parquet, ".parquet"),
    }
    for fmt in formats:
        if fmt not in dispatch:
            print(f"  [WARN] Unknown format '{fmt}', skipping.")
            continue
        fn, ext = dispatch[fmt]
        out_path = base_path + ext
        try:
            fn(records, out_path)
            saved[fmt] = out_path
        except Exception as e:
            print(f"  [WARN] Could not save {fmt}: {e}")
    return saved
