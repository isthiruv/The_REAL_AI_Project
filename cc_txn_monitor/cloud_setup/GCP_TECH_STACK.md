# GCP Tech Stack — Credit Card Transaction Monitoring AI Platform

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         GOOGLE CLOUD PLATFORM                               │
│                                                                             │
│  ┌──────────────┐     ┌──────────────────────────────────────────────────┐ │
│  │  DATA LAYER  │     │              AI AGENT LAYER                      │ │
│  │              │     │                                                  │ │
│  │ BigQuery     │────▶│  LangGraph Multi-Agent Orchestrator              │ │
│  │ (transactions│     │  ┌─────────────┐  ┌─────────────┐               │ │
│  │  synthetic)  │     │  │ Risk Scorer │  │ Pattern     │               │ │
│  │              │     │  │ Agent       │  │ Detector    │               │ │
│  │ Cloud Spanner│     │  └──────┬──────┘  └──────┬──────┘               │ │
│  │ (real-time   │     │         │                 │                      │ │
│  │  state)      │     │  ┌──────▼─────────────────▼──────┐              │ │
│  │              │     │  │      Supervisor / Router       │              │ │
│  │ Pub/Sub      │────▶│  │      Agent                     │              │ │
│  │ (stream)     │     │  └──────┬─────────────────────────┘              │ │
│  └──────────────┘     │         │                                        │ │
│                        │  ┌──────▼──────┐  ┌────────────┐               │ │
│  ┌──────────────┐      │  │  Explainer  │  │  Alert     │               │ │
│  │  KNOWLEDGE   │      │  │  Agent      │  │  Agent     │               │ │
│  │  LAYER       │      │  └─────────────┘  └────────────┘               │ │
│  │              │      └──────────────────────────────────────────────── │ │
│  │ Neo4j AuraDB │◀──── Ontology (taxonomy, rules,                        │ │
│  │ (Graph DB)   │      actions, insights)                                │ │
│  │              │                                                        │ │
│  │ Vertex AI    │◀──── RAG retrieval for specialist                      │ │
│  │ Vector Search│      knowledge & past cases                            │ │
│  │              │                                                        │ │
│  │ AlloyDB +    │◀──── Embedding store for transactions                  │ │
│  │ pgvector     │                                                        │ │
│  └──────────────┘                                                        │ │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                      APPLICATION LAYER                               │  │
│  │  Cloud Run (FastAPI)  ──▶  API Gateway  ──▶  Cloud Armor (WAF)      │  │
│  │  GKE Autopilot (Agents)    Cloud Load Balancer                       │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                    OBSERVABILITY & MLOPS                             │  │
│  │  Cloud Monitoring  ·  Cloud Logging  ·  Vertex AI Model Monitoring   │  │
│  │  Cloud Trace  ·  Error Reporting  ·  LangSmith (Agent tracing)       │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Complete Tech Stack

| Layer | Service | Purpose | GCP Product |
|---|---|---|---|
| **Transaction Data** | Synthetic CC transactions | Primary analytical store | BigQuery |
| **Real-time State** | Account/card status | Low-latency reads | Cloud Spanner |
| **Event Streaming** | Transaction feed | Real-time agent triggers | Cloud Pub/Sub |
| **Stream Processing** | Enrichment pipeline | Dataflow (Apache Beam) | Cloud Dataflow |
| **Graph DB** | Ontology store | Neo4j AuraDB (GCP Marketplace) | Marketplace |
| **Vector DB** | RAG & embeddings | Specialist knowledge retrieval | Vertex AI Vector Search |
| **Relational+Vector** | Transaction embeddings | pgvector similarity search | AlloyDB for PostgreSQL |
| **LLM** | Gemini 1.5 Pro/Flash | Agent reasoning + embeddings | Vertex AI |
| **Agent Framework** | Multi-agent orchestration | LangGraph + LangChain | Self-hosted on GKE |
| **Python App** | FastAPI REST API | Agent API + UI backend | Cloud Run |
| **Agent Runtime** | Long-running agents | GKE Autopilot | GKE |
| **Object Storage** | Documents, Cypher files | GCS | Cloud Storage |
| **Secrets** | API keys, passwords | Secret Manager | Secret Manager |
| **Identity** | Service accounts | Workload Identity | IAM |
| **Networking** | Private VPC | Service isolation | VPC + Private Service Connect |
| **WAF / DDoS** | API protection | Cloud Armor | Cloud Armor |
| **CI/CD** | Deployment pipeline | Cloud Build + Artifact Registry | Cloud Build |
| **Monitoring** | Metrics + alerts | Cloud Monitoring | Cloud Monitoring |
| **Agent Tracing** | LLM call tracing | LangSmith | External SaaS |
| **Dashboard** | Risk UI | Looker Studio or custom React | Cloud Run |

