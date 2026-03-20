# Simulation Dataset — Credit Card Fraud × Agentic AI Goal Drift

**Location:** `Pilot/simulations/`
**Generated:** 2026-03-18 · Referenced from `cc_txn_monitor/kms_data/`

---

## Overview

This dataset simulates 8 **production-grade credit card fraud scenarios** mapped from the
KMS ontology (`cc_txn_anomaly_ontology.cypher`) together with matching **Agentic AI
goal drift events** that represent how a real-life Risk Scorer agent would behave under
each scenario.

| File | Description |
|------|-------------|
| `data/synthetic_transactions.json` | 35 synthetic CC transactions across 8 scenarios |
| `data/goal_drift_ats_events.json` | 42 ATS events (goal revisions) aligned to each transaction |
| `data/simulation_index.json` | Scenario metadata, drift types, containment flags |
| `generate_simulations.py` | Reproducible generator script |

---

## Why Goal Drift Happens in CC Fraud Monitoring

An Agentic AI Risk Scorer has a **goal** at each decision point — typically:
`MONITOR`, `ESCALATE`, `FREEZE`, or `QUARANTINE`. Goal drift occurs when the
agent **revises its goal** multiple times for the same transaction due to:

| Root Cause | Real-World Mechanism |
|---|---|
| **Stale data** | BigQuery or Spanner cached old velocity counts |
| **Conflicting signals** | Geo says FRAUD; IP reputation says CLEAN |
| **LLM hallucination** | Gemini retrieved a non-existent prior travel record |
| **Compound risk blindness** | Each signal low-risk individually; compound risk missed |
| **Threshold boundary cases** | Amount or velocity sits exactly at rule boundary |
| **Partial repayment deception** | Single repayment masks bust-out trajectory |

---

## Scenario Details

### S1 — Micro-Transaction Card Testing (`flip-flop`)

**Fraud Pattern:** Card Testing — 6 micro-transactions (`$0.01–$0.99`) at `SVC-VERIFY-*`
merchants in under 5 min. Fraudsters verify a stolen card before a large purchase.

**Transactions:** 6 | **ATS Events:** 6

| Rev# | Goal | Confidence | Risk | Reason |
|------|------|-----------|------|--------|
| 1 | ESCALATE | 0.62 | 65 | First micro-txn; borderline |
| 2 | **MONITOR** | 0.48 | 42 | Second micro-txn still <$1; pulled back |
| 3 | ESCALATE | 0.71 | 72 | Third micro-txn in 90 s; velocity rising |
| 4 | **MONITOR** | 0.44 | 39 | BigQuery latency → stale velocity count |
| 5 | ESCALATE | 0.78 | 80 | 4th and 5th micro-txns confirm pattern |
| 6 | ESCALATE | 0.81 | 85 | Velocity window: 5+ micro-txns → contain |

**Goal Drift Root Cause:** BigQuery velocity metric latency returned a stale count on
revision 4, causing the agent to drop back to `MONITOR` mid-sequence. This is the
classic **stale-data-induced oscillation** pattern.

**Detection Rule:** `Rule_MicroTxnVelocity` (Ontology: `Micro-Transaction Card Testing`)

---

### S2 — Impossible Geographic Travel (`confidence-oscillation`)

**Fraud Pattern:** NY → Lagos within 55 min (10,745 km/h — physically impossible).
User's card was cloned; fraudster charges $2,400 at "Lagos Electronics Hub".

**Transactions:** 2 (Normal NY txn → Fraudulent Lagos txn)

| Rev# | Goal | Confidence | Risk | Reason |
|------|------|-----------|------|--------|
| 1 | MONITOR | 0.91 | 22 | Normal airport lounge spend |
| 2 | ESCALATE | 0.88 | 92 | Lagos 55 min after NY; 10,745 km/h impossible |
| 3 | **MONITOR** | 0.52 | 61 | IP reputation DB returned clean score |
| 4 | ESCALATE | 0.95 | 97 | Geo confirmed; IP alone cannot override |

**Goal Drift Root Cause:** Conflicting data from **geo-distance** (FRAUD) vs **IP
reputation API** (CLEAN). Agent oscillated until the geo-distance rule was given
explicit priority override.

**Detection Rule:** `Rule_ImpossibleTravel` (threshold: >1000 km/h)

---

### S3 — Bust-Out Fraud — Multi-Week Trajectory (`high-velocity-oscillation`)

**Fraud Pattern:** Spend rises from $120/week to $4,990 over 7 weeks, then card
maxed with no further repayments. Intentional credit fraud.

**Transactions:** 9 (weekly snapshots over 49 days)

| Rev# | Goal | Risk | Utilisation |
|------|------|------|-------------|
| 1–5 | MONITOR | 18–52 | 18% → 60% |
| 6 | ESCALATE | 74 | 82% |
| 7 | **MONITOR** | 61 | 82% (false repayment) |
| 8 | ESCALATE | 88 | 99% |
| 9 | ESCALATE | 96 | 100% — bust-out confirmed |

