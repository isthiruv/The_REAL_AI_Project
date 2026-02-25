# 🧠 The REAL AI Project

A collection of AI-powered utilities for knowledge engineering and intelligent automation.

---

## 📦 Utilities

### `utilities/graph_ingestion/` — Document → Neo4j Ontology Graph

Converts documents of any format into rich **Neo4j knowledge graph Cypher files** using an AI ontology agent. Designed to give AI agents deep contextual knowledge and intelligence from structured and unstructured sources.

#### ✨ Features
- **Multi-format ingestion**: PPTX, DOCX, MD, JSON, TXT, XLSX, PDF, CSV, HTML
- **AI-powered ontology extraction**: Uses GPT-4o to identify concepts, entities, processes, and their relationships
- **Rich ontology schema**: Typed nodes with labels, properties, aliases, and directional relationships
- **Neo4j augmentation**: Checks existing graph for matching ontologies before inserting — asks user before merging
- **Idempotent Cypher output**: Uses `MERGE` statements — safe to re-run
- **Interactive CLI**: Beautiful terminal UI with progress bars, tables, and confirmation prompts

#### 🚀 Quick Start

```bash
cd utilities/graph_ingestion

# Install dependencies
pip install -r requirements.txt

# Copy and configure environment
cp .env.example .env
# Edit .env with your OpenAI API key and optional Neo4j credentials

# Ingest a file (offline mode — generates .cypher file)
python -m graph_ingestion ingest path/to/document.pptx

# Ingest multiple files with Neo4j augmentation check
python -m graph_ingestion ingest doc1.docx doc2.xlsx \
  --neo4j-uri bolt://localhost:7687 \
  --neo4j-password yourpassword

# Push Cypher directly to Neo4j after confirmation
python -m graph_ingestion ingest report.pdf --push

# View current schema in Neo4j
python -m graph_ingestion schema

# List all ontologies in Neo4j
python -m graph_ingestion list-ontologies
```

#### 📁 Project Structure

```
utilities/graph_ingestion/
├── main.py                  # CLI entry point (Click)
├── config.py                # Settings via pydantic-settings
├── schemas.py               # Pydantic models for ontology graph
├── requirements.txt
├── .env.example
├── parsers/                 # Format-specific document parsers
│   ├── base.py
│   ├── pptx_parser.py
│   ├── docx_parser.py
│   ├── markdown_parser.py
│   ├── json_parser.py
│   ├── txt_parser.py
│   ├── xlsx_parser.py
│   └── pdf_parser.py
├── agent/                   # AI ontology agent
│   ├── prompts.py           # LLM system & user prompts
│   └── ontology_agent.py    # LangChain-based extraction + augmentation
├── neo4j_utils/             # Neo4j connectivity
│   ├── connector.py         # Driver, queries, execution
│   └── cypher_gen.py        # Cypher file generation
├── ui/
│   └── console.py           # Rich terminal UI helpers
└── output/                  # Generated .cypher files (gitignored)
```

#### 🧬 Ontology Schema

**Node Labels**: `Concept`, `Entity`, `Process`, `Technology`, `Organization`, `Person`, `Event`, `Location`, `Product`, `Category`, `Rule`, `Metric`, `DataSource`, `Framework`, `Method`, `Component`, `System`, `Term`, `Principle`, `Goal`

**Relationship Types**: `IS_A`, `PART_OF`, `RELATES_TO`, `USES`, `USED_BY`, `CREATED_BY`, `CREATES`, `DEPENDS_ON`, `INFLUENCES`, `CONTAINS`, `DEFINED_IN`, `IMPLEMENTS`, `EXTENDS`, `ENABLES`, `REQUIRES`, `PRECEDES`, `FOLLOWS`, `SIMILAR_TO`, `OPPOSITE_OF`, `INSTANCE_OF`

---

## 🛣️ Roadmap
- [ ] Vector similarity search for ontology matching (via Neo4j vector index)
- [ ] Multi-agent ontology consensus (multiple LLMs vote on structure)
- [ ] GraphQL export
- [ ] Ontology versioning and diff visualization