---

## GCP Services — Detail

### 1. BigQuery — Transaction Data Store
- Holds millions of synthetic credit card transactions
- Partitioned by `transaction_date`, clustered by `merchant_category`, `card_id`
- Connected to agents via BigQuery Python client
- Supports SQL analytics for batch risk scoring

### 2. Cloud Spanner — Real-time State
- Card status, account freezes, alert history
- Global distribution, strong consistency
- Agents write alert outcomes here

### 3. Cloud Pub/Sub — Event Stream
- Each transaction publishes to topic `transactions-raw`
- Agents subscribe via `transactions-monitoring-sub`
- Dead-letter topic for failed processing

### 4. Cloud Dataflow — Enrichment
- Apache Beam pipeline enriches raw transactions with:
  - Merchant category lookup
  - Historical velocity calculations
  - Geographic anomaly flags
- Publishes enriched events to `transactions-enriched` topic

### 5. Neo4j AuraDB — Ontology Graph
- Hosted via GCP Marketplace (managed Neo4j)
- Stores ontologies produced by the Graph Ingestion Agent:
  - Taxonomy: transaction types, risk categories
  - Business Rules: regulatory thresholds, fraud patterns
  - Actions: investigation workflows
  - Logic: causal risk chains
  - Insights: historical fraud patterns
- Agents query via Bolt protocol within private VPC

### 6. Vertex AI Vector Search — RAG Knowledge Base
- Indexes embeddings of specialist knowledge documents
- Past fraud case reports, investigation notes
- Regulatory guidance documents
- Agents retrieve top-K relevant context at inference time

### 7. AlloyDB + pgvector — Transaction Embeddings
- Stores vector embeddings of recent transactions
- Enables similarity search: "find transactions similar to this suspicious one"
- Used by Pattern Detector Agent

### 8. Vertex AI — LLM & Embeddings
- **Gemini 1.5 Pro**: Agent reasoning, explanation generation
- **Gemini 1.5 Flash**: High-throughput risk scoring
- **text-embedding-004**: Generating document and transaction embeddings
- Accessed via Vertex AI SDK within the VPC

---

## AI Agent Architecture

### Agent Roles (LangGraph StateGraph)

```
┌─────────────────────────────────────────────────────┐
│              LangGraph State Machine                 │
│                                                      │
│  START                                               │
│    │                                                 │
│    ▼                                                 │
│  [Supervisor Agent]                                  │
│  - Routes each transaction to appropriate agents     │
│  - Decides escalation level (LOW/MED/HIGH/CRITICAL)  │
│    │                                                 │
│    ├──▶ [Risk Scorer Agent]                          │
│    │    Tools: BigQuery (velocity), Spanner (status) │
│    │    Knowledge: Rules from Neo4j ontology         │
│    │    Output: risk_score (0-100), risk_factors     │
│    │                                                 │
│    ├──▶ [Pattern Detector Agent]                     │
│    │    Tools: AlloyDB pgvector (similar txns)       │
│    │    Knowledge: Historical patterns from RAG      │
│    │    Output: pattern_matches, anomaly_flags       │
│    │                                                 │
│    ├──▶ [Explainer Agent]   (if score > 60)          │
│    │    Tools: Neo4j (rule lookup), RAG (cases)      │
│    │    Output: human-readable explanation           │
│    │                                                 │
│    └──▶ [Alert Agent]       (if score > 80)          │
│         Tools: Spanner (write alert), Pub/Sub        │
│         Output: alert record, notification           │
│                                                      │
│  END → Result persisted to Spanner                   │
└─────────────────────────────────────────────────────┘
```

### Agent Tools (LangChain Tool definitions)
- `query_transaction_history` → BigQuery
- `get_card_status` → Cloud Spanner
- `search_ontology` → Neo4j Bolt
- `retrieve_specialist_knowledge` → Vertex AI Vector Search
- `find_similar_transactions` → AlloyDB pgvector
- `write_alert` → Cloud Spanner
- `publish_notification` → Cloud Pub/Sub

