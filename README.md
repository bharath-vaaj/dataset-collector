# 🔍 Keyword-to-Dataset Pipeline

A Python pipeline that turns **any word or phrase** into a large, structured raw dataset by automatically collecting relevant information from multiple open-source APIs and knowledge bases — in parallel.

---

## 🚀 What It Does

Type a keyword like `"black hole"` or `"climate change"` and the pipeline fans out to 7 different data sources simultaneously, collects all relevant content, deduplicates it, normalizes it into a unified schema, and saves the result as **JSONL**, **CSV**, and/or **Parquet** — ready for training, analysis, or research.

```bash
python collect.py "black hole" --formats jsonl,csv,parquet
```

---

## 📦 Data Sources

| Source | What It Collects | API Docs |
|---|---|---|
| 🌐 **Wikipedia** | Article text, summaries, and inner sections | [MediaWiki REST API](https://en.wikipedia.org/api/rest_v1/) |
| 🔷 **Wikidata** | Structured facts, entity properties via SPARQL | [Wikidata SPARQL](https://query.wikidata.org/) |
| 📄 **ArXiv** | Research paper abstracts, authors, categories | [ArXiv API](https://arxiv.org/help/api) |
| 🤗 **HuggingFace** | Dataset cards, task tags, download stats | [HF Hub API](https://huggingface.co/docs/hub/api) |
| 📊 **Kaggle** | Dataset metadata, file lists, usability ratings | [Kaggle API](https://www.kaggle.com/docs/api) |
| 🔗 **DBpedia** | RDF ontology triples, typed structured facts | [DBpedia SPARQL](https://dbpedia.org/sparql) |
| 📚 **Open Library** | Books, authors, subjects, editions, ratings | [Open Library API](https://openlibrary.org/developers/api) |

All sources except Kaggle require **no API key**.

---

## 🗂️ Project Structure

```
dataset_collector/
├── collect.py                    # CLI entry point
├── requirements.txt
├── core/
│   ├── schema.py                 # Universal DataRecord dataclass
│   ├── base_collector.py         # Abstract base class for all collectors
│   ├── aggregator.py             # Dedup + merge engine
│   ├── formatters.py             # JSONL / CSV / Parquet writers
│   └── pipeline.py               # Parallel orchestrator
└── collectors/
    ├── wikipedia_collector.py
    ├── wikidata_collector.py
    ├── arxiv_collector.py
    ├── huggingface_collector.py
    ├── kaggle_collector.py
    ├── dbpedia_collector.py
    └── openlibrary_collector.py
```

---

## ⚙️ Installation

**Requirements:** Python 3.10+

```bash
git clone https://github.com/your-bharat-vaaj/dataset-collector.git
cd dataset-collector
pip install -r requirements.txt
```

### Kaggle Setup (optional)

Kaggle collection is skipped unless credentials are configured. To enable it:

1. Create a free account at [kaggle.com](https://www.kaggle.com)
2. Go to **Account → Create API Token** (downloads `kaggle.json`)
3. Place it at `~/.kaggle/kaggle.json`, or set environment variables:

```bash
export KAGGLE_USERNAME=your_username
export KAGGLE_KEY=your_api_key
```

---

## 🧑‍💻 Usage

### Basic

```bash
python collect.py "black hole"
```

### Choose specific sources

```bash
python collect.py "quantum computing" --sources wikipedia,arxiv,huggingface
```

### More records, all output formats

```bash
python collect.py "climate change" --max 30 --formats jsonl,csv,parquet
```

### Custom output path

```bash
python collect.py "machine learning" --output datasets/ml_raw
```

### All options

```
python collect.py <keyword> [OPTIONS]

Options:
  --sources     Comma-separated sources to use (default: all 7)
                Choices: wikipedia, wikidata, arxiv, huggingface,
                         kaggle, dbpedia, openlibrary
  --max         Max records to fetch per source (default: 20)
  --formats     Output formats: jsonl, csv, parquet (default: jsonl,csv)
  --output      Base output path without extension (default: output/<keyword>)
  --workers     Parallel threads (default: 6)
  --threshold   Jaccard similarity dedup threshold 0.0–1.0 (default: 0.85)
  --min-words   Drop records shorter than N words (default: 20)
```

---

## 📋 Output Schema

Every record — regardless of source — is normalized into the same schema:

| Field | Type | Description |
|---|---|---|
| `source` | str | Which collector produced this record |
| `keyword` | str | The original search term |
| `title` | str | Title of the article / paper / dataset |
| `content` | str | Main text body |
| `url` | str | Link to the original source |
| `date_published` | str | Publication date (if available) |
| `date_collected` | str | UTC timestamp of collection |
| `content_type` | str | `text`, `abstract`, `dataset_ref`, `structured` |
| `entity_type` | str | `article`, `paper`, `dataset`, `fact`, `book` |
| `tags` | list | Source tags and topic labels |
| `authors` | list | Author names (where available) |
| `categories` | list | Subject / category labels |
| `related_entities` | list | Aliases or linked entities |
| `word_count` | int | Number of words in `content` |
| `relevance_score` | float | 0.0–1.0 quality/relevance estimate |
| `content_hash` | str | SHA-256 of content (used for exact dedup) |
| `extra` | dict | Source-specific overflow metadata |

### Example record (JSONL)

```json
{
  "source": "arxiv",
  "keyword": "black hole",
  "title": "Quantum effects near black holes",
  "content": "Title: Quantum effects near black holes\n\nAbstract: This paper investigates Hawking radiation...",
  "url": "https://arxiv.org/abs/2401.01000",
  "date_published": "2024-01-05",
  "date_collected": "2025-01-15T10:32:11.421Z",
  "content_type": "abstract",
  "entity_type": "paper",
  "tags": ["arxiv", "research", "paper", "gr-qc"],
  "authors": ["Author A", "Author B"],
  "categories": ["gr-qc", "hep-th"],
  "relevance_score": 0.85,
  "word_count": 312,
  "content_hash": "a3f9c2...",
  "extra": { "doi": "10.1234/example", "updated": "2024-01-10" }
}
```

---

## 🧠 How Deduplication Works

The aggregator runs 3 stages before saving:

1. **Short-record filter** — drops records below `--min-words` (removes stubs and noise)
2. **Exact dedup** — compares SHA-256 hashes; identical content is dropped immediately
3. **Near-dedup via Jaccard similarity** — tokenizes each record's content into a word set and computes overlap against all already-kept records. Records with ≥ 85% similarity are dropped as near-duplicates (threshold tunable via `--threshold`)

Records are then sorted by `relevance_score` descending so the best content comes first in the output file.

---

## ⚡ Architecture: Why It's Fast

All 7 collectors run **in parallel** using `ThreadPoolExecutor`. Since each collector is bottlenecked by network I/O (waiting for API responses), running them concurrently means the total time is roughly equal to the slowest single source — not the sum of all of them.

```
Serial:   Wikipedia(3s) + ArXiv(4s) + HuggingFace(2s) + ... = ~18s
Parallel: max(3s, 4s, 2s, ...) = ~4s
```

---

## ➕ Adding a New Source

1. Create `collectors/mysource_collector.py`
2. Subclass `BaseCollector` and implement `collect(keyword) -> List[DataRecord]`
3. Add one line to `ALL_COLLECTORS` in `core/pipeline.py`

```python
# core/pipeline.py
from collectors.mysource_collector import MySourceCollector

ALL_COLLECTORS = {
    ...
    "mysource": MySourceCollector,   # ← add this
}
```

That's it. The CLI, parallel runner, deduplicator, and formatters all pick it up automatically.


---

## 🙌 Contributing

Pull requests are welcome!
