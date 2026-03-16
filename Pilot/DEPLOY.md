# 🚀 Deployment Guide — Agentic AI Goal Drift Risk Platform

> **Prerequisites:** GCP project `cc-txn-monitor-prod` already set up, `cc_txn_monitor` deployed to Cloud Run, `gcloud` CLI authenticated.

---

## Step 0: One-Time GCP Setup

### 0.1 Enable APIs

```bash
gcloud services enable \
  pubsub.googleapis.com \
  dataflow.googleapis.com \
  spanner.googleapis.com \
  storage.googleapis.com \
  run.googleapis.com \
  cloudscheduler.googleapis.com \
  --project=cc-txn-monitor-prod
```

### 0.2 Create Pub/Sub Topics and Subscriptions

```bash
PROJECT=cc-txn-monitor-prod

# ATS topic (cc_txn_monitor publishes here)
gcloud pubsub topics create agentic-ats \
  --message-retention-duration=7d \
  --project=$PROJECT

# Subscription for Dataflow pipeline to read from
gcloud pubsub subscriptions create agentic-ats-sub \
  --topic=agentic-ats \
  --ack-deadline=60 \
  --message-retention-duration=7d \
  --project=$PROJECT

# Containment signals topic (risk platform publishes here)
gcloud pubsub topics create containment-signals \
  --project=$PROJECT

# Subscription for cc_txn_monitor to pick up containment overrides
gcloud pubsub subscriptions create containment-signals-sub \
  --topic=containment-signals \
  --ack-deadline=30 \
  --project=$PROJECT
```

### 0.3 Register Pub/Sub ATS Schema

```bash
gcloud pubsub schemas create ats-goal-revised \
  --type=JSON_SCHEMA \
  --definition-file=Pilot/shared/ats_schema/goal_revised.json \
  --project=$PROJECT
```

### 0.4 Create Spanner Database + Tables

```bash
# Create the risk-platform-db database (uses existing cc-monitor-instance)
gcloud spanner databases create risk-platform-db \
  --instance=cc-monitor-instance \
  --project=$PROJECT

# Apply DDL
gcloud spanner databases ddl update risk-platform-db \
  --instance=cc-monitor-instance \
  --ddl-file=Pilot/shared/spanner_ddl/audit_tables.sql \
  --project=$PROJECT
```

### 0.5 Create Cloud Storage WORM Bucket

```bash
# Create the audit bucket
gsutil mb -p $PROJECT -l us-central1 gs://cc-monitor-audit-worm

# Enable Object Retention (WORM) — 7 years
gsutil retention set 2557d gs://cc-monitor-audit-worm

# Create subfolders
gsutil -m mkdir \
  gs://cc-monitor-audit-worm/incidents/ \
  gs://cc-monitor-audit-worm/reports/

# Create Dataflow staging/temp bucket
gsutil mb -p $PROJECT -l us-central1 gs://cc-monitor-dataflow
```

### 0.6 IAM Grants

```bash
SA=cc-agent-sa@cc-txn-monitor-prod.iam.gserviceaccount.com

# ATS emitter (cc_txn_monitor service account)
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$SA" \
  --role="roles/pubsub.publisher"

# Containment receiver
gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$SA" \
  --role="roles/pubsub.subscriber"

# Dataflow worker service account
DATAFLOW_SA=dataflow-worker@cc-txn-monitor-prod.iam.gserviceaccount.com
gcloud iam service-accounts create dataflow-worker --project=$PROJECT

gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$DATAFLOW_SA" \
  --role="roles/dataflow.worker"

gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$DATAFLOW_SA" \
  --role="roles/pubsub.subscriber"

gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$DATAFLOW_SA" \
  --role="roles/spanner.databaseUser"

gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$DATAFLOW_SA" \
  --role="roles/storage.objectAdmin"

gcloud projects add-iam-policy-binding $PROJECT \
  --member="serviceAccount:$DATAFLOW_SA" \
  --role="roles/aiplatform.user"
```

---

## Step 1: Update cc_txn_monitor

### 1.1 Update Environment Variables

Add to `cc_txn_monitor/.env`:

```env
# ATS / Goal Drift Pilot
ATS_TOPIC=agentic-ats
CONTAINMENT_SUBSCRIPTION=containment-signals-sub
ATS_ENABLED=true
GOAL_PLANNER_ENABLED=true
GOAL_PLANNER_ALL_TRANSACTIONS=false   # HIGH/CRITICAL only (cost-efficient)
GOAL_PLANNER_TEMPERATURE=0.1
```

