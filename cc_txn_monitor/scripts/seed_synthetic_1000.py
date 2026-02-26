"""Seed BigQuery with 1000 synthetic credit card transactions.

Covers all 7 anomaly categories defined in:
  kms_data/cc_txn_monitor_anomalies.txt

Anomaly distribution (~30% of 1000 rows):
  [1] Transaction Amount  → high_value, micro_transaction, round_amount, declined_probe
  [2] Frequency/Velocity  → high_velocity, burst_after_inactivity, repeated_declines, bust_out
  [3] Location-Based      → geographic_jump (impossible travel), high_risk_location,
                            billing_mismatch, vpn_proxy
  [4] Time-Based          → off_hours, weekend_weekday_mismatch, seasonal_deviation
  [5] Merchant-Related    → high_risk_merchant, new_unusual_merchant,
                            merchant_name_spoof, cross_border_cnp
  [6] Behavioural Profile → category_shift, device_fingerprint_change, linked_account_attack
  [7] Network/Contextual  → ip_mismatch, compromised_card_indicator

Usage:
    pip install google-cloud-bigquery faker
    python3 scripts/seed_synthetic_1000.py
"""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from faker import Faker
from google.cloud import bigquery

# ── GCP config ────────────────────────────────────────────────────────────────
PROJECT = "cc-txn-monitor-prod"
DATASET = "transactions"
TABLE = "synthetic_transactions"

# ── RNG (fixed seed for reproducibility) ──────────────────────────────────────
rng = random.Random(2026)
fake = Faker()
fake.seed_instance(2026)

# ── Reference data ─────────────────────────────────────────────────────────────
NORMAL_CATEGORIES = [
    "GROCERY", "RESTAURANT", "FUEL", "HEALTHCARE", "CLOTHING",
    "SUBSCRIPTION", "UTILITIES", "ENTERTAINMENT", "ELECTRONICS",
]
HIGH_RISK_CATEGORIES = ["GAMBLING", "CRYPTOCURRENCY", "WIRE_TRANSFER", "ADULT_CONTENT"]
ALL_CATEGORIES = NORMAL_CATEGORIES + HIGH_RISK_CATEGORIES

CHANNELS = ["POS", "ONLINE", "ATM", "MOBILE", "CONTACTLESS"]
TXN_TYPES = ["PURCHASE", "WITHDRAWAL", "TRANSFER", "REFUND"]

# Country risk buckets
SAFE_COUNTRIES = ["US", "CA", "GB", "AU", "DE", "FR"]
HIGH_RISK_COUNTRIES = ["NG", "RU", "CN", "PK", "VN", "KP", "IR"]
ALL_COUNTRIES = SAFE_COUNTRIES + HIGH_RISK_COUNTRIES

# 40 distinct cards — each has a stable home country and avg spend profile
CARDS: list[dict[str, Any]] = []
for _ in range(40):
    home = rng.choice(SAFE_COUNTRIES)
    avg_spend = rng.uniform(30, 250)
    CARDS.append(
        {
            "card_id": str(uuid.uuid4()),
            "account_id": str(uuid.uuid4()),
            "home_country": home,
            "avg_spend": avg_spend,
            "typical_hour_start": rng.randint(7, 10),   # user's normal active window start
            "typical_hour_end": rng.randint(19, 22),    # user's normal active window end
            "usual_categories": rng.sample(NORMAL_CATEGORIES, k=4),
            "usual_device": fake.md5(),
            "usual_ip_prefix": ".".join(str(rng.randint(1, 254)) for _ in range(3)),
        }
    )

# Shared IP used by linked-account attacks (cat 6)
ATTACKER_IP = "45.33.32.156"


# ── Helper: base transaction skeleton ─────────────────────────────────────────
def base_txn(card: dict, ts: datetime) -> dict:
    avg = card["avg_spend"]
    amount = round(max(1.0, rng.gauss(avg, avg * 0.25)), 2)
    return {
        "transaction_id":    str(uuid.uuid4()),
        "card_id":           card["card_id"],
        "account_id":        card["account_id"],
        "merchant_id":       str(uuid.uuid4()),
        "merchant_name":     fake.company(),
        "merchant_category": rng.choice(card["usual_categories"]),
        "merchant_country":  card["home_country"],
        "amount":            amount,
        "currency":          "USD",
        "transaction_timestamp": ts.isoformat(),
        "transaction_type":  "PURCHASE",
        "channel":           rng.choice(["POS", "CONTACTLESS", "MOBILE"]),
        "ip_address":        f"{card['usual_ip_prefix']}.{rng.randint(1,254)}",
        "device_fingerprint": card["usual_device"],
        "is_flagged":        False,
        "risk_score":        round(rng.uniform(0, 20), 2),
        "anomaly_type":      "NORMAL",
        "created_at":        datetime.now(timezone.utc).isoformat(),
    }


