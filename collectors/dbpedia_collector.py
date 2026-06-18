"""
collectors/dbpedia_collector.py
--------------------------------
Queries DBpedia's SPARQL endpoint for RDF triples about the keyword.
DBpedia is the structured data extraction of Wikipedia — it gives
you typed facts (e.g. birthDate, country, genre, foundedBy) that
Wikipedia prose doesn't easily expose.

API: DBpedia SPARQL  https://dbpedia.org/sparql  (no key needed)
"""

from __future__ import annotations
import requests
from typing import List
from core.base_collector import BaseCollector
from core.schema import DataRecord

SPARQL = "https://dbpedia.org/sparql"
LOOKUP = "https://lookup.dbpedia.org/api/search"


class DBpediaCollector(BaseCollector):
    name = "dbpedia"

    def _lookup(self, keyword: str) -> list[str]:
        """Return DBpedia resource URIs for the keyword."""
        params = {
            "query": keyword,
            "maxResults": 5,
            "format": "json",
        }
        r = requests.get(LOOKUP, params=params, timeout=self.timeout,
                         headers={"Accept": "application/json"})
        r.raise_for_status()
        results = r.json().get("docs", [])
        return [d.get("resource", [None])[0] for d in results if d.get("resource")]

    def _get_triples(self, resource_uri: str) -> list[dict]:
        """Fetch key properties for a resource URI via SPARQL."""
        query = f"""
        SELECT ?pred ?obj WHERE {{
          <{resource_uri}> ?pred ?obj .
          FILTER (
            isLiteral(?obj) &&
            (lang(?obj) = 'en' || lang(?obj) = '')
          )
          FILTER NOT EXISTS {{ <{resource_uri}> <http://dbpedia.org/ontology/wikiPageWikiLink> ?obj }}
        }}
        LIMIT 50
        """
        r = requests.get(
            SPARQL,
            params={"query": query, "format": "json"},
            timeout=self.timeout,
            headers={"Accept": "application/sparql-results+json"},
        )
        r.raise_for_status()
        return r.json().get("results", {}).get("bindings", [])

    def collect(self, keyword: str) -> List[DataRecord]:
        records: List[DataRecord] = []

        uris = self._lookup(keyword)
        for uri in uris[:5]:
            if not uri:
                continue
            try:
                triples = self._get_triples(uri)
            except Exception:
                continue

            if not triples:
                continue

            # Group by predicate, clean up predicate label
            facts: dict[str, list[str]] = {}
            for t in triples:
                pred_full = t.get("pred", {}).get("value", "")
                obj_val = t.get("obj", {}).get("value", "")
                # Convert URI to short label: .../ontology/birthDate → birthDate
                pred_label = pred_full.split("/")[-1].split("#")[-1]
                if pred_label and obj_val:
                    facts.setdefault(pred_label, [])
                    if obj_val not in facts[pred_label]:
                        facts[pred_label].append(obj_val)

            # Extract name/abstract for content header
            name = facts.pop("name", [uri.split("/")[-1].replace("_", " ")])[0]
            abstract = " ".join(facts.pop("abstract", [])[:1])
            comment = " ".join(facts.pop("comment", [])[:1])

            content_lines = [f"DBpedia Entity: {name}", f"URI: {uri}"]
            if abstract:
                content_lines.append(f"\nAbstract: {abstract[:800]}")
            elif comment:
                content_lines.append(f"\nComment: {comment[:500]}")

            content_lines.append("\nStructured Properties:")
            for pred, vals in list(facts.items())[:30]:
                val_str = "; ".join(str(v) for v in vals[:5])
                # Skip very long values or noise
                if len(val_str) > 300 or pred.startswith("wiki"):
                    continue
                content_lines.append(f"  {pred}: {val_str}")

            content = "\n".join(content_lines)
            if len(content) < 120:
                continue

            records.append(DataRecord(
                source=self.name,
                keyword=keyword,
                title=name,
                content=content,
                url=uri.replace("http://dbpedia.org/resource/",
                                "https://dbpedia.org/page/"),
                content_type="structured",
                entity_type="fact",
                tags=["dbpedia", "rdf", "ontology", "structured"],
                extra={
                    "resource_uri": uri,
                    "structured_facts": {k: v for k, v in list(facts.items())[:50]},
                },
                relevance_score=0.80,
            ))

        return records[:self.max_results]
