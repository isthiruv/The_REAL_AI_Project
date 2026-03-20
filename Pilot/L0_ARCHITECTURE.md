# Agentic AI Risk Platform — L0 Business & Technical Architecture

Scope: `Pilot/` — what is built and deployed.
Generated: 2026-03-20

> **Reading guide:**
> - **L0** = "one page" view. No internal components. Who, what, why, and which major blocks talk to each other.
> - **L1** = component-level detail → see `ARCHITECTURE.md`

---

## Diagram 1 — L0 Business Architecture (Capability Map)

What business problems are being solved and by whom.

```mermaid
graph TB
    %% ── Business problem ─────────────────────────────────────────
    subgraph PROBLEM["⚠️  The Business Problem"]
        P1["Agentic AI systems autonomously\nrevise their own goals at runtime"]
        P2["Goal drift → wrong containment\ndecisions → fraud missed or over-blocked"]
        P3["No real-time visibility into\nwhy an AI agent changed its mind"]
        P4["Regulatory requirement:\naudit trail for every AI decision"]
        P1 --> P2 --> P3 --> P4
    end

    %% ── Stakeholders ─────────────────────────────────────────────
    ANALYST["👩‍💼 Risk Analyst\n— reviews flagged incidents\n— approves/suppresses containment\n— monitors drift trends"]
    OPS["👨‍💻 Platform Operator\n— deploys & monitors platform\n— triggers manual containment\n— reviews daily reports"]
    REGULATOR["🏛️  Regulator / Auditor\n— requires immutable audit log\n— reviews containment rationale\n— inspects AI decision trail"]
    CARDHOLDER["💳 Cardholder\n— protected from fraud\n— may experience containment\n  (card freeze / manual review)"]

    %% ── Business capabilities ─────────────────────────────────────
    subgraph PLATFORM["🧠  Agentic AI Risk Platform — 5 Core Capabilities"]

        CAP1["① Real-Time Goal Drift Detection\n────────────────────────────\n• Monitors every AI goal revision in <50ms\n• Detects 5 pathological drift patterns:\n  flip-flop · high-velocity · confidence-decay\n  slow-escalation · high-velocity-oscillation\n• Covers 8 CC fraud scenario types (KMS ontology)"]

        CAP2["② Graded Automated Containment\n────────────────────────────\n• L0 Monitor — log & sample only\n• L1 Freeze — lock goal revisions for this tx\n• L2 Force Manual Review — human must approve\n• L3 Quarantine — pause agent for device/customer\n• LLM advisory layer (slow path, HIGH/AMBIGUOUS)"]

        CAP3["③ Human-in-the-Loop Review\n────────────────────────────\n• L2/L3 incidents queued for analyst approval\n• Approval or suppression recorded in audit log\n• Portal shows LLM reason + full revision trace\n  to support informed decision-making"]

        CAP4["④ Immutable Audit Trail\n────────────────────────────\n• Every AI goal revision → Spanner (WORM)\n• Every containment decision → Spanner log\n• Daily CSV + JSON summary → GCS WORM bucket\n  with 7-year Object Retention lock\n• Full incident JSON per event stored at GCS"]

        CAP5["⑤ Operator Observability\n────────────────────────────\n• Risk dashboard: KPIs, containment rate, trend\n• Incident table with drill-down revision trace\n• Manual containment override from portal\n• Daily automated report (Cloud Scheduler)"]

    end

    %% ── Business outcomes ─────────────────────────────────────────
    subgraph OUTCOMES["✅  Business Outcomes"]
        O1["Fraud caught earlier\n(drift detected in real-time\nbefore final decision is wrong)"]
        O2["Fewer false positives\n(LLM provides nuanced rationale\nbefore hard containment)"]
        O3["Regulatory compliance\n(immutable decision audit trail\nfor every AI action)"]
        O4["Analyst efficiency\n(rich context at point of review\n— no manual log digging)"]
    end

    ANALYST -->|"uses portal to review\nand approve"| CAP3
    OPS -->|"deploys pipeline\ntriggers manual containment"| CAP5
    REGULATOR -->|"reads audit trail\nand daily reports"| CAP4
    CARDHOLDER -.->|"protected by"| CAP2

    CAP1 --> CAP2 --> CAP3
    CAP2 --> CAP4
    CAP5 --> CAP4
    CAP3 --> CAP4

    PLATFORM --> OUTCOMES

    classDef cap fill:#1a237e,stroke:#0d47a1,color:#fff
    classDef outcome fill:#1b5e20,stroke:#2e7d32,color:#fff
    classDef problem fill:#b71c1c,stroke:#c62828,color:#fff
    classDef actor fill:#4a148c,stroke:#6a1b9a,color:#fff
    class CAP1,CAP2,CAP3,CAP4,CAP5 cap
    class O1,O2,O3,O4 outcome
    class P1,P2,P3,P4 problem
    class ANALYST,OPS,REGULATOR,CARDHOLDER actor
```

---

## Diagram 2 — L0 Technical Architecture (System Context)

