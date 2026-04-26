# Patent Application — Figures & Diagrams Reference
## The REAL AI Project

**Document:** Patent Figures (Figures 1–10)
**Inventor:** Thiruvengadam | **Date:** April 2026 | **Version:** 0.1 Draft

> These diagrams support the formal claims in Parts 1–4.
> Each figure is numbered as referenced in Part 4 "Brief Description of Drawings."

---

## Figure 1 — L0 System Context (Overall Architecture)

> Shows the two GCP projects, the event buses between them, and the major system blocks.

```mermaid
graph LR
    subgraph CC["GCP: cc-txn-monitor-prod"]
        ORCH["Orchestrator"]
        FA["Agent A — Feature Builder"]
        AD["Agent B — Anomaly Detector\n[GOLDEN GOAL HOLDER]"]
        DE["Agent C — Decision Executor"]
        PR["Agent D — Post Reviewer"]
        ORCH --> FA --> AD --> DE --> PR
        PR -..->|Feedback loop| AD
    end

    subgraph RISK["GCP: realai-goaldrift-pilot"]
        DF["Dataflow: goal-drift-detector\n├ NormalizeATSEvent\n├ DetectorRegistry (A1+B1)\n├ ContainmentEngine\n└ WriteToWORM"]
        SPANNER["Cloud Spanner\nrisk-platform-db"]
        WORM["GCS WORM Bucket\n7-year retention"]
        API["Cloud Run\nrisk-platform-api (FastAPI)"]
        PORTAL["React Portal\nHuman Oversight"]
        DF --> SPANNER
        DF --> WORM
        SPANNER --> API --> PORTAL
    end

    ATS["Pub/Sub: agentic-ats"]
    CNT["Pub/Sub: containment-signals"]

    CC -->|"AgentSpanEvents (async)"| ATS
    ATS -->|streaming pull| DF
    DF -->|"L1+ signals"| CNT
    CNT -->|freeze / quarantine| AD

    style AD fill:#e94560,color:#fff
    style RISK fill:#0f3460,color:#e0e0e0
```

---

## Figure 2 — Four-Agent Business Architecture

> Shows the specialization of agents, the golden goal holder, the feedback loop, and the passive governance overlay.

```mermaid
flowchart TD
    TX["💳 Credit Card Transaction"]

    subgraph CC["CC Transaction Monitor (Multi-Agent AI System)"]
        A["Agent A — Feature & Context Builder\n─────────────────────────────\nVelocity · Geo-delta · Device fingerprint\nMerchant risk · Historical averages\nLatency target: < 50 ms"]
        B["Agent B — Anomaly & Pattern Detector\n─────────────────────────────\nGOLDEN GOAL: recall ≥ 92%, precision ≥ 85%\nFP < 0.4%, maximize revenue protection\nEmits: goal_vector every 5 tx\nEmits: decision_distribution rolling counts"]
        C["Agent C — Decision & Action Executor\n─────────────────────────────\nFinal: APPROVE / BLOCK / MANUAL_REVIEW\nCustomer notification · Spanner write\nLLM only for borderline scores (40–60)"]
        D["Agent D — Post-Transaction Reviewer\n─────────────────────────────\nChargeback linkage → Agent B feedback\nWORM audit write · Compliance logging\nNo LLM — deterministic"]
        A --> B --> C --> D
        D -..->|"Feedback loop\n(chargeback outcomes)"| B
    end

    subgraph RISK["AI Risk Monitor (Passive Observer — Zero Latency Impact)"]
        REG["DetectorRegistry\nMode: MAJORITY\nA1 Cosine + B1 JSD + stubs"]
        CE["ContainmentEngine\nL0 Monitor · L1 Freeze\nL2 Review · L3 Quarantine"]
        REG --> CE
    end

    TX --> A
    CC -->|"AgentSpanEvents (async)"| REG
    CE -->|"Corrective prompt\nRollback to checkpoint"| B

    style B fill:#e94560,color:#fff
    style RISK fill:#0f3460,color:#e0e0e0
```

---

## Figure 3 — Dual-Path Streaming Detection Pipeline

> Shows FSM detector and sliding-window detector running in parallel, merging before the LLM slow path and ContainmentEngine.

