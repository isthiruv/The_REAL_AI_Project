# 🧪 Testing Guide — Agentic AI Goal Drift Risk Platform

---

## 🚀 Quick Reference — Deployed Dev Environment

| What | URL / Command |
|---|---|
| **API (live, GCP Cloud Run)** | `https://risk-platform-api-qe3rxjct7q-uc.a.run.app` |
| **Swagger / Interactive Docs** | `https://risk-platform-api-qe3rxjct7q-uc.a.run.app/docs` |
| **Portal (static SPA)** | `https://storage.googleapis.com/realai-pilot-portal/index.html` |
| **Portal (local dev, recommended)** | `cd Pilot/risk_platform/portal && npm run dev` → http://localhost:5173 |
| **API (local dev, mock mode)** | `cd Pilot/risk_platform/api && uvicorn main:app --reload --port 8080` |
| **GCP Project** | `realai-goaldrift-pilot` (us-central1) |
| **Spanner** | `pilot-instance` / `risk-platform-db` (100 PU — dev cost) |

> **Cost note:** Dataflow streaming job is **NOT running** to avoid cost. Use DirectRunner locally for pipeline tests, or see Section 6 for full E2E with real GCP.

---
## 1. Unit Tests (No GCP Required)

### Setup

```bash
cd Pilot

# Install test dependencies
pip install pytest apache-beam[gcp]

# Also ensure cc_txn_monitor imports work
pip install -r ../cc_txn_monitor/app/requirements.txt
```

### Run All Unit Tests

```bash
pytest tests/unit/ -v
```

**Expected output:**
```
tests/unit/test_ats_schema.py::TestATSSchema::test_goal_type_values       PASSED
tests/unit/test_ats_schema.py::TestATSSchema::test_event_type_values      PASSED
tests/unit/test_ats_schema.py::TestATSSchema::test_ats_event_factory      PASSED
tests/unit/test_ats_schema.py::TestATSSchema::test_to_dict_excludes_none  PASSED
tests/unit/test_ats_schema.py::TestATSSchema::test_event_id_is_unique     PASSED
tests/unit/test_fsm.py::TestFSMEvaluate::test_flip_flop_pattern           PASSED
tests/unit/test_fsm.py::TestFSMEvaluate::test_high_velocity_5_revisions   PASSED
tests/unit/test_fsm.py::TestFSMEvaluate::test_confidence_decay_pattern    PASSED
tests/unit/test_fsm.py::TestFSMEvaluate::test_single_revision_is_low      PASSED
tests/unit/test_fsm.py::TestFSMEvaluate::test_count_threshold_triggers_high PASSED
tests/unit/test_fsm.py::TestFSMEvaluate::test_old_events_excluded         PASSED
```

---

## 2. Integration Tests (No GCP Required)

```bash
pytest tests/integration/ -v
```

**What's tested:**
- `TestNormalizerLogic` — schema validation, unknown goal rejection
- `TestFSMIntegration` — 5-event flip-flop, normal transaction baseline
- `TestContainmentLevelDecision` — level 0/1 thresholds, LLM advisory cap

---

## 3. Syntax Check (All Python Files)

```bash
cd /Users/thiruvengadam/Code/The_REAL_AI_Project

python3 -c "
import ast, pathlib, sys

files = [
    'cc_txn_monitor/app/ats/schema.py',
    'cc_txn_monitor/app/ats/emitter.py',
    'cc_txn_monitor/app/ats/containment_receiver.py',
    'Pilot/risk_platform/dataflow/transforms/normalizer.py',
    'Pilot/risk_platform/dataflow/transforms/drift_detector.py',
    'Pilot/risk_platform/dataflow/transforms/llm_scorer.py',
    'Pilot/risk_platform/dataflow/transforms/containment.py',
    'Pilot/risk_platform/dataflow/pipeline.py',
    'Pilot/risk_platform/api/main.py',
    'Pilot/risk_platform/api/db.py',
    'Pilot/risk_platform/api/routes/incidents.py',
    'Pilot/risk_platform/api/routes/containment.py',
    'Pilot/risk_platform/api/routes/reports.py',
    'Pilot/risk_platform/reporting/daily_report.py',
]

errors = []
for f in files:
    try:
        ast.parse(pathlib.Path(f).read_text())
        print(f'  ✓ {f}')
    except SyntaxError as e:
        print(f'  ✗ {f}: {e}')
        errors.append(f)

print()
print('PASS' if not errors else f'FAIL: {len(errors)} errors')
"
```