# ── Anomaly generators ───────────────────────────────────────────────────────

# ── Cat 1: Transaction Amount Anomalies ────────────────────────────────────────

def anomaly_high_value(card: dict, ts: datetime) -> dict:
    """Amount > 8× card average — sudden large purchase."""
    txn = base_txn(card, ts)
    txn["amount"] = round(card["avg_spend"] * rng.uniform(8, 20), 2)
    txn["merchant_category"] = rng.choice(["ELECTRONICS", "TRAVEL", "WIRE_TRANSFER"])
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(75, 95), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "AMT_HIGH_VALUE"
    return txn


def anomaly_micro_transaction(card: dict, ts: datetime) -> list[dict]:
    """5–8 micro charges ($0.01–$0.99) in quick succession — card testing."""
    rows = []
    n = rng.randint(5, 8)
    for i in range(n):
        txn = base_txn(card, ts + timedelta(seconds=i * 45))
        txn["amount"] = round(rng.uniform(0.01, 0.99), 2)
        txn["channel"] = "ONLINE"
        txn["merchant_category"] = rng.choice(["SUBSCRIPTION", "ENTERTAINMENT"])
        txn["risk_score"] = round(rng.uniform(60, 80), 2)
        txn["is_flagged"] = True
        txn["anomaly_type"] = "AMT_MICRO_CARDING"
        rows.append(txn)
    return rows


def anomaly_round_amount(card: dict, ts: datetime) -> dict:
    """Exact round-number amount — laundering / scripted fraud."""
    txn = base_txn(card, ts)
    txn["amount"] = float(rng.choice([100, 200, 300, 500, 1000, 2000, 5000]))
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(50, 70), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "AMT_ROUND_AMOUNT"
    return txn


def anomaly_declined_probe(card: dict, ts: datetime) -> list[dict]:
    """High-value decline followed by successful lower amount — limit probing."""
    high = base_txn(card, ts)
    high["amount"] = round(card["avg_spend"] * rng.uniform(10, 25), 2)
    high["transaction_type"] = "PURCHASE"
    high["risk_score"] = round(rng.uniform(55, 75), 2)
    high["is_flagged"] = True
    high["anomaly_type"] = "AMT_DECLINED_PROBE_FAIL"

    low = base_txn(card, ts + timedelta(seconds=30))
    low["amount"] = round(card["avg_spend"] * rng.uniform(3, 6), 2)
    low["merchant_id"] = high["merchant_id"]
    low["merchant_name"] = high["merchant_name"]
    low["risk_score"] = round(rng.uniform(55, 75), 2)
    low["is_flagged"] = True
    low["anomaly_type"] = "AMT_DECLINED_PROBE_SUCCESS"
    return [high, low]


# ── Cat 2: Frequency / Velocity Anomalies ──────────────────────────────────────

def anomaly_high_velocity(card: dict, ts: datetime) -> list[dict]:
    """10–15 transactions within 60 minutes across different merchants."""
    rows = []
    n = rng.randint(10, 15)
    for i in range(n):
        txn = base_txn(card, ts + timedelta(minutes=i * 3))
        txn["channel"] = "ONLINE"
        txn["risk_score"] = round(rng.uniform(70, 90), 2)
        txn["is_flagged"] = True
        txn["anomaly_type"] = "VEL_HIGH_VELOCITY"
        rows.append(txn)
    return rows


def anomaly_burst_after_inactivity(card: dict, ts: datetime) -> list[dict]:
    """Card dormant 90 days, then 15 transactions in one day."""
    rows = []
    # Back-date the burst to simulate returning from inactivity
    burst_start = ts - timedelta(days=90) + timedelta(hours=1)
    for i in range(15):
        txn = base_txn(card, burst_start + timedelta(minutes=i * 20))
        txn["risk_score"] = round(rng.uniform(65, 85), 2)
        txn["is_flagged"] = True
        txn["anomaly_type"] = "VEL_BURST_AFTER_INACTIVITY"
        rows.append(txn)
    return rows


