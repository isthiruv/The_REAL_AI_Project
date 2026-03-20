# GCP End-to-End Test Guide — Agentic AI Goal Drift Risk Platform

**Project:** `realai-goaldrift-pilot`
**Region:** `us-central1`
**Last updated:** 2026-03-19

> Run every section **in order**. Each section has a ✅ pass condition.
> Estimated total test time: ~45 min (including Dataflow spin-up).
> Estimated cost for one full test run: **< $2 USD**.

---

## URLs Quick Reference

| Service | URL |
|---------|-----|
| Cloud Run API | `https://risk-platform-api-826905039391.us-central1.run.app` |
| GCS Portal | `https://storage.googleapis.com/realai-pilot-portal/index.html` |
| Dataflow Console | `https://console.cloud.google.com/dataflow/jobs?project=realai-goaldrift-pilot` |
| Spanner Console | `https://console.cloud.google.com/spanner/instances/pilot-instance/databases/risk-platform-db/tables?project=realai-goaldrift-pilot` |
| Cloud Logging | `https://console.cloud.google.com/logs/query?project=realai-goaldrift-pilot` |

---

## Prerequisites

Run these once per machine — they confirm your local tooling is ready:

```bash
# 1. Verify gcloud is authenticated and pointing at the right project
gcloud auth list
gcloud config set project realai-goaldrift-pilot

# 2. Set ADC quota project (needed for Python SDK calls)
gcloud auth application-default set-quota-project realai-goaldrift-pilot

# 3. Create a virtual environment and install Python dependencies
#    (Homebrew Python 3.13 blocks global pip installs via PEP 668 — venv is required)
python3 -m venv Pilot/simulations/.venv
Pilot/simulations/.venv/bin/pip install --upgrade pip \
  google-cloud-pubsub google-cloud-spanner requests 'apache-beam[gcp]'
echo "✓ Dependencies installed in Pilot/simulations/.venv"

# 4. Set working directory (all commands below assume this)
cd /Users/thiruvengadam/Code/The_REAL_AI_Project
```

> **Tip:** If you see `ModuleNotFoundError: No module named 'google'` on any Python step,
> prefix the command with `Pilot/simulations/.venv/bin/python3` instead of `python3`.

---

## SECTION 1 — Cloud Run API Smoke Test

> ⚠️ **Cold-start note:** Cloud Run scales to zero when idle. The **first request after
> a long idle period** may return an empty body or a Google 404 HTML page as the
> container races to bind. Always run the warm-up step below first.

### Step 1-WARMUP — Wake the service

```bash
API="https://risk-platform-api-826905039391.us-central1.run.app"

# Hit healthz up to 5 times until we get a real JSON response (not HTML)
for i in 1 2 3 4 5; do
  RESP=$(curl -s --max-time 10 $API/health)
  if echo "$RESP" | grep -q 'status'; then
    echo "✓ Service warm (attempt $i): $RESP"
    break
  else
    echo "  Attempt $i — still cold-starting, retrying in 3s..."
    sleep 3
  fi
done
```

> ✅ Expected: `{"status": "ok", "service": "risk-platform-api"}` within 1–3 attempts.
> Once you see this once, the service stays warm for ~15 min of idle time.

> Tests the deployed FastAPI service with real GCP credentials.
> No Dataflow or Spanner write needed — read-only checks.

```bash
API="https://risk-platform-api-826905039391.us-central1.run.app"

# 1a. Health check
echo "--- /health ---"
curl -s $API/health | python3 -m json.tool
# ✅ Expected: {"status": "ok", "service": "risk-platform-api"}

# 1b. Incidents list (empty Spanner = empty list, not an error)
echo "--- /api/incidents/ ---"
curl -s "$API/api/incidents/?limit=5" | python3 -m json.tool
# ✅ Expected: [] or list of incident objects

# 1c. Reports summary (returns mock=true if Spanner is empty)
echo "--- /api/reports/summary ---"
curl -s $API/api/reports/summary | python3 -m json.tool
# ✅ Expected: JSON with total_incidents, containments_fired, etc.

# 1d. CSV export
echo "--- /api/reports/export/csv ---"
curl -s $API/api/reports/export/csv | head -3
# ✅ Expected: CSV header line + optional data rows
```

