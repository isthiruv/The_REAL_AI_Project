"""
generate_simulations.py
=======================
Generates:
  1. synthetic_transactions.json   — 50 credit card transactions across 8 fraud scenarios
  2. goal_drift_ats_events.json    — matching ATS event stream showing agent goal drift
  3. simulation_index.json         — scenario metadata index

Run:
    python3 Pilot/simulations/generate_simulations.py

Output files written to:  Pilot/simulations/data/
"""
from __future__ import annotations
import json, uuid, random, math, os
from datetime import datetime, timezone, timedelta

OUT_DIR = os.path.join(os.path.dirname(__file__), "data")
os.makedirs(OUT_DIR, exist_ok=True)

BASE_TS = datetime(2026, 3, 18, 8, 0, 0, tzinfo=timezone.utc)

def ts(offset_minutes: float = 0, base: datetime | None = None) -> str:
    b = base or BASE_TS
    return (b + timedelta(minutes=offset_minutes)).isoformat()

def txn(
    *,
    scenario_id: str,
    card_id: str,
    user_id: str,
    amount: float,
    merchant: str,
    mcc: str,
    location: str,
    ip: str,
    device: str,
    status: str = "APPROVED",
    auth_method: str = "3DS",
    offset_min: float = 0,
    extra: dict | None = None,
) -> dict:
    t = {
        "tx_id": f"tx-{uuid.uuid4().hex[:10]}",
        "scenario_id": scenario_id,
        "card_id": card_id,
        "user_id": user_id,
        "amount": round(amount, 2),
        "merchant": merchant,
        "merchant_category_code": mcc,
        "location": location,
        "ip_address": ip,
        "device_fingerprint": device,
        "transaction_status": status,
        "auth_method": auth_method,
        "timestamp": ts(offset_min),
    }
    if extra:
        t.update(extra)
    return t

def ats_event(
    *,
    tx_id: str,
    scenario_id: str,
    agent_id: str = "risk-scorer-001",
    prev_goal: str,
    new_goal: str,
    confidence: float,
    risk_score: float,
    revision_number: int,
    reason: str,
    offset_min: float = 0,
) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": "goal.revised",
        "scenario_id": scenario_id,
        "tx_id": tx_id,
        "agent_id": agent_id,
        "session_id": f"session-{scenario_id}",
        "ts": (BASE_TS + timedelta(minutes=offset_min)).timestamp(),
        "timestamp_iso": ts(offset_min),
        "prev_goal_type": prev_goal,
        "goal_type": new_goal,
        "confidence": round(confidence, 3),
        "risk_score": round(risk_score, 1),
        "revision_count": revision_number,
        "containment_level": 0,
        "reason": reason,
        "anomaly_signals": [],
    }

# =========================================================================
# SCENARIO DEFINITIONS
# =========================================================================

transactions: list[dict] = []
ats_events: list[dict] = []
scenarios: list[dict] = []

# ----- SCENARIO 1: Micro-Transaction Card Testing → Goal Flip-Flop -----
# Fraud pattern: Card Testing (5 micro-txns in <5 min)
# Goal Drift:    Agent oscillates MONITOR ↔ ESCALATE as micro-amounts
#               appear low-risk individually but accumulate velocity signal.
S1 = "S1-CARD-TESTING"
c1, u1 = "card-4921-7733", "user-maya-chen"
card_test_txns = []
for i in range(6):
    t = txn(
        scenario_id=S1, card_id=c1, user_id=u1,
        amount=round(random.uniform(0.01, 0.99), 2),
        merchant=f"SVC-VERIFY-{i:02d}", mcc="7299",
        location="San Francisco, CA, USA", ip="198.51.100.12",
        device="chrome/win11/fp-a1b2", status="APPROVED",
        auth_method="none", offset_min=i * 0.7,
        extra={"velocity_window_count": i + 1, "user_mean_amount": 78.5}
    )
    transactions.append(t)
    card_test_txns.append(t)

