# Local Setup & Execution Guide

Follow these steps to set up the **REAL AI Project** in your local development environment using the newly implemented provider abstraction layer.

## 1. Prerequisites

Ensure you have the following installed:
- **Docker & Docker Compose**: For running local infrastructure (Postgres, Kafka, MinIO).
- **Python 3.10+**: The core language for the application.
- **`virtualenv` or `conda`**: To manage project dependencies.

## 2. Start Infrastructure

Launch the local infrastructure stack using Docker Compose:

```bash
docker-compose up -d
```

This will start:
- **Postgres**: (Port 5432) for transaction history and incident storage.
- **Redpanda (Kafka)**: (Port 19092) for messaging and telemetry.
- **MinIO**: (Port 9000) for object storage.
- **Neo4j**: (Port 7687) for graph-based fraud detection.

## 3. Environment Configuration

Create or update your `.env` file in the root directory (or set these in your shell):

```bash
# Core Toggles
SQL_PROVIDER=postgres
MESSAGING_PROVIDER=kafka
VERTEX_AI_ENABLED=true  # Set to false if you don't have GCP credentials

# Postgres Connection
DATABASE_URL=postgresql://realai:realai_password@localhost:5432/cc_monitor
# (Note: Use risk_platform database for the Pilot API)

# Kafka Connection
KAFKA_BOOTSTRAP_SERVERS=localhost:19092
KAFKA_GROUP_ID=cc-txn-monitor

# GCP Environment (For Vertex AI / ID naming)
GCP_PROJECT=cc-txn-monitor-prod
GCP_REGION=us-central1
```

## 4. Install Dependencies

Set up your Python environment and install the required packages for both components:

### CC Transaction Monitor
```bash
cd cc_txn_monitor
python -m venv venv
source venv/bin/activate
pip install -r app/requirements.txt
cd ..
```

### Pilot Risk Platform API
```bash
cd Pilot/risk_platform/api
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cd ../../..
```

## 5. Seed the Database

Populate your local Postgres instance with historical transactions to enable velocity checks:

```bash
# From the root directory
export DATABASE_URL="postgresql://realai:realai_password@localhost:5432/cc_monitor"
python cc_txn_monitor/scripts/seed_transactions.py
```

## 6. Run the Project

### Start the CC Transaction Monitor (Agent Pipeline)
```bash
cd cc_txn_monitor
export SQL_PROVIDER=postgres
export MESSAGING_PROVIDER=kafka
python app/main.py
```

### Start the Pilot Risk Platform API (Dashboard Backend)
In a new terminal:
```bash
cd Pilot/risk_platform/api
export SQL_PROVIDER=postgres
export MESSAGING_PROVIDER=kafka
export DATABASE_URL="postgresql://realai:realai_password@localhost:5432/risk_platform"
uvicorn main:app --reload --port 8000
```

## 7. Verify the Setup

1. **Check API**: Visit `http://localhost:8000/docs` to see the Risk Platform API documentation.
2. **Submit Transaction**: Send a test POST request to the CC Monitor endpoint (e.g., `http://localhost:8080/process`) and watch the logs for the `Risk Scorer` and `Alert Agent` processing the transaction using local Postgres and Kafka.

> [!IMPORTANT]
> If you are running without GCP credentials, ensure `VERTEX_AI_ENABLED=false`. Some LLM-based features (Goal Planner, Explainer) may require a fallback or will log warnings when disabled.