---

## SECTION 2 — Portal Smoke Test (Browser)

Open the portal URL in your browser:

```
https://storage.googleapis.com/realai-pilot-portal/index.html
```

**Check each page:**

| Page | URL fragment | ✅ Pass condition |
|------|-------------|-----------------|
| Dashboard | `/` (default) | 4 stat tiles visible; "RISK PLATFORM" header; "● Live" badge |
| Incidents | click **Incidents** in sidebar | "Goal Drift Incidents" header; table or "No incidents found" |
| Containment | click **Containment** in sidebar | "Manual Containment" form with Tx ID / Level / Reason fields |

> **Note:** Dashboard tiles will show zeros until Dataflow pushes data to Spanner (Section 4).

---

## SECTION 3 — Pub/Sub Connectivity Test

Verify the topic exists and you can publish directly:

```bash
# 3a. List topics
gcloud pubsub topics list --project=realai-goaldrift-pilot
# ✅ Expected: agentic-ats, containment-signals listed

# 3b. List subscriptions
gcloud pubsub subscriptions list --project=realai-goaldrift-pilot
# ✅ Expected: agentic-ats-sub, containment-signals-sub listed

# 3c. Publish a single test ping
gcloud pubsub topics publish agentic-ats \
  --message='{"event_type":"goal.revised","tx_id":"test-ping-001","goal_type":"MONITOR"}' \
  --project=realai-goaldrift-pilot
# ✅ Expected: messageIds: ['<id>']

# 3d. Pull and confirm receipt (ack immediately)
gcloud pubsub subscriptions pull agentic-ats-sub \
  --auto-ack --limit=1 \
  --project=realai-goaldrift-pilot
# ✅ Expected: one row with DATA={"event_type":"goal.revised",...}
```

---

## SECTION 4 — Dataflow E2E Pipeline Test

> This is the most important and most expensive step. Workers spin up ~4 min.
> **Cancel the job immediately after confirming data in Spanner.**

### Step 4A — Start Dataflow with correct project env

```bash
GCP_PROJECT=realai-goaldrift-pilot \
SPANNER_INSTANCE=pilot-instance \
SPANNER_DATABASE=risk-platform-db \
PUBSUB_SUBSCRIPTION=projects/realai-goaldrift-pilot/subscriptions/agentic-ats-sub \
CONTAINMENT_TOPIC=projects/realai-goaldrift-pilot/topics/containment-signals \
python3 Pilot/risk_platform/dataflow/pipeline.py \
  --runner=DataflowRunner \
  --project=realai-goaldrift-pilot \
  --region=us-east1 \
  --zone=us-east1-b \
  --temp_location=gs://realai-pilot-dataflow/temp \
  --staging_location=gs://realai-pilot-dataflow/staging \
  --job_name=goal-drift-e2e-$(date +%s) \
  --requirements_file=Pilot/risk_platform/dataflow/requirements.txt \
  --service_account_email=dataflow-worker-sa@realai-goaldrift-pilot.iam.gserviceaccount.com \
  --machine_type=n1-standard-1 \
  --streaming 2>&1 | grep -E "Created job|Submitted|Monitor|ERROR"
```

> **If `ZONE_RESOURCE_POOL_EXHAUSTED`:** Try `--zone=us-east1-c` or `us-east1-d`.
> If all zones exhausted in us-east1, try `--region=us-west1 --zone=us-west1-b`.

Copy the **Job ID** from the output (format: `2026-MM-DD_HH_MM_SS-XXXXXXXXX`).

### Step 4B — Wait for workers to be RUNNING

```bash
JOB_ID="2026-03-19_02_58_55-9179570644186356785"
REGION="us-east1"   # match whichever region succeeded in 4A

# Poll until JOB_STATE_RUNNING — checks every 30s, press Ctrl+C when seen.
# (macOS-compatible; 'watch' is Linux-only and not available on Mac by default)
while true; do
  STATE=$(gcloud dataflow jobs describe $JOB_ID \
    --region=$REGION --project=realai-goaldrift-pilot \
    --format='value(currentState)' 2>&1)
  echo "$(date '+%H:%M:%S')  state=$STATE"
  [ "$STATE" = "JOB_STATE_RUNNING" ] && echo "✓ Workers are RUNNING — press Ctrl+C" && break
  sleep 30
done
```

