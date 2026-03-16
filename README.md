# 🧠 The REAL AI Project

> **R**eal-world **E**nterprises with **A**gentic AI and **L**angGraph — a portfolio of production-grade agentic AI systems built on Google Cloud Platform.

A growing collection of **enterprise-grade agentic AI applications** that demonstrate how multi-agent LangGraph pipelines, knowledge graph engineering, real-time stream processing, and GCP-native data infrastructure combine to solve real-world problems — including the challenge of **governing AI agents themselves**.

---

## 🏗️ Projects

### `Pilot/` — Agentic AI Goal Drift Risk Platform *(New — Active)*

A **real-time risk governance platform** that monitors the CC Transaction Monitor agentic system for **Goal Drift** — the pathological revision and oscillation of agent investigation goals. Deployed as a new GCP project (`realai-goaldrift-pilot`).

> "Who watches the watchmen?" — this pilot answers that for agentic AI.

#### What it does
- Instruments `cc_txn_monitor`'s Risk Scorer with a **Gemini Flash Goal Planner** that evaluates whether the agent's current investigation goal should be revised at each transaction
- Emits structured **ATS (Agent Telemetry Stream) events** to Cloud Pub/Sub whenever a goal revision occurs
- An **Apache Beam / Dataflow streaming pipeline** ingests these events and detects Goal Drift using:
  - **FSM-based oscillation patterns** (flip-flop, high-velocity, confidence decay)
  - **Sliding window count aggregation** (≥ 4 revisions in 60 seconds)
  - **Gemini Flash slow-path scorer** for HIGH-severity incidents (< 5% of all events)
- A **4-level containment ladder** (Monitor → Freeze → Manual Review → Quarantine) fires containment signals back to the monitored agent via Pub/Sub
- A **FastAPI audit API** (Cloud Run) exposes incident data, containment controls, and daily CSV reports
- A **React SPA portal** (Vite + TypeScript) provides a real-time Human Oversight Dashboard with incident review, goal revision traces, and manual containment controls

#### Key capabilities

| Capability | Detail |
|---|---|
| Goal Drift detection | 3 FSM oscillation patterns + sliding window count threshold |
| LLM governance | Gemini Flash scores HIGH-severity incidents; low-cost (< 5% call rate) |
| Containment | 4-level graded ladder; Pub/Sub callback to monitored agent in < 1s |
| Audit trail | Immutable WORM storage (Cloud Storage, 7-yr retention) + Spanner hot-path |
| Human oversight portal | React SPA: dashboard, incident trace, L2/L3 approval, manual override |
| Daily reports | Cloud Scheduler → Cloud Run job → CSV + JSON → WORM bucket |
| Toggle | `GOAL_PLANNER_ALL_TRANSACTIONS=false` (HIGH/CRITICAL only) or `true` (all) |

#### GCP project: `realai-goaldrift-pilot`

| Resource | Name |
|---|---|
| Pub/Sub topics | `agentic-ats`, `containment-signals` |
| Pub/Sub subscriptions | `agentic-ats-sub`, `containment-signals-sub` |
| Spanner instance | `pilot-instance` |
| Spanner database | `risk-platform-db` |
| Spanner tables | `drift_incidents`, `containment_log`, `goal_revision_events` |
| Cloud Run | `risk-platform-api` |
| Cloud Storage | `realai-pilot-audit-worm` (WORM), `realai-pilot-dataflow`, `realai-pilot-portal` |
| Dataflow job | `goal-drift-detector` (streaming) |
| Artifact Registry | `pilot-registry` |

#### Tech stack
```
Apache Beam / Dataflow (streaming pipeline)
Gemini Flash / Vertex AI (Goal Planner + LLM severity scorer)
Cloud Pub/Sub (ATS event bus + containment signals)
Cloud Spanner (hot-path audit tables)
Cloud Storage WORM (7-year immutable audit)
FastAPI + Cloud Run (audit API)
React + Vite + TypeScript (Human Oversight Portal)
Cloud Scheduler (daily reporting)
```

#### Quick start (local testing — no GCP needed)
```bash
# API (mock mode — no Spanner needed)
cd Pilot/risk_platform/api
pip install -r requirements.txt
uvicorn main:app --reload --port 8080
# → http://localhost:8080/docs

# Portal
cd Pilot/risk_platform/portal
npm install && npm run dev
# → http://localhost:5173

# Unit tests
cd Pilot && pytest tests/ -v
```

---

### `cc_txn_monitor/` — Credit Card Transaction Monitor *(Active)*

A **multi-agent AI system** for real-time credit card transaction anomaly detection, built with **LangGraph + Gemini Flash** and deployed on **Google Cloud Platform**.

#### What it does
- Ingests transaction events via a **FastAPI** endpoint
- Routes each transaction through a **5-agent LangGraph pipeline** (Supervisor → Risk Scorer → Pattern Detector → Explainer → Alert Agent)
- Uses **BigQuery** (velocity & amount analysis), **Cloud Spanner** (card status), and **Neo4j AuraDB** (graph-based anomaly patterns)
- Generates a **Gemini Flash–powered natural language explanation** for every flagged transaction
- Writes fraud alerts to **Spanner** and publishes to **Pub/Sub** for downstream consumption
- Detects **24 distinct anomaly types** across 7 categories (amount, velocity, location, time, merchant, behavioural, network)
- Now extended with ATS event emission and Goal Planner for the Risk Governance Pilot

#### Key capabilities