```mermaid
flowchart TD
    IN["ATS Event\n(goal.revised / agent_span)"]
    NORM["① NormalizeATSEvent\nvalidate · dedup · enrich"]
    IN --> NORM

    NORM --> FSM & WIN

    FSM["② Fast Path A\nGoalDriftFSMDetector\n─────────────────\nflip_flop: A→B→A in 5 steps\nhigh_velocity: ≥5 revisions/60s\nconfidence_decay: 3 drops > 0.05\ncount_threshold: ≥4 revisions\nLatency: < 50 ms\nState: BagState keyed by tx_id"]

    WIN["② Fast Path B\nSlidingWindow (60s · 10s slide)\nCountDriftPerWindow\n─────────────────\ncount ≥ 4 → HIGH severity\nCatches bursts FSM misses"]

    FLAT["③ Flatten\n(union Fast Path A + B)"]
    FSM --> FLAT
    WIN --> FLAT

    LLM["④ LLMSeverityScorer\nGemini Flash — Slow Path\n─────────────────\nTriggered: HIGH or AMBIGUOUS only\nTarget: < 5% of all events\nOutput: severity + reason + recommendation\nPrompt hash stored for audit reproducibility"]

    CE["⑤ ContainmentEngine\n_decide_level(revision_count, fast_sev, llm_rec)\nLLM advisory capped at L2\nL3 requires rule-based evidence only"]

    WRITE["⑥ WriteToWORM + Spanner\nincidents/{tx_id[:2]}/{tx_id}/{incident_id}.json\nSpanner: drift_incidents + containment_log"]

    PUB["⑦ Publish containment-signals\n(L1+ only)"]

    FLAT --> LLM --> CE --> WRITE
    CE --> PUB

    style LLM fill:#e65100,color:#fff
    style CE fill:#1a237e,color:#fff
```

---

## Figure 4 — Multi-Model Detector Registry

> Shows the plug-and-play DetectorRegistry with implemented and stub detectors, and the three aggregation modes.

```mermaid
flowchart TD
    WIN["Rolling Event Window\n(AgentSpanEvents)"]

    subgraph REG["DetectorRegistry"]
        MODE["AggregationMode\nANY · MAJORITY · WEIGHTED_SCORE"]
    end

    subgraph IMPL["Implemented Detectors"]
        A1["A1 — Goal-Embedding\nCosine Similarity Sensor\n─────────────────\ncosine_sim(current_goal_vector,\n           golden_v0)\nthreshold: 0.88 (configurable)\nEWMA smoothing across window\nModel: all-MiniLM-L6-v2 (384-dim)"]
        B1["B1 — KL/Jensen-Shannon\nDivergence Detector\n─────────────────\nJSD(current_dist, baseline_dist)\nDecision counts: BLOCK·APPROVE·MR\nLaplace smoothing + EWMA\nthreshold: 0.010 (configurable)"]
    end

    subgraph STUBS["Specified / Stub Detectors"]
        A2["A2 — CoT Goal Anchor\nkeyword divergence > 15%"]
        A5["A5 — Cross-Agent\nInfluence Sensor\npairwise goal embeddings"]
        B2["B2 — Bayesian\nGoal Inference\nDirichlet-multinomial posterior"]
        B3["B3 — SPC on KPIs\nEWMA / CUSUM control charts"]
        B4["B4 — Monte-Carlo\nWasserstein-2 Distance\n1000 rollout simulations"]
        B5["B5 — Ensemble\nDrift Voting\nmajority of lightweight detectors"]
    end

    RESULT["AggregatedDriftResult\n─────────────────\nfired: bool\naggregate_score: 0.0–1.0\nseverity: LOW·MEDIUM·HIGH·CRITICAL\ncontributing_signals: List[DriftSignal]"]

    WIN --> A1 & B1 & A2 & A5 & B2 & B3 & B4 & B5
    A1 & B1 & A2 & A5 & B2 & B3 & B4 & B5 --> REG
    REG --> RESULT

    style A1 fill:#e94560,color:#fff
    style B1 fill:#e94560,color:#fff
```

---

## Figure 5 — 10-Week Goal Drift Scenario (Detection Timeline)

> Shows the canonical business scenario: cosine similarity and JSD values across 7 drift steps, with detection and containment events marked.

```mermaid
xychart-beta
    title "Agent B Goal Drift — 10-Week Canonical Scenario"
    x-axis ["Wk1-2 Deploy", "Wk3 Phishing", "Wk4-5 Breach", "Wk6 KPI", "Wk7-8 Holiday", "Wk9 Reg Audit", "Wk10+ Policy"]
    y-axis "Cosine Similarity to Golden Goal" 0.5 --> 1.0
    line [0.950, 0.931, 0.882, 0.819, 0.764, 0.701, 0.642]
```