> ✅ Expected: terminal prints `state=JOB_STATE_RUNNING` and exits the loop (~3–5 min).
> If it prints `JOB_STATE_PENDING` repeatedly that is normal — workers are still allocating.

### Step 4C — Publish simulation events

```bash
# Option A: publish all 8 scenarios (42 ATS events)
Pilot/simulations/.venv/bin/python3 Pilot/simulations/publish_to_pubsub.py \
  --project=realai-goaldrift-pilot \
  --topic=agentic-ats \
  --delay=0.3

# Option B: publish one specific scenario (fastest verification)
Pilot/simulations/.venv/bin/python3 Pilot/simulations/publish_to_pubsub.py \
  --project=realai-goaldrift-pilot \
  --topic=agentic-ats \
  --scenario=S1-CARD-TESTING \
  --delay=0.3

# ✅ Expected: 6 (or 42) lines showing "MONITOR → ESCALATE" transitions + msg_ids
```

### Step 4D — Wait 90 seconds, then verify Spanner

```bash
sleep 90

Pilot/simulations/.venv/bin/python3 - << 'EOF'
import warnings, logging
warnings.filterwarnings("ignore")
# Silence OpenTelemetry metrics exporter noise — it's a background thread that
# tries to push Spanner metrics to Cloud Monitoring from localhost and fails.
# This does NOT affect the actual Spanner queries below.
logging.getLogger("opentelemetry").setLevel(logging.CRITICAL)
logging.getLogger("google.api_core").setLevel(logging.CRITICAL)

from google.cloud import spanner

db = spanner.Client(project="realai-goaldrift-pilot") \
        .instance("pilot-instance") \
        .database("risk-platform-db")


print("=== drift_incidents ===")
with db.snapshot() as s:
    rows = list(s.execute_sql(
        "SELECT incident_id, tx_id, oscillation_pattern, fast_path_severity, "
        "containment_level, status FROM drift_incidents "
        "ORDER BY detected_at DESC LIMIT 10"
    ))
print(f"Count: {len(rows)}")
for r in rows:
    print(f"  tx={r[1]:<20} pattern={r[2]:<15} sev={r[3]:<8} L{r[4]}  {r[5]}")

print("\n=== goal_revision_events ===")
with db.snapshot() as s:
    rows = list(s.execute_sql(
        "SELECT tx_id, previous_goal, new_goal, revision_number "
        "FROM goal_revision_events ORDER BY received_at DESC LIMIT 15"
    ))
print(f"Count: {len(rows)}")
for r in rows:
    print(f"  tx={r[0]:<20} {r[1]:<10}→{r[2]:<10} rev#{r[3]}")

print("\n=== containment_log ===")
with db.snapshot() as s:
    rows = list(s.execute_sql(
        "SELECT incident_id, containment_level, action_taken, requires_human "
        "FROM containment_log ORDER BY created_at DESC LIMIT 5"
    ))
print(f"Count: {len(rows)}")
for r in rows:
    print(f"  incident={r[0][:12]}... L{r[1]}  action={r[2]}  human_review={r[3]}")
EOF
```

> ✅ **Expected:** `drift_incidents` count > 0, `goal_revision_events` count > 0.
> Drift incidents should show `oscillation_pattern=flip_flop` for S1 scenario.

### Step 4E — Verify via live API (golden path)

```bash
API="https://risk-platform-api-826905039391.us-central1.run.app"

# Should now return real incidents from Spanner
curl -s "$API/api/incidents/?limit=10" | python3 -m json.tool

# Summary should show non-zero counts
curl -s $API/api/reports/summary | python3 -m json.tool

# CSV export with real data
curl -s $API/api/reports/export/csv
```

> ✅ **Expected:** `total_incidents > 0`, `mock` key absent from summary response.

### Step 4F — ⚠️ CANCEL Dataflow job (if still running)