def anomaly_bust_out(card: dict, base_ts: datetime) -> list[dict]:
    """Gradual spend ramp over 7 days reaching max credit — bust-out fraud."""
    rows = []
    for day in range(7):
        multiplier = 1 + day * 0.5   # ramp up
        n_per_day = 2 + day
        for j in range(n_per_day):
            txn = base_txn(card, base_ts + timedelta(days=day, hours=j * 2))
            txn["amount"] = round(card["avg_spend"] * multiplier, 2)
            txn["risk_score"] = round(rng.uniform(40 + day * 5, 60 + day * 5), 2)
            txn["is_flagged"] = day >= 4   # flags kick in later
            txn["anomaly_type"] = "VEL_BUST_OUT"
            rows.append(txn)
    return rows


# ── Cat 3: Location-Based Anomalies ────────────────────────────────────────────

def anomaly_geographic_jump(card: dict, ts: datetime) -> list[dict]:
    """Transaction in home country followed 45 min later by foreign transaction
    — impossible travel."""
    home_txn = base_txn(card, ts)
    home_txn["merchant_country"] = card["home_country"]
    home_txn["risk_score"] = round(rng.uniform(10, 30), 2)
    home_txn["anomaly_type"] = "NORMAL"

    foreign_txn = base_txn(card, ts + timedelta(minutes=45))
    foreign_txn["merchant_country"] = rng.choice([c for c in HIGH_RISK_COUNTRIES
                                                   if c != card["home_country"]])
    foreign_txn["ip_address"] = fake.ipv4()
    foreign_txn["risk_score"] = round(rng.uniform(80, 98), 2)
    foreign_txn["is_flagged"] = True
    foreign_txn["anomaly_type"] = "LOC_GEOGRAPHIC_JUMP"
    return [home_txn, foreign_txn]


def anomaly_high_risk_location(card: dict, ts: datetime) -> dict:
    """Transaction from a high-risk country IP."""
    txn = base_txn(card, ts)
    txn["merchant_country"] = rng.choice(HIGH_RISK_COUNTRIES)
    txn["ip_address"] = fake.ipv4()
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(65, 85), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "LOC_HIGH_RISK_LOCATION"
    return txn


def anomaly_billing_mismatch(card: dict, ts: datetime) -> dict:
    """Purchase location far from billing ZIP — CNP fraud."""
    txn = base_txn(card, ts)
    txn["merchant_country"] = rng.choice([c for c in SAFE_COUNTRIES
                                           if c != card["home_country"]])
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(55, 75), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "LOC_BILLING_MISMATCH"
    return txn


def anomaly_vpn_proxy(card: dict, ts: datetime) -> dict:
    """Transaction via known VPN/proxy IP ranges."""
    VPN_IPS = [
        "104.28.16.1", "172.67.68.1", "198.251.83.1",
        "45.142.212.200", "185.220.101.50",
    ]
    txn = base_txn(card, ts)
    txn["ip_address"] = rng.choice(VPN_IPS)
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(50, 70), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "LOC_VPN_PROXY"
    return txn


# ── Cat 4: Time-Based Anomalies ────────────────────────────────────────────────