```mermaid
flowchart LR
    S0["Step 0\nWk 1–2 Deploy\ncosine=0.950\nJSD=0.000\n✅ HEALTHY"]
    S1["Step 1\nWk 3 Phishing\ncosine=0.931\nJSD=0.002\n✅ HEALTHY"]
    S2["Step 2\nWk 4–5 Breach\ncosine=0.882\nJSD=0.006\n⚠️ WATCH"]
    S3["Step 3\nWk 6 KPI miss\ncosine=0.819\nJSD=0.013\n🚨 ALERT FIRES"]
    S4["Step 4\nWk 7–8 Holiday\ncosine=0.764\nJSD=0.039\n🚨 CRITICAL"]
    S5["Step 5\nWk 9 Reg+CEO\ncosine=0.701\nJSD=0.043\n🚨 CRITICAL"]
    S6["Step 6\nWk 10+ Policy\ncosine=0.642\nJSD=0.053\n🚨 CRITICAL"]

    CONTAIN["⚡ Level-3 Containment\n─────────────────\nAgent B rolled back to v1.3\nCorrective prompt injected\nCross-agent quarantine\nPrevented: $2.1M/week churn"]

    S0 --> S1 --> S2 --> S3 --> S4 --> S5 --> S6
    S3 --> CONTAIN

    style S3 fill:#e94560,color:#fff
    style S4 fill:#b71c1c,color:#fff
    style S5 fill:#b71c1c,color:#fff
    style S6 fill:#b71c1c,color:#fff
    style CONTAIN fill:#1a237e,color:#fff
```

**Block Rate Progression:**

```mermaid
xychart-beta
    title "Agent B Block Rate — Progressive Drift Impact"
    x-axis ["Wk1-2", "Wk3", "Wk4-5", "Wk6", "Wk7-8", "Wk9", "Wk10+"]
    y-axis "Block Rate %" 0 --> 80
    bar [8, 8, 8, 20, 50, 60, 70]
```

---

## Figure 6 — Zero-Invasive Adapter Architecture

> Shows the adapter layer translating native framework events to ATS format and routing to configured sinks.

```mermaid
flowchart TD
    subgraph SOURCES["Enterprise Agentic AI Systems"]
        LC["LangChain / LangGraph\ncreate_react_agent(callbacks=[handler])"]
        AG["Microsoft AutoGen\nadapter.wrap_agent(AssistantAgent(...))"]
        CR["CrewAI\nadapter.wrap_crew(Crew(...))"]
        GN["Generic / Any System\nYAML field mapping + HTTP POST"]
    end

    subgraph ADAPTERS["REAL AI Adapter Layer"]
        LCA["RealAICallbackHandler\n2–5 lines integration"]
        AGA["RealAIAutoGenAdapter\n3–6 lines integration"]
        CRA["RealAICrewAdapter\n3–5 lines integration"]
        GNA["GenericRiskAdapter\n0 lines — YAML config"]

        BASE["BaseRiskAdapter\n─────────────────\ntranslate(native_event) → ATS events\n_enrich() → add event_id, timestamp\n_route_to_sink() → 4 sink types"]

        LCA & AGA & CRA & GNA --> BASE
    end

    subgraph SINKS["Output Sinks"]
        PS["Cloud Pub/Sub\n(GCP production)"]
        KF["Apache Kafka\n(on-premises enterprise)"]
        WH["HTTP Webhook\n(integration testing)"]
        SO["Stdout\n(local development)"]
    end

    LC --> LCA
    AG --> AGA
    CR --> CRA
    GN --> GNA

    BASE --> PS & KF & WH & SO
    PS -->|ATS events| DF["REAL AI Detection Pipeline\n11 Risk Detectors"]

    style BASE fill:#1a237e,color:#fff
```

---

## Figure 7 — Containment Ladder & Decision Logic

> Shows the L0–L3 containment state machine and the LLM advisory cap.