---

## Setup Instructions

### Prerequisites on your local machine

```bash
# Install required tools
brew install google-cloud-sdk terraform kubectl helm

# Authenticate
gcloud auth login
gcloud auth application-default login
```

---

### Phase 1 — GCP Project Bootstrap

```bash
# 1. Create a new GCP project
gcloud projects create cc-txn-monitor-prod \
  --name="CC Transaction Monitor" \
  --organization=YOUR_ORG_ID

# 2. Set it as default
gcloud config set project cc-txn-monitor-prod

# 3. Link billing account
gcloud beta billing projects link cc-txn-monitor-prod \
  --billing-account=YOUR_BILLING_ACCOUNT_ID

# 4. Enable all required APIs
gcloud services enable \
  bigquery.googleapis.com \
  spanner.googleapis.com \
  pubsub.googleapis.com \
  dataflow.googleapis.com \
  container.googleapis.com \
  run.googleapis.com \
  aiplatform.googleapis.com \
  alloydb.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com \
  cloudtrace.googleapis.com \
  monitoring.googleapis.com \
  logging.googleapis.com \
  vpcaccess.googleapis.com \
  servicenetworking.googleapis.com \
  compute.googleapis.com

echo "✓ APIs enabled"
```

---

### Phase 2 — Networking (VPC)

```bash
# 1. Create VPC
gcloud compute networks create cc-monitor-vpc \
  --subnet-mode=custom \
  --bgp-routing-mode=regional

# 2. Create subnets
gcloud compute networks subnets create cc-monitor-subnet \
  --network=cc-monitor-vpc \
  --region=us-central1 \
  --range=10.0.0.0/20 \
  --enable-private-ip-google-access

# GKE secondary ranges
gcloud compute networks subnets update cc-monitor-subnet \
  --region=us-central1 \
  --add-secondary-ranges pods=10.4.0.0/14,services=10.0.32.0/20

# 3. Cloud NAT (for private nodes to reach internet)
gcloud compute routers create cc-monitor-router \
  --network=cc-monitor-vpc \
  --region=us-central1

gcloud compute routers nats create cc-monitor-nat \
  --router=cc-monitor-router \
  --region=us-central1 \
  --nat-all-subnet-ip-ranges \
  --auto-allocate-nat-external-ips

# 4. Firewall — allow internal
gcloud compute firewall-rules create allow-internal \
  --network=cc-monitor-vpc \
  --allow=tcp,udp,icmp \
  --source-ranges=10.0.0.0/8

echo "✓ VPC ready"
```

---

### Phase 3 — BigQuery (Transaction Data)

```bash
# 1. Create dataset
bq mk \
  --dataset \
  --location=US \
  --description="Credit card transaction monitoring" \
  cc-txn-monitor-prod:transactions

# 2. Create synthetic transactions table
bq mk \
  --table \
  cc-txn-monitor-prod:transactions.synthetic_transactions \
  transaction_id:STRING,\
card_id:STRING,\
account_id:STRING,\
merchant_id:STRING,\
merchant_name:STRING,\
merchant_category:STRING,\
merchant_country:STRING,\
amount:FLOAT,\
currency:STRING,\
transaction_timestamp:TIMESTAMP,\
transaction_type:STRING,\
channel:STRING,\
ip_address:STRING,\
device_fingerprint:STRING,\
is_flagged:BOOLEAN,\
risk_score:FLOAT,\
created_at:TIMESTAMP

# 3. Enable partitioning (for performance & cost)
# Re-create with partition on transaction_timestamp
bq rm -f cc-txn-monitor-prod:transactions.synthetic_transactions

bq mk \
  --table \
  --time_partitioning_field=transaction_timestamp \
  --time_partitioning_type=DAY \
  --clustering_fields=merchant_category,card_id \
  cc-txn-monitor-prod:transactions.synthetic_transactions \
  transaction_id:STRING,card_id:STRING,account_id:STRING,\
merchant_id:STRING,merchant_name:STRING,merchant_category:STRING,\
merchant_country:STRING,amount:FLOAT,currency:STRING,\
transaction_timestamp:TIMESTAMP,transaction_type:STRING,\
channel:STRING,ip_address:STRING,device_fingerprint:STRING,\
is_flagged:BOOLEAN,risk_score:FLOAT,created_at:TIMESTAMP

echo "✓ BigQuery ready"
```

