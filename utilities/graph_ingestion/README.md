# Graph Ingestion Agent

An AI-powered agent that ingests documents of any format, extracts structured ontologies, generates Neo4j Cypher files, and augments existing knowledge graphs automatically.

---

## Architecture

```
graph_ingestion/
├── main.py                    ← CLI entrypoint (Click)
├── config.py                  ← Pydantic-settings: OpenAI + Neo4j config
├── schemas.py                 ← Pydantic models: OntologyGraph, AugmentationPlan, etc.
├── requirements.txt
│
├── parsers/                   ← Document ingestion layer
│   ├── __init__.py            ← Factory: get_parser(filepath)
│   ├── base.py                ← Abstract BaseParser
│   ├── pptx_parser.py         ← .pptx / .ppt
│   ├── docx_parser.py         ← .docx / .doc
│   ├── xlsx_parser.py         ← .xlsx / .xls / .csv
│   ├── json_parser.py         ← .json / .jsonl / .ndjson
│   ├── md_parser.py           ← .md / .markdown / .mdx
│   ├── txt_parser.py          ← .txt / .xml / .html / .yaml / .toml / .rst …
│   └── pdf_parser.py          ← .pdf
│
├── agent/                     ← AI agent layer
│   ├── __init__.py
│   ├── extractor.py           ← OntologyExtractionAgent (LangChain + GPT-4o)
│   ├── augmentor.py           ← AugmentationAgent (similarity + LLM disambiguation)
│   └── pipeline.py            ← IngestionPipeline (orchestrates all steps)
│
├── neo4j_utils/               ← Database layer
│   ├── __init__.py
│   ├── client.py              ← Neo4jClient (queries, uploads, health checks)
│   └── cypher_generator.py    ← Generates .cypher files (all 6 ontology categories)
│
├── ui/                        ← Terminal UI
│   ├── __init__.py
│   └── console_ui.py          ← Rich panels, tables, progress spinners
│
└── output/                    ← Generated .cypher files (git-ignored)
```

---

## Ontology Categories Produced

Every ingested document produces Cypher covering **six semantic layers**:

| # | Category | Node Labels | Key Relationship Types |
|---|---|---|---|
| 1 | **Taxonomy** | `Concept`, `Category`, `Term`, `Framework`, `Principle` | `IS_A`, `PART_OF`, `INSTANCE_OF` |
| 2 | **Business Rules** | `Rule` | `REQUIRES`, `ENABLES`, `DEPENDS_ON` |
| 3 | **Actions** | `Process` | `PRECEDES`, `FOLLOWS`, `USES`, `CREATES` |
| 4 | **Logic** | *(relationship-encoded)* | `INFLUENCES`, `DEPENDS_ON`, `ENABLES` |
| 5 | **Data** | `DataSource`, `Metric` | `DEFINED_IN`, `USED_BY`, `CONTAINS` |
| 6 | **Insights** | `Goal`, `Metric`, `Principle` | `RELATES_TO`, `INFLUENCES`, `ENABLES` |

---

## Quick Start

### 1. Install dependencies

```bash
cd utilities/graph_ingestion
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your OpenAI API key and (optionally) Neo4j credentials
```

### 3. Ingest a document

```bash
# Single file — writes Cypher to ./output/
python main.py ingest my_document.pptx

# Single file + upload to Neo4j
python main.py ingest my_document.xlsx --upload

# Batch — entire directory
python main.py ingest-dir ./documents/ --recursive

# Skip augmentation check (treat all nodes as new)
python main.py ingest my_document.pdf --force-new

# See Cypher output in the terminal
python main.py ingest my_document.md --cypher-preview
```

### 4. Check Neo4j connection

```bash
python main.py db-status
```

### 5. Upload an existing Cypher file

```bash
python main.py upload-cypher output/my_document_20260224_120000.cypher
```

### 6. List supported formats

```bash
python main.py list-formats
```

---

## Supported File Formats

| Format | Extensions |
|---|---|
| PowerPoint | `.pptx`, `.ppt` |
| Word Document | `.docx`, `.doc` |
| Excel / CSV | `.xlsx`, `.xls`, `.csv` |
| JSON / JSONL | `.json`, `.jsonl`, `.ndjson` |
| Markdown | `.md`, `.markdown`, `.mdx` |
| PDF | `.pdf` |
| Plain text | `.txt`, `.xml`, `.html`, `.htm`, `.yaml`, `.yml`, `.toml`, `.ini`, `.cfg`, `.log`, `.rst` |

---

## Augmentation Logic

When Neo4j is configured, before writing any new node the agent:

1. Fetches all existing nodes from the DB
2. Computes name similarity (Levenshtein ratio) for each new node
3. For ambiguous matches (55–80% similarity), calls the LLM to decide:

| Decision | Meaning |
|---|---|
| `SKIP` | Exact duplicate — discard |
| `MERGE` | Same concept — update existing node's properties |
| `LINK` | Related but distinct — create new node + `SIMILAR_TO` edge |
| `CREATE_NEW` | Genuinely new — insert without linking |

---

## Output Files

All `.cypher` files are written to `./output/` with timestamped filenames:

```
output/
  my_presentation_20260224_120000.cypher    ← full ontology (new mode)
  report_20260224_130000.cypher             ← augmentation diff (augment mode)
```

Cypher files use `MERGE` semantics — they are **idempotent** and safe to re-run.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | *(required)* | OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o` | OpenAI model |
| `OPENAI_MAX_TOKENS` | `4096` | Max LLM response tokens |
| `OPENAI_TEMPERATURE` | `0.0` | LLM temperature |
| `NEO4J_URI` | `bolt://localhost:7687` | Neo4j bolt URI |
| `NEO4J_USER` | `neo4j` | Neo4j username |
| `NEO4J_PASSWORD` | *(optional)* | Neo4j password — omit for offline mode |
| `NEO4J_DATABASE` | `neo4j` | Neo4j database name |
| `OUTPUT_DIR` | `./output` | Directory for generated Cypher files |

---

## Using as a Library (Other Agents)

Other AI agents in this project can import the pipeline directly:

```python
from utilities.graph_ingestion.agent.pipeline import IngestionPipeline
from pathlib import Path

with IngestionPipeline() as pipeline:
    result = pipeline.ingest(Path("context_document.pptx"), upload=True)
    
    if result.success:
        graph = result.graph          # OntologyGraph — nodes + relationships
        plan  = result.augmentation_plan  # AugmentationPlan — what changed
        print(f"Added {len(graph.nodes)} nodes to ontology")
```

The ontologies stored in Neo4j then serve as shared context for all other agents querying the graph.
