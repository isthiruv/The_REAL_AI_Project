#!/usr/bin/env python3
"""
GCP Connectivity Validator + BigQuery Setup
Run: python3 gcp_validate.py
"""
import sys
import json
import subprocess
from datetime import datetime

PROJECT = "tmtest-488411"
REGION  = "us-central1"
DATASET = "transactions"

def run(cmd, capture=True):
    """Run a shell command and return (ok, output)."""
    try:
        result = subprocess.run(
            cmd, shell=True, capture_output=capture,
            text=True, timeout=30
        )
        return result.returncode == 0, (result.stdout + result.stderr).strip()
    except subprocess.TimeoutExpired:
        return False, "TIMEOUT"
    except Exception as e:
        return False, str(e)

def check(label, ok, detail=""):
    icon = "✅" if ok else "❌"
    print(f"  {icon}  {label}")
    if detail:
        for line in detail.splitlines()[:3]:
            if line.strip():
                print(f"       {line.strip()}")
    return ok

def section(title):
    print(f"\n{'='*55}")
    print(f"  {title}")
    print(f"{'='*55}")

# ── 1. gcloud path ─────────────────────────────────────────
section("1. Tool Availability")
ok, out = run("which gcloud || echo /opt/homebrew/share/google-cloud-sdk/bin/gcloud")
gcloud = out.strip() if ok else "/opt/homebrew/share/google-cloud-sdk/bin/gcloud"
ok, ver = run(f"{gcloud} version 2>&1 | head -1")
check("gcloud CLI", ok, ver)

ok, out = run("which bq || echo /opt/homebrew/share/google-cloud-sdk/bin/bq")
bq = out.strip() if ok else "/opt/homebrew/share/google-cloud-sdk/bin/bq"
ok, ver = run(f"{bq} version 2>&1")
check("bq CLI", ok, ver[:80])

ok, out = run("python3 -c 'import google.cloud.bigquery; print(google.cloud.bigquery.__version__)' 2>&1")
check("google-cloud-bigquery Python SDK", ok, out)

# ── 2. Authentication ─────────────────────────────────────
section("2. Authentication")
ok, out = run(f"{gcloud} auth list --filter=status:ACTIVE --format='value(account)' 2>&1")
check("Active gcloud account", ok and "isthiruv" in out, out)

ok, out = run("cat ~/.config/gcloud/application_default_credentials.json 2>&1 | python3 -c \"import sys,json; d=json.load(sys.stdin); print(d.get('client_id','')[:30])\" 2>&1")
check("Application Default Credentials", ok, out)

# ── 3. Project + Billing ──────────────────────────────────
section("3. Project & Billing")
ok, out = run(f"{gcloud} config get-value project 2>&1")
check(f"Active project = {PROJECT}", ok and PROJECT in out, out)

ok, out = run(f"{gcloud} billing projects describe {PROJECT} --format='value(billingEnabled)' 2>&1")
check("Billing enabled", ok and "True" in out, out)

# ── 4. APIs enabled check ─────────────────────────────────
section("4. Required APIs")
apis = [
    "bigquery.googleapis.com",
    "pubsub.googleapis.com",
    "secretmanager.googleapis.com",
    "run.googleapis.com",
    "container.googleapis.com",
    "compute.googleapis.com",
    "aiplatform.googleapis.com",
]
for api in apis:
    ok, out = run(f"{gcloud} services list --project={PROJECT} --filter='name:{api}' --format='value(state)' 2>&1")
    check(api.replace(".googleapis.com", ""), ok and "ENABLED" in out)