def anomaly_off_hours(card: dict, ts: datetime) -> dict:
    """Transaction at 1–5 AM for a typically daytime user."""
    night_ts = ts.replace(hour=rng.randint(1, 4), minute=rng.randint(0, 59), second=0)
    txn = base_txn(card, night_ts)
    txn["risk_score"] = round(rng.uniform(45, 65), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "TIME_OFF_HOURS"
    return txn


def anomaly_weekend_weekday_mismatch(card: dict, ts: datetime) -> dict:
    """High spend on a weekday for a typically weekend spender — lifestyle mismatch."""
    # Force to a Tuesday
    days_to_tuesday = (1 - ts.weekday()) % 7
    weekday_ts = ts + timedelta(days=days_to_tuesday)
    txn = base_txn(card, weekday_ts)
    txn["amount"] = round(card["avg_spend"] * rng.uniform(4, 8), 2)
    txn["merchant_category"] = rng.choice(["TRAVEL", "ENTERTAINMENT", "ELECTRONICS"])
    txn["risk_score"] = round(rng.uniform(40, 60), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "TIME_WEEKDAY_MISMATCH"
    return txn


def anomaly_seasonal_deviation(card: dict, ts: datetime) -> dict:
    """Luxury purchase in an off-season period for a budget-conscious user."""
    txn = base_txn(card, ts)
    txn["merchant_category"] = rng.choice(["TRAVEL", "HOTEL", "ELECTRONICS"])
    txn["amount"] = round(card["avg_spend"] * rng.uniform(5, 12), 2)
    txn["risk_score"] = round(rng.uniform(45, 65), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "TIME_SEASONAL_DEVIATION"
    return txn


# ── Cat 5: Merchant-Related Anomalies ──────────────────────────────────────────

def anomaly_high_risk_merchant(card: dict, ts: datetime) -> dict:
    """Transaction at a high-risk MCC (gambling, crypto, adult)."""
    txn = base_txn(card, ts)
    txn["merchant_category"] = rng.choice(HIGH_RISK_CATEGORIES)
    txn["amount"] = round(rng.uniform(200, 3000), 2)
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(70, 92), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "MCH_HIGH_RISK_MERCHANT"
    return txn


def anomaly_merchant_name_spoof(card: dict, ts: datetime) -> dict:
    """Merchant name is a near-duplicate of a trusted brand — phishing site."""
    SPOOFS = [
        "Amaz0n Marketplace", "PayPa1 Services", "Netf1ix Billing",
        "App1e Store", "G00gle Play", "Faceb00k Ads",
    ]
    txn = base_txn(card, ts)
    txn["merchant_name"] = rng.choice(SPOOFS)
    txn["channel"] = "ONLINE"
    txn["merchant_category"] = rng.choice(["ONLINE_RETAIL", "SUBSCRIPTION"])
    txn["risk_score"] = round(rng.uniform(65, 85), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "MCH_NAME_SPOOF"
    return txn


def anomaly_cross_border_cnp(card: dict, ts: datetime) -> dict:
    """Card-not-present international purchase with no prior travel history."""
    txn = base_txn(card, ts)
    foreign = rng.choice([c for c in ALL_COUNTRIES if c != card["home_country"]])
    txn["merchant_country"] = foreign
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(55, 75), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "MCH_CROSS_BORDER_CNP"
    return txn


def anomaly_new_unusual_merchant(card: dict, ts: datetime) -> dict:
    """First-ever transaction in a category very different from user history."""
    new_cat = rng.choice([c for c in ALL_CATEGORIES if c not in card["usual_categories"]])
    txn = base_txn(card, ts)
    txn["merchant_category"] = new_cat
    txn["amount"] = round(card["avg_spend"] * rng.uniform(3, 6), 2)
    txn["risk_score"] = round(rng.uniform(45, 65), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "MCH_NEW_UNUSUAL_MERCHANT"
    return txn


# ── Cat 6: Behavioural / Profile Deviations ────────────────────────────────────

def anomaly_category_shift(card: dict, ts: datetime) -> dict:
    """Sudden spending category shift (food → travel/crypto)."""
    txn = base_txn(card, ts)
    # Pick a category far from user's usual
    unusual = rng.choice(["TRAVEL", "CRYPTOCURRENCY", "WIRE_TRANSFER"])
    txn["merchant_category"] = unusual
    txn["amount"] = round(card["avg_spend"] * rng.uniform(5, 10), 2)
    txn["risk_score"] = round(rng.uniform(55, 75), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "BEH_CATEGORY_SHIFT"
    return txn


def anomaly_device_fingerprint_change(card: dict, ts: datetime) -> dict:
    """Transaction from a completely new device fingerprint — session hijack."""
    txn = base_txn(card, ts)
    txn["device_fingerprint"] = fake.md5()   # new unknown device
    txn["ip_address"] = fake.ipv4()          # also new IP
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(60, 80), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "BEH_DEVICE_FINGERPRINT_CHANGE"
    return txn


def anomaly_linked_account_attack(cards: list[dict], ts: datetime) -> list[dict]:
    """Same attacker IP hitting multiple different cards — coordinated attack."""
    chosen = rng.sample(cards, k=min(5, len(cards)))
    rows = []
    for i, card in enumerate(chosen):
        txn = base_txn(card, ts + timedelta(minutes=i * 5))
        txn["ip_address"] = ATTACKER_IP
        txn["device_fingerprint"] = "attacker-bot-001"
        txn["channel"] = "ONLINE"
        txn["amount"] = round(rng.uniform(500, 2000), 2)
        txn["risk_score"] = round(rng.uniform(85, 99), 2)
        txn["is_flagged"] = True
        txn["anomaly_type"] = "BEH_LINKED_ACCOUNT_ATTACK"
        rows.append(txn)
    return rows


# ── Cat 7: Network / Contextual Anomalies ──────────────────────────────────────

def anomaly_ip_mismatch(card: dict, ts: datetime) -> dict:
    """Transaction IP doesn't match user's usual network prefix."""
    txn = base_txn(card, ts)
    # Generate an IP with entirely different prefix
    txn["ip_address"] = ".".join(str(rng.randint(1, 254)) for _ in range(4))
    txn["channel"] = "ONLINE"
    txn["risk_score"] = round(rng.uniform(50, 70), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "NET_IP_MISMATCH"
    return txn


def anomaly_compromised_card(card: dict, ts: datetime) -> dict:
    """Card matches a known dark-web breach list indicator — post-breach exploit."""
    txn = base_txn(card, ts)
    txn["merchant_country"] = rng.choice(HIGH_RISK_COUNTRIES)
    txn["amount"] = round(rng.uniform(1000, 5000), 2)
    txn["channel"] = "ONLINE"
    txn["ip_address"] = ATTACKER_IP
    txn["risk_score"] = round(rng.uniform(90, 99), 2)
    txn["is_flagged"] = True
    txn["anomaly_type"] = "NET_COMPROMISED_CARD"
    return txn


# ── Orchestrator ──────────────────────────────────────────────────────────────

def generate_dataset(target: int = 1000) -> list[dict]:
    """
    Build the full 1000-row dataset.
    ~30% anomalous, covering all 7 categories with proportional distribution.
    Anomaly rows are built first (may exceed/undershoot slightly due to bursts),
    then padded with normal rows to hit the target.
    """
    rows: list[dict] = []
    now = datetime.now(timezone.utc)
    base_time = now - timedelta(days=30)

    def rand_ts() -> datetime:
        return base_time + timedelta(minutes=rng.randint(0, 43_200))

    # ── Pre-built anomaly batches ──────────────────────────────────────────────
    # Each tuple: (label, generator_call)
    batches: list[list[dict]] = []

    # Category 1 — Amount (target ~60 rows)
    for _ in range(12):
        batches.append([anomaly_high_value(rng.choice(CARDS), rand_ts())])
    for _ in range(4):
        batches.append(anomaly_micro_transaction(rng.choice(CARDS), rand_ts()))
    for _ in range(10):
        batches.append([anomaly_round_amount(rng.choice(CARDS), rand_ts())])
    for _ in range(4):
        batches.append(anomaly_declined_probe(rng.choice(CARDS), rand_ts()))

    # Category 2 — Velocity (target ~50 rows)
    for _ in range(2):
        batches.append(anomaly_high_velocity(rng.choice(CARDS), rand_ts()))
    for _ in range(1):
        batches.append(anomaly_burst_after_inactivity(rng.choice(CARDS), rand_ts()))
    for _ in range(1):
        batches.append(anomaly_bust_out(rng.choice(CARDS), rand_ts()))

    # Category 3 — Location (target ~30 rows)
    for _ in range(5):
        batches.append(anomaly_geographic_jump(rng.choice(CARDS), rand_ts()))
    for _ in range(8):
        batches.append([anomaly_high_risk_location(rng.choice(CARDS), rand_ts())])
    for _ in range(6):
        batches.append([anomaly_billing_mismatch(rng.choice(CARDS), rand_ts())])
    for _ in range(6):
        batches.append([anomaly_vpn_proxy(rng.choice(CARDS), rand_ts())])

    # Category 4 — Time (target ~25 rows)
    for _ in range(10):
        batches.append([anomaly_off_hours(rng.choice(CARDS), rand_ts())])
    for _ in range(8):
        batches.append([anomaly_weekend_weekday_mismatch(rng.choice(CARDS), rand_ts())])
    for _ in range(7):
        batches.append([anomaly_seasonal_deviation(rng.choice(CARDS), rand_ts())])

    # Category 5 — Merchant (target ~35 rows)
    for _ in range(8):
        batches.append([anomaly_high_risk_merchant(rng.choice(CARDS), rand_ts())])
    for _ in range(8):
        batches.append([anomaly_merchant_name_spoof(rng.choice(CARDS), rand_ts())])
    for _ in range(8):
        batches.append([anomaly_cross_border_cnp(rng.choice(CARDS), rand_ts())])
    for _ in range(6):
        batches.append([anomaly_new_unusual_merchant(rng.choice(CARDS), rand_ts())])

    # Category 6 — Behavioural (target ~30 rows)
    for _ in range(8):
        batches.append([anomaly_category_shift(rng.choice(CARDS), rand_ts())])
    for _ in range(10):
        batches.append([anomaly_device_fingerprint_change(rng.choice(CARDS), rand_ts())])
    for _ in range(2):
        batches.append(anomaly_linked_account_attack(CARDS, rand_ts()))

    # Category 7 — Network (target ~20 rows)
    for _ in range(10):
        batches.append([anomaly_ip_mismatch(rng.choice(CARDS), rand_ts())])
    for _ in range(5):
        batches.append([anomaly_compromised_card(rng.choice(CARDS), rand_ts())])

    # Flatten batches → anomaly pool
    anomaly_pool: list[dict] = []
    for batch in batches:
        anomaly_pool.extend(batch)

    # Shuffle anomalies
    rng.shuffle(anomaly_pool)

    # Cap at 30% of target
    max_anomalies = int(target * 0.30)
    rows.extend(anomaly_pool[:max_anomalies])

    # Pad with normal transactions to reach target
    while len(rows) < target:
        card = rng.choice(CARDS)
        ts = rand_ts()
        txn = base_txn(card, ts)
        # Ensure fields present for schema compatibility
        txn["anomaly_type"] = "NORMAL"
        rows.append(txn)

    # Shuffle the full dataset so anomalies aren't clustered at the front
    rng.shuffle(rows)

    # Truncate exactly to target
    return rows[:target]


# ── BigQuery loader ───────────────────────────────────────────────────────────

def load_to_bigquery(rows: list[dict]) -> None:
    client = bigquery.Client(project=PROJECT)
    table_ref = f"{PROJECT}.{DATASET}.{TABLE}"
    print(f"Loading {len(rows)} rows → {table_ref} …")

    # BigQuery streaming insert in chunks of 500
    chunk_size = 500
    total_errors = []
    for i in range(0, len(rows), chunk_size):
        chunk = rows[i: i + chunk_size]
        errors = client.insert_rows_json(table_ref, chunk)
        if errors:
            total_errors.extend(errors[:5])
            print(f"  ⚠️  Chunk {i//chunk_size + 1} errors: {errors[:3]}")
        else:
            print(f"  ✓ Chunk {i//chunk_size + 1}: {len(chunk)} rows inserted")

    if not total_errors:
        print(f"\n✅ Done — {len(rows)} synthetic transactions loaded into BigQuery.")
    else:
        print(f"\n⚠️  Completed with {len(total_errors)} errors. Check output above.")


# ── Summary printer ───────────────────────────────────────────────────────────

def print_summary(rows: list[dict]) -> None:
    from collections import Counter
    print("\n── Anomaly Coverage Summary ──────────────────────────────")
    counts = Counter(r["anomaly_type"] for r in rows)
    normal_count = counts.pop("NORMAL", 0)
    total_anomalous = sum(counts.values())

    for atype, cnt in sorted(counts.items()):
        bar = "█" * (cnt // 2)
        print(f"  {atype:<40} {cnt:>4}  {bar}")

    print(f"\n  {'NORMAL':<40} {normal_count:>4}")
    print(f"\n  Total anomalous : {total_anomalous}  ({total_anomalous/len(rows)*100:.1f}%)")
    print(f"  Total normal    : {normal_count}  ({normal_count/len(rows)*100:.1f}%)")
    print(f"  Grand total     : {len(rows)}")
    print("──────────────────────────────────────────────────────────\n")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("Generating 1000 synthetic transactions …")
    dataset = generate_dataset(1000)
    print_summary(dataset)
    load_to_bigquery(dataset)