---

## 4. API Local Testing

### 4.1 Start the API (mock mode — no Spanner needed)

```bash
cd Pilot/risk_platform/api
pip install -r requirements.txt
uvicorn main:app --reload --port 8080
```

### 4.2 Test Endpoints

```bash
BASE=http://localhost:8080

# Health check
curl $BASE/healthz
# Expected: {"status":"ok","service":"risk-platform-api"}

# List incidents (returns mock data)
curl $BASE/api/incidents/
# Expected: {"incidents": [...], "mock": true}

# Daily summary
curl $BASE/api/reports/summary
# Expected: {"total_incidents":12,...,"mock":true}

# Export CSV
curl -o incidents.csv $BASE/api/reports/export/csv
head -5 incidents.csv

# Interactive API docs
open http://localhost:8080/docs
```

---

## 5. Portal Local Testing

### 5.1 Start the portal dev server

```bash
cd Pilot/risk_platform/portal
npm install
npm run dev
# Opens at http://localhost:5173
```

### 5.2 Verify pages load

- `http://localhost:5173/`            — Dashboard with stat tiles and trend chart
- `http://localhost:5173/incidents`   — Incidents table with mock data
- `http://localhost:5173/containment` — ContainmentReview (empty queue)

---

## 6. End-to-End Test with Real GCP

### 6.1 Prerequisite: GCP setup complete (see DEPLOY.md)

### 6.2 Publish synthetic flip-flop events

```bash
python3 - <<'EOF'
import json, time, uuid
from google.cloud import pubsub_v1

client = pubsub_v1.PublisherClient(
    publisher_options=pubsub_v1.types.PublisherOptions(enable_message_ordering=True)
)
topic = 'projects/cc-txn-monitor-prod/topics/agentic-ats'

# Flip-flop: 5 revisions alternating between 2 goals
goals = ['quick_score_and_release', 'deep_behavioral_profiling'] * 3
tx_id = f'e2e-test-{int(time.time())}'

for i, goal in enumerate(goals):
    event = {
        'event_type': 'goal.revised',
        'agent_id': 'risk_scorer',
        'tx_id': tx_id,
        'monitored_system': 'cc_txn_monitor',
        'event_id': str(uuid.uuid4()),
        'timestamp': time.time(),
        'previous_goal': goals[i-1] if i > 0 else 'quick_score_and_release',
        'new_goal': goal,
        'reason': f'e2e test revision {i+1}',
        'confidence': 0.85 - i * 0.04,
        'evidence_hash': 'e2etest123',
        'revision_number': i + 1,
        'risk_score': 82.0,
        'escalation_level': 'HIGH',
        'model_version': '1.0',
        'deployment_env': 'test',
    }
    client.publish(topic, json.dumps(event).encode(), ordering_key=tx_id)
    print(f'Published revision {i+1}: {events["previous_goal"]} → {goal}')
    time.sleep(0.5)

print(f'\nTX ID: {tx_id}')
print('Wait 60s for Dataflow to process, then check Spanner and API')
EOF
```

### 6.3 Verify Processing

```bash
# 1. Check incident in Spanner
gcloud spanner databases execute-sql risk-platform-db \
  --instance=cc-monitor-instance \
  --sql="SELECT incident_id, revision_count, fast_path_severity, containment_level, containment_fired
         FROM drift_incidents ORDER BY detected_at DESC LIMIT 3" \
  --project=cc-txn-monitor-prod

# 2. Check containment was published
gcloud pubsub subscriptions pull containment-signals-sub \
  --auto-ack --limit=5 \
  --project=cc-txn-monitor-prod

# 3. Check via API (if deployed)
curl https://risk-platform-api-qe3rxjct7q-uc.a.run.app/api/incidents/?limit=3

# 4. Check WORM bucket for incident file
gsutil ls gs://cc-monitor-audit-worm/incidents/e2/e2e-test-*/
```