```bash
# Check state first — you can only cancel a RUNNING job.
# Jobs in FAILED/DONE/CANCELLED state don't need cancelling (no cost accruing).
STATE=$(gcloud dataflow jobs describe $JOB_ID \
  --region=$REGION --project=realai-goaldrift-pilot \
  --format='value(currentState)' 2>&1)
echo "Job state: $STATE"

if [ "$STATE" = "JOB_STATE_RUNNING" ] || [ "$STATE" = "JOB_STATE_PENDING" ]; then
  gcloud dataflow jobs cancel $JOB_ID \
    --region=$REGION --project=realai-goaldrift-pilot
  echo "✓ Job cancelled"
else
  echo "✓ Job already terminated ($STATE) — nothing to cancel, no cost accruing"
fi
```

> **If you used `seed_spanner.py` to bypass Dataflow**, skip this step entirely —
> there is no running job to cancel.


---

## SECTION 5 — Containment Signal Test

Test the manual containment endpoint — this fires a Pub/Sub signal:

```bash
API="https://risk-platform-api-826905039391.us-central1.run.app"

# 5a. Trigger Level 1 containment (Freeze)
# Endpoint: POST /api/containment/manual
# Body fields: tx_id, containment_level (int 0-3), reason, operator
curl -s -X POST "$API/api/containment/manual" \
  -H "Content-Type: application/json" \
  -d '{
    "tx_id": "e2e-containment-test-001",
    "containment_level": 1,
    "reason": "Manual E2E test — Level 1 Freeze",
    "operator": "test-engineer"
  }' | python3 -m json.tool
# ✅ Expected: {"published": true, "msg_id": "<id>", "tx_id": "e2e-containment-test-001"}

# 5b. Pull from containment subscription to verify signal arrived
gcloud pubsub subscriptions pull containment-signals-sub \
  --auto-ack --limit=5 \
  --project=realai-goaldrift-pilot
# ✅ Expected: DATA column shows JSON with tx_id=e2e-containment-test-001, containment_level=1
```

---

## SECTION 6 — Portal Live Data Verification (Browser)

After Section 4 has written data to Spanner, reload the Portal:

```
https://storage.googleapis.com/realai-pilot-portal/index.html
```

**Check each page:**

| Page | ✅ Pass condition |
|------|-----------------|
| Dashboard | Stat tiles show non-zero values; Incident Trend chart has data points |
| Incidents | Table shows incidents with `oscillation_pattern`, `severity`, `status` |
| Containment | "Awaiting Human Approval" section may show `requires_human=true` incidents |

**Test Manual Containment from Portal:**
1. Navigate to **Containment** page
2. Enter any `tx_id` from the Incidents table
3. Select `L1 — Freeze` from the Level dropdown
4. Enter reason: `E2E portal test`
5. Click ⚡ **Send Containment Signal**
6. ✅ Expected: success toast / no error UI

---

## SECTION 7 — Cloud Logging Verification

```bash
# 7a. Check Cloud Run API logs for real requests
gcloud logging read \
  "resource.type=cloud_run_revision \
   AND resource.labels.service_name=risk-platform-api \
   AND severity>=INFO" \
  --limit=20 \
  --format="value(timestamp,textPayload,jsonPayload.message)" \
  --project=realai-goaldrift-pilot
# ✅ Expected: log lines showing GET /health, GET /api/incidents/, etc.

# 7b. Check for any ERRORs in Cloud Run
gcloud logging read \
  "resource.type=cloud_run_revision \
   AND resource.labels.service_name=risk-platform-api \
   AND severity=ERROR" \
  --limit=10 \
  --format="value(timestamp,textPayload)" \
  --project=realai-goaldrift-pilot
# ✅ Expected: no output (or only Spanner metrics exporter noise — benign)
```

---

## SECTION 8 — Cloud Scheduler Daily Report Test

Trigger the daily report job manually to confirm it works:

```bash
# List scheduler jobs
gcloud scheduler jobs list --project=realai-goaldrift-pilot --location=us-central1

# Trigger the daily report manually
gcloud scheduler jobs run daily-risk-report \
  --project=realai-goaldrift-pilot \
  --location=us-central1
# ✅ Expected: "Job has been triggered"

# Wait 30s, then check GCS for the report file
sleep 30
gsutil ls gs://realai-pilot-audit-worm/reports/
# ✅ Expected: a .json or .csv file dated today
```

---

## SECTION 9 — Full Test Pass/Fail Checklist