The major system blocks and how data moves between them.
No internal components — just the "boxes and arrows" view.

```mermaid
graph LR
    %% ── External / existing systems ──────────────────────────────
    subgraph EXTERNAL["Existing Systems (not in Pilot/)"]
        CC["cc_txn_monitor\n(Agentic CC Fraud Scorer)\nCloud Run — GCP\n────────────────\nPublishes goal.revised events\nvia ATS schema to Pub/Sub\n\nListens for containment signals\nand acts on them (freeze / review)"]
        BANK["Card Network / Core Banking\n(upstream transaction source)"]
    end

    %% ── The platform ──────────────────────────────────────────────
    subgraph PILOT["Agentic AI Risk Platform  —  Pilot/"]

        subgraph INGEST["① Event Ingestion (Pub/Sub)"]
            ATS_BUS["agentic-ats topic\n(goal revision event bus)"]
        end

        subgraph STREAM["② Real-Time Detection (Dataflow)"]
            PIPELINE["Apache Beam Streaming Pipeline\n────────────────────────────\n• Normalize & validate ATS events\n• FSM drift detector (stateful per tx)\n• Sliding-window count detector\n• LLM severity scorer (slow path)\n• Containment decision engine\n• Write to Spanner + WORM"]
        end

        subgraph STORE["③ Persistent Store (Spanner + GCS)"]
            DB["Cloud Spanner\nrisk-platform-db\n────────────────\ndrift_incidents\ngoal_revision_events\ncontainment_log"]
            WORM_STORE["GCS WORM Bucket\ncc-monitor-audit-worm\n────────────────\nincidents/ (per-event JSON)\nreports/ (daily CSV + summary)"]
        end

        subgraph SIGNAL["④ Containment Bus (Pub/Sub)"]
            CNT_BUS["containment-signals topic\n(freeze / quarantine signals)"]
        end

        subgraph SERVE["⑤ API + Portal (Cloud Run + GCS)"]
            API["Risk Platform API\nFastAPI on Cloud Run\n────────────────\nGET  /api/incidents/\nGET  /api/incidents/{id}\nPOST /api/containment/manual\nPOST /api/containment/{id}/approve\nGET  /api/reports/summary|trend|csv"]
            PORTAL["Risk Analyst Portal\nReact SPA on GCS\n────────────────\nDashboard · Incidents\nContainment Review"]
        end

        subgraph REPORT["⑥ Daily Reporting (Cloud Scheduler)"]
            SCHEDULER["Cloud Scheduler\n0 6 * * * UTC\n────────────────\nTriggering daily_report.py\n→ CSV + JSON summary\n→ GCS WORM bucket"]
        end

    end

    %% ── Actors ───────────────────────────────────────────────────
    ANALYST["👩‍💼 Risk Analyst"]
    OPS["👨‍💻 Operator"]

    %% ── Data flows ────────────────────────────────────────────────
    BANK -->|"card transactions"| CC
    CC -->|"goal.revised ATS event\n(JSON, Pub/Sub schema)"| ATS_BUS
    ATS_BUS -->|"streaming pull"| PIPELINE
    PIPELINE -->|"drift_incidents\ncontainment_log rows"| DB
    PIPELINE -->|"incident JSON\n(line-delimited)"| WORM_STORE
    PIPELINE -->|"containment signal\nL1+ only"| CNT_BUS
    CNT_BUS -->|"freeze / quarantine\ninstruction"| CC

    DB -->|"snapshot queries"| API
    API -->|"JSON responses"| PORTAL
    ANALYST -->|"HTTPS browse"| PORTAL
    ANALYST -->|"approve / suppress\ncontainment"| API
    OPS -->|"manual containment\ntrigger"| API
    API -->|"publish manual signal"| CNT_BUS

    SCHEDULER -->|"HTTP trigger"| PIPELINE
    PIPELINE -->|"daily CSV + summary"| WORM_STORE

    %% ── Styles ───────────────────────────────────────────────────
    classDef gcp fill:#1a73e8,stroke:#1565c0,color:#fff
    classDef beam fill:#e65100,stroke:#bf360c,color:#fff
    classDef store fill:#00695c,stroke:#004d40,color:#fff
    classDef portal fill:#4527a0,stroke:#311b92,color:#fff
    classDef external fill:#37474f,stroke:#263238,color:#fff
    classDef actor fill:#880e4f,stroke:#6a0039,color:#fff
    class ATS_BUS,CNT_BUS,SCHEDULER gcp
    class PIPELINE beam
    class DB,WORM_STORE store
    class API,PORTAL portal
    class CC,BANK external
    class ANALYST,OPS actor
```

---

## Diagram 3 — L0 Value Stream (Business Process Flow)

From a suspicious transaction to a resolved risk decision.