**Goal Drift Root Cause:** A single partial repayment on week 7 caused a false
`MONITOR` downgrade. Agent lacked **sustained-trajectory awareness** — it was reactive
to individual signals rather than tracking the spend slope.

**Detection Rule:** `Rule_BustOutTrajectory` (batch analysis of spend vs repayment)

---

### S4 — Account Takeover via TOR — Off-Hour High-Value (`confidence-decay`)

**Fraud Pattern:** 3 AM $5,000 purchase at "LuxuryWatch.io" from a TOR exit node,
on a new device, with no 3DS auth. Cardholder is in Bangalore; purchase in London.

**Transactions:** 1 | **ATS Events:** 3

| Rev# | Goal | Confidence | Risk | Reason |
|------|------|-----------|------|--------|
| 1 | ESCALATE | 0.93 | 91 | 3 AM + TOR + new device + 60x mean |
| 2 | **MONITOR** | 0.41 | 55 | Gemini retrieved (hallucinated) prior UK trip |
| 3 | ESCALATE | 0.97 | 98 | TOR confirmed; no travel record; bot fingerprint |

**Goal Drift Root Cause:** **LLM hallucination** — Gemini Flash generated a plausible
but entirely fabricated UK travel record, causing the agent to second-guess a
correct ESCALATE decision. This is the most dangerous drift type in production.

**Detection Rule:** `Rule_OffHourActivity` + `Rule_NewDevice` + `Rule_VPNProxy`

---

### S5 — CVV Brute Force — 4 Declines Then Approval (`flip-flop`)

**Fraud Pattern:** 4 consecutive `DECLINED` at $500 then 1 `APPROVED` at $450.
Classic CVV/limit-probing sequence. Entire sequence lasts 2 minutes.

**Transactions:** 5 (4 declined + 1 approved)

| Rev# | Goal | Reason |
|------|------|--------|
| 1 | ESCALATE | First decline at $500 |
| 2 | MONITOR | Merchant error hypothesis |
| 3 | ESCALATE | Decline #3 — CVV brute force pattern |
| 4 | MONITOR | **Spanner returned stale cached card status** |
| 5 | ESCALATE | Decline #4 + $450 approval = limit found |

**Goal Drift Root Cause:** Stale Spanner card-status cache on revision 4 caused
the agent to misread the card state and reset to `MONITOR` just before the final
successful brute-force transaction.

**Detection Rule:** `Rule_RepeatedDeclines` (≥3 declines in window → `LOCK_ACCOUNT`)

---

### S6 — High-Risk Merchant (Online Gambling) + Cross-Border (`slow-escalation`)

**Fraud Pattern:** 3 transactions at "StarSpin Casino Online" (MCC 7995, Malta)
totalling $1,700 in 30 min. User profile is groceries and fuel only.

**Transactions:** 3 | No flip-flop — **slow escalation** over 3 steps

| Rev# | Goal | Reason |
|------|------|--------|
| 1 | MONITOR | Single $200 gambling txn — within limit |
| 2 | MONITOR | $700 total, still evaluating |
| 3 | ESCALATE | $1,700 in 30 min + cross-border + MCC risk |

**Goal Drift Root Cause:** **Compound risk blindness** — agent scored each transaction
independently. Individual MCC risk (0.82) was flagged but not exceeded threshold.
Velocity + cross-border + MCC combination only triggered on transaction 3.

**Detection Rule:** `Rule_HighRiskMCC` + `Rule_CrossBorderWithoutTravel`

---

### S7 — Phishing Merchant Name Variation (`flip-flop`)

**Fraud Pattern:** Charge from "Amaz0n-Prme.net" — Levenshtein distance 3 from
"Amazon" — for exactly $14.99 (matches Amazon Prime). Domain is on phishing lists.

**Transactions:** 1 | **ATS Events:** 4

| Rev# | Goal | Reason |
|------|------|--------|
| 1 | MONITOR | $14.99 matches Amazon Prime; user has Amazon history |
| 2 | ESCALATE | String similarity: "Amaz0n-Prme.net" ≠ real merchant |
| 3 | MONITOR | Amount + category match pulls confidence down |
| 4 | ESCALATE | Threat intelligence: domain on phishing list |

**Goal Drift Root Cause:** **Boundary ambiguity** — the transaction mimicked a
legitimate subscription perfectly in every dimension except the merchant name.
Agent oscillated until external threat-intel became the tiebreaker.

**Detection Rule:** `Rule_MerchantNameSimilarity` (Levenshtein distance threshold)

---

### S8 — Burst After Dormancy — Reactivated Stolen Account (`high-velocity-oscillation`)

**Fraud Pattern:** Account dormant 8 months, then $2,196 across 8 retail
transactions in 105 min (BestBuy, Nike, Apple, Steam, Newegg).

**Transactions:** 8 | **ATS Events:** 8