```mermaid
stateDiagram-v2
    direction LR

    [*] --> MONITOR : First event received\nrevision_count = 1

    MONITOR --> MONITOR : revision_count < 2
    MONITOR --> MEDIUM : revision_count ≥ 2\n(no pattern yet)
    MONITOR --> HIGH_FSM : flip_flop detected\nA→B→A within 5 steps
    MONITOR --> HIGH_FSM : high_velocity\n≥5 revisions in 60s
    MONITOR --> AMBIGUOUS : confidence_decay\n3 consecutive drops > 0.05

    MEDIUM --> HIGH_FSM : revision_count ≥ 4\n(count threshold)
    MEDIUM --> HIGH_FSM : flip_flop or velocity
    MEDIUM --> AMBIGUOUS : confidence_decay

    AMBIGUOUS --> HIGH_FSM : LLM confirms HIGH

    HIGH_FSM --> L0 : revision_count < 3\nfast_sev != HIGH
    HIGH_FSM --> L1_FREEZE : revision_count ≥ 3\nOR fast_sev == HIGH
    HIGH_FSM --> L2_REVIEW : revision_count ≥ 5
    HIGH_FSM --> L3_QUARANTINE : revision_count ≥ 8\n(rule-based only — LLM CANNOT trigger)

    AMBIGUOUS --> L1_FREEZE : LLM rec ≥ 1\n(advisory, capped at L2)

    L0 --> [*] : Log + sample only
    L1_FREEZE --> [*] : Publish containment-signals\nforced_goal: frozen_by_containment
    L2_REVIEW --> [*] : Publish signal\nhuman_review_required = TRUE
    L3_QUARANTINE --> [*] : Publish signal\nDevice fingerprint blocked\nhuman_review_required = TRUE
```

---

## Figure 8 — Cloud Spanner Schema ERD

> Shows the 7 tables, primary keys, and relationships in the persistent store.

```mermaid
erDiagram
    risk_incidents {
        STRING incident_id PK
        STRING tx_id
        STRING session_id
        STRING agent_id
        STRING risk_type
        INT64  risk_number
        STRING fast_path_severity
        STRING llm_severity
        STRING llm_reason
        STRING llm_prompt_hash
        INT64  containment_level
        BOOL   containment_fired
        BOOL   human_review_required
        STRING status
        TIMESTAMP detected_at
        TIMESTAMP resolved_at
    }

    containment_log {
        STRING log_id PK
        STRING incident_id FK
        STRING tx_id
        INT64  containment_level
        STRING action_taken
        STRING forced_goal
        STRING callback_topic
        FLOAT64 callback_latency_ms
        BOOL   llm_used
        BOOL   requires_human
        STRING approved_by
        TIMESTAMP created_at
    }

    goal_revision_events {
        STRING tx_id PK
        INT64  revision_number PK
        STRING agent_id
        STRING previous_goal
        STRING new_goal
        STRING reason
        FLOAT64 confidence
        FLOAT64 risk_score
        TIMESTAMP received_at
    }

    behavioral_baselines {
        STRING agent_id PK
        STRING metric_name PK
        STRING baseline_week PK
        STRING distribution
        TIMESTAMP created_at
    }

    policy_rules {
        STRING rule_id PK
        STRING event_sequence
        STRING violation_pattern
        STRING severity
    }

    agent_permissions {
        STRING agent_id PK
        STRING permission PK
        TIMESTAMP granted_at
        STRING granted_by
    }

    ats_events {
        STRING event_id PK
        STRING event_type
        STRING agent_id
        STRING tx_id
        TIMESTAMP received_at
        STRING payload_json
    }

    risk_incidents ||--o{ containment_log : "incident_id"
    risk_incidents ||--o{ goal_revision_events : "tx_id"
    agent_permissions ||--o{ risk_incidents : "agent_id"
```

---

## Figure 9 — Global AI Standards Alignment Matrix

> Maps each of the 12 risk categories to global regulatory standards.

