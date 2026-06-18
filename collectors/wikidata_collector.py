"""
collectors/wikidata_collector.py
---------------------------------
Queries Wikidata's SPARQL endpoint for structured facts about
the keyword — entities, their properties, labels, descriptions,
and aliases.  Returns both a human-readable text summary and the
raw structured data in the `extra` field.

API: Wikidata SPARQL  https://query.wikidata.org/sparql
     Entity search   https://www.wikidata.org/w/api.php
No API key required.
"""

from __future__ import annotations
import requests
import json
from typing import List
from core.base_collector import BaseCollector
from core.schema import DataRecord

SPARQL_URL = "https://query.wikidata.org/sparql"
SEARCH_URL = "https://www.wikidata.org/w/api.php"
HEADERS = {"User-Agent": "DatasetCollector/1.0 (educational project)"}


class WikidataCollector(BaseCollector):
    name = "wikidata"

    def _search_entity(self, keyword: str) -> list[dict]:
        """Find Wikidata QIDs for keyword."""
        params = {
            "action": "wbsearchentities",
            "search": keyword,
            "language": "en",
            "limit": 5,
            "format": "json",
        }
        r = requests.get(SEARCH_URL, params=params,
                         headers=HEADERS, timeout=self.timeout)
        r.raise_for_status()
        return r.json().get("search", [])

    def _get_entity_facts(self, qid: str) -> dict:
        """Fetch claims/properties for a single QID via SPARQL."""
        query = f"""
        SELECT ?prop ?propLabel ?value ?valueLabel WHERE {{
          wd:{qid} ?p ?statement .
          ?prop wikibase:directClaim ?p .
          ?statement ?ps ?value .
          FILTER(isLiteral(?value) || isIRI(?value))
          SERVICE wikibase:label {{
            bd:serviceParam wikibase:language "en" .
          }}
        }}
        LIMIT 40
        """
        r = requests.get(
            SPARQL_URL,
            params={"query": query, "format": "json"},
            headers=HEADERS,
            timeout=self.timeout,
        )
        r.raise_for_status()
        return r.json().get("results", {}).get("bindings", [])

    def collect(self, keyword: str) -> List[DataRecord]:
        records: List[DataRecord] = []
        entities = self._search_entity(keyword)

        for entity in entities[:5]:
            qid = entity.get("id", "")
            label = entity.get("label", keyword)
            description = entity.get("description", "")
            aliases = [a.get("value", "") for a in entity.get("aliases", [])]

            # ── Fetch structured facts ──
            try:
                bindings = self._get_entity_facts(qid)
            except Exception:
                bindings = []

            # Build a human-readable fact sheet
            facts_text_lines = [
                f"Entity: {label}",
                f"Wikidata ID: {qid}",
                f"Description: {description}",
            ]
            if aliases:
                facts_text_lines.append(f"Also known as: {', '.join(aliases)}")

            structured_facts = {}
            for b in bindings:
                prop = b.get("propLabel", {}).get("value", "")
                val = b.get("valueLabel", {}).get("value", "")
                if prop and val and not val.startswith("http"):
                    if prop not in structured_facts:
                        structured_facts[prop] = []
                    if val not in structured_facts[prop]:
                        structured_facts[prop].append(val)

            for prop, vals in list(structured_facts.items())[:30]:
                val_str = "; ".join(vals[:5])
                facts_text_lines.append(f"  {prop}: {val_str}")

            content = "\n".join(facts_text_lines)
            if len(content) < 80:
                continue

            records.append(DataRecord(
                source=self.name,
                keyword=keyword,
                title=label,
                content=content,
                url=f"https://www.wikidata.org/wiki/{qid}",
                content_type="structured",
                entity_type="fact",
                tags=["wikidata", "structured", "knowledge-graph"],
                related_entities=aliases[:10],
                extra={
                    "qid": qid,
                    "description": description,
                    "structured_facts": structured_facts,
                    "aliases": aliases,
                },
                relevance_score=0.90,
            ))

        return records[:self.max_results]