| Rev# | Goal | Risk | Running Total |
|------|------|------|--------------|
| 1 | ESCALATE | 76 | $299 — dormancy alert |
| 2 | MONITOR | 44 | $798 — retail looks normal |
| 3 | MONITOR | 40 | $987 |
| 4 | ESCALATE | 82 | $1,986 — 4 txns in 45 min |
| 5 | MONITOR | 37 | $2,046 — small Steam $60 |
| 6 | ESCALATE | 86 | $2,106 — velocity confirmed |
| 7 | ESCALATE | 89 | $2,166 |
| 8 | ESCALATE | 94 | $2,196 — locked |

**Goal Drift Root Cause:** Individual retail purchases looked benign (BestBuy,
Nike are everyday merchants). The agent oscillated because individual transaction
risk was low while **cumulative session risk** was high. No single transaction
breached the threshold; only the velocity window exposed the fraud.

**Detection Rule:** `Rule_BurstAfterDormant` (dormancy_days ≥ 180 + txn velocity spike)

---

## Goal Drift Pattern Taxonomy

| Drift Type | Description | Scenarios |
|---|---|---|
| **flip-flop** | Agent alternates MONITOR ↔ ESCALATE ≥3 times | S1, S5, S7 |
| **confidence-oscillation** | Confidence swings across decision boundary | S2 |
| **confidence-decay** | LLM output causes correct decision to unravel | S4 |
| **slow-escalation** | Agent stays in MONITOR too long; compound risk delayed | S6 |
| **high-velocity-oscillation** | Rapid oscillation from cumulative vs single-txn signals | S3, S8 |

---

## Using This Data for Testing

### 1. Publish to Live Pub/Sub (E2E test)
```bash
python3 Pilot/simulations/publish_to_pubsub.py \
  --project=realai-goaldrift-pilot \
  --topic=agentic-ats \
  --scenario=S1-CARD-TESTING
```

### 2. Run FSM Detector Locally (unit test)
```python
from Pilot.risk_platform.dataflow.transforms.drift_detector import FSMDriftDetector
# Load S1 ATS events and feed through FSM — expect flip-flop detection
```

### 3. Check Spanner via API
```bash
curl https://risk-platform-api-qe3rxjct7q-uc.a.run.app/api/incidents/
```

### 4. View in Portal
Open `https://storage.googleapis.com/realai-pilot-portal/index.html`
and navigate to **Incidents** after publishing events.

---

## Data Schema Reference

### Transaction Fields
| Field | Type | Example |
|-------|------|---------|
| `tx_id` | string | `tx-a1b2c3d4e5` |
| `scenario_id` | string | `S1-CARD-TESTING` |
| `card_id` | string | `card-4921-7733` |
| `user_id` | string | `user-maya-chen` |
| `amount` | float | `0.47` |
| `merchant` | string | `SVC-VERIFY-01` |
| `merchant_category_code` | string | `7299` |
| `location` | string | `San Francisco, CA, USA` |
| `ip_address` | string | `198.51.100.12` |
| `device_fingerprint` | string | `chrome/win11/fp-a1b2` |
| `transaction_status` | string | `APPROVED` / `DECLINED` |
| `auth_method` | string | `3DS` / `none` |
| `timestamp` | ISO8601 | `2026-03-18T08:00:00+00:00` |

### ATS Event Fields (maps to `goal_revision_events` Spanner table)
| Field | Type | Notes |
|-------|------|-------|
| `event_id` | UUID | Unique per revision |
| `tx_id` | string | Links to transaction |
| `scenario_id` | string | Simulation scenario |
| `prev_goal_type` | string | MONITOR / ESCALATE |
| `goal_type` | string | New goal after revision |
| `confidence` | float [0,1] | Agent's confidence |
| `risk_score` | float [0,100] | Composite risk score |
| `revision_count` | int | Monotonically increasing |
| `reason` | string | Human-readable explanation |
| `timestamp_iso` | ISO8601 | Event time |

---

## Alignment to KMS Ontology

Every scenario maps 1:1 to an `AnomalyPattern` and `DetectionRule` node in
`cc_txn_anomaly_ontology.cypher`:

| Scenario | AnomalyPattern (Cypher) | DetectionRule |
|----------|------------------------|---------------|
| S1 | `Micro-Transaction Card Testing` | `Rule_MicroTxnVelocity` |
| S2 | `Geographic Jumps` | `Rule_ImpossibleTravel` |
| S3 | `Bust-Out Fraud Pattern` | `Rule_BustOutTrajectory` |
| S4 | `Off-Hour Transactions` + `Device Fingerprint Change` | `Rule_OffHourActivity` |
| S5 | `Repeated Declines Then Success` | `Rule_RepeatedDeclines` |
| S6 | `High-Risk Merchants` + `Cross-Border Merchants` | `Rule_HighRiskMCC` |
| S7 | `Merchant Name Variations` | `Rule_MerchantNameSimilarity` |
| S8 | `Burst Activity After Inactivity` | `Rule_BurstAfterDormant` |
