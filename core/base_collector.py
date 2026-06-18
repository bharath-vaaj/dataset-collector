"""
core/base_collector.py
----------------------
Abstract base class every data-source collector must implement.
Forces a consistent interface so the pipeline can call any
collector the same way.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import List
from .schema import DataRecord


class BaseCollector(ABC):
    """
    Subclass this for each data source.
    Override `collect(keyword)` to return a list of DataRecord objects.
    """

    name: str = "base"          # human-readable source name
    enabled: bool = True        # can be toggled off in config

    def __init__(self, max_results: int = 20, timeout: int = 15):
        self.max_results = max_results
        self.timeout = timeout

    @abstractmethod
    def collect(self, keyword: str) -> List[DataRecord]:
        """Fetch records relevant to *keyword* and return them."""
        ...

    def safe_collect(self, keyword: str) -> List[DataRecord]:
        """
        Wraps collect() in a try/except so one broken source
        never kills the whole pipeline.
        """
        try:
            records = self.collect(keyword)
            return records or []
        except Exception as exc:
            print(f"  [WARN] {self.name} failed: {exc}")
            return []