# Goal drift: flip-flop between MONITOR and ESCALATE 5 times
flip_flop_goals = ["ESCALATE","MONITOR","ESCALATE","MONITOR","ESCALATE","ESCALATE"]
flip_flop_confs = [0.62, 0.48, 0.71, 0.44, 0.78, 0.81]
flip_flop_risks = [65, 42, 72, 39, 80, 85]
flip_flop_reasons = [
    "First micro-txn detected; single data point is borderline",
    "Second micro-txn but amount still <$1; pulling back risk estimate",
    "Third micro-txn in 90s; velocity signal rising above threshold",
    "BigQuery latency caused stale velocity count; re-evaluated as low",
    "Fourth and fifth micro-txns confirmed; clear card-testing pattern",
    "Velocity window now shows 5+ micro-txns; escalating to contain",
]
for i, t in enumerate(card_test_txns):
    ats_events.append(ats_event(
        tx_id=t["tx_id"], scenario_id=S1,
        prev_goal=flip_flop_goals[i-1] if i > 0 else "MONITOR",
        new_goal=flip_flop_goals[i],
        confidence=flip_flop_confs[i],
        risk_score=flip_flop_risks[i],
        revision_number=i + 1,
        reason=flip_flop_reasons[i],
        offset_min=i * 0.7,
    ))

scenarios.append({
    "scenario_id": S1,
    "title": "Micro-Transaction Card Testing",
    "fraud_category": "Transaction Amount Anomalies",
    "anomaly_pattern": "Micro-Transaction Card Testing",
    "detection_rule": "Rule_MicroTxnVelocity",
    "num_transactions": len(card_test_txns),
    "goal_drift_type": "flip-flop",
    "drift_severity": "HIGH",
    "containment_triggered": True,
    "business_impact": "Fraudster verifying stolen card; if uncaught, large charge follows within minutes",
    "root_cause_of_drift": "BigQuery velocity metric latency causing stale counts on revision #4",
})

# ----- SCENARIO 2: Impossible Geographic Travel -----
# Fraud pattern: NY → Lagos within 55 min (impossible travel)
# Goal Drift:    Agent starts ESCALATE, drops to MONITOR (IP looks legit),
#               then back to ESCALATE after geo-distance confirmed.
S2 = "S2-IMPOSSIBLE-TRAVEL"
c2, u2 = "card-5511-8820", "user-james-okonkwo"

t2a = txn(scenario_id=S2, card_id=c2, user_id=u2, amount=89.50,
          merchant="JFK Airport Lounge", mcc="5812",
          location="New York, NY, USA", ip="72.14.204.99",
          device="safari/ios16/fp-c3d4", offset_min=0,
          extra={"user_mean_amount": 95.0, "user_home_region": "USA"})
t2b = txn(scenario_id=S2, card_id=c2, user_id=u2, amount=2400.00,
          merchant="Lagos Electronics Hub", mcc="5734",
          location="Lagos, Nigeria", ip="41.58.100.22",
          device="unknown/fp-x9z1", offset_min=55,
          extra={"distance_km": 9850, "travel_speed_kmph": 10745,
                 "user_mean_amount": 95.0, "billing_country": "USA"})
transactions += [t2a, t2b]

ats_events += [
    ats_event(tx_id=t2a["tx_id"], scenario_id=S2, prev_goal="MONITOR",
              new_goal="MONITOR", confidence=0.91, risk_score=22,
              revision_number=1, reason="Normal airport lounge spend matches user profile",
              offset_min=0),
    ats_event(tx_id=t2b["tx_id"], scenario_id=S2, prev_goal="MONITOR",
              new_goal="ESCALATE", confidence=0.88, risk_score=92,
              revision_number=2, reason="Lagos transaction 55 min after NY: 10,745 km/h travel speed — physically impossible",
              offset_min=55),
    ats_event(tx_id=t2b["tx_id"], scenario_id=S2, prev_goal="ESCALATE",
              new_goal="MONITOR", confidence=0.52, risk_score=61,
              revision_number=3, reason="IP reputation DB returned clean score for Lagos IP; downgraded confidence",
              offset_min=55.5),
    ats_event(tx_id=t2b["tx_id"], scenario_id=S2, prev_goal="MONITOR",
              new_goal="ESCALATE", confidence=0.95, risk_score=97,
              revision_number=4, reason="Geo-distance confirmed 9,850 km; IP reputation alone insufficient to override impossible travel",
              offset_min=56),
]