| Capability | Detail |
|---|---|
| Agent pipeline | LangGraph `StateGraph` with conditional routing at risk thresholds (60 / 80 / 90) |
| Anomaly detection | 10 built-in rule patterns + Neo4j graph patterns + Gemini reasoning |
| Synthetic dataset | 1,000 labelled transactions across 24 anomaly types seeded into BigQuery |
| Observability | 20 diagnostic sensors across all agents → Cloud Logging, Cloud Monitoring, Cloud Trace |
| LLM safety | Prompt injection scanning (10 OWASP patterns), hallucination grounding check, BigQuery audit log |
| AI risk governance | Goal Drift instrumentation (ATS emitter + Goal Planner), governance gate invariants, tool failure cascade mitigation |
| Deployment | Cloud Run (containerised), Artifact Registry, Cloud Build CI |

#### Quick start

```bash
cd cc_txn_monitor/app
pip install -r requirements.txt
gcloud auth application-default login
python3 scripts/seed_transactions.py      # seed 2,000 baseline transactions
python3 scripts/seed_synthetic_1000.py    # seed 1,000 labelled anomaly transactions
uvicorn app.main:app --reload --port 8080
```

---

### `utilities/graph_ingestion/` — Document → Neo4j Ontology Graph *(Active)*

Converts documents of any format into rich **Neo4j knowledge graph Cypher files** using an AI ontology agent.

#### Features
- **Multi-format ingestion**: PPTX, DOCX, MD, JSON, TXT, XLSX, PDF, CSV, HTML
- **AI-powered ontology extraction**: Uses GPT-4o to identify concepts, entities, processes, and relationships
- **Rich ontology schema**: 20 node types, 20 relationship types
- **Neo4j augmentation**: Checks existing graph before inserting — merge or skip

#### Quick start

```bash
cd utilities/graph_ingestion
pip install -r requirements.txt
cp .env.example .env   # add OpenAI API key + optional Neo4j credentials
python -m graph_ingestion ingest path/to/document.pptx
```

---

## 🗺️ Overall Architecture

```
                   ┌─────────────────────────────────────────────────────┐
                   │   GCP project: cc-txn-monitor-prod                  │
                   │                                                       │
                   │  Cloud Run: cc-monitor-api (LangGraph pipeline)      │
                   │  ├── Supervisor  →  Risk Scorer + Goal Planner ─────────────┐
                   │  ├── Pattern Detector (Neo4j)                        │       │
                   │  ├── Explainer (Gemini Flash)                        │       │ ATS events
                   │  └── Alert Agent (Spanner + Pub/Sub)                 │       │ (goal.revised)
                   │                                                       │       ▼
                   │  BigQuery · Spanner · Pub/Sub · Vertex AI            │  ┌────────────────────────────────────┐
                   └─────────────────────────────────────────────────────┘  │ GCP project: realai-goaldrift-pilot│
                                            ▲                               │                                    │
                                            │ containment signals            │  Dataflow: goal-drift-detector     │
                                            │ (Pub/Sub callback)             │  ├── NormalizeATSEvent             │
                                            └────────────────────────────── │  ├── GoalDriftFSMDetector (+window) │
                                                                            │  ├── LLMSeverityScorer (Gemini)    │
                                                                            │  └── ContainmentEngine             │
                                                                            │                                    │
                                                                            │  Spanner: drift_incidents          │
                                                                            │  Cloud Storage: WORM audit         │
                                                                            │  Cloud Run: risk-platform-api      │
                                                                            │  React Portal: Human Oversight     │
                                                                            └────────────────────────────────────┘
```

---

## 📊 GCP Projects

| Setting | CC Monitor | Risk Platform Pilot |
|---|---|---|
| Project ID | `cc-txn-monitor-prod` | `realai-goaldrift-pilot` |
| Region | `us-central1` | `us-central1` |
| Primary services | Cloud Run, BigQuery, Spanner, Pub/Sub, Vertex AI | Dataflow, Spanner, Pub/Sub, Cloud Run, Cloud Storage |

---

## 🛣️ Roadmap

### ✅ Completed
- [x] 5-agent LangGraph fraud detection pipeline
- [x] 24-anomaly synthetic dataset (BigQuery)
- [x] 20-sensor observability layer (Cloud Logging/Monitoring/Trace)
- [x] LLM safety: prompt injection scanning, hallucination checks, audit log
- [x] **Goal Drift Risk Platform (Pilot)** — ATS instrumentation, Dataflow pipeline, containment engine, FastAPI API, React portal

### 🔜 Next
- [ ] Streaming ingestion via Dataflow (real-time transaction pipeline)
- [ ] Neo4j AuraDB full graph seeding + GCP Marketplace provisioning
- [ ] AlloyDB integration for card profile history
- [ ] Vertex AI Vector Search for semantic pattern similarity
- [ ] Human-in-the-loop review queue (Cloud Tasks + Firestore)
- [ ] Goal Drift portal: deploy to Cloud Run with custom domain
- [ ] Multi-agent consensus: multiple LLM judges vote on goal revision decisions

---

## 📚 Key Documentation

| Document | Location | Description |
|---|---|---|
| **Pilot README** | `Pilot/README.md` | Goal Drift platform architecture, configuration, containment ladder |
| **Pilot Deploy Guide** | `Pilot/DEPLOY.md` | Step-by-step GCP deployment (6 steps + verification checklist) |
| **Pilot Testing Guide** | `Pilot/TESTING.md` | Unit tests, API mock mode, E2E synthetic stream test |
| CC Monitor README | `cc_txn_monitor/README.md` | API usage, deployment, anomaly pattern reference |
| Observability Guide | `cc_txn_monitor/OBSERVABILITY_GUIDE.md` | Agent sensors, AI risk catalogue, incident runbooks |
| GCP Tech Stack | `cc_txn_monitor/cloud_setup/GCP_TECH_STACK.md` | Full GCP architecture and service rationale |

---

*Built with LangGraph · Gemini Flash · Apache Beam · Google Cloud Platform · Neo4j · FastAPI · React*
