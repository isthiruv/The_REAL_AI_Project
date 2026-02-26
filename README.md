# 🧠 The REAL AI Project

> **R**eal-world **E**nterprises with **A**gentic AI and **L**angGraph — a collection of production-grade AI systems built on Google Cloud Platform.

A growing portfolio of **agentic AI applications** that demonstrate how multi-agent LangGraph pipelines, knowledge graph engineering, and GCP-native data infrastructure can be combined to solve real-world enterprise problems.

---

## 🏗️ Projects

### `cc_txn_monitor/` — Credit Card Transaction Monitor *(Active)*

A **multi-agent AI system** for real-time credit card transaction anomaly detection, built with **LangGraph + Gemini Flash** and deployed on **Google Cloud Platform**.

#### What it does
- Ingests transaction events via a **FastAPI** endpoint
- Routes each transaction through a **5-agent LangGraph pipeline** (Supervisor → Risk Scorer → Pattern Detector → Explainer → Alert Agent)
- Uses **BigQuery** (velocity & amount analysis), **Cloud Spanner** (card status), and **Neo4j AuraDB** (graph-based anomaly patterns)
- Generates a **Gemini Flash–powered natural language explanation** for every flagged transaction
- Writes fraud alerts to **Spanner** and publishes to **Pub/Sub** for downstream consumption
- Detects **24 distinct anomaly types** across 7 categories (amount, velocity, location, time, merchant, behavioural, network), modelled from industry-standard PCI DSS fraud patterns

#### Key capabilities

| Capability | Detail |
|---|---|
| Agent pipeline | LangGraph `StateGraph` with conditional routing at risk thresholds (60 / 80 / 90) |
| Anomaly detection | 10 built-in rule patterns + Neo4j graph patterns + Gemini reasoning |
| Synthetic dataset | 1,000 labelled transactions across 24 anomaly types seeded into BigQuery |
| Observability | 20 diagnostic sensors across all agents → Cloud Logging, Cloud Monitoring, Cloud Trace |
| LLM safety | Prompt injection scanning (10 OWASP patterns), hallucination grounding check, BigQuery audit log |
| AI risk governance | Goal drift detection, governance gate invariants, tool failure cascade mitigation |
| Deployment | Cloud Run (containerised), Artifact Registry, Cloud Build CI |
| Cost profile | Non-prod: **~$400–600/mo** (Spanner 100PU, Cloud Run min=0, GKE Autopilot scale-to-zero) |

#### Tech stack

```
LangGraph + Gemini Flash (Vertex AI)
FastAPI + Cloud Run
BigQuery (transactions + observability)
Cloud Spanner (card status + alerts)
Neo4j AuraDB (graph anomaly patterns)
Cloud Pub/Sub (alert stream)
Cloud Logging / Monitoring / Trace (observability)
```

#### Quick start

```bash
cd cc_txn_monitor/app
pip install -r requirements.txt
gcloud auth application-default login
python3 scripts/seed_transactions.py      # seed 2,000 baseline transactions
python3 scripts/seed_synthetic_1000.py    # seed 1,000 labelled anomaly transactions
uvicorn app.main:app --reload --port 8080
```

#### Project structure

```
cc_txn_monitor/
├── app/
│   ├── agents/
│   │   ├── graph.py            # LangGraph StateGraph — wires all nodes
│   │   ├── supervisor.py       # Triage + pre-screening agent
│   │   ├── risk_scorer.py      # BigQuery + Spanner risk scoring agent
│   │   ├── pattern_detector.py # Neo4j graph pattern matching agent
│   │   ├── explainer.py        # Gemini Flash explanation agent
│   │   └── alert_agent.py      # Spanner write + Pub/Sub publish agent
│   ├── observability/
│   │   ├── sensors.py          # Core hub: emit events, metrics, traces
│   │   ├── invariants.py       # State coherence checker (goal drift, governance)
│   │   └── llm_audit.py        # Injection scan, hallucination check, BQ audit
│   ├── tools/                  # BigQuery, Spanner, Neo4j, Pub/Sub tool wrappers
│   ├── api/                    # FastAPI routes and Pydantic models
│   ├── config.py               # Pydantic-settings configuration
│   ├── state.py                # LangGraph AgentState TypedDict
│   └── main.py                 # FastAPI application entry point
├── scripts/
│   ├── seed_transactions.py        # 2,000 transaction baseline dataset
│   ├── seed_synthetic_1000.py      # 1,000 transactions across 24 anomaly types
│   └── seed_neo4j_patterns.py      # Neo4j AuraDB pattern graph seeding
├── cloud_setup/
│   ├── GCP_TECH_STACK.md           # Full GCP architecture reference
│   ├── NON_PROD_CONFIG.md          # Cost-optimised dev environment config
│   └── cloudbuild.yaml             # Cloud Build CI pipeline
├── kms_data/
│   ├── cc_txn_monitor_anomalies.txt    # Anomaly taxonomy reference
│   └── cc_txn_anomaly_ontology.cypher  # Neo4j graph patterns (Cypher)
├── OBSERVABILITY_GUIDE.md          # Agentic AI observability & risk governance guide
├── Dockerfile
└── README.md
```