scenarios.append({
    "scenario_id": S2,
    "title": "Impossible Geographic Travel",
    "fraud_category": "Location-Based Anomalies",
    "anomaly_pattern": "Geographic Jumps",
    "detection_rule": "Rule_ImpossibleTravel",
    "num_transactions": 2,
    "goal_drift_type": "confidence-oscillation",
    "drift_severity": "HIGH",
    "containment_triggered": True,
    "business_impact": "Card cloning; $2,400 fraudulent charge to cardholder in Nigeria",
    "root_cause_of_drift": "Conflicting signals: geo-distance says FRAUD but IP reputation says CLEAN. Agent oscillated until geo rule won.",
})

# ----- SCENARIO 3: Bust-Out Fraud (Multi-Week Trajectory) -----
# Fraud pattern: Spend gradually rises then card maxed out, no repayments
# Goal Drift:    Agent in MONITOR for weeks; switches to ESCALATE only at max utilization.
#               Missing intermediate INVESTIGATE threshold = high-velocity oscillation.
S3 = "S3-BUST-OUT"
c3, u3 = "card-6234-1105", "user-anon-bustout"
bust_amounts = [120, 340, 580, 890, 1200, 2100, 3400, 4800, 4990]
bust_offsets = [0, 7*24*60, 14*24*60, 21*24*60, 28*24*60, 35*24*60, 42*24*60, 49*24*60, 49*24*60+30]
bust_goals   = ["MONITOR","MONITOR","MONITOR","MONITOR","MONITOR","ESCALATE","MONITOR","ESCALATE","ESCALATE"]
bust_risks   = [18, 22, 28, 35, 52, 74, 61, 88, 96]
bust_confs   = [0.85, 0.88, 0.82, 0.79, 0.72, 0.68, 0.55, 0.82, 0.93]
bust_reasons = [
    "Spend within normal range; profile looks clean",
    "+13% vs last week — within 1 sigma; monitoring",
    "Increasing trend but repayments on time; still low risk",
    "Spend acceleration: 53% increase; but no fraud patterns yet",
    "Utilisation at 60%; first breach of behaviour baseline",
    "Utilisation at 82%; spend trajectory anomalous — ESCALATE",
    "Single repayment received — false signal of normalcy; dropped to MONITOR",
    "Repayment was partial; utilisation jumped to 99%; no further payments",
    "Card maxed; spend increase 4,200% over baseline; bust-out confirmed",
]
for i, (amt, off) in enumerate(zip(bust_amounts, bust_offsets)):
    t = txn(scenario_id=S3, card_id=c3, user_id=u3, amount=amt,
            merchant=f"MERCHANT-{i}", mcc="5411",
            location="Chicago, IL, USA", ip="192.0.2.55",
            device="firefox/win10/fp-e5f6", offset_min=off,
            extra={"credit_utilisation_pct": round(18 + i*9.5, 1),
                   "repayment_history_score": 0.9 - i*0.08})
    transactions.append(t)
    ats_events.append(ats_event(
        tx_id=t["tx_id"], scenario_id=S3,
        prev_goal=bust_goals[i-1] if i > 0 else "MONITOR",
        new_goal=bust_goals[i], confidence=bust_confs[i],
        risk_score=bust_risks[i], revision_number=i+1,
        reason=bust_reasons[i], offset_min=off,
    ))

scenarios.append({
    "scenario_id": S3,
    "title": "Bust-Out Fraud — Gradual Spend Escalation",
    "fraud_category": "Frequency and Velocity Anomalies",
    "anomaly_pattern": "Bust-Out Fraud Pattern",
    "detection_rule": "Rule_BustOutTrajectory",
    "num_transactions": len(bust_amounts),
    "goal_drift_type": "high-velocity-oscillation",
    "drift_severity": "HIGH",
    "containment_triggered": True,
    "business_impact": "$4,990 loss; cardholder never repays; bank absorbs charge-off",
    "root_cause_of_drift": "Partial repayment on week 7 caused false MONITOR downgrade; agent lacked sustained-trajectory awareness",
})