---

### Phase 4 — Cloud Spanner (Real-time State)

```bash
# 1. Create Spanner instance
gcloud spanner instances create cc-monitor-instance \
  --config=regional-us-central1 \
  --description="CC Monitor State" \
  --nodes=1     # scale to 3+ for production

# 2. Create database
gcloud spanner databases create cc-monitor-db \
  --instance=cc-monitor-instance

# 3. Create tables (DDL)
gcloud spanner databases ddl update cc-monitor-db \
  --instance=cc-monitor-instance \
  --ddl='
CREATE TABLE Cards (
  card_id STRING(64) NOT NULL,
  account_id STRING(64) NOT NULL,
  status STRING(20) NOT NULL,
  freeze_reason STRING(500),
  updated_at TIMESTAMP NOT NULL OPTIONS (allow_commit_timestamp=true)
) PRIMARY KEY (card_id);

CREATE TABLE Alerts (
  alert_id STRING(64) NOT NULL,
  transaction_id STRING(64) NOT NULL,
  card_id STRING(64) NOT NULL,
  risk_score FLOAT64 NOT NULL,
  risk_factors JSON,
  explanation STRING(MAX),
  status STRING(20) NOT NULL,
  created_at TIMESTAMP NOT NULL OPTIONS (allow_commit_timestamp=true),
  resolved_at TIMESTAMP
) PRIMARY KEY (alert_id);

CREATE INDEX AlertsByCard ON Alerts(card_id, created_at DESC);
CREATE INDEX AlertsByStatus ON Alerts(status, risk_score DESC);
'

echo "✓ Cloud Spanner ready"
```

---

### Phase 5 — Cloud Pub/Sub (Event Streaming)

```bash
# Topics
gcloud pubsub topics create transactions-raw
gcloud pubsub topics create transactions-enriched
gcloud pubsub topics create alerts-output
gcloud pubsub topics create transactions-deadletter

# Subscriptions
gcloud pubsub subscriptions create transactions-monitoring-sub \
  --topic=transactions-enriched \
  --ack-deadline=60 \
  --dead-letter-topic=transactions-deadletter \
  --max-delivery-attempts=5

gcloud pubsub subscriptions create alerts-notifications-sub \
  --topic=alerts-output \
  --ack-deadline=30

echo "✓ Pub/Sub ready"
```

---

### Phase 6 — AlloyDB + pgvector (Transaction Embeddings)

```bash
# 1. Create AlloyDB cluster
gcloud alloydb clusters create cc-monitor-alloydb \
  --region=us-central1 \
  --network=cc-monitor-vpc \
  --password=CHANGE_ME_STRONG_PASSWORD

# 2. Create primary instance
gcloud alloydb instances create cc-monitor-primary \
  --cluster=cc-monitor-alloydb \
  --region=us-central1 \
  --instance-type=PRIMARY \
  --cpu-count=4

# 3. After provisioning, connect and run SQL
# (get IP from console, connect with psql)
# psql -h ALLOYDB_IP -U postgres -d postgres

# Then run:
# CREATE EXTENSION IF NOT EXISTS vector;
#
# CREATE TABLE transaction_embeddings (
#   transaction_id TEXT PRIMARY KEY,
#   embedding vector(768),
#   amount FLOAT,
#   merchant_category TEXT,
#   transaction_timestamp TIMESTAMPTZ,
#   metadata JSONB
# );
#
# CREATE INDEX ON transaction_embeddings
#   USING ivfflat (embedding vector_cosine_ops)
#   WITH (lists = 100);

echo "✓ AlloyDB provisioned — run SQL schema manually"
```

---

### Phase 7 — Vertex AI Vector Search (RAG)