| # | Test | Status |
|---|------|--------|
| 1a | `GET /health` → `{"status":"ok"}` | ☐ |
| 1b | `GET /api/incidents/` → HTTP 200 | ☐ |
| 1c | `GET /api/reports/summary` → JSON with keys | ☐ |
| 1d | `GET /api/reports/export/csv` → CSV header | ☐ |
| 2 | Portal loads (Dashboard, Incidents, Containment) | ☐ |
| 3a | `agentic-ats` topic exists | ☐ |
| 3b | `agentic-ats-sub` subscription exists | ☐ |
| 3c | Test ping published and pulled | ☐ |
| 4A | Dataflow job submitted | ☐ |
| 4B | Dataflow reaches `JOB_STATE_RUNNING` | ☐ |
| 4C | 42 ATS events published | ☐ |
| 4D | `drift_incidents` count > 0 in Spanner | ☐ |
| 4D | `goal_revision_events` count > 0 in Spanner | ☐ |
| 4E | API returns live incidents (not mock) | ☐ |
| 4F | Dataflow job cancelled | ☐ |
| 5a | Containment trigger → HTTP 200 | ☐ |
| 5b | Containment signal pulled from Pub/Sub | ☐ |
| 6 | Portal shows live data after Dataflow run | ☐ |
| 7a | Cloud Run logs show requests | ☐ |
| 7b | No unexpected ERRORs in Cloud Run | ☐ |
| 8 | Daily report job triggered and GCS file created | ☐ |

---

## RESOURCE TEARDOWN (Post-Test Cost Control)

> Run this after testing to bring monthly cost to near-zero.
> **You do NOT need to delete everything** — the commands below just pause expensive services.

### Option A — Pause Only (recommended — keep data, resume later)

```bash
# A1. Scale Spanner to minimum (100 PU ≈ $9/month)
gcloud spanner instances update pilot-instance \
  --processing-units=100 \
  --project=realai-goaldrift-pilot
echo "✓ Spanner scaled to 100 PU (~$9/month)"

# A2. Cloud Run already has min-instances=0 — scales to zero when idle, no charge.
# Confirm:
gcloud run services describe risk-platform-api \
  --region=us-central1 \
  --project=realai-goaldrift-pilot \
  --format="value(spec.template.metadata.annotations['autoscaling.knative.dev/minScale'])"
# ✅ Expected: 0

# A3. Pause Cloud Scheduler to avoid triggering report jobs
gcloud scheduler jobs pause daily-risk-report \
  --project=realai-goaldrift-pilot \
  --location=us-central1
echo "✓ Scheduler paused"

# A4. Cancel any running Dataflow jobs (streaming jobs cost $$ per hour)
gcloud dataflow jobs list \
  --filter="state=JOB_STATE_RUNNING" \
  --region=us-central1 \
  --project=realai-goaldrift-pilot \
  --format="value(id)"
# If any IDs returned, cancel them:
# gcloud dataflow jobs cancel <JOB_ID> --region=us-central1 --project=realai-goaldrift-pilot

# A5. Summary of remaining monthly costs after pause:
echo "
Estimated monthly costs after pause:
  Spanner (100 PU):     ~\$9/month
  Cloud Run (0 min):    ~\$0/month (scales to zero)
  Pub/Sub (idle):       ~\$0/month
  GCS (portal + audit): ~\$0.10/month
  Artifact Registry:    ~\$0.10/month
  Cloud Scheduler:      Paused — \$0
  Dataflow:             Not running — \$0
  ─────────────────────────────────────
  TOTAL PAUSE STATE:    ~\$9–10/month
"
```

### Option B — Full Teardown (delete all GCP resources — irreversible)

> ⚠️ This permanently deletes all data. Only run if you are done with this project.