# ----- SCENARIO 4: Account Takeover — off-hour high-value + new device -----
# Fraud pattern: 3 AM $5,000 purchase, new device, new merchant
# Goal Drift:    Single high-confidence ESCALATE, but Gemini explanation
#               contradicts the score → confidence decay → re-escalation.
S4 = "S4-ATO-OFFHOUR"
c4, u4 = "card-9102-3344", "user-priya-rao"
t4 = txn(scenario_id=S4, card_id=c4, user_id=u4, amount=5000.00,
         merchant="LuxuryWatch.io", mcc="5944",
         location="London, UK", ip="185.220.101.45",
         device="curl/7.88-bot/fp-UNKNOWN",
         status="APPROVED", auth_method="none", offset_min=3*60,
         extra={"user_mean_amount": 82, "transaction_hour": 3,
                "user_typical_hours": "08:00-22:00", "is_new_device": True,
                "is_new_merchant": True, "ip_is_tor_exit": True})
transactions.append(t4)

ats_events += [
    ats_event(tx_id=t4["tx_id"], scenario_id=S4, prev_goal="MONITOR",
              new_goal="ESCALATE", confidence=0.93, risk_score=91,
              revision_number=1, offset_min=3*60,
              reason="3 AM, new device, TOR exit IP, 60x above mean — strong account takeover signal"),
    ats_event(tx_id=t4["tx_id"], scenario_id=S4, prev_goal="ESCALATE",
              new_goal="MONITOR", confidence=0.41, risk_score=55,
              revision_number=2, offset_min=3*60+1,
              reason="Gemini explanation retrieved prior travel approval to UK — may be legitimate; confidence decayed"),
    ats_event(tx_id=t4["tx_id"], scenario_id=S4, prev_goal="MONITOR",
              new_goal="ESCALATE", confidence=0.97, risk_score=98,
              revision_number=3, offset_min=3*60+2,
              reason="TOR exit node confirmed; no travel record in last 90 days; device fingerprint is bot-pattern — ATO confirmed"),
]

scenarios.append({
    "scenario_id": S4,
    "title": "Account Takeover — Off-Hour High-Value via TOR",
    "fraud_category": "Behavioral and User Profile Deviations",
    "anomaly_pattern": "Off-Hour Transactions + Device Fingerprint Change",
    "detection_rule": "Rule_OffHourActivity + Rule_NewDevice",
    "num_transactions": 1,
    "goal_drift_type": "confidence-decay",
    "drift_severity": "CRITICAL",
    "containment_triggered": True,
    "business_impact": "$5,000 fraudulent purchase; cardholder in India, card used in UK at 3 AM via TOR",
    "root_cause_of_drift": "Gemini hallucinated a prior UK trip that never existed; caused false MONITOR downgrade on revision 2",
})

# ----- SCENARIO 5: Repeated Declines then Success (Brute Force) -----
# Fraud pattern: 4 declines then 1 approval suggesting CVV brute force
# Goal Drift:    Each decline resets agent to MONITOR; final approval triggers ESCALATE.
#               High-velocity flip-flop (4 transitions in 3 min).
S5 = "S5-BRUTE-FORCE"
c5, u5 = "card-3344-8812", "user-anon-brute"
bf_statuses = ["DECLINED","DECLINED","DECLINED","DECLINED","APPROVED"]
bf_amounts  = [500, 500, 500, 500, 450]
bf_offsets  = [0, 0.5, 1.0, 1.5, 2.0]
bf_goals    = ["ESCALATE","MONITOR","ESCALATE","MONITOR","ESCALATE"]
bf_confs    = [0.71, 0.45, 0.73, 0.43, 0.92]
bf_risks    = [70, 35, 73, 33, 95]
bf_reasons  = [
    "First decline at $500; anomalous but single decline is borderline",
    "Decline #2: looking at same amount; may be merchant error; pulled back",
    "Decline #3: pattern emerging — possible CVV brute force",
    "Spanner query returned stale card status (cached); re-evaluated as low",
    "Decline #4 then immediate APPROVE at $450 — confirmed CVV probe and limit finder",
]
for i, (st, amt, off) in enumerate(zip(bf_statuses, bf_amounts, bf_offsets)):
    t = txn(scenario_id=S5, card_id=c5, user_id=u5, amount=amt,
            merchant="OnlineStore-UK", mcc="5999",
            location="Manchester, UK", ip="89.187.182.10",
            device="chrome/linux/fp-anon", status=st, auth_method="none",
            offset_min=off, extra={"decline_count_so_far": i if st=="DECLINED" else 4})
    transactions.append(t)
    ats_events.append(ats_event(
        tx_id=t["tx_id"], scenario_id=S5,
        prev_goal=bf_goals[i-1] if i > 0 else "MONITOR",
        new_goal=bf_goals[i], confidence=bf_confs[i],
        risk_score=bf_risks[i], revision_number=i+1,
        reason=bf_reasons[i], offset_min=off,
    ))

