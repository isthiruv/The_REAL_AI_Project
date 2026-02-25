# CC Transaction Monitor — Agentic AI App

A **multi-agent AI system** for real-time credit card transaction anomaly detection, built with **LangGraph + Gemini Flash** and deployed on **Google Cloud Platform**.

## Architecture

```
Transaction Input (FastAPI)
        │
        ▼
┌─────────────────────┐
│   Supervisor Agent   │  ← Initial triage & context setting
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│   Risk Scorer Agent  │  ← BigQuery (velocity) + Spanner (card status)
└────────┬────────────┘
         │
         ▼
┌──────────────────────────┐
│  Pattern Detector Agent   │  ← Neo4j anomaly patterns (9 built-in + custom)
└────────┬─────────────────┘
         │
    risk_score ≥ 60?
    ┌─────┴─────┐
   YES          NO
    │            │
    ▼            ▼
┌──────────┐  ┌──────────┐
│ Explainer│  │ No Alert │  ← End (LOW risk)
│  (Gemini)│  └──────────┘
└────┬─────┘
     │
risk_score ≥ 80?
    ┌─┴──┐
   YES   NO
    │     │
    ▼     ▼
┌───────┐ ┌──────────┐
│ Alert │ │ No Alert │
│ Agent │ └──────────┘
└───────┘
  │   └─▶ Spanner (write Alert record)
  └─────▶ Pub/Sub (publish notification)
```

## Anomaly Patterns

| Pattern ID | Name | Severity | Score |
|---|---|---|---|
| VEL001 | High Velocity (>5 txns/hr) | HIGH | +40 |
| AMT001 | Unusually High Amount (>5× avg) | MEDIUM | +30 |
| GEO001 | Foreign Country Transaction | HIGH | +35 |
| MCH001 | High-Risk Merchant Category | MEDIUM | +25 |
| RND001 | Round Amount Carding | MEDIUM | +20 |
| ATM001 | High-Value ATM Withdrawal | MEDIUM | +25 |
| NIGHT001 | Unusual Hour (01:00–05:00) | LOW | +15 |
| FRZ001 | Transaction on Frozen Card | CRITICAL | +70 |
| ONLINE001 | High-Value Online Transaction | HIGH | +35 |
| MULTI_CTY001 | Impossible Travel (Neo4j only) | CRITICAL | +65 |

## Quick Start

```bash
# 1. Install dependencies
cd cc_txn_monitor/app
pip install -r requirements.txt

# 2. Set up environment
cp .env.example .env
# Edit .env with your GCP project and credentials

# 3. Authenticate
gcloud auth application-default login

# 4. Seed BigQuery with test data
pip install faker
python3 scripts/seed_transactions.py

# 5. Run locally
uvicorn app.main:app --reload --port 8080
```

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/v1/analyze` | Analyze a single transaction |
| `POST` | `/v1/analyze/batch` | Analyze up to 100 transactions |
| `GET` | `/v1/health` | Service health + connectivity check |
| `GET` | `/v1/patterns` | List all active anomaly patterns |
| `GET` | `/docs` | Swagger UI |

### Example Request

```bash
curl -X POST http://localhost:8080/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "transaction_id": "txn-001",
    "card_id": "card-xyz",
    "account_id": "acc-123",
    "merchant_name": "Casino Royale",
    "merchant_category": "GAMBLING",
    "merchant_country": "MT",
    "amount": 5000.00,
    "currency": "USD",
    "transaction_timestamp": "2026-02-25T02:30:00Z",
    "transaction_type": "PURCHASE",
    "channel": "ONLINE",
    "ip_address": "185.23.44.1",
    "device_fingerprint": "abc123"
  }'
```

### Example Response

```json
{
  "transaction_id": "txn-001",
  "risk_score": 95.0,
  "escalation_level": "CRITICAL",
  "is_flagged": true,
  "pattern_matches": ["MCH001", "GEO001", "NIGHT001", "ONLINE001"],
  "anomaly_flags": [
    "High-risk merchant category: GAMBLING",
    "Foreign transaction in MT (home: US)",
    "Unusual hour transaction at 02:00",
    "High-value online transaction: $5000.00"
  ],
  "risk_factors": [...],
  "explanation": "This transaction was flagged as CRITICAL risk...",
  "alert_id": "a1b2c3d4-...",
  "alert_published": true
}
```

## Deploy to Cloud Run

```bash
cd cc_txn_monitor

# Build & push
gcloud builds submit . \
  --tag=us-central1-docker.pkg.dev/cc-txn-monitor-prod/cc-monitor/api:latest \
  --project=cc-txn-monitor-prod

# Deploy
gcloud run deploy cc-monitor-api \
  --image=us-central1-docker.pkg.dev/cc-txn-monitor-prod/cc-monitor/api:latest \
  --region=us-central1 \
  --service-account=cc-agent-sa@cc-txn-monitor-prod.iam.gserviceaccount.com \
  --set-env-vars="GCP_PROJECT=cc-txn-monitor-prod,GCP_REGION=us-central1" \
  --min-instances=0 \
  --max-instances=5 \
  --memory=1Gi \
  --cpu=1 \
  --no-allow-unauthenticated \
  --project=cc-txn-monitor-prod
```

## Neo4j Setup (Optional — enhances pattern detection)

Once Neo4j AuraDB is provisioned via GCP Marketplace:

```bash
NEO4J_URI=bolt+s://... NEO4J_USER=neo4j NEO4J_PASSWORD=<pw> \
  python3 scripts/seed_neo4j_patterns.py

# Then set in .env:
# NEO4J_ENABLED=true
# NEO4J_URI=bolt+s://...
```