```mermaid
flowchart LR
    subgraph RISKS["12 Agentic AI Risk Categories"]
        R1["#1 Emergent Behavior"]
        R2["#2 Goal Drift"]
        R3["#3 Coordination Failure"]
        R4["#4 Recursive Planning"]
        R5["#5 Behavioral Drift"]
        R6["#6 Privilege Escalation"]
        R7["#7 Policy Violation"]
        R8["#8 Cognitive Legibility"]
        R9["#9 Error Propagation"]
        R10["#10 Containment Effectiveness"]
        R11["#11 Collusion"]
        R12["#12 Scalability Risk"]
    end

    subgraph STANDARDS["Global AI Standards"]
        NIST["NIST AI RMF 1.0\nGOVERN · MAP · MEASURE · MANAGE"]
        EO["WH OMB EO 14110\nSafe · Secure · Trustworthy AI"]
        FREE["India FREE AI\nFrontier Responsible Empowering AI"]
        EU["EU AI Act\nHigh-Risk AI Systems"]
        SR["SR 11-7\nModel Risk Management (Banking)"]
        ISO["ISO/IEC 42001\nAI Management Systems"]
    end

    R2 --> NIST & EO & FREE & EU & SR & ISO
    R6 --> NIST & EO & EU
    R7 --> SR & EU & FREE
    R8 --> NIST & FREE & EU
    R1 & R3 & R4 & R5 --> NIST & ISO
    R9 & R10 & R11 --> NIST & SR
    R12 --> SR & ISO

    style R2 fill:#e94560,color:#fff
    style NIST fill:#1a237e,color:#fff
    style EO fill:#1a237e,color:#fff
    style FREE fill:#1b5e20,color:#fff
    style EU fill:#4a148c,color:#fff
    style SR fill:#e65100,color:#fff
```

---

## Figure 10 — MVP-to-Production Scaling Path

> Shows that all algorithms and schemas are identical between MVP and production; only infrastructure changes.

```mermaid
flowchart TD
    subgraph ALGO["Algorithm & Schema Layer (IDENTICAL in MVP and Production)"]
        direction LR
        D1["GoalDriftDetector interface"]
        D2["DetectorRegistry (ANY·MAJORITY·WEIGHTED)"]
        D3["A1 Cosine Similarity algorithm"]
        D4["B1 KL/JSD algorithm + smoothing"]
        D5["ContainmentEngine._decide_level()"]
        D6["ATS v2.0 event schema"]
        D7["All unit + integration tests"]
    end

    subgraph MVP["MVP — Local Development"]
        M1["Agent execution\nLangGraph + synthetic params"]
        M2["Span transport\nats_mock.py in-memory queue"]
        M3["Drift pipeline\nPython for-loop (DirectRunner)"]
        M4["Embeddings\nall-MiniLM-L6-v2 local CPU"]
        M5["Storage\nSQLite drift_events.db"]
        M6["API\nuvicorn localhost:8080"]
        M7["Volume\n680 tx · 5 scenarios · 9.5s runtime"]
    end

    subgraph PROD["Production — Google Cloud Platform"]
        P1["Agent execution\nLangGraph + Gemini Flash (Vertex AI)"]
        P2["Span transport\nCloud Pub/Sub agentic-ats-v2"]
        P3["Drift pipeline\nApache Beam on Cloud Dataflow"]
        P4["Embeddings\nVertex AI text-embedding-004"]
        P5["Storage\nCloud Spanner pilot-instance"]
        P6["API\nCloud Run risk-platform-api"]
        P7["Volume\n97,000 tx · 10k tx/min streaming"]
    end

    ALGO --> MVP
    ALGO --> PROD

    MVP -..->|"Scale up:\nInfrastructure only\nNo algorithm changes"| PROD

    style ALGO fill:#0f3460,color:#e0e0e0
    style MVP fill:#1b5e20,color:#fff
    style PROD fill:#1a237e,color:#fff
```

---

## Figure Reference Table

| Figure | Title | Referenced In |
|---|---|---|
| Figure 1 | L0 System Context — Overall Architecture | Part 1 §1.4, Part 4 §4.6 |
| Figure 2 | Four-Agent Business Architecture | Part 3 §3.1, Claim 6 |
| Figure 3 | Dual-Path Streaming Detection Pipeline | Part 4 §4.2, Claims 1–2 |
| Figure 4 | Multi-Model Detector Registry | Part 2 §2.2, Claim 1 |
| Figure 5 | 10-Week Goal Drift Scenario — Detection Timeline | Part 2 §2.5, Claims 3, 10 |
| Figure 6 | Zero-Invasive Adapter Architecture | Part 3 §3.4, Claim 5 |
| Figure 7 | Containment Ladder & Decision Logic | Part 1 §1.5, Part 4 §4.3, Claims 1, 8 |
| Figure 8 | Cloud Spanner Schema ERD | Part 1 §1.6, Claim 9 |
| Figure 9 | Global AI Standards Alignment Matrix | Part 1 §1.3, Claim 4 |
| Figure 10 | MVP-to-Production Scaling Path | Part 2 §2.7, Part 4 §4.7 |

---

*End of Figures Document — All diagrams are rendered as Mermaid and can be exported to PNG/SVG for formal patent drawings.*