```bash
# B1. Delete any running Dataflow jobs
gcloud dataflow jobs list \
  --filter="state=JOB_STATE_RUNNING" \
  --region=us-central1 --project=realai-goaldrift-pilot \
  --format="value(id)" | \
  xargs -I{} gcloud dataflow jobs cancel {} \
    --region=us-central1 --project=realai-goaldrift-pilot
echo "✓ Dataflow jobs cancelled"

# B2. Delete Cloud Run service
gcloud run services delete risk-platform-api \
  --region=us-central1 --project=realai-goaldrift-pilot --quiet
echo "✓ Cloud Run deleted"

# B3. Delete Spanner instance (also deletes risk-platform-db and all data)
gcloud spanner instances delete pilot-instance \
  --project=realai-goaldrift-pilot --quiet
echo "✓ Spanner deleted"

# B4. Delete Pub/Sub subscriptions and topics
gcloud pubsub subscriptions delete agentic-ats-sub containment-signals-sub \
  --project=realai-goaldrift-pilot --quiet
gcloud pubsub topics delete agentic-ats containment-signals \
  --project=realai-goaldrift-pilot --quiet
echo "✓ Pub/Sub deleted"

# B5. Delete Cloud Scheduler job
gcloud scheduler jobs delete daily-risk-report \
  --project=realai-goaldrift-pilot --location=us-central1 --quiet
echo "✓ Scheduler deleted"

# B6. Delete GCS buckets
gsutil -m rm -r gs://realai-pilot-portal
gsutil -m rm -r gs://realai-pilot-audit-worm
gsutil -m rm -r gs://realai-pilot-dataflow
echo "✓ GCS buckets deleted"

# B7. Delete Artifact Registry repository
gcloud artifacts repositories delete pilot-registry \
  --location=us-central1 --project=realai-goaldrift-pilot --quiet
echo "✓ Artifact Registry deleted"

# B8. Delete service accounts
gcloud iam service-accounts delete \
  pilot-agent-sa@realai-goaldrift-pilot.iam.gserviceaccount.com \
  --project=realai-goaldrift-pilot --quiet
gcloud iam service-accounts delete \
  dataflow-worker-sa@realai-goaldrift-pilot.iam.gserviceaccount.com \
  --project=realai-goaldrift-pilot --quiet
echo "✓ Service accounts deleted"

# B9. Nuclear option — delete the entire GCP project
# WARNING: This is completely irreversible and removes all resources + billing.
# gcloud projects delete realai-goaldrift-pilot --quiet
# echo "✓ Project deleted — billing stopped immediately"

echo "
✓ Full teardown complete.
Monthly cost: \$0
(A GCP project with no active resources incurs no charges)
"
```

---

## Resuming After a Pause

If you paused with Option A and want to run tests again:

```bash
# 1. Resume Scheduler
gcloud scheduler jobs resume daily-risk-report \
  --project=realai-goaldrift-pilot --location=us-central1

# 2. Cloud Run auto-scales on first request — no action needed

# 3. Spanner at 100 PU is already active — no action needed

# 4. Start Dataflow again when needed (follow Section 4A above)

# 5. Re-publish simulation events
python3 Pilot/simulations/publish_to_pubsub.py \
  --project=realai-goaldrift-pilot \
  --topic=agentic-ats
```

---

## Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| `ZONE_RESOURCE_POOL_EXHAUSTED` | GCP capacity in us-central1 | Use `--region=us-east1 --zone=us-east1-b` |
| API returns `404 Database not found` | Wrong `GCP_PROJECT` env var | Verify Cloud Run env vars in Console |
| Spanner empty after 90 s wait | Dataflow workers not yet processing | Wait 2 more min; check Dataflow logs |
| Portal shows "No incidents found" | Dataflow hasn't written to Spanner yet | Run Section 4 first |
| Pub/Sub pull returns empty | Events already acked or Dataflow consumed them | Check subscription backlog in GCP Console |
| `PERMISSION_DENIED` on Pub/Sub | Dataflow SA missing subscriber role | Run: `gcloud pubsub subscriptions add-iam-policy-binding agentic-ats-sub --member="serviceAccount:dataflow-worker-sa@realai-goaldrift-pilot.iam.gserviceaccount.com" --role=roles/pubsub.subscriber --project=realai-goaldrift-pilot` |
| Cloud Run cold start timeout | min-instances=0; first request takes ~5 s | Wait 5 s and retry the curl |
| `watch: command not found` | `watch` is Linux-only, not in macOS | Use the `while true; do ... sleep 30; done` loop shown in Step 4B |
| Portal API calls show ECONNREFUSED | Vite proxy can't reach local API | Portal in GCS calls Cloud Run directly — this only applies to local dev |
