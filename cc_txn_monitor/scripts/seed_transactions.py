"""Seed BigQuery with synthetic credit card transactions.

Generates 2000 transactions with ~15% deliberately anomalous ones.

Usage:
    pip install google-cloud-bigquery faker
    python3 scripts/seed_transactions.py
"""

import random
import uuid
from datetime import datetime, timedelta, timezone

from faker import Faker
from google.cloud import bigquery

PROJECT = "cc-txn-monitor-prod"
DATASET = "transactions"
TABLE = "synthetic_transactions"

fake = Faker()
rng = random.Random(42)

MERCHANT_CATEGORIES = [
    "GROCERY", "RESTAURANT", "FUEL", "TRAVEL", "HOTEL",
    "ELECTRONICS", "CLOTHING", "HEALTHCARE", "ENTERTAINMENT",
    "ONLINE_RETAIL", "GAMBLING", "CRYPTOCURRENCY", "WIRE_TRANSFER",
    "ATM", "SUBSCRIPTION", "UTILITIES",
]

HIGH_RISK_CATEGORIES = {"GAMBLING", "CRYPTOCURRENCY", "WIRE_TRANSFER"}

CHANNELS = ["POS", "ONLINE", "ATM", "MOBILE", "CONTACTLESS"]
TXN_TYPES = ["PURCHASE", "WITHDRAWAL", "TRANSFER", "REFUND"]
COUNTRIES = ["US", "US", "US", "US", "US", "GB", "CA", "MX", "IN", "CN", "NG", "RU"]

# Generate a pool of 50 cards
CARDS = [
    {"card_id": str(uuid.uuid4()), "account_id": str(uuid.uuid4())}
    for _ in range(50)
]

AVG_AMOUNTS = {cat: rng.uniform(20, 300) for cat in MERCHANT_CATEGORIES}
AVG_AMOUNTS.update({"ATM": 150, "WIRE_TRANSFER": 800, "CRYPTOCURRENCY": 500})


def make_normal_transaction(card: dict, ts: datetime) -> dict:
    category = rng.choice([c for c in MERCHANT_CATEGORIES if c not in HIGH_RISK_CATEGORIES])
    avg = AVG_AMOUNTS[category]
    amount = round(max(1.0, rng.gauss(avg, avg * 0.3)), 2)
    return {
        "transaction_id": str(uuid.uuid4()),
        "card_id": card["card_id"],
        "account_id": card["account_id"],
        "merchant_id": str(uuid.uuid4()),
        "merchant_name": fake.company(),
        "merchant_category": category,
        "merchant_country": "US",
        "amount": amount,
        "currency": "USD",
        "transaction_timestamp": ts.isoformat(),
        "transaction_type": "PURCHASE",
        "channel": rng.choice(["POS", "CONTACTLESS", "MOBILE"]),
        "ip_address": fake.ipv4(),
        "device_fingerprint": fake.md5(),
        "is_flagged": False,
        "risk_score": round(rng.uniform(0, 20), 2),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }


def make_anomalous_transaction(card: dict, ts: datetime, anomaly_type: str) -> dict:
    txn = make_normal_transaction(card, ts)
    txn["is_flagged"] = True

    if anomaly_type == "velocity":
        # Multiple rapid transactions
        txn["risk_score"] = round(rng.uniform(75, 95), 2)
        txn["channel"] = "ONLINE"

    elif anomaly_type == "high_amount":
        avg = AVG_AMOUNTS.get(txn["merchant_category"], 100)
        txn["amount"] = round(avg * rng.uniform(6, 15), 2)
        txn["risk_score"] = round(rng.uniform(70, 90), 2)

    elif anomaly_type == "foreign":
        txn["merchant_country"] = rng.choice(["NG", "RU", "CN", "IN"])
        txn["risk_score"] = round(rng.uniform(65, 85), 2)

    elif anomaly_type == "high_risk_merchant":
        txn["merchant_category"] = rng.choice(list(HIGH_RISK_CATEGORIES))
        txn["amount"] = round(rng.uniform(200, 2000), 2)
        txn["risk_score"] = round(rng.uniform(70, 95), 2)

    elif anomaly_type == "round_amount":
        txn["amount"] = float(rng.choice([100, 200, 300, 500, 1000, 2000]))
        txn["channel"] = "ONLINE"
        txn["risk_score"] = round(rng.uniform(50, 70), 2)

    elif anomaly_type == "night_time":
        night_ts = ts.replace(hour=rng.randint(1, 4), minute=rng.randint(0, 59))
        txn["transaction_timestamp"] = night_ts.isoformat()
        txn["risk_score"] = round(rng.uniform(40, 65), 2)

    return txn


def generate_transactions(n: int = 2000) -> list[dict]:
    rows = []
    base_time = datetime.now(timezone.utc) - timedelta(days=30)
    anomaly_types = ["velocity", "high_amount", "foreign", "high_risk_merchant", "round_amount", "night_time"]

    for i in range(n):
        card = rng.choice(CARDS)
        ts = base_time + timedelta(minutes=rng.randint(0, 43200))  # spread over 30 days

        # ~15% anomalous
        if rng.random() < 0.15:
            txn = make_anomalous_transaction(card, ts, rng.choice(anomaly_types))
        else:
            txn = make_normal_transaction(card, ts)

        rows.append(txn)

    return rows


def seed_bigquery():
    client = bigquery.Client(project=PROJECT)
    table_ref = f"{PROJECT}.{DATASET}.{TABLE}"

    print(f"Generating 2000 synthetic transactions...")
    rows = generate_transactions(2000)

    flagged = sum(1 for r in rows if r["is_flagged"])
    print(f"  Normal: {len(rows) - flagged} | Anomalous: {flagged} ({flagged/len(rows)*100:.1f}%)")

    print(f"Inserting into BigQuery {table_ref}...")
    errors = client.insert_rows_json(table_ref, rows)

    if errors:
        print(f"Errors: {errors[:3]}")
    else:
        print(f"✓ {len(rows)} transactions seeded into BigQuery")


if __name__ == "__main__":
    seed_bigquery()