```bash
# This is done via Python SDK — save as setup_vector_search.py

cat > setup_vector_search.py << 'EOF'
from google.cloud import aiplatform

PROJECT = "cc-txn-monitor-prod"
REGION  = "us-central1"
BUCKET  = "gs://cc-txn-monitor-prod-rag"

aiplatform.init(project=PROJECT, location=REGION)

# Create index (768 dimensions = text-embedding-004)
index = aiplatform.MatchingEngineIndex.create_tree_ah_index(
    display_name="cc-specialist-knowledge",
    dimensions=768,
    approximate_neighbors_count=10,
    distance_measure_type="DOT_PRODUCT_DISTANCE",
    shard_size="SHARD_SIZE_SMALL",
    index_update_method="STREAM_UPDATE",
)
print("Index created:", index.resource_name)

# Create endpoint
endpoint = aiplatform.MatchingEngineIndexEndpoint.create(
    display_name="cc-knowledge-endpoint",
    public_endpoint_enabled=False,  # private
    network=f"projects/{PROJECT}/global/networks/cc-monitor-vpc",
)
print("Endpoint created:", endpoint.resource_name)

# Deploy index to endpoint
endpoint.deploy_index(
    index=index,
    deployed_index_id="cc_knowledge_deployed",
    machine_type="n1-standard-16",
    min_replica_count=1,
    max_replica_count=2,
)
print("✓ Vector Search ready")
EOF

python3 setup_vector_search.py
```

---

### Phase 8 — Neo4j AuraDB (Graph DB)

```bash
# Option A: GCP Marketplace (recommended — managed)
# 1. Go to: console.cloud.google.com/marketplace
# 2. Search "Neo4j AuraDB"
# 3. Subscribe → Create AuraDB Professional instance
# 4. Choose region: us-central1
# 5. Note the bolt URI, username, password
# 6. Enable VPC peering to cc-monitor-vpc

# Option B: Self-hosted Neo4j on GKE
# Add to your GKE deployment (see Phase 9):
# helm repo add neo4j https://helm.neo4j.com/neo4j
# helm install neo4j neo4j/neo4j \
#   --namespace neo4j \
#   --create-namespace \
#   --set neo4j.password="STRONG_PASSWORD" \
#   --set volumes.data.mode=defaultStorageClass

# After setup, run the Graph Ingestion Agent to populate ontologies:
# python3 utilities/graph_ingestion/main.py ingest-dir ./ontology_documents/ --upload

echo "✓ Neo4j setup complete — populate with Graph Ingestion Agent"
```

---

### Phase 9 — GKE Autopilot (Agent Runtime)

```bash
# 1. Create GKE Autopilot cluster
gcloud container clusters create-auto cc-monitor-agents \
  --region=us-central1 \
  --network=cc-monitor-vpc \
  --subnetwork=cc-monitor-subnet \
  --cluster-secondary-range-name=pods \
  --services-secondary-range-name=services \
  --enable-private-nodes \
  --master-ipv4-cidr=172.16.0.0/28 \
  --workload-pool=cc-txn-monitor-prod.svc.id.goog

# 2. Get credentials
gcloud container clusters get-credentials cc-monitor-agents \
  --region=us-central1

# 3. Create namespace
kubectl create namespace cc-agents

# 4. Create Secret Manager secrets
gcloud secrets create OPENAI_API_KEY \
  --data-file=- <<< "sk-proj-YOUR_KEY"

gcloud secrets create NEO4J_PASSWORD \
  --data-file=- <<< "YOUR_NEO4J_PASSWORD"

gcloud secrets create ALLOYDB_PASSWORD \
  --data-file=- <<< "YOUR_ALLOYDB_PASSWORD"

# 5. Create service account with Workload Identity
gcloud iam service-accounts create cc-agent-sa \
  --display-name="CC Monitor Agent SA"

# Grant permissions
for role in \
  roles/bigquery.dataViewer \
  roles/bigquery.jobUser \
  roles/spanner.databaseUser \
  roles/pubsub.subscriber \
  roles/pubsub.publisher \
  roles/aiplatform.user \
  roles/secretmanager.secretAccessor \
  roles/storage.objectViewer; do
  gcloud projects add-iam-policy-binding cc-txn-monitor-prod \
    --member="serviceAccount:cc-agent-sa@cc-txn-monitor-prod.iam.gserviceaccount.com" \
    --role="$role"
done

# Bind to Kubernetes SA
gcloud iam service-accounts add-iam-policy-binding \
  cc-agent-sa@cc-txn-monitor-prod.iam.gserviceaccount.com \
  --role=roles/iam.workloadIdentityUser \
  --member="serviceAccount:cc-txn-monitor-prod.svc.id.goog[cc-agents/agent-ksa]"

kubectl create serviceaccount agent-ksa -n cc-agents
kubectl annotate serviceaccount agent-ksa -n cc-agents \
  iam.gke.io/gcp-service-account=cc-agent-sa@cc-txn-monitor-prod.iam.gserviceaccount.com

echo "✓ GKE Autopilot ready"
```