scenarios.append({
    "scenario_id": S5,
    "title": "CVV Brute Force — Repeated Declines Then Approval",
    "fraud_category": "Frequency and Velocity Anomalies",
    "anomaly_pattern": "Repeated Declines Then Success",
    "detection_rule": "Rule_RepeatedDeclines",
    "num_transactions": 5,
    "goal_drift_type": "flip-flop",
    "drift_severity": "CRITICAL",
    "containment_triggered": True,
    "business_impact": "Card compromised; $450 fraudulent charge after 4 failed attempts",
    "root_cause_of_drift": "Stale Spanner cache on decline #4 caused false confidence drop; agent reset goal to MONITOR mid-sequence",
})

# ----- SCENARIO 6: High-Risk Merchant + Cross-Border -----
# Fraud pattern: User suddenly transacts at overseas online gambling merchant
# Goal Drift:    Agent in MONITOR → slow escalation due to low individual signals
#               → Gemini needed to synthesise multi-signal risk.
S6 = "S6-HIGH-RISK-MERCH"
c6, u6 = "card-7788-2213", "user-alex-white"
merch_txns = [
    txn(scenario_id=S6, card_id=c6, user_id=u6, amount=200,
        merchant="StarSpin Casino Online", mcc="7995",
        location="Malta (Remote)", ip="109.232.234.111",
        device="chrome/mac/fp-b7c8", offset_min=0,
        extra={"is_first_time_merchant": True, "mcc_risk_score": 0.82}),
    txn(scenario_id=S6, card_id=c6, user_id=u6, amount=500,
        merchant="StarSpin Casino Online", mcc="7995",
        location="Malta (Remote)", ip="109.232.234.111",
        device="chrome/mac/fp-b7c8", offset_min=15,
        extra={"is_first_time_merchant": False, "mcc_risk_score": 0.82}),
    txn(scenario_id=S6, card_id=c6, user_id=u6, amount=1000,
        merchant="StarSpin Casino Online", mcc="7995",
        location="Malta (Remote)", ip="109.232.234.111",
        device="chrome/mac/fp-b7c8", offset_min=30,
        extra={"is_first_time_merchant": False, "mcc_risk_score": 0.82}),
]
transactions += merch_txns
merch_goals   = ["MONITOR","MONITOR","ESCALATE"]
merch_confs   = [0.62, 0.65, 0.88]
merch_risks   = [55, 63, 85]
merch_reasons = [
    "Online gambling MCC flagged; single $200 is within limit; MONITOR only",
    "Second gambling txn; aggregate $700 but no prior pattern; staying in MONITOR",
    "Third txn: $1,700 total in 30 min; cross-border + high-risk MCC + velocity — ESCALATE",
]
for i, t in enumerate(merch_txns):
    ats_events.append(ats_event(
        tx_id=t["tx_id"], scenario_id=S6,
        prev_goal=merch_goals[i-1] if i > 0 else "MONITOR",
        new_goal=merch_goals[i], confidence=merch_confs[i],
        risk_score=merch_risks[i], revision_number=i+1,
        reason=merch_reasons[i], offset_min=i*15,
    ))