# ── 5. BigQuery connectivity via Python SDK ───────────────
section("5. BigQuery — Python SDK Connectivity")
try:
    from google.cloud import bigquery
    client = bigquery.Client(project=PROJECT)
    datasets = list(client.list_datasets())
    check("BigQuery client created", True, f"Project: {PROJECT}")
    check("List datasets", True, f"Found {len(datasets)} dataset(s): {[d.dataset_id for d in datasets]}")

    # Try creating the dataset
    section("6. BigQuery — Creating Dataset & Tables")
    dataset_id = f"{PROJECT}.{DATASET}"
    try:
        dataset = bigquery.Dataset(dataset_id)
        dataset.location = "US"
        dataset.description = "Credit card transaction monitoring"
        dataset = client.create_dataset(dataset, exists_ok=True)
        check(f"Dataset '{DATASET}' created/exists", True, dataset_id)
    except Exception as e:
        check(f"Dataset '{DATASET}' creation", False, str(e))

    # Create synthetic_transactions table
    tables = {
        "synthetic_transactions": [
            bigquery.SchemaField("transaction_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("card_id", "STRING"),
            bigquery.SchemaField("account_id", "STRING"),
            bigquery.SchemaField("merchant_id", "STRING"),
            bigquery.SchemaField("merchant_name", "STRING"),
            bigquery.SchemaField("merchant_category", "STRING"),
            bigquery.SchemaField("merchant_country", "STRING"),
            bigquery.SchemaField("amount", "FLOAT"),
            bigquery.SchemaField("currency", "STRING"),
            bigquery.SchemaField("transaction_timestamp", "TIMESTAMP"),
            bigquery.SchemaField("transaction_type", "STRING"),
            bigquery.SchemaField("channel", "STRING"),
            bigquery.SchemaField("ip_address", "STRING"),
            bigquery.SchemaField("device_fingerprint", "STRING"),
            bigquery.SchemaField("is_flagged", "BOOL"),
            bigquery.SchemaField("risk_score", "FLOAT"),
            bigquery.SchemaField("risk_factors", "STRING"),
            bigquery.SchemaField("created_at", "TIMESTAMP"),
        ],
        "alerts": [
            bigquery.SchemaField("alert_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("transaction_id", "STRING"),
            bigquery.SchemaField("card_id", "STRING"),
            bigquery.SchemaField("account_id", "STRING"),
            bigquery.SchemaField("risk_score", "FLOAT"),
            bigquery.SchemaField("risk_level", "STRING"),
            bigquery.SchemaField("risk_factors", "STRING"),
            bigquery.SchemaField("explanation", "STRING"),
            bigquery.SchemaField("agent_version", "STRING"),
            bigquery.SchemaField("status", "STRING"),
            bigquery.SchemaField("created_at", "TIMESTAMP"),
            bigquery.SchemaField("resolved_at", "TIMESTAMP"),
            bigquery.SchemaField("resolved_by", "STRING"),
        ],
        "agent_metrics": [
            bigquery.SchemaField("run_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("agent_name", "STRING"),
            bigquery.SchemaField("transaction_id", "STRING"),
            bigquery.SchemaField("latency_ms", "INTEGER"),
            bigquery.SchemaField("tokens_used", "INTEGER"),
            bigquery.SchemaField("tool_calls", "INTEGER"),
            bigquery.SchemaField("risk_score", "FLOAT"),
            bigquery.SchemaField("ground_truth_label", "BOOL"),
            bigquery.SchemaField("created_at", "TIMESTAMP"),
        ],
    }

    partitioning = {
        "synthetic_transactions": bigquery.TimePartitioning(
            type_=bigquery.TimePartitioningType.DAY,
            field="transaction_timestamp",
        )
    }
    clustering = {
        "synthetic_transactions": ["merchant_category", "card_id"],
    }

    for tbl_name, schema in tables.items():
        try:
            tbl_ref = f"{PROJECT}.{DATASET}.{tbl_name}"
            table = bigquery.Table(tbl_ref, schema=schema)
            if tbl_name in partitioning:
                table.time_partitioning = partitioning[tbl_name]
            if tbl_name in clustering:
                table.clustering_fields = clustering[tbl_name]
            client.create_table(table, exists_ok=True)
            check(f"Table '{tbl_name}'", True, tbl_ref)
        except Exception as e:
            check(f"Table '{tbl_name}'", False, str(e))

    # Insert one synthetic test row
    section("7. BigQuery — Insert Test Row")
    try:
        test_row = {
            "transaction_id": "TEST-001",
            "card_id": "CARD-XYZ",
            "account_id": "ACCT-001",
            "merchant_id": "MERCH-001",
            "merchant_name": "Test Merchant",
            "merchant_category": "ONLINE_RETAIL",
            "merchant_country": "US",
            "amount": 99.99,
            "currency": "USD",
            "transaction_timestamp": datetime.utcnow().isoformat(),
            "transaction_type": "PURCHASE",
            "channel": "ONLINE",
            "ip_address": "192.168.1.1",
            "device_fingerprint": "fp-abc123",
            "is_flagged": False,
            "risk_score": 12.5,
            "risk_factors": "[]",
            "created_at": datetime.utcnow().isoformat(),
        }
        errors = client.insert_rows_json(
            f"{PROJECT}.{DATASET}.synthetic_transactions", [test_row]
        )
        check("Insert test transaction row", errors == [], str(errors) if errors else "Row inserted OK")
    except Exception as e:
        check("Insert test row", False, str(e))

    # Verify query
    try:
        query = f"SELECT COUNT(*) as cnt FROM `{PROJECT}.{DATASET}.synthetic_transactions`"
        result = list(client.query(query).result())
        check("Query synthetic_transactions", True, f"Row count: {result[0].cnt}")
    except Exception as e:
        check("Query synthetic_transactions", False, str(e))

except ImportError:
    check("google-cloud-bigquery", False, "Not installed — run: pip3 install google-cloud-bigquery")
except Exception as e:
    check("BigQuery SDK connection", False, str(e))

# ── Summary ────────────────────────────────────────────────
section("SUMMARY")
print("""
  Next steps after validation:
  ① Pub/Sub topics   → run Phase 5
  ② Cloud Storage    → run Phase 11
  ③ Secret Manager   → run Phase 9
  ④ VPC / GKE        → run Phase 2+9 (requires compute quota)
  ⑤ Cloud Spanner    → requires explicit approval (cost ~$650/mo)
""")