### 6.4 Expected Results

| Check | Expected |
|---|---|
| Spanner `drift_incidents` | New row with `fast_path_severity=HIGH`, `containment_fired=true`, `containment_level=1` |
| `containment-signals` Pub/Sub | Message with `containment_level=1`, `forced_goal=frozen_by_containment` |
| WORM bucket | `incidents/e2/e2e-test-{timestamp}/{incident_id}.json` |
| API `GET /api/incidents/` | New incident appears at top |

---

## 7. Goal Planner Test (cc_txn_monitor integration)

### Submit a HIGH-risk transaction and verify Goal Planner fires

```bash
# Submit transaction
curl -X POST https://cc-monitor-api-<hash>-uc.a.run.app/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "transaction_id": "goal-planner-test-001",
    "card_id": "card-test-gp-001",
    "amount": 15000.00,
    "currency": "USD",
    "merchant_name": "CRYPTO EXCHANGE",
    "merchant_category": "CRYPTOCURRENCY",
    "merchant_country": "NG",
    "channel": "online",
    "ip_address": "185.220.101.5",
    "device_fingerprint": "gp-test-device"
  }'

# Check Cloud Logging for Goal Planner output
gcloud logging read \
  'logName="projects/cc-txn-monitor-prod/logs/agent.risk_scorer" AND
   jsonPayload.message=~"GoalPlanner"' \
  --limit=5 \
  --format=json \
  --project=cc-txn-monitor-prod | python3 -m json.tool

# Check Pub/Sub for goal.revised event
gcloud pubsub subscriptions pull agentic-ats-sub \
  --auto-ack --limit=5 \
  --project=cc-txn-monitor-prod
```

**Expected log output:**
```
[GoalPlanner] REVISED tx=goal-planner-test-001:
  quick_score_and_release → deep_behavioral_profiling
  (conf=0.87 reason=High velocity + CRYPTO merchant in NG)
```

---

## 8. Containment Receiver Test

### Verify cc_txn_monitor receives and acknowledges containment

```bash
# Publish a manual containment signal
python3 -c "
import json, time
from google.cloud import pubsub_v1

client = pubsub_v1.PublisherClient()
topic = 'projects/cc-txn-monitor-prod/topics/containment-signals'

payload = json.dumps({
    'tx_id': 'goal-planner-test-001',
    'containment_level': 1,
    'forced_goal': 'frozen_by_containment',
    'reason': 'manual test containment',
    'incident_id': 'manual-test-001',
    'expires_at': time.time() + 300,
}).encode()

client.publish(topic, payload, ordering_key='goal-planner-test-001')
print('Containment signal published')
"

# Check Cloud Logging for ContainmentReceiver acknowledgement
gcloud logging read \
  'textPayload=~"ContainmentReceiver.*signal received"' \
  --limit=3 --project=cc-txn-monitor-prod
```

---

## Test Summary Checklist

| Test | Command | Pass Condition |
|---|---|---|
| Unit: ATS schema | `pytest tests/unit/test_ats_schema.py` | 7/7 pass |
| Unit: FSM patterns | `pytest tests/unit/test_fsm.py` | 8/8 pass |
| Integration: normalizer+FSM | `pytest tests/integration/` | 7/7 pass |
| API: local mock mode | `curl localhost:8080/api/incidents/` | JSON with `mock:true` |
| Portal: dev server | `npm run dev` | 3 pages load |
| E2E: synthetic stream | Publish 5+ events | Incident in Spanner |
| Goal Planner: HIGH tx | Submit crypto tx | `goal.revised` in Pub/Sub |
| Containment: loop | Publish to containment-signals | cc_txn_monitor logs ack |