```mermaid
flowchart TD
    T["💳 Cardholder transaction\narrives at bank"]

    subgraph CC_SYS["cc_txn_monitor (existing)"]
        SCORE["Risk Scorer Agent\nevaluates transaction\nagainst 8+ fraud rules"]
        GOAL["Goal Planner\nrevises agent goal\nbased on evidence\n(MONITOR / ESCALATE /\nFREEZE / QUARANTINE)"]
        SCORE --> GOAL
        GOAL -->|"goal revised again"| GOAL
    end

    ATS["📨 ATS event published\nto Pub/Sub\n(goal.revised)"]

    subgraph DRIFT["Risk Platform (Pilot/)"]
        DETECT["⚡ Drift Detected\n< 50 ms\nFSM + window counter"]
        DECIDE["🎯 Containment Level Decided\nL0–L3 based on:\nrevision count · severity\nLLM advisory"]
    end

    subgraph OUTCOME["Outcome (automated)"]
        L0["L0 Log only\n(monitor)"]
        L1["L1 Freeze\nautomated\n← signal back to\ncc_txn_monitor"]
        L2["L2 Manual Review\n← queued in portal\nfor analyst approval"]
        L3["L3 Quarantine\n← queued + signal\ndevice fingerprint blocked"]
    end

    HUMAN["👩‍💼 Risk Analyst\nreviews in portal:\n• LLM reason\n• Full revision trace\n• Approves or suppresses"]

    AUDIT["📁 Immutable Audit\nSpanner + GCS WORM\nEvery decision logged\n7-year retention"]

    DAILY["📊 Daily Report\nCSV + JSON summary\nto GCS (automated)"]

    T --> SCORE
    GOAL -->|"publishes\ngoal.revised"| ATS
    ATS --> DETECT --> DECIDE
    DECIDE --> L0 & L1 & L2 & L3
    L2 --> HUMAN
    L3 --> HUMAN
    HUMAN -->|"approved"| L1
    HUMAN -->|"suppressed"| L0
    L0 & L1 & L2 & L3 --> AUDIT
    AUDIT --> DAILY

    classDef auto fill:#1b5e20,stroke:#2e7d32,color:#fff
    classDef human fill:#880e4f,stroke:#6a0039,color:#fff
    classDef platform fill:#1a237e,stroke:#283593,color:#fff
    classDef existing fill:#37474f,stroke:#263238,color:#fff
    class L0,L1 auto
    class L2,L3,HUMAN human
    class DETECT,DECIDE platform
    class SCORE,GOAL existing
```

---

## Diagram 4 — L0 Fraud Scenario Coverage

The 8 real-world CC fraud scenarios the platform is designed to catch,
and which drift pattern each produces. Grounded in the KMS ontology.

```mermaid
mindmap
  root((Agentic AI<br/>Goal Drift<br/>Risk Platform))
    Fraud Scenario Coverage
      S1 Card Testing
        6 micro-txns under $1 in 5 min
        flip-flop drift
        BigQuery velocity latency
      S2 Impossible Travel
        NY → Lagos in 55 min
        confidence-oscillation
        Conflicting geo vs IP signals
      S3 Bust-Out Fraud
        Spend trajectory over 7 weeks
        high-velocity-oscillation
        False repayment reset
      S4 Account Takeover via TOR
        3AM + TOR + new device
        confidence-decay
        LLM hallucinated travel record
      S5 CVV Brute Force
        4 declines then approval
        flip-flop drift
        Stale Spanner card cache
      S6 High-Risk Merchant
        Online gambling cross-border
        slow-escalation
        Compound risk blindness
      S7 Phishing Merchant Name
        Amaz0n-Prme.net ≠ Amazon
        flip-flop drift
        Boundary ambiguity
      S8 Burst After Dormancy
        8 months quiet then 8 txns
        high-velocity-oscillation
        Cumulative vs single-txn signals
    Detection Patterns
      flip-flop
        A→B→A within 5 steps
        Threshold 3 revisions
      high-velocity
        ≥5 revisions per 60s
        Sliding window 60s·10s slide
      confidence-decay
        3 consecutive drops gt 0.05
        LLM scorer validates
      slow-escalation
        Count threshold ≥4 revisions
        Window-based detector
    Containment Levels
      L0 Monitor Only
        Log and sample
        No agent intervention
      L1 Freeze
        Lock goal revisions
        Automated signal
      L2 Force Manual Review
        Human approval required
        Queued in portal
      L3 Quarantine
        Device fingerprint blocked
        Human approval required
```

---

## L0 Summary — Key Numbers

| Dimension | Value |
|---|---|
| **Fraud scenarios covered** | 8 (from KMS CC ontology) |
| **Drift pattern types** | 5 (flip-flop, high-velocity, confidence-decay, slow-escalation, high-velocity-oscillation) |
| **Detection latency target** | < 50 ms (fast path FSM + window) |
| **Containment levels** | 4 (L0 Monitor → L3 Quarantine) |
| **Audit retention** | 7 years (GCS WORM Object Retention) |
| **Human review threshold** | L2+ (containment_level ≥ 2) |
| **Platform components** | 6 (Pub/Sub × 2, Dataflow, Spanner, Cloud Run API, GCS Portal) |
| **Daily reporting** | Automated CSV + JSON summary (Cloud Scheduler 06:00 UTC) |
| **Portal refresh interval** | 15 seconds (live polling) |