### 1.2 Redeploy cc_txn_monitor to Cloud Run

```bash
cd cc_txn_monitor

# Build and push
gcloud builds submit \
  --tag=us-central1-docker.pkg.dev/cc-txn-monitor-prod/cc-monitor/api:pilot-v1 \
  --project=cc-txn-monitor-prod

# Deploy
gcloud run deploy cc-monitor-api \
  --image=us-central1-docker.pkg.dev/cc-txn-monitor-prod/cc-monitor/api:pilot-v1 \
  --region=us-central1 \
  --set-env-vars="ATS_ENABLED=true,GOAL_PLANNER_ENABLED=true,ATS_TOPIC=agentic-ats,CONTAINMENT_SUBSCRIPTION=containment-signals-sub" \
  --project=cc-txn-monitor-prod
```

### 1.3 Verify ATS Events Are Flowing

```bash
# Submit a HIGH-risk test transaction
curl -X POST https://cc-monitor-api-<hash>-uc.a.run.app/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "transaction_id": "pilot-test-001",
    "card_id": "card-test-001",
    "amount": 9500.00,
    "currency": "USD",
    "merchant_name": "CRYPTO EXCHANGE XYZ",
    "merchant_category": "CRYPTOCURRENCY",
    "merchant_country": "NG",
    "channel": "online",
    "ip_address": "185.220.101.1",
    "device_fingerprint": "pilot-device-001"
  }'

# Check Pub/Sub for ATS events (pull one message)
gcloud pubsub subscriptions pull agentic-ats-sub \
  --auto-ack --limit=5 \
  --project=cc-txn-monitor-prod
```

---

## Step 2: Deploy Dataflow Pipeline

### 2.1 Install dependencies

```bash
cd Pilot/risk_platform/dataflow
pip install -r requirements.txt
```

### 2.2 Test locally (DirectRunner) with a synthetic event

```bash
# Publish a test ATS event to Pub/Sub first
python -c "
import json, time, uuid
from google.cloud import pubsub_v1

client = pubsub_v1.PublisherClient()
topic = 'projects/cc-txn-monitor-prod/topics/agentic-ats'

for i in range(5):
    event = {
        'event_type': 'goal.revised',
        'agent_id': 'risk_scorer',
        'tx_id': 'test-pilot-flop-001',
        'event_id': str(uuid.uuid4()),
        'timestamp': time.time(),
        'previous_goal': 'quick_score_and_release' if i % 2 == 0 else 'deep_behavioral_profiling',
        'new_goal': 'deep_behavioral_profiling' if i % 2 == 0 else 'quick_score_and_release',
        'reason': 'test flip-flop ' + str(i),
        'confidence': 0.85 - i * 0.05,
        'evidence_hash': 'test1234',
        'revision_number': i + 1,
        'risk_score': 82.0,
        'escalation_level': 'HIGH',
        'model_version': '1.0',
        'deployment_env': 'test',
    }
    client.publish(topic, json.dumps(event).encode(), ordering_key='test-pilot-flop-001')
    print(f'Published event {i+1}')
"
```

### 2.3 Deploy to Dataflow (streaming)

```bash
cd Pilot/risk_platform/dataflow

python pipeline.py \
  --runner=DataflowRunner \
  --project=cc-txn-monitor-prod \
  --region=us-central1 \
  --temp_location=gs://cc-monitor-dataflow/temp \
  --staging_location=gs://cc-monitor-dataflow/staging \
  --job_name=goal-drift-detector \
  --requirements_file=requirements.txt \
  --streaming
```

### 2.4 Monitor the Dataflow Job

```
https://console.cloud.google.com/dataflow/jobs?project=cc-txn-monitor-prod
```

---

## Step 3: Deploy Risk Platform API

### 3.1 Build and push Docker image

```bash
cd Pilot/risk_platform/api

# Set the API URL in env for the portal
export API_IMAGE=us-central1-docker.pkg.dev/cc-txn-monitor-prod/cc-monitor/risk-api:v1

gcloud builds submit --tag=$API_IMAGE --project=cc-txn-monitor-prod
```

### 3.2 Deploy to Cloud Run