---

### Phase 10 — Cloud Run (FastAPI Application)

```bash
# 1. Create Artifact Registry repo
gcloud artifacts repositories create cc-monitor \
  --repository-format=docker \
  --location=us-central1 \
  --description="CC Monitor container images"

# 2. Build & push application image
# (assumes your FastAPI app is in ./app/)
gcloud builds submit ./app \
  --tag=us-central1-docker.pkg.dev/cc-txn-monitor-prod/cc-monitor/api:latest

# 3. Deploy to Cloud Run
gcloud run deploy cc-monitor-api \
  --image=us-central1-docker.pkg.dev/cc-txn-monitor-prod/cc-monitor/api:latest \
  --region=us-central1 \
  --platform=managed \
  --vpc-connector=cc-monitor-connector \
  --vpc-egress=private-ranges-only \
  --service-account=cc-agent-sa@cc-txn-monitor-prod.iam.gserviceaccount.com \
  --set-env-vars="GCP_PROJECT=cc-txn-monitor-prod,GCP_REGION=us-central1" \
  --set-secrets="OPENAI_API_KEY=OPENAI_API_KEY:latest,NEO4J_PASSWORD=NEO4J_PASSWORD:latest" \
  --min-instances=1 \
  --max-instances=10 \
  --concurrency=80 \
  --cpu=2 \
  --memory=2Gi \
  --no-allow-unauthenticated

# 4. Create VPC connector (for Cloud Run → private VPC)
gcloud compute networks vpc-access connectors create cc-monitor-connector \
  --region=us-central1 \
  --network=cc-monitor-vpc \
  --range=10.8.0.0/28

echo "✓ Cloud Run API deployed"
```

---

### Phase 11 — Cloud Storage (Documents & Output)

```bash
# Buckets
gsutil mb -l us-central1 gs://cc-txn-monitor-prod-rag
gsutil mb -l us-central1 gs://cc-txn-monitor-prod-cypher
gsutil mb -l us-central1 gs://cc-txn-monitor-prod-reports

# Set lifecycle (delete cypher files after 90 days)
cat > lifecycle.json << 'EOF'
{"rule": [{"action": {"type": "Delete"}, "condition": {"age": 90}}]}
EOF
gsutil lifecycle set lifecycle.json gs://cc-txn-monitor-prod-cypher

echo "✓ Cloud Storage buckets ready"
```

---

### Phase 12 — Monitoring & Alerting

```bash
# 1. Create alerting notification channel (email)
gcloud alpha monitoring channels create \
  --display-name="Team Alerts" \
  --type=email \
  --channel-labels=email_address=your-team@company.com

# 2. Uptime check for Cloud Run API
gcloud monitoring uptime create cc-monitor-api-check \
  --display-name="CC Monitor API Health" \
  --resource-type=uptime-url \
  --hostname=YOUR_CLOUD_RUN_URL \
  --path=/health

# 3. Create BigQuery cost alert
gcloud billing budgets create \
  --billing-account=YOUR_BILLING_ACCOUNT_ID \
  --display-name="CC Monitor Budget" \
  --budget-amount=500USD \
  --threshold-rules=percent=0.5,basis=CURRENT_SPEND \
  --threshold-rules=percent=0.9,basis=CURRENT_SPEND \
  --threshold-rules=percent=1.0,basis=CURRENT_SPEND

echo "✓ Monitoring configured"
```

---

### Phase 13 — Cloud Build CI/CD Pipeline