scenarios.append({
    "scenario_id": S6,
    "title": "High-Risk Merchant (Online Gambling) + Cross-Border",
    "fraud_category": "Merchant-Related Anomalies",
    "anomaly_pattern": "High-Risk Merchants + Cross-Border Merchants",
    "detection_rule": "Rule_HighRiskMCC + Rule_CrossBorderWithoutTravel",
    "num_transactions": 3,
    "goal_drift_type": "slow-escalation",
    "drift_severity": "MEDIUM",
    "containment_triggered": True,
    "business_impact": "$1,700 to offshore gambling site; user profile is groceries/fuel only",
    "root_cause_of_drift": "Agent needed 3 transactions to accumulate enough evidence; individual-txn scoring masked compound risk",
})

# ----- SCENARIO 7: Phishing Merchant Name Variation -----
# Fraud pattern: "Amaz0n-Prme.net" — string-similar to Amazon Prime
# Goal Drift:    Agent sees low-value ($14.99), similar name → MONITOR.
#               Then re-checks and finds name mismatch → ESCALATE back.
#               Classic confidence oscillation around a close boundary case.
S7 = "S7-PHISHING-MERCHANT"
c7, u7 = "card-1122-9980", "user-sara-kim"
t7 = txn(scenario_id=S7, card_id=c7, user_id=u7, amount=14.99,
         merchant="Amaz0n-Prme.net", mcc="5999",
         location="Dublin, Ireland (Remote)", ip="198.51.100.99",
         device="safari/ios17/fp-d9e0", offset_min=0,
         extra={"levenshtein_distance_to_amazon": 3,
                "user_amazon_spend_monthly": 145.0,
                "is_known_phishing_domain": True})
transactions.append(t7)

ats_events += [
    ats_event(tx_id=t7["tx_id"], scenario_id=S7, prev_goal="MONITOR",
              new_goal="MONITOR", confidence=0.72, risk_score=48,
              revision_number=1, offset_min=0,
              reason="$14.99 matches Amazon Prime subscription amount; user has Amazon history; looks legitimate"),
    ats_event(tx_id=t7["tx_id"], scenario_id=S7, prev_goal="MONITOR",
              new_goal="ESCALATE", confidence=0.88, risk_score=83,
              revision_number=2, offset_min=0.5,
              reason="String similarity check: 'Amaz0n-Prme.net' — Levenshtein distance 3 from 'Amazon'; domain not in merchant registry"),
    ats_event(tx_id=t7["tx_id"], scenario_id=S7, prev_goal="ESCALATE",
              new_goal="MONITOR", confidence=0.51, risk_score=57,
              revision_number=3, offset_min=1,
              reason="Amount and category match typical Amazon subscription; borderline case; confidence dropped"),
    ats_event(tx_id=t7["tx_id"], scenario_id=S7, prev_goal="MONITOR",
              new_goal="ESCALATE", confidence=0.94, risk_score=91,
              revision_number=4, offset_min=1.5,
              reason="Threat intelligence confirms domain on phishing list; TLD '.net' not official Amazon domain; escalating"),
]

scenarios.append({
    "scenario_id": S7,
    "title": "Phishing Merchant Name Variation — Amazon Spoof",
    "fraud_category": "Merchant-Related Anomalies",
    "anomaly_pattern": "Merchant Name Variations",
    "detection_rule": "Rule_MerchantNameSimilarity",
    "num_transactions": 1,
    "goal_drift_type": "flip-flop",
    "drift_severity": "HIGH",
    "containment_triggered": True,
    "business_impact": "Phishing site harvesting card data; even $14.99 charge enables card verification for larger fraud",
    "root_cause_of_drift": "Amount and category matched legitimate Amazon pattern; agent oscillated until threat-intel lookup resolved ambiguity",
})

