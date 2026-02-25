# Non-Prod Environment Configuration
## Project: `cc-txn-monitor-prod` (Environment: Development)

> **Purpose**: This project is designated as a **non-production development environment**
> for building and testing the CC Transaction Monitoring AI Platform.
> All resources are scaled down and governed for OPEX control.

---

## Environment Tags & Labels

| Attribute | Value |
|---|---|
| `environment` | `development` |
| `team` | `ai-platform` |
| `cost-center` | `rd` |
| `managed-by` | `isthiruv` |

Applied to: Project, BigQuery dataset, GCS buckets, Artifact Registry.

---

## Resource Scaling (Non-Prod vs Production)

| Service | Prod Config | **Non-Prod Config** | Monthly Savings |
|---|---|---|---|
| Cloud Spanner | 1 node (1000 PU) | **100 Processing Units** | **~$585/mo** |
| GKE Autopilot | Steady workload | **Scale to zero when idle** | ~$150/mo |
| Vertex AI Vector Search | n1-standard-16 × 2 replicas | **n1-standard-16 × 1 replica** | ~$80/mo |
| AlloyDB | 4 vCPU primary | **Not provisioned (use Cloud SQL for dev)** | ~$380/mo |
| Cloud Run | min-instances=1 | **min-instances=0** | ~$30/mo |
| BigQuery | 7-day time travel | **48-hour time travel** | ~$10/mo |
| **Total estimate** | ~$2,100/mo | **~$400-600/mo** | **~$1,500/mo** |

---

## Services Disabled for Non-Prod

The following APIs are disabled until actively needed:

```bash
# Re-enable when ready to build streaming pipeline:
gcloud services enable dataflow.googleapis.com --project=cc-txn-monitor-prod
```

| API | Reason Disabled |
|---|---|
| `dataflow.googleapis.com` | Streaming pipeline not yet built |

---

## GCS Lifecycle Policies (Cost Control)

| Bucket | 30 days | 180 days |
|---|---|---|
| `cc-txn-monitor-prod-rag` | Move to Nearline | Delete |
| `cc-txn-monitor-prod-reports` | Move to Nearline | Delete |
| `cc-txn-monitor-prod-cypher` | — | Delete after 90 days |

---

## Billing Budget

| Setting | Value |
|---|---|
| Budget | **$300 USD / month** |
| Alert at 50% | Email notification ($150) |
| Alert at 80% | Email notification ($240) |
| Alert at 100% | Email notification ($300) |
| Alert at 120% | Email notification ($360) — action required |

### ⚠️ Manual Setup Required
The billing budget must be set via the Console (CLI limitation with personal billing accounts):

1. Go to → https://console.cloud.google.com/billing/019C50-0460EA-049A88/budgets
2. Click **"Create Budget"**
3. Set:
   - Name: `CC Monitor Non-Prod Budget`
   - Scope: Project `cc-txn-monitor-prod`
   - Amount: `$300`
   - Alerts: 50%, 80%, 100%, 120%
   - Email alerts to: `isthiruv@gmail.com`

---

## IAM Access Control

Only the following principals have access:

| Principal | Role | Purpose |
|---|---|---|
| `isthiruv@gmail.com` | `roles/owner` | Project owner |
| `cc-agent-sa@...` | Specific roles only | Agent service account |
| GCP Service Agents | Auto-managed | Internal GCP services |

**No external users, no allUsers, no allAuthenticatedUsers.**

---

## Non-Prod Best Practices Checklist

- [x] Project labeled with `environment=development`
- [x] Spanner scaled to 100 Processing Units (minimum)
- [x] BigQuery time travel reduced to 48 hours
- [x] GCS lifecycle policies set (Nearline → Delete)
- [x] Dataflow API disabled (not yet needed)
- [x] All resources labelled for cost attribution
- [x] GKE Autopilot (auto-scales to zero when no pods running)
- [ ] Billing budget $300/mo alerts configured **(manual — see above)**
- [ ] AlloyDB NOT provisioned (use Cloud SQL Postgres for dev testing)
- [ ] Vertex AI Vector Search deployment: scale to 1 replica only
- [ ] Cloud Run: set `--min-instances=0` when deploying

---

## Promoting to Production

When ready to promote to production:

```bash
# 1. Create separate prod project (never re-use this project)
gcloud projects create cc-txn-monitor-prod-v2 --name="CC Transaction Monitor PROD"

# 2. Scale Spanner back up
gcloud spanner instances update cc-monitor-instance --nodes=3

# 3. Re-enable all APIs
gcloud services enable dataflow.googleapis.com

# 4. Apply prod labels
gcloud alpha projects update cc-txn-monitor-prod-v2 \
  --update-labels=environment=production

# 5. Increase budget to $2,500/mo with PagerDuty alerts
```

---

## Quick Cost Check Commands

```bash
# Check current Spanner processing units
gcloud spanner instances describe cc-monitor-instance \
  --project=cc-txn-monitor-prod \
  --format="value(processingUnits)"

# Check GKE resource usage (should be minimal when idle)
kubectl top nodes
kubectl top pods -n cc-agents

# Check BigQuery on-demand query cost estimate
bq query --dry_run --use_legacy_sql=false \
  'SELECT COUNT(*) FROM `cc-txn-monitor-prod.transactions.synthetic_transactions`'

# List active services
gcloud services list --project=cc-txn-monitor-prod \
  --filter="state:ENABLED" --format="value(config.name)"
```
