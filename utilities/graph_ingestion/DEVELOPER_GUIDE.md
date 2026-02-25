# Developer Guide — Graph Ingestion Agent

This guide covers the internal architecture, data flow, how to extend the system, and how other AI agents in this project should consume the ontologies stored in Neo4j.

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Data Flow (Step by Step)](#2-data-flow-step-by-step)
3. [Schema Reference](#3-schema-reference)  
   3a. [OntologyNode](#3a-ontologynode)  
   3b. [OntologyRelationship](#3b-ontologyrelationship)  
   3c. [OntologyGraph](#3c-ontologygraph)  
   3d. [AugmentationPlan](#3d-augmentationplan)  
   3e. [ParsedDocument](#3e-parseddocument)
4. [Ontology Category Reference](#4-ontology-category-reference)
5. [Extending: Adding a New Parser](#5-extending-adding-a-new-parser)
6. [Extending: Adding New Node Labels or Relationship Types](#6-extending-adding-new-node-labels-or-relationship-types)
7. [Extending: Customising the AI Prompt](#7-extending-customising-the-ai-prompt)
8. [Using the Pipeline as a Library](#8-using-the-pipeline-as-a-library)
9. [How Other Agents Should Query the Ontology](#9-how-other-agents-should-query-the-ontology)
10. [Neo4j Cypher File Format](#10-neo4j-cypher-file-format)
11. [Augmentation Logic Details](#11-augmentation-logic-details)
12. [Configuration Reference](#12-configuration-reference)
13. [Design Decisions & Trade-offs](#13-design-decisions--trade-offs)

---

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                      Graph Ingestion Agent                          │
│                                                                     │
│  INPUT FILES                                                        │
│  (.pptx .docx .xlsx .csv .json .jsonl .md .pdf .txt .html …)       │
│       │                                                             │
│       ▼                                                             │
│  ┌──────────────────────────────┐                                   │
│  │       PARSER LAYER           │  parsers/__init__.py              │
│  │   get_parser(filepath)       │  → PptxParser / DocxParser /      │
│  │   → ParsedDocument           │     XlsxParser / JsonParser /     │
│  └──────────────┬───────────────┘     MdParser / TxtParser /       │
│                 │                      PdfParser                    │
│                 ▼                                                   │
│  ┌──────────────────────────────┐                                   │
│  │    AI EXTRACTION AGENT       │  agent/extractor.py               │
│  │  OntologyExtractionAgent     │  → GPT-4o (structured output)     │
│  │  ParsedDocument → OntologyGraph │ → Pydantic-validated response  │
│  └──────────────┬───────────────┘                                   │
│                 │                                                   │
│       ┌─────────┴──────────┐                                        │
│       │                    │                                        │
│       ▼                    ▼                                        │
│  ┌─────────────┐   ┌──────────────────────────┐                    │
│  │  OFFLINE    │   │   AUGMENTATION AGENT     │  agent/augmentor.py│
│  │  (no Neo4j) │   │  AugmentationAgent        │  → fetch existing  │
│  │             │   │  → compare new vs existing│    nodes from DB   │
│  │ Full Cypher │   │  → SKIP/MERGE/LINK/CREATE │  → similarity +    │
│  └──────┬──────┘   │  → AugmentationPlan       │    LLM decision    │
│         │          └──────────┬───────────────┘                    │
│         │                     │                                     │
│         └──────────┬──────────┘                                     │
│                    ▼                                                 │
│  ┌──────────────────────────────┐                                   │
│  │    CYPHER GENERATOR          │  neo4j_utils/cypher_generator.py  │
│  │  generate_cypher()           │  → 6 ontology category sections   │
│  │  generate_augmentation_cypher│  → MERGE semantics (idempotent)   │
│  │  → .cypher file on disk      │  → timestamped output files       │
│  └──────────────┬───────────────┘                                   │
│                 │                                                   │
│       ┌─────────┴──────────┐                                        │
│       ▼                    ▼                                        │
│  ┌─────────────┐   ┌──────────────────┐                            │
│  │ OUTPUT DIR  │   │   NEO4J CLIENT   │  neo4j_utils/client.py     │
│  │ ./output/   │   │  Neo4jClient     │  → bolt driver             │
│  │ *.cypher    │   │  run_cypher_file()│  → MERGE node/rel         │
│  └─────────────┘   └──────────────────┘                            │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 2. Data Flow (Step by Step)

```
Step 1 ─ PARSE
  filepath (Path)
       │
       ▼
  get_parser(filepath)           # parsers/__init__.py — extension→parser map
       │
       ▼
  parser.parse(filepath)         # e.g. MdParser.parse()
       │
       ▼
  ParsedDocument                 # schemas.py
    .filename       str
    .file_type      str          # "md", "pptx", "json", …
    .content        str          # full extracted text (≤28k chars sent to LLM)
    .sections       list[dict]   # [{title, content}, …] — document structure
    .metadata       dict         # file-specific metadata (slide_count, sheet_names, …)
    .word_count     int
    .page_count     int


Step 2 ─ AI EXTRACT
  ParsedDocument
       │
       ▼
  OntologyExtractionAgent.extract(doc)
    → builds SystemMessage + HumanMessage
    → calls ChatOpenAI.with_structured_output(OntologyGraph)
    → LLM returns validated JSON that Pydantic coerces to OntologyGraph
       │
       ▼
  OntologyGraph                  # schemas.py
    .domain         str          # "Machine Learning", "Healthcare", …
    .subdomain      str
    .description    str
    .nodes          list[OntologyNode]
    .relationships  list[OntologyRelationship]
    .source_file    str          # stamped after LLM call
    .ingested_at    str          # ISO-8601 timestamp


Step 3 ─ AUGMENT (if Neo4j is available)
  OntologyGraph + existing Neo4j nodes
       │
       ▼
  AugmentationAgent.plan(graph)
    → fetches all existing nodes via Neo4jClient.fetch_all_nodes()
    → for each new node: compute SequenceMatcher similarity vs all existing names
    → if ambiguous (0.55–0.80): ask LLM for MERGE/LINK/CREATE_NEW/SKIP decision
       │
       ▼
  AugmentationPlan               # schemas.py
    .truly_new_nodes     list[OntologyNode]
    .matched_nodes       list[NodeMatch]   # each has .recommendation
    .new_relationships   list[OntologyRelationship]
    .source_graph        OntologyGraph


Step 4 ─ GENERATE CYPHER
  OntologyGraph / AugmentationPlan
       │
       ▼
  generate_cypher(graph)          # full mode
  generate_augmentation_cypher(plan)  # diff/augment mode
       │
       ▼
  str (Cypher script)
    // Header comment
    // TAXONOMY section     ← Concept, Category, Term, Framework, Principle nodes
    // BUSINESS RULES       ← Rule nodes
    // ACTIONS & PROCESSES  ← Process nodes
    // DATA SOURCES         ← DataSource, Metric nodes
    // INSIGHTS & GOALS     ← Goal nodes
    // ENTITIES             ← remaining nodes
    // RELATIONSHIPS        ← MERGE (a)-[r:TYPE]->(b)
    // GRAPH METADATA       ← OntologyMeta node


Step 5 ─ WRITE FILE
  write_cypher_file(cypher, output_dir, stem)
       │
       ▼
  ./output/{stem}_{YYYYMMDD_HHMMSS}.cypher


Step 6 ─ UPLOAD (optional)
  Neo4jClient.run_cypher_file(cypher_content)
    → splits on ";"
    → runs each statement in a session
    → returns {executed, succeeded, failed}
```

---

## 3. Schema Reference

All schemas live in `schemas.py` and are Pydantic v2 models.

### 3a. OntologyNode

```python
class OntologyNode(BaseModel):
    id: str               # e.g. "node_a3f2b1c0" — unique within this graph
    labels: list[str]     # e.g. ["Concept", "Framework"] — from NODE_LABELS vocab
    name: str             # canonical name — "Machine Learning"
    aliases: list[str]    # ["ML", "Statistical Learning"]
    description: str      # 2-4 sentence explanation
    properties: dict      # domain-specific: {"domain": "AI", "year": 1950}
    source_section: str   # "Slide 3", "## Introduction", "Sheet: KPIs"
```

**Approved `labels` vocabulary** (from `schemas.NODE_LABELS`):
```
Concept, Entity, Process, Technology, Organization, Person, Event,
Location, Product, Category, Rule, Metric, DataSource, Framework,
Method, Component, System, Term, Principle, Goal
```

### 3b. OntologyRelationship

```python
class OntologyRelationship(BaseModel):
    from_id: str          # must match an OntologyNode.id in this graph
    to_id: str            # must match an OntologyNode.id in this graph
    type: str             # from RELATIONSHIP_TYPES vocab
    label: str            # human-readable: "is a subfield of"
    properties: dict      # optional extra properties
```

**Approved `type` vocabulary** (from `schemas.RELATIONSHIP_TYPES`):
```
IS_A, PART_OF, RELATES_TO, USES, USED_BY, CREATED_BY, CREATES,
DEPENDS_ON, INFLUENCES, CONTAINS, DEFINED_IN, IMPLEMENTS, EXTENDS,
ENABLES, REQUIRES, PRECEDES, FOLLOWS, SIMILAR_TO, OPPOSITE_OF, INSTANCE_OF
```

### 3c. OntologyGraph

```python
class OntologyGraph(BaseModel):
    domain: str                          # "Healthcare", "Finance", …
    subdomain: str                       # optional more specific area
    description: str                     # 2-3 sentence summary
    nodes: list[OntologyNode]
    relationships: list[OntologyRelationship]
    source_file: str                     # set by pipeline, not LLM
    ingested_at: str                     # ISO-8601, set by pipeline
```

### 3d. AugmentationPlan

```python
class AugmentationPlan(BaseModel):
    truly_new_nodes: list[OntologyNode]
    matched_nodes: list[NodeMatch]       # each has a .recommendation
    new_relationships: list[OntologyRelationship]
    source_graph: OntologyGraph

class NodeMatch(BaseModel):
    new_node: OntologyNode
    existing_node_id: str
    existing_node_name: str
    existing_labels: list[str]
    existing_description: str
    similarity_reason: str
    recommendation: str    # "MERGE" | "LINK" | "SKIP" | "CREATE_NEW"
```

### 3e. ParsedDocument

```python
class ParsedDocument(BaseModel):
    filename: str
    file_type: str          # "pptx", "md", "json", …
    content: str            # full text content
    metadata: dict          # parser-specific (slide_count, etc.)
    sections: list[dict]    # [{"title": "...", "content": "..."}, …]
    word_count: int
    page_count: int
```

---

## 4. Ontology Category Reference

The LLM is instructed to produce nodes covering all six categories. The Cypher generator assigns each node to a section based on its label:

| Section | Labels | Relationship types emphasised |
|---|---|---|
| **Taxonomy** | `Concept`, `Category`, `Term`, `Framework`, `Principle` | `IS_A`, `PART_OF`, `INSTANCE_OF` |
| **Business Rules** | `Rule` | `REQUIRES`, `ENABLES`, `DEPENDS_ON` |
| **Actions** | `Process` | `PRECEDES`, `FOLLOWS`, `USES`, `CREATES` |
| **Data** | `DataSource`, `Metric` | `DEFINED_IN`, `USED_BY`, `CONTAINS` |
| **Insights** | `Goal` | `RELATES_TO`, `INFLUENCES`, `ENABLES` |
| **Entities** | Everything else | All relationship types |

> **Logic** is encoded implicitly via INFLUENCES, DEPENDS_ON, ENABLES relationships — it does not get a separate section but is woven through all categories.

---

## 5. Extending: Adding a New Parser

1. Create `parsers/my_format_parser.py`:

```python
from __future__ import annotations
from pathlib import Path
from parsers.base import BaseParser
from schemas import ParsedDocument

class MyFormatParser(BaseParser):

    @property
    def supported_extensions(self) -> list[str]:
        return [".myext", ".myfmt"]

    def parse(self, filepath: Path) -> ParsedDocument:
        # Read and transform the file
        content = filepath.read_text(encoding="utf-8")
        sections = [{"title": "Main", "content": content}]
        metadata = {"custom_key": "custom_value"}

        return self._make_doc(
            filepath, content, sections, metadata,
            page_count=1
        )
```

2. Register it in `parsers/__init__.py`:

```python
from parsers.my_format_parser import MyFormatParser

_ALL_PARSERS: list[BaseParser] = [
    PptxParser(),
    DocxParser(),
    # ... existing parsers ...
    MyFormatParser(),   # ← add here
]
```

That's it. The factory and CLI will automatically discover it.

3. Add tests in `tests/test_parsers.py`:

```python
class TestMyFormatParser:
    def test_basic(self, tmp_path):
        from parsers.my_format_parser import MyFormatParser
        f = tmp_path / "file.myext"
        f.write_text("content here")
        doc = MyFormatParser().parse(f)
        assert "content here" in doc.content
```

---

## 6. Extending: Adding New Node Labels or Relationship Types

Edit `schemas.py`:

```python
NODE_LABELS: list[str] = [
    # ... existing labels ...
    "Hypothesis",        # ← new
    "Regulation",        # ← new
    "Dataset",           # ← new
]

RELATIONSHIP_TYPES: list[str] = [
    # ... existing types ...
    "VALIDATED_BY",      # ← new
    "REGULATED_BY",      # ← new
    "DERIVED_FROM",      # ← new
]
```

The LLM prompt automatically includes the updated vocabulary (the field descriptions reference `NODE_LABELS` and `RELATIONSHIP_TYPES` directly), and the Cypher generator handles any valid label string.

If you add a new structural category (e.g., "Hypotheses"), also update the `emit_section` block in `neo4j_utils/cypher_generator.py`:

```python
hypothesis_nodes = [n for n in graph.nodes if has_label(n, "Hypothesis")]
emit_section("HYPOTHESES", hypothesis_nodes)
```

---

## 7. Extending: Customising the AI Prompt

The system prompt is in `agent/extractor.py` as `_SYSTEM_PROMPT`. You can:

**Add domain-specific extraction instructions:**
```python
_SYSTEM_PROMPT = """
... existing prompt ...

DOMAIN-SPECIFIC RULES:
- When processing healthcare documents, always extract regulatory bodies as Organization nodes.
- Clinical trial phases should be captured as Process nodes with sequence relationships.
"""
```

**Add few-shot examples** (improves consistency for specialised domains):
```python
def _build_user_prompt(doc: ParsedDocument) -> str:
    example = """
    EXAMPLE OUTPUT FORMAT:
    {
      "domain": "Healthcare",
      "nodes": [{"id": "node_001", "labels": ["Process"], "name": "Clinical Trial Phase I", ...}],
      "relationships": [{"from_id": "node_001", "to_id": "node_002", "type": "PRECEDES"}]
    }
    """
    return f"{example}\n\nNow process this document:\n{doc.content}"
```

**Switch models** (e.g. use o1 for complex technical docs):
```python
# In config.py or via .env
OPENAI_MODEL=o1-preview
OPENAI_MAX_TOKENS=32768
```

---

## 8. Using the Pipeline as a Library

Other agents in this project can import and use the ingestion pipeline directly, without going through the CLI:

```python
from pathlib import Path
from utilities.graph_ingestion.agent.pipeline import IngestionPipeline
from utilities.graph_ingestion.schemas import OntologyGraph, OntologyNode

# ── Basic usage ───────────────────────────────────────────────────────────────
with IngestionPipeline() as pipeline:
    result = pipeline.ingest(Path("my_document.pptx"))

if result.success:
    graph: OntologyGraph = result.graph
    print(f"Domain: {graph.domain}")
    print(f"Nodes: {len(graph.nodes)}")
    for node in graph.nodes:
        print(f"  {node.labels} → {node.name}")

# ── With Neo4j upload ─────────────────────────────────────────────────────────
with IngestionPipeline() as pipeline:
    result = pipeline.ingest(
        Path("business_rules.xlsx"),
        upload=True,       # upload to Neo4j after extraction
        force_new=False,   # check existing ontology for augmentation
    )

# ── Batch directory ───────────────────────────────────────────────────────────
with IngestionPipeline() as pipeline:
    results = pipeline.ingest_directory(
        Path("./documents/"),
        upload=True,
        recursive=True,
    )
    for r in results:
        print(f"{r.source_file}: {r.node_count} nodes, success={r.success}")

# ── Access the augmentation plan ──────────────────────────────────────────────
with IngestionPipeline() as pipeline:
    result = pipeline.ingest(Path("update.md"), upload=True)

if result.augmentation_plan:
    plan = result.augmentation_plan
    print(f"Truly new: {len(plan.truly_new_nodes)}")
    for match in plan.matched_nodes:
        print(f"  {match.new_node.name} → {match.recommendation} → {match.existing_node_name}")
```

### IngestionResult fields

```python
@dataclass
class IngestionResult:
    source_file: str
    success: bool
    mode: str               # "new" | "augment"
    node_count: int
    relationship_count: int
    cypher_file: str        # path to the generated .cypher file
    upload_result: dict     # {"executed": N, "succeeded": N, "failed": N}
    elapsed_seconds: float
    errors: list[str]
    graph: OntologyGraph | None
    augmentation_plan: AugmentationPlan | None
```

---

## 9. How Other Agents Should Query the Ontology

Once documents are ingested and uploaded, other AI agents can use the stored ontology as **shared context** by querying Neo4j directly.

### Setup

```python
from utilities.graph_ingestion.neo4j_utils.client import Neo4jClient
from utilities.graph_ingestion.config import settings

db = Neo4jClient(
    uri=settings.neo4j_uri,
    user=settings.neo4j_user,
    password=settings.neo4j_password,
    database=settings.neo4j_database,
)
```

### Useful Query Patterns

**Get all concepts in a domain:**
```python
nodes = db.run_query("""
    MATCH (n:Concept)
    WHERE n.name IS NOT NULL
    RETURN n.name AS name, n.description AS description
    ORDER BY n.name
""")
```

**Get the full neighbourhood of a concept:**
```python
context = db.run_query("""
    MATCH path = (n {name: $concept_name})-[*1..2]-(m)
    RETURN n, relationships(path), m
    LIMIT 50
""", {"concept_name": "Machine Learning"})
```

**Find all business rules related to a topic:**
```python
rules = db.run_query("""
    MATCH (r:Rule)-[:RELATES_TO|ENABLES|REQUIRES]-(n)
    WHERE toLower(n.name) CONTAINS toLower($topic)
    RETURN r.name AS rule, r.description AS description
""", {"topic": "AI deployment"})
```

**Get shortest path between two concepts:**
```python
path = db.run_query("""
    MATCH (a {name: $from_name}), (b {name: $to_name}),
          p = shortestPath((a)-[*..6]-(b))
    RETURN [node IN nodes(p) | node.name] AS path
""", {"from_name": "Supervised Learning", "to_name": "Neural Network"})
```

**Find all actions/processes an agent should know about:**
```python
actions = db.run_query("""
    MATCH (p:Process)
    OPTIONAL MATCH (p)-[:PRECEDES]->(next:Process)
    RETURN p.name AS action, p.description AS description,
           collect(next.name) AS next_steps
    ORDER BY p.name
""")
```

**Text-search across all nodes:**
```python
results = db.run_query("""
    MATCH (n)
    WHERE n.name IS NOT NULL
      AND toLower(n.description) CONTAINS toLower($keyword)
    RETURN n.name AS name, labels(n) AS labels, n.description AS description
    ORDER BY n.name
    LIMIT 20
""", {"keyword": "fairness"})
```

### Closing the Connection

Always close the client when done:
```python
db.close()
```

Or use it as a context manager (add `__enter__`/`__exit__` if needed) or with `try/finally`.

---

## 10. Neo4j Cypher File Format

Generated `.cypher` files follow this structure:

```cypher
// ================================================================
// Ontology Cypher — Auto-generated by Graph Ingestion Agent
// Domain    : Machine Learning
// Subdomain : Supervised Learning
// Source    : lecture_notes.md
// Generated : 2026-02-24T12:00:00+00:00
// ================================================================

// ===================================================
// ── TAXONOMY — Concepts, Categories, Frameworks …
// ===================================================
MERGE (n:Concept {id: 'node_a3f2b1'})
ON CREATE SET n.name = 'Machine Learning', n.description = '…', n.created_at = '2026-02-24T12:00:00+00:00'
ON MATCH  SET n.name = 'Machine Learning', n.description = '…', n.updated_at = '2026-02-24T12:00:00+00:00';

// ===================================================
// ── BUSINESS RULES
// ===================================================
MERGE (n:Rule {id: 'node_b1c2d3'})
ON CREATE SET n.name = 'Bias Audit Required', …;

// ===================================================
// ── RELATIONSHIPS
// ===================================================
MATCH (a {id: 'node_a3f2b1'})
MATCH (b {id: 'node_x9y8z7'})
MERGE (a)-[r:IS_A]->(b);

// ===================================================
// ── GRAPH METADATA
// ===================================================
MERGE (meta:OntologyMeta {source_file: 'lecture_notes.md'})
SET meta.domain = 'Machine Learning', meta.node_count = 28, …;
```

**Key properties:**
- All statements are terminated with `;`
- All string values are single-quoted with `'` escaped as `\'`
- All `MERGE` semantics — re-running is safe and idempotent
- `ON CREATE SET` stamps `created_at`, `ON MATCH SET` stamps `updated_at`

---

## 11. Augmentation Logic Details

```
For each new node extracted from a document:

  1. Compute similarity against ALL existing DB nodes
     using difflib.SequenceMatcher on normalised names
     (lowercase, remove hyphens/underscores)

  2. Check aliases: if new node's name ≈ any existing alias → +0.15 boost

  3. Apply thresholds:

     similarity ≥ 0.92  → SKIP     (exact/near-exact duplicate)
     similarity ≥ 0.80  → MERGE    (same concept, update properties)
     0.55–0.80          → LLM call → MERGE | LINK | CREATE_NEW | SKIP
     similarity < 0.55  → CREATE_NEW (unambiguously new)

  4. LLM disambiguation prompt:
     Provides both node names, labels, descriptions, and similarity score.
     LLM responds with ONLY the action word.
     Fallback to rules if LLM fails.

  5. Generate Cypher accordingly:
     SKIP       → comment in output file only
     MERGE      → MATCH existing, SET updated_at + augmented_from
     LINK       → MERGE existing update + CREATE new node + SIMILAR_TO edge
     CREATE_NEW → standard MERGE (n:Label {id: …}) ON CREATE SET …
```

---

## 12. Configuration Reference

All configuration is in `config.py` using `pydantic-settings`. Values can be set in `.env` or as environment variables.

| Variable | Type | Default | Description |
|---|---|---|---|
| `OPENAI_API_KEY` | `str` | `""` | OpenAI API key — required for AI extraction |
| `OPENAI_MODEL` | `str` | `"gpt-4o"` | OpenAI model name |
| `OPENAI_MAX_TOKENS` | `int` | `4096` | Maximum tokens in LLM response |
| `OPENAI_TEMPERATURE` | `float` | `0.0` | LLM temperature (0 = deterministic) |
| `NEO4J_URI` | `str` | `"bolt://localhost:7687"` | Neo4j bolt/neo4j URI |
| `NEO4J_USER` | `str` | `"neo4j"` | Neo4j username |
| `NEO4J_PASSWORD` | `str` | `""` | Neo4j password — empty = offline mode |
| `NEO4J_DATABASE` | `str` | `"neo4j"` | Database name |
| `OUTPUT_DIR` | `str` | `"./output"` | Directory for generated Cypher files |

**Checking config programmatically:**
```python
from config import settings
print(settings.has_openai())   # True/False
print(settings.has_neo4j())    # True/False
print(settings.output_path)    # Path object, directory created if needed
```

---

## 13. Design Decisions & Trade-offs

### Why Pydantic structured output instead of free-form JSON parsing?

Pydantic + LangChain's `with_structured_output()` enforces the schema at the LLM call level. The LLM receives the Pydantic model's JSON Schema and must return valid, type-coerced output. This eliminates an entire class of bugs from malformed JSON or missing fields.

### Why MERGE instead of CREATE in generated Cypher?

`MERGE` makes every Cypher file idempotent — you can re-run it against the same database without creating duplicates. This is critical for the augmentation workflow where the same concept may appear in multiple documents.

### Why split statements with `;` rather than one transaction?

Running all statements in one transaction would roll back everything on a single failure. Splitting by `;` allows partial success — if 2 out of 50 statements fail, the other 48 still apply successfully. The failed ones are logged.

### Why difflib.SequenceMatcher for similarity instead of embeddings?

- **No extra API calls** for every node during augmentation
- **Fast** — runs in milliseconds even for large ontologies
- **Deterministic** — same input always gives same score
- **Good enough** for name matching (the specific use case here)

For semantic similarity (e.g., "Car" vs "Automobile"), the LLM disambiguation layer handles these cases when similarity is in the ambiguous range.

### Why offline mode?

Many workflows don't have a running Neo4j instance available at ingestion time. Offline mode lets teams:
1. Run ingestion in CI/CD pipelines
2. Store Cypher files in version control for review
3. Upload to Neo4j separately (possibly to multiple environments)

### Why 28,000 character content limit sent to LLM?

GPT-4o has a context window of ~128k tokens. 28k characters ≈ ~7k tokens of document content, leaving ample room for the system prompt, structured output schema, and the response. For longer documents, increase `OPENAI_MAX_TOKENS` and the content limit in `extractor.py` (`max_content_chars`).
