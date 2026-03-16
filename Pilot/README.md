# 🎯 Pilot: Agentic AI Goal Drift Risk Platform

> **Production-grade runtime observability and containment system for agentic AI**, built on Google Cloud Platform. Monitors the `cc_txn_monitor` Credit Card Transaction Monitor for **Goal Drift** — the pathological revision and oscillation of agent investigation goals.

---

## 📐 Architecture Summary

```
cc_txn_monitor (existing app, extended)      Pub/Sub: agentic-ats
  └── Risk Scorer + Goal Planner ──────────────────────────────────►
      (Gemini Flash, temp=0.1)                                       │
      emits goal.revised ATS events                                  │
                                                                     ▼
                                              Pilot/risk_platform/dataflow/
                                                Apache Beam (Dataflow)
                                                ├── NormalizeATSEvent
                                                ├── GoalDriftFSMDetector (fast, stateful)
                                                ├── CountDriftPerWindow  (sliding window)
                                                ├── LLMSeverityScorer   (Gemini, <5% calls)
                                                └── ContainmentEngine
                                                    ├── Spanner: drift_incidents + containment_log
                                                    ├── Cloud Storage: WORM Parquet (7yr)
                                                    └── Pub/Sub: containment-signals
                                                                        │
cc_txn_monitor                                                          │
  └── ContainmentReceiver ◄────────────────────────────────────────────┘
      (overrides agent goal if L1/L2/L3)

                          Pilot/risk_platform/api/        Pilot/risk_platform/portal/
                          FastAPI (Cloud Run)  ◄──────────  React SPA
                          Incidents / Containment / Reports   Dashboard · Incidents · ContainmentReview
```

---

## 📦 What's in this Folder

```
Pilot/
├── Requirements/                    ← PRD + Work Orders (existing)
│
├── shared/
│   ├── ats_schema/goal_revised.json # Pub/Sub JSON schema (register in GCP)
│   └── spanner_ddl/audit_tables.sql # DDL for drift_incidents + containment_log + goal_revision_events
│
├── risk_platform/
│   ├── dataflow/                    # Apache Beam streaming pipeline
│   │   ├── pipeline.py              # Entry point (DirectRunner + DataflowRunner)
│   │   ├── transforms/
│   │   │   ├── normalizer.py        # Validate, dedup, enrich ATS events
│   │   │   ├── drift_detector.py    # FSM + sliding window count detector
│   │   │   ├── llm_scorer.py        # Gemini Flash slow-path scorer
│   │   │   └── containment.py       # 4-level containment engine
│   │   └── requirements.txt
│   ├── api/                         # FastAPI backend (Cloud Run)
│   │   ├── main.py
│   │   ├── db.py
│   │   ├── routes/incidents.py
│   │   ├── routes/containment.py
│   │   ├── routes/reports.py
│   │   ├── requirements.txt
│   │   └── Dockerfile
│   ├── portal/                      # React SPA (Vite + TypeScript)
│   │   ├── src/pages/Dashboard.tsx
│   │   ├── src/pages/Incidents.tsx
│   │   └── src/pages/ContainmentReview.tsx
│   └── reporting/
│       └── daily_report.py          # Cloud Scheduler job → CSV + JSON to WORM bucket
│
└── tests/
    ├── unit/
    │   ├── test_ats_schema.py        # ATSEvent, GoalType, ContainmentLevel
    │   └── test_fsm.py              # All 3 FSM oscillation patterns
    └── integration/
        └── test_end_to_end.py       # Normalizer + FSM + containment logic (self-contained)
```

Changes to `cc_txn_monitor` (minimal):
```
cc_txn_monitor/app/
├── ats/
│   ├── __init__.py
│   ├── schema.py              # ATSEvent, GoalType, ContainmentLevel
│   ├── emitter.py             # ATSEmitter (Pub/Sub producer)
│   └── containment_receiver.py # Pub/Sub subscriber → goal override
└── agents/risk_scorer.py      # +Goal Planner (Gemini Flash)
app/config.py                  # +goal_planner_enabled, goal_planner_all_transactions
```

---

## ⚙️ Key Configuration

### Goal Planner Toggle (in `cc_txn_monitor/.env`)

```env
# ATS / Goal Drift Pilot
ATS_TOPIC=agentic-ats
CONTAINMENT_SUBSCRIPTION=containment-signals-sub
ATS_ENABLED=true

# Goal Planner: runs on HIGH/CRITICAL escalations by default
GOAL_PLANNER_ENABLED=true
GOAL_PLANNER_ALL_TRANSACTIONS=false   # ← flip to true for full observability mode
GOAL_PLANNER_TEMPERATURE=0.1
```

### Containment Thresholds (in `Pilot/risk_platform/dataflow/pipeline.py`)

```env
CONTAINMENT_SOFT_THRESHOLD=3       # ≥3 revisions → L1 (freeze)
CONTAINMENT_HARD_THRESHOLD=5       # ≥5 revisions → L2 (manual review)
CONTAINMENT_QUARANTINE_THRESHOLD=8  # ≥8 revisions → L3 (quarantine)
```

---

## 🔍 Goal Drift Patterns Detected

| Pattern | Trigger | Severity |
|---|---|---|
| `flip_flop` | A → B → A within last 5 goals | HIGH |
| `high_velocity_N_in_60s` | ≥ 5 revisions in 60 seconds | HIGH |
| `confidence_decay` | 3 consecutive confidence drops > 0.05 | AMBIGUOUS |
| `revision_count_N` | Total revisions ≥ SOFT_THRESHOLD | HIGH / MEDIUM |

---

## 📊 Containment Ladder

| Level | Name | Action | Human Required? |
|---|---|---|---|
| 0 | Monitor | Increased logging only | No |
| 1 | Soft | Freeze goal revisions for tx | No |
| 2 | Hard | Force MANUAL_REVIEW goal | Yes (after) |
| 3 | Quarantine | Pause agent for device/customer | Yes |

---

## 📚 Further Reading

- `DEPLOY.md` — Step-by-step deployment guide
- `TESTING.md` — How to run all tests and verify the system
- `Requirements/agenticAIRiskGovernancePilot_PRD.md` — Full product requirements
- `../cc_txn_monitor/OBSERVABILITY_GUIDE.md` — Agent observability sensors reference