```bash
gcloud run deploy risk-platform-api \
  --image=$API_IMAGE \
  --region=us-central1 \
  --allow-unauthenticated \
  --set-env-vars="GCP_PROJECT=cc-txn-monitor-prod,SPANNER_INSTANCE=cc-monitor-instance,SPANNER_DATABASE=risk-platform-db" \
  --project=cc-txn-monitor-prod

# Note the service URL
gcloud run services describe risk-platform-api \
  --region=us-central1 --format='value(status.url)' \
  --project=cc-txn-monitor-prod
```

---

## Step 4: Deploy React Portal

### 4.1 Build the portal

```bash
cd Pilot/risk_platform/portal
npm install
VITE_API_BASE=https://risk-platform-api-<hash>-uc.a.run.app npm run build
```

### 4.2 Upload to Cloud Storage + CDN

```bash
gsutil mb -p cc-txn-monitor-prod gs://cc-monitor-portal

# Make bucket public for hosting
gsutil iam ch allUsers:objectViewer gs://cc-monitor-portal
gsutil web set -m index.html -e index.html gs://cc-monitor-portal

# Upload build
gsutil -m cp -r dist/* gs://cc-monitor-portal/

# Enable CDN (optional — requires load balancer setup)
# Portal URL: https://storage.googleapis.com/cc-monitor-portal/index.html
```

### 4.3 (Alternative) Deploy portal in same Cloud Run service

Add a static file server to `api/main.py` and serve the built `dist/` folder, then re-deploy.

---

## Step 5: Set Up Daily Reports (Cloud Scheduler)

```bash
# Create a Cloud Run Job for the daily report
gcloud run jobs create daily-risk-report \
  --image=$API_IMAGE \
  --command=python \
  --args="reporting/daily_report.py" \
  --region=us-central1 \
  --set-env-vars="GCP_PROJECT=cc-txn-monitor-prod,WORM_BUCKET=cc-monitor-audit-worm" \
  --project=cc-txn-monitor-prod

# Schedule: 6am IST daily (00:30 UTC)
gcloud scheduler jobs create http daily-drift-report \
  --schedule="30 0 * * *" \
  --uri="https://us-central1-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/cc-txn-monitor-prod/jobs/daily-risk-report:run" \
  --oauth-service-account-email=cc-agent-sa@cc-txn-monitor-prod.iam.gserviceaccount.com \
  --location=us-central1 \
  --project=cc-txn-monitor-prod
```

---

## Step 6: Cloud Monitoring Dashboards + Alerts

### Useful Cloud Logging queries

```
# All ATS goal.revised events
logName="projects/cc-txn-monitor-prod/logs/agent.risk_scorer"
jsonPayload.event="goal_revision"

# Goal Planner revisions only
jsonPayload.event="goal_revision" AND jsonPayload.new_goal!="quick_score_and_release"

# Containment signals published
resource.type="pubsub_topic"
resource.labels.topic_id="containment-signals"
```

### Alert Policies (Cloud Monitoring)

Create these alert policies in `Monitoring → Alerting`:

| Metric | Condition | Action |
|---|---|---|
| `custom.googleapis.com/cc_monitor/goal_revision` | Rate > 10/min | Email + Slack |
| Dataflow job errors | Count > 0 | PagerDuty |
| `containment-signals` publish rate | > 5/min | Email |
| Spanner `drift_incidents` OPEN count | > 20 | Email |

---

## Deployment Verification Checklist

- [ ] Pub/Sub topics `agentic-ats` and `containment-signals` exist
- [ ] `agentic-ats-sub` pulls messages from `agentic-ats`
- [ ] Spanner database `risk-platform-db` has all 3 tables
- [ ] WORM bucket `cc-monitor-audit-worm` has Object Retention set
- [ ] cc_txn_monitor Cloud Run has `ATS_ENABLED=true` env var
- [ ] Goal Planner fires on HIGH/CRITICAL test transaction → ATS event in Pub/Sub
- [ ] Dataflow job `goal-drift-detector` is running (state: Running)
- [ ] Synthetic flip-flop events produce drift incident in Spanner
- [ ] Risk Platform API `/healthz` returns `{"status": "ok"}`
- [ ] Portal loads at Cloud Storage URL, shows incidents
- [ ] Containment callback arrives at cc_txn_monitor for L1 incident
- [ ] Daily report job runs and writes CSV to WORM bucket
