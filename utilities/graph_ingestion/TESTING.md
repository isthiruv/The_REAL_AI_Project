# Testing Guide — Graph Ingestion Agent

This guide walks you through every level of testing: unit tests (no external services needed), manual CLI smoke tests, and full end-to-end integration tests with a live Neo4j database.

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Environment Setup](#2-environment-setup)
3. [Running the Automated Test Suite](#3-running-the-automated-test-suite)
4. [Manual CLI Smoke Tests](#4-manual-cli-smoke-tests)  
   4a. [List Supported Formats](#4a-list-supported-formats)  
   4b. [Ingest a Plain Text File](#4b-ingest-a-plain-text-file)  
   4c. [Ingest a Markdown File](#4c-ingest-a-markdown-file)  
   4d. [Ingest a JSON File](#4d-ingest-a-json-file)  
   4e. [Ingest a CSV File](#4e-ingest-a-csv-file)  
   4f. [Ingest a PPTX File](#4f-ingest-a-pptx-file)
5. [Neo4j Integration Tests](#5-neo4j-integration-tests)  
   5a. [Start Neo4j Locally](#5a-start-neo4j-locally)  
   5b. [Database Status Check](#5b-database-status-check)  
   5c. [Ingest + Upload to Neo4j](#5c-ingest--upload-to-neo4j)  
   5d. [Augmentation Test (Second Ingest)](#5d-augmentation-test-second-ingest)  
   5e. [Upload a Cypher File Directly](#5e-upload-a-cypher-file-directly)
6. [Batch Ingestion Test](#6-batch-ingestion-test)
7. [Verifying Output in Neo4j Browser](#7-verifying-output-in-neo4j-browser)
8. [Troubleshooting](#8-troubleshooting)

---

## 1. Prerequisites

| Requirement | Version | Check |
|---|---|---|
| Python | 3.9+ | `python3 --version` |
| pip | Any recent | `pip3 --version` |
| OpenAI API Key | Active account with GPT-4o access | [platform.openai.com](https://platform.openai.com) |
| Neo4j | 5.x *(optional for offline tests)* | `neo4j --version` or Docker |

---

## 2. Environment Setup

Run all commands from inside the `graph_ingestion/` directory:

```bash
cd /Users/thiruvengadam/Code/The_REAL_AI_Project/utilities/graph_ingestion
```

### Step 2.1 — Create a Virtual Environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

> **Windows:** use `.venv\Scripts\activate` instead.

### Step 2.2 — Install Dependencies

```bash
pip install -r requirements.txt
```

You should see all packages install without errors. Key ones to verify:

```bash
pip show pydantic langchain-openai neo4j rich click pdfplumber
```

### Step 2.3 — Configure Environment Variables

```bash
cp .env.example .env
```

Open `.env` and fill in your values:

```ini
# REQUIRED — get from https://platform.openai.com/api-keys
OPENAI_API_KEY=sk-proj-...

# OPTIONAL — only needed for Neo4j integration tests
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password_here
NEO4J_DATABASE=neo4j

# Where generated .cypher files are saved
OUTPUT_DIR=./output
```

### Step 2.4 — Verify Configuration Loads

```bash
python3 -c "from config import settings; print('Model:', settings.openai_model); print('OpenAI ready:', settings.has_openai())"
```

Expected output:
```
Model: gpt-4o
OpenAI ready: True
```

---

## 3. Running the Automated Test Suite

The test suite covers **schemas, parsers, cypher generation, and augmentation logic** — all without requiring OpenAI or Neo4j.

### Run All 67 Tests

```bash
python3 -m pytest tests/ -v
```

Expected output (abbreviated):

```
============================= test session starts ==============================
collected 67 items

tests/test_augmentor.py::TestSimilarityHelpers::test_normalise PASSED
tests/test_augmentor.py::TestSimilarityHelpers::test_similarity_exact PASSED
...
tests/test_cypher_generator.py::TestValueToLiteral::test_string PASSED
tests/test_cypher_generator.py::TestGenerateCypher::test_all_section_headers_present PASSED
...
tests/test_parsers.py::TestMarkdownParser::test_sections_by_heading PASSED
...
tests/test_schemas.py::TestOntologyNode::test_default_id_generated PASSED
...
============================== 67 passed in 0.43s ==============================
```

### Run a Specific Test File

```bash
# Only parser tests
python3 -m pytest tests/test_parsers.py -v

# Only cypher generator tests
python3 -m pytest tests/test_cypher_generator.py -v

# Only augmentation logic
python3 -m pytest tests/test_augmentor.py -v

# Only schema validation
python3 -m pytest tests/test_schemas.py -v
```

### Run Tests with Coverage

```bash
pip install pytest-cov
python3 -m pytest tests/ --cov=. --cov-report=term-missing --cov-omit="tests/*,ui/*"
```

### Run Tests by Keyword

```bash
# Only tests with "cypher" in the name
python3 -m pytest tests/ -k "cypher" -v

# Only augmentation matching tests
python3 -m pytest tests/ -k "match" -v
```

---

## 4. Manual CLI Smoke Tests

### First, Check the CLI Loads

```bash
python3 main.py --help
```

Expected:
```
Usage: main.py [OPTIONS] COMMAND [ARGS]...

  Graph Ingestion Agent — ingest documents and build Neo4j ontologies.

Commands:
  db-status      Check Neo4j connectivity and display current ontology...
  ingest         Ingest a single document and produce an ontology Cypher...
  ingest-dir     Ingest all supported documents in a directory.
  list-formats   List all file formats this agent can ingest.
  upload-cypher  Upload an existing .cypher file directly to Neo4j...
```

### 4a. List Supported Formats

```bash
python3 main.py list-formats
```

Expected: a table showing 13+ supported extensions and their parser class names.

---

### 4b. Ingest a Plain Text File

Create a quick sample file:

```bash
cat > /tmp/test_sample.txt << 'EOF'
MACHINE LEARNING FUNDAMENTALS

SUPERVISED LEARNING
Supervised learning uses labelled training data to learn a mapping from inputs to outputs.
Common algorithms include linear regression, decision trees, and neural networks.

UNSUPERVISED LEARNING
Unsupervised learning finds hidden patterns in unlabelled data.
Clustering and dimensionality reduction are key techniques.

REINFORCEMENT LEARNING
An agent learns by interacting with an environment and receiving rewards or penalties.
Deep Q-Networks and Policy Gradient methods are widely used.
EOF
```

Ingest it (offline — generates Cypher file only, no upload):

```bash
python3 main.py ingest /tmp/test_sample.txt
```

Expected:
- Banner and config table print
- Progress through 5 pipeline steps (parse → extract → cypher → write)
- A result panel showing node/relationship counts
- A node/relationship preview table
- A `.cypher` file created in `./output/`

Verify the output file was created:

```bash
ls -la output/
cat output/test_sample_*.cypher | head -60
```

You should see well-formed Cypher with MERGE statements, section headers for each ontology category, and a graph metadata node at the end.

---

### 4c. Ingest a Markdown File

```bash
cat > /tmp/test_ontology.md << 'EOF'
---
title: AI Governance Framework
author: Test User
---

# AI Governance

AI Governance refers to the policies, rules, and processes that guide responsible AI development.

## Core Principles

**Transparency** requires that AI systems be explainable to stakeholders.
**Fairness** ensures AI does not discriminate against protected groups.
**Accountability** assigns responsibility for AI outcomes to specific actors.

## Business Rules

- All AI models must pass a bias audit before deployment.
- High-risk AI systems require human oversight at decision points.
- Data used in training must be documented in a Data Card.

## Key Actions

1. Conduct a risk assessment before any AI project begins.
2. Establish a model registry to track all deployed models.
3. Perform quarterly audits of model performance in production.
EOF
```

```bash
python3 main.py ingest /tmp/test_ontology.md --preview
```

Check that the extracted ontology captures:
- **Taxonomy** nodes: Transparency, Fairness, Accountability, AI Governance
- **Rule** nodes: bias audit, human oversight, Data Card rules
- **Process** nodes: risk assessment, model registry, quarterly audits

---

### 4d. Ingest a JSON File

```bash
cat > /tmp/test_framework.json << 'EOF'
{
  "framework": "NIST AI Risk Management Framework",
  "version": "1.0",
  "core_functions": [
    {
      "name": "GOVERN",
      "description": "Establish AI risk management policies and accountability structures"
    },
    {
      "name": "MAP",
      "description": "Identify and categorise AI risks in context"
    },
    {
      "name": "MEASURE",
      "description": "Analyse and assess AI risks using quantitative methods"
    },
    {
      "name": "MANAGE",
      "description": "Prioritise and act on AI risks through treatments and monitoring"
    }
  ],
  "target_audience": ["AI developers", "Risk managers", "Policy makers"],
  "publication_year": 2023
}
EOF
```

```bash
python3 main.py ingest /tmp/test_framework.json
```

The agent should extract the four functions as **Process** nodes, the framework itself as a **Framework** node, and relationships like `IS_A`, `PART_OF`, `CONTAINS`.

---

### 4e. Ingest a CSV File

```bash
cat > /tmp/test_metrics.csv << 'EOF'
Metric Name,Category,Description,Target,Unit
Model Accuracy,Performance,Proportion of correct predictions,>95%,Percentage
False Positive Rate,Fairness,Rate of incorrect positive predictions for protected groups,<2%,Percentage
Inference Latency,Performance,Time to generate a single prediction,<100ms,Milliseconds
Data Drift Score,Monitoring,Statistical measure of input distribution change,<0.1,Score
Model Coverage,Reliability,Fraction of inputs the model can confidently handle,>90%,Percentage
EOF
```

```bash
python3 main.py ingest /tmp/test_metrics.csv
```

Expect **Metric** nodes for each KPI row, extracted from the CSV headers and content.

---

### 4f. Ingest a PPTX File

If you have an existing PowerPoint file:

```bash
python3 main.py ingest /path/to/your/file.pptx --preview --cypher-preview
```

The `--cypher-preview` flag will print the first 30 lines of the generated Cypher directly in the terminal.

---

## 5. Neo4j Integration Tests

### 5a. Start Neo4j Locally

**Option A — Docker (easiest):**

```bash
docker run \
  --name neo4j-test \
  -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/testpassword123 \
  -d neo4j:5-community
```

Wait ~20 seconds for Neo4j to start, then open: http://localhost:7474

**Option B — Neo4j Desktop:**
Download from https://neo4j.com/download/ and create a local Database.

**Option C — Neo4j AuraDB (cloud free tier):**
Sign up at https://neo4j.com/cloud/platform/aura-graph-database/

### Update `.env` with Neo4j credentials:

```ini
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=testpassword123
NEO4J_DATABASE=neo4j
```

---

### 5b. Database Status Check

```bash
python3 main.py db-status
```

Expected:
```
Connecting to bolt://localhost:7687 …
✓ Connected.

┌─────────────────────────────┐
│  Ontology Database Stats    │
├──────────────┬──────────────┤
│ total_nodes  │ 0            │
│ total_rels   │ 0            │
└──────────────┴──────────────┘
```

If you see `✗ Cannot reach Neo4j`, check that the Docker container is running:
```bash
docker ps | grep neo4j
docker logs neo4j-test | tail -10
```

---

### 5c. Ingest + Upload to Neo4j

```bash
python3 main.py ingest /tmp/test_ontology.md --upload
```

The output should now include a DB upload line in the result panel:
```
DB upload    15 ✓  0 ✗  of 15 statements
```

Verify in Neo4j Browser (http://localhost:7474):
```cypher
MATCH (n) RETURN n LIMIT 50
```

You should see a graph with nodes and relationships from the ingested Markdown file.

---

### 5d. Augmentation Test (Second Ingest)

Now ingest a *related but different* document to test the augmentation logic:

```bash
cat > /tmp/test_ontology_v2.md << 'EOF'
# Responsible AI

Responsible AI is a set of practices ensuring AI systems are ethical and safe.

## Transparency

Transparency in AI means stakeholders can understand how a model makes decisions.
Related to XAI (Explainable AI) techniques.

## New Principle: Robustness

Robustness refers to an AI system's ability to perform reliably under distribution shift.
This is distinct from but related to Fairness.

## New Action: Red Teaming

Red teaming is the practice of adversarially probing an AI system for vulnerabilities.
It should be conducted before any high-risk AI deployment.
EOF
```

```bash
python3 main.py ingest /tmp/test_ontology_v2.md --upload
```

In the augmentation plan table you should see:
- **SKIP** for "Transparency" (already exists, exact match)
- **CREATE** for "Robustness" (new concept)
- **CREATE** for "Red Teaming" (new process node)
- **MERGE** or **LINK** for overlapping concepts

In Neo4j Browser, run:
```cypher
MATCH (n) RETURN n
```
The graph should now have more nodes, with `SIMILAR_TO` edges connecting related new/existing concepts.

---

### 5e. Upload a Cypher File Directly

If you want to re-upload a previously generated file without re-running the AI:

```bash
# Find your most recent cypher file
ls -t output/*.cypher | head -1

# Upload it
python3 main.py upload-cypher output/test_ontology_20260224_120000.cypher
```

Expected:
```
✓ Done. 18 succeeded · 0 failed · 18 total statements.
```

---

## 6. Batch Ingestion Test

Create a small test directory:

```bash
mkdir -p /tmp/batch_test
cp /tmp/test_sample.txt /tmp/batch_test/
cp /tmp/test_ontology.md /tmp/batch_test/
cp /tmp/test_framework.json /tmp/batch_test/
cp /tmp/test_metrics.csv /tmp/batch_test/
```

Ingest all at once (offline — no upload):

```bash
python3 main.py ingest-dir /tmp/batch_test/
```

Or with upload:

```bash
python3 main.py ingest-dir /tmp/batch_test/ --upload
```

Expected: a batch summary table with one row per file, showing status, mode, node count, relationship count, and elapsed time.

---

## 7. Verifying Output in Neo4j Browser

Open **http://localhost:7474** and run these Cypher queries:

### See all nodes by label:
```cypher
MATCH (n) 
RETURN labels(n) AS Labels, count(n) AS Count 
ORDER BY Count DESC
```

### See the full ontology graph (up to 100 nodes):
```cypher
MATCH (n)-[r]->(m) RETURN n, r, m LIMIT 100
```

### Find all taxonomy concepts:
```cypher
MATCH (n:Concept) RETURN n.name, n.description ORDER BY n.name
```

### Find all business rules:
```cypher
MATCH (n:Rule) RETURN n.name, n.description
```

### Find all processes/actions:
```cypher
MATCH (n:Process) RETURN n.name, n.description
```

### Find all relationships of a specific type:
```cypher
MATCH (a)-[r:IS_A]->(b) RETURN a.name, b.name
```

### Check augmentation metadata:
```cypher
MATCH (m:OntologyMeta) RETURN m
```

### Find cross-graph SIMILAR_TO links (from augmentation):
```cypher
MATCH (a)-[:SIMILAR_TO]->(b) RETURN a.name, b.name
```

---

## 8. Troubleshooting

### ❌ `OPENAI_API_KEY is not configured`

- Check `.env` exists in `graph_ingestion/` directory
- Ensure the key starts with `sk-` (or `sk-proj-`)
- Make sure there are no spaces around the `=` sign in `.env`

```bash
python3 -c "import os; os.environ['OPENAI_API_KEY']=''; from config import settings; print(settings.has_openai())"
```

---

### ❌ `ModuleNotFoundError`

You're likely running Python outside the virtual environment, or didn't install dependencies:

```bash
# Re-activate venv
source .venv/bin/activate

# Check pip installed to the right python
which python3
pip show pydantic
```

If running tests and getting import errors, make sure `conftest.py` is adding the root to `sys.path` (it does this automatically).

---

### ❌ `Cannot reach Neo4j`

1. Check Neo4j is running: `docker ps | grep neo4j`
2. Check bolt port: `nc -zv localhost 7687`
3. Check credentials match `.env` values
4. For AuraDB, the URI should start with `neo4j+s://` not `bolt://`

---

### ❌ `Unsupported file type`

Run `python3 main.py list-formats` to see all supported extensions. If you need a new format, see the Developer Guide (`DEVELOPER_GUIDE.md`) for how to add a custom parser.

---

### ❌ LLM returns empty/invalid structured output

This happens rarely with very short or very non-textual documents. Try:

```bash
# Increase max tokens
OPENAI_MAX_TOKENS=8192 python3 main.py ingest myfile.pdf
```

Or split the document into smaller chunks and ingest each separately.

---

### ❌ Cypher upload partially fails

Some Cypher statements may fail if:
- A node ID referenced in a relationship doesn't exist yet (ordering issue)
- The Neo4j user lacks write permissions

Check failed statements in the terminal output (`X ✗ failed`). Re-running the upload is safe — all statements use `MERGE` and are idempotent.