---

### `utilities/graph_ingestion/` — Document → Neo4j Ontology Graph *(Active)*

Converts documents of any format into rich **Neo4j knowledge graph Cypher files** using an AI ontology agent. Designed to give AI agents deep contextual knowledge from structured and unstructured sources.

#### Features
- **Multi-format ingestion**: PPTX, DOCX, MD, JSON, TXT, XLSX, PDF, CSV, HTML
- **AI-powered ontology extraction**: Uses GPT-4o to identify concepts, entities, processes, and relationships
- **Rich ontology schema**: 20 node types, 20 relationship types, typed properties
- **Neo4j augmentation**: Checks existing graph before inserting — merge or skip
- **Idempotent Cypher output**: Uses `MERGE` statements — safe to re-run
- **Interactive CLI**: Rich terminal UI with progress bars and confirmation prompts

#### Quick start

```bash
cd utilities/graph_ingestion
pip install -r requirements.txt
cp .env.example .env   # add OpenAI API key + optional Neo4j credentials

python -m graph_ingestion ingest path/to/document.pptx
python -m graph_ingestion ingest report.pdf --push   # push straight to Neo4j
python -m graph_ingestion schema                      # view current schema
```

#### Project structure

```
utilities/graph_ingestion/
├── main.py                  # CLI entry point (Click)
├── config.py                # Settings via pydantic-settings
├── schemas.py               # Pydantic models for ontology graph
├── parsers/                 # Format-specific document parsers (PPTX, DOCX, PDF…)
├── agent/                   # AI ontology agent (LangChain + GPT-4o)
├── neo4j_utils/             # Neo4j driver, Cypher generation
└── ui/                      # Rich terminal UI helpers
```

---

## 🗺️ Architecture Overview

```
                    ┌─────────────────────────────────────────┐
                    │          Google Cloud Platform           │
                    │  project: cc-txn-monitor-prod           │
                    │                                         │
                    │  ┌──────────────────────────────────┐  │
                    │  │   Cloud Run: cc-monitor-api       │  │
                    │  │                                   │  │
                    │  │  FastAPI ──▶ LangGraph Pipeline   │  │
                    │  │              │                    │  │
                    │  │    ┌─────────▼──────────────┐    │  │
                    │  │    │ 5-Agent Monitoring Graph│    │  │
                    │  │    │  Supervisor             │    │  │
                    │  │    │  → Risk Scorer          │    │  │
                    │  │    │  → Pattern Detector     │    │  │
                    │  │    │  → Explainer (Gemini)   │    │  │
                    │  │    │  → Alert Agent          │    │  │
                    │  │    └─────────────────────────┘    │  │
                    │  └──────────────────────────────────┘  │
                    │                                         │
                    │  BigQuery ─── Spanner ─── Pub/Sub      │
                    │  Vertex AI ── Artifact Registry        │
                    │  Cloud Logging / Monitoring / Trace     │
                    └─────────────────────────────────────────┘
                                        │
                    ┌───────────────────┘
                    │ External services
                    │  Neo4j AuraDB (graph patterns)
                    └────────────────────────────────
```

---

## 📊 GCP Project

| Setting | Value |
|---|---|
| Project ID | `cc-txn-monitor-prod` |
| Region | `us-central1` |
| Environment | Development (non-prod, cost-optimised) |
| Monthly budget | $300 USD |
| Cloud Run service | `cc-monitor-api` |
| BigQuery datasets | `transactions`, `audit` |
| Spanner instance | `cc-monitor-instance` |

---

## 🛣️ Roadmap

### CC Transaction Monitor
- [ ] Streaming ingestion via Dataflow + Pub/Sub (real-time pipeline)
- [ ] Neo4j AuraDB provisioning via GCP Marketplace + full graph seeding
- [ ] AlloyDB integration for card profile history
- [ ] Vertex AI Vector Search for semantic pattern similarity
- [ ] Human-in-the-loop review queue (Cloud Tasks + Firestore)
- [ ] Front-end alert dashboard (Cloud Run + React)
- [ ] Model evaluation pipeline: precision/recall on synthetic dataset

### Graph Ingestion
- [ ] Vector similarity search for ontology matching (Neo4j vector index)
- [ ] Multi-agent ontology consensus (multiple LLMs vote on structure)
- [ ] GraphQL export
- [ ] Ontology versioning and diff visualisation

---

## 📚 Key Documentation

| Document | Location | Description |
|---|---|---|
| CC Monitor README | `cc_txn_monitor/README.md` | API usage, deployment, anomaly pattern reference |
| Observability Guide | `cc_txn_monitor/OBSERVABILITY_GUIDE.md` | Agent sensors, AI risk catalogue, incident runbooks |
| GCP Tech Stack | `cc_txn_monitor/cloud_setup/GCP_TECH_STACK.md` | Full GCP architecture and service rationale |
| Non-Prod Config | `cc_txn_monitor/cloud_setup/NON_PROD_CONFIG.md` | Cost-optimised dev environment settings |

---

*Built with LangGraph · Gemini Flash · Google Cloud Platform · Neo4j · FastAPI*