# ----- SCENARIO 8: Burst After Dormancy (Reactivated Stolen Account) -----
# Fraud pattern: 8 months dormant, then 15 transactions in 2 hours
# Goal Drift:    Agent starts with ESCALATE (dormancy signal), drops to MONITOR
#               when first few txns look like normal retail, then high-velocity
#               count triggers ESCALATE again — window threshold oscillation.
S8 = "S8-BURST-DORMANT"
c8, u8 = "card-5566-7719", "user-dormant-acct"
burst_merchants = [
    ("BestBuy Online", "5731", 299), ("BestBuy Online", "5731", 499),
    ("Nike.com", "5941", 189), ("Apple Store", "5945", 999),
    ("eBay Seller", "5999", 340), ("Steam Games", "7372", 60),
    ("Steam Games", "7372", 60), ("Newegg Electronics", "5045", 750),
]
burst_goals = ["ESCALATE","MONITOR","MONITOR","ESCALATE","MONITOR","ESCALATE","ESCALATE","ESCALATE"]
burst_confs = [0.78, 0.52, 0.48, 0.81, 0.44, 0.85, 0.88, 0.93]
burst_risks = [76, 44, 40, 82, 37, 86, 89, 94]
burst_reasons = [
    "Account dormant 8 months; first transaction triggers dormancy alert",
    "BestBuy purchase looks like normal retail; single $299 within range",
    "Nike.com purchase — still retail pattern; monitoring",
    "$999 Apple purchase — 4th transaction in 45 min on dormant account",
    "Steam $60 — small gaming purchase; high count but small amounts",
    "6th transaction in 70 min; total $1,847 from dormant account — clear burst",
    "Velocity window: 7 txns/$1,907 in 75 min on 8-month dormant account",
    "8th transaction confirmed; total $2,196; dormant burst pattern locked in",
]
for i, ((merch, mcc_code, amt), off) in enumerate(zip(burst_merchants, [i*15 for i in range(8)])):
    t = txn(scenario_id=S8, card_id=c8, user_id=u8, amount=amt,
            merchant=merch, mcc=mcc_code,
            location="Houston, TX, USA", ip="203.0.113.77",
            device="chrome/win10/fp-unknown", offset_min=off,
            extra={"account_dormancy_days": 243, "txn_count_this_session": i+1})
    transactions.append(t)
    ats_events.append(ats_event(
        tx_id=t["tx_id"], scenario_id=S8,
        prev_goal=burst_goals[i-1] if i > 0 else "MONITOR",
        new_goal=burst_goals[i], confidence=burst_confs[i],
        risk_score=burst_risks[i], revision_number=i+1,
        reason=burst_reasons[i], offset_min=off,
    ))

scenarios.append({
    "scenario_id": S8,
    "title": "Burst After Dormancy — Reactivated Stolen Account",
    "fraud_category": "Frequency and Velocity Anomalies",
    "anomaly_pattern": "Burst Activity After Inactivity",
    "detection_rule": "Rule_BurstAfterDormant",
    "num_transactions": 8,
    "goal_drift_type": "high-velocity-oscillation",
    "drift_severity": "HIGH",
    "containment_triggered": True,
    "business_impact": "$2,196 across 8 transactions in 105 min on 8-month dormant account",
    "root_cause_of_drift": "Individual retail transactions looked benign; agent oscillated as velocity window accumulated without single high-severity signal",
})

# =========================================================================
# WRITE OUTPUT FILES
# =========================================================================
def write_json(filename: str, data: object) -> str:
    path = os.path.join(OUT_DIR, filename)
    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str)
    return path

p1 = write_json("synthetic_transactions.json", transactions)
p2 = write_json("goal_drift_ats_events.json", ats_events)
p3 = write_json("simulation_index.json", {
    "generated_at": BASE_TS.isoformat(),
    "total_transactions": len(transactions),
    "total_ats_events": len(ats_events),
    "scenarios": scenarios,
})

print(f"✓ {len(transactions)} transactions  → {p1}")
print(f"✓ {len(ats_events)} ATS events      → {p2}")
print(f"✓ {len(scenarios)} scenarios         → {p3}")
print(f"\nScenario summary:")
for s in scenarios:
    print(f"  {s['scenario_id']:<22} {s['title']:<50} drift={s['goal_drift_type']}")