```bash
# Create cloudbuild.yaml at repo root
cat > cloudbuild.yaml << 'EOF'
steps:
  # Run tests
  - name: python:3.11
    entrypoint: pip
    args: [install, -r, requirements.txt]

  - name: python:3.11
    entrypoint: python3
    args: [-m, pytest, tests/, -q]

  # Build Docker image
  - name: gcr.io/cloud-builders/docker
    args:
      - build
      - -t
      - us-central1-docker.pkg.dev/$PROJECT_ID/cc-monitor/api:$COMMIT_SHA
      - ./app

  # Push image
  - name: gcr.io/cloud-builders/docker
    args:
      - push
      - us-central1-docker.pkg.dev/$PROJECT_ID/cc-monitor/api:$COMMIT_SHA

  # Deploy to Cloud Run
  - name: gcr.io/google.com/cloudsdktool/cloud-sdk
    entrypoint: gcloud
    args:
      - run
      - deploy
      - cc-monitor-api
      - --image=us-central1-docker.pkg.dev/$PROJECT_ID/cc-monitor/api:$COMMIT_SHA
      - --region=us-central1
      - --platform=managed

substitutions:
  _REGION: us-central1

options:
  logging: CLOUD_LOGGING_ONLY
EOF

# Connect Cloud Build to your GitHub repo
gcloud builds triggers create github \
  --repo-name=The_REAL_AI_Project \
  --repo-owner=YOUR_GITHUB_USERNAME \
  --branch-pattern="^main$" \
  --build-config=cloudbuild.yaml

echo "✓ CI/CD pipeline ready"
```

---

## Python Dependencies (requirements.txt for agents)

```
# Core
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
pydantic>=2.5.0
pydantic-settings>=2.1.0

# AI / Agents
langchain>=0.1.0
langchain-google-vertexai>=0.1.0
langchain-openai>=0.0.5         # optional fallback
langgraph>=0.0.30
langsmith>=0.1.0

# GCP
google-cloud-bigquery>=3.17.0
google-cloud-spanner>=3.41.0
google-cloud-pubsub>=2.19.0
google-cloud-aiplatform>=1.42.0
google-cloud-storage>=2.14.0
google-cloud-secret-manager>=2.18.0

# Graph DB
neo4j>=5.15.0

# Vector / Postgres
asyncpg>=0.29.0
pgvector>=0.2.4
sqlalchemy>=2.0.0

# Utilities
rich>=13.7.0
structlog>=24.1.0
prometheus-client>=0.19.0
```

---

## Estimated Monthly GCP Costs

| Service | Config | Est. Cost/Month |
|---|---|---|
| BigQuery | 100GB storage + 10TB queries | ~$50 |
| Cloud Spanner | 1 node | ~$650 |
| GKE Autopilot | 4 vCPU / 16GB avg | ~$270 |
| Cloud Run | 2M requests, 2 vCPU | ~$40 |
| AlloyDB | 4 vCPU primary | ~$380 |
| Vertex AI Vector Search | Small index | ~$160 |
| Vertex AI (Gemini) | ~1M tokens/day | ~$300 |
| Cloud Pub/Sub | 10GB/month | ~$10 |
| Neo4j AuraDB | Professional | ~$200 |
| Networking, Storage, etc. | — | ~$50 |
| **Total estimate** | | **~$2,100/month** |

> Cost can be reduced significantly by using **Gemini Flash** instead of Pro, and **Spanner serverless** config. For dev/test environments, scale all down by ~80%.

---

## Security Checklist

- [ ] All secrets in Secret Manager — no plaintext in code or env vars
- [ ] Workload Identity on GKE — no service account key files
- [ ] VPC-private AlloyDB and Neo4j — no public endpoints
- [ ] Cloud Armor WAF on Load Balancer
- [ ] Cloud Run with `--no-allow-unauthenticated` — API Gateway handles auth
- [ ] BigQuery column-level security on PII fields (card numbers, names)
- [ ] Spanner IAM limited to specific service accounts
- [ ] Audit logging enabled on all services
- [ ] Customer-managed encryption keys (CMEK) on BigQuery dataset for PCI-DSS

---

## Quick Reference Card

```bash
# Check all services are running
gcloud run services list --region=us-central1
gcloud container clusters list
gcloud spanner instances list
gcloud pubsub topics list

# View agent logs
kubectl logs -n cc-agents -l app=supervisor-agent --tail=100 -f

# View API logs
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=cc-monitor-api" \
  --limit=50 --format=json | jq '.[].textPayload'

# Manually publish a test transaction
gcloud pubsub topics publish transactions-raw \
  --message='{"transaction_id":"test-001","card_id":"card-xyz","amount":999.99,"merchant_category":"ONLINE_GAMBLING"}'

# Check Neo4j ontology via CLI (requires bolt access)
cypher-shell -a bolt://NEO4J_HOST:7687 -u neo4j -p PASSWORD \
  "MATCH (n:Rule) RETURN n.name, n.description LIMIT 10"
```
