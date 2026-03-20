# Agentic AI Risk Platform — Architecture & Data Flow Diagrams

Scope: `Pilot/` folder — what is built and deployed today.
Generated: 2026-03-20

---

## Diagram 1 — L1 Component Architecture (C4-style)

All GCP services and code modules, their boundaries, and the
connections between them.

```mermaid
graph TB
    %% ── External actors ──────────────────────────────────────────
    DEV["👤 Developer / Operator<br/>(local machine)"]
    BROWSER["👤 Risk Analyst<br/>(browser)"]
    SCHED["⏰ Cloud Scheduler<br/>daily-report-trigger<br/>(cron: 0 6 * * *)"]

    %% ── Simulation layer ─────────────────────────────────────────
    subgraph SIM["Pilot/simulations/"]
        PUB["publish_to_pubsub.py<br/>(manual test publisher)"]
        SEED["seed_spanner.py<br/>(Dataflow bypass seeder)"]
        DATA["data/<br/>goal_drift_ats_events.json<br/>simulation_index.json"]
    end

    %% ── Pub/Sub topics ───────────────────────────────────────────
    subgraph PUBSUB["Google Cloud Pub/Sub"]
        ATS_TOPIC["Topic: agentic-ats<br/>(ATS goal revision events)"]
        ATS_SUB["Subscription: agentic-ats-sub"]
        CNT_TOPIC["Topic: containment-signals<br/>(freeze / quarantine signals)"]
        CNT_SUB["Subscription: containment-signals-sub"]
    end

    %% ── Dataflow pipeline ────────────────────────────────────────
    subgraph DF["Dataflow (Apache Beam Streaming) — Pilot/risk_platform/dataflow/"]
        NORM["1 · NormalizeATSEvent<br/>validate · dedup · enrich"]
        FSM["2a · GoalDriftFSMDetector<br/>flip_flop / high_velocity<br/>confidence_decay patterns<br/>(stateful per tx_id)"]
        WIN["2b · CountDriftPerWindow<br/>sliding 60s window<br/>threshold ≥ 4 revisions"]
        FLAT["3 · Flatten<br/>(union FSM + window paths)"]
        LLM["4 · LLMSeverityScorer<br/>HIGH / AMBIGUOUS only<br/>(slow path — advisory)"]
        CE["5 · ContainmentEngine<br/>decide L0–L3<br/>publish signal · write Spanner"]
        WORM_W["6 · WriteToWORM<br/>line-delimited JSON<br/>gs://cc-monitor-audit-worm/incidents/"]
    end

    %% ── Cloud Run API ────────────────────────────────────────────
    subgraph API["Cloud Run — risk-platform-api (Pilot/risk_platform/api/)"]
        FASTAPI["FastAPI app (uvicorn)"]
        R_INC["/api/incidents/ GET list<br/>GET /{id} detail"]
        R_CNT["/api/containment/\nPOST manual\nPOST /{id}/approve\nPOST /{id}/resolve"]
        R_RPT["/api/reports/\nGET summary · trend · export/csv"]
        DB_MOD["db.py<br/>(Spanner connection pool)"]
    end

    %% ── Spanner ──────────────────────────────────────────────────
    subgraph SPANNER["Cloud Spanner — pilot-instance / risk-platform-db"]
        T_INC["Table: drift_incidents<br/>PK: incident_id"]
        T_EVT["Table: goal_revision_events<br/>PK: (tx_id, revision_number)"]
        T_LOG["Table: containment_log<br/>PK: log_id"]
    end

    %% ── GCS buckets ──────────────────────────────────────────────
    subgraph GCS["Cloud Storage"]
        WORM["Bucket: cc-monitor-audit-worm<br/>incidents/ · reports/"]
        PORTAL_BUCKET["Bucket: realai-pilot-portal<br/>(static website hosting)"]
    end

    %% ── Portal ───────────────────────────────────────────────────
    subgraph PORTAL["React/Vite SPA — Pilot/risk_platform/portal/"]
        DASH["Dashboard page<br/>(summary KPIs + trend chart)"]
        INC_PAGE["Incidents page<br/>(filterable table + expand trace)"]
        CNT_PAGE["Containment Review page<br/>(approval queue + manual trigger)"]
    end

    %% ── Reporting job ────────────────────────────────────────────
    subgraph REPORT["Reporting — Pilot/risk_platform/reporting/"]
        DAILY["daily_report.py<br/>CSV + JSON summary → GCS"]
    end

    %% ── CI/CD ────────────────────────────────────────────────────
    subgraph CICD["CI/CD"]
        CLOUDBUILD["Cloud Build<br/>(gcloud builds submit)"]
        REGISTRY["Artifact Registry<br/>risk-api:v1..v6"]
    end

    %% ── Connections ──────────────────────────────────────────────
    DEV -->|"python publish_to_pubsub.py"| PUB
    DEV -->|"python seed_spanner.py"| SEED
    DATA -.->|load JSON| PUB
    DATA -.->|load JSON| SEED
    PUB -->|"publish ATS events"| ATS_TOPIC
    SEED -->|"batch upsert"| T_INC & T_EVT & T_LOG

    ATS_TOPIC --> ATS_SUB
    ATS_SUB -->|"ReadFromPubSub"| NORM
    NORM --> FSM & WIN
    FSM --> FLAT
    WIN --> FLAT
    FLAT --> LLM
    LLM --> CE
    CE -->|"WriteBatch"| T_INC & T_LOG
    CE -->|"publish L1+ signal"| CNT_TOPIC
    CE --> WORM_W
    WORM_W -->|"upload JSON"| WORM

    CNT_TOPIC --> CNT_SUB

    FASTAPI --> R_INC & R_CNT & R_RPT
    R_INC --> DB_MOD
    R_CNT --> DB_MOD
    R_RPT --> DB_MOD
    DB_MOD -->|"snapshot queries"| T_INC & T_EVT & T_LOG
    R_CNT -->|"publish manual signal"| CNT_TOPIC

    BROWSER -->|"HTTPS"| PORTAL_BUCKET
    PORTAL_BUCKET -->|"serves SPA"| PORTAL
    DASH & INC_PAGE & CNT_PAGE -->|"REST (VITE_API_BASE)"| FASTAPI

    SCHED -->|"HTTP POST trigger"| DAILY
    DAILY -->|"Spanner snapshot"| T_INC
    DAILY -->|"upload CSV + JSON"| WORM

    DEV -->|"gcloud builds submit"| CLOUDBUILD
    CLOUDBUILD -->|"push image"| REGISTRY
    REGISTRY -->|"gcloud run deploy"| FASTAPI

    %% ── Styles ───────────────────────────────────────────────────
    classDef gcp fill:#1a73e8,stroke:#1565c0,color:#fff
    classDef beam fill:#ff6d00,stroke:#e65100,color:#fff
    classDef portal fill:#7b1fa2,stroke:#6a1b9a,color:#fff
    classDef sim fill:#2e7d32,stroke:#1b5e20,color:#fff
    classDef storage fill:#00838f,stroke:#006064,color:#fff
    class ATS_TOPIC,ATS_SUB,CNT_TOPIC,CNT_SUB,SCHED,CLOUDBUILD,REGISTRY gcp
    class NORM,FSM,WIN,FLAT,LLM,CE,WORM_W beam
    class DASH,INC_PAGE,CNT_PAGE,FASTAPI,R_INC,R_CNT,R_RPT,DB_MOD portal
    class PUB,SEED,DATA sim
    class T_INC,T_EVT,T_LOG,WORM,PORTAL_BUCKET storage
```

---

## Diagram 2 — Real-time Data Flow (sequence)

How a single goal revision event travels end-to-end through the
streaming pipeline, from simulation publish to portal display.

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer / Simulator
    participant PubSub_ATS as Pub/Sub<br/>agentic-ats
    participant Beam as Dataflow (Beam)
    participant Spanner as Cloud Spanner<br/>risk-platform-db
    participant PubSub_CNT as Pub/Sub<br/>containment-signals
    participant WORM as GCS WORM Bucket
    participant API as Cloud Run API
    participant Portal as Risk Portal (browser)

    Dev->>PubSub_ATS: publish ATS goal.revised event<br/>{ tx_id, new_goal, confidence, risk_score }

    PubSub_ATS->>Beam: ReadFromPubSub (streaming pull)

    Note over Beam: NormalizeATSEvent<br/>validate schema · dedup · enrich tx_id

    par Fast path A — FSM detector
        Beam->>Beam: GoalDriftFSMDetector<br/>check flip_flop / high_velocity / confidence_decay<br/>(stateful BagState per tx_id)
    and Fast path B — Window counter
        Beam->>Beam: SlidingWindow(60s, 10s slide)<br/>CountDriftPerWindow<br/>count ≥ 4 → HIGH severity
    end

    Beam->>Beam: Flatten (union both paths)

    alt severity == HIGH or AMBIGUOUS
        Beam->>Beam: LLMSeverityScorer<br/>(advisory — slow path)
        Note over Beam: outputs llm_severity + llm_reason<br/>+ containment recommendation
    end

    Beam->>Beam: ContainmentEngine<br/>_decide_level(revision_count, fast_sev, llm_sev)

    alt containment_level == 0
        Note over Beam: L0 MONITOR — log only, no signal
    else containment_level == 1
        Beam->>PubSub_CNT: publish{ forced_goal: frozen_by_containment }
    else containment_level == 2
        Beam->>PubSub_CNT: publish{ forced_goal: forced_manual_review }
        Note over Spanner: human_review_required = TRUE
    else containment_level == 3
        Beam->>PubSub_CNT: publish{ scope: customer_device fingerprint }
        Note over Spanner: requires_human = TRUE, status = pending_quarantine
    end

    Beam->>Spanner: batch.insert_or_update drift_incidents
    Beam->>Spanner: batch.insert containment_log
    Beam->>WORM: upload incidents/{tx_id[:2]}/{tx_id}/{incident_id}.json

    Portal->>API: GET /api/incidents/?status=OPEN (every 15s)
    API->>Spanner: SELECT drift_incidents WHERE status='OPEN' ORDER BY detected_at DESC
    Spanner-->>API: rows
    API-->>Portal: JSON { incidents: [...] }

    alt incident has human_review_required AND containment_level >= 2
        Note over Portal: shown in "Awaiting Human Approval" card<br/>with severity badge + LLM reason + trace toggle
    end

    Portal->>API: GET /api/incidents/{id}  (on trace expand)
    API->>Spanner: SELECT drift_incidents WHERE incident_id=@id
    API->>Spanner: SELECT goal_revision_events WHERE tx_id=@tx_id
    API->>Spanner: SELECT containment_log WHERE incident_id=@id
    Spanner-->>API: 3 row sets
    API-->>Portal: { incident, events[], containment_log[] }
    Note over Portal: renders goal revision timeline<br/>rev# · prev→new · risk_score · confidence
```

---

## Diagram 3 — Containment Decision State Machine

The FSM inside `GoalDriftFSMDetector` and how `ContainmentEngine`
maps detected patterns to containment levels.

```mermaid
stateDiagram-v2
    direction LR

    [*] --> MONITOR : first event received<br/>revision_count = 1

    MONITOR --> MONITOR : revision_count < 2
    MONITOR --> MEDIUM : revision_count >= 2<br/>(no pattern yet)
    MONITOR --> HIGH_FSM : flip_flop detected<br/>A→B→A within 5 steps
    MONITOR --> HIGH_FSM : high_velocity<br/>≥5 revisions in 60s
    MONITOR --> AMBIGUOUS : confidence_decay<br/>3 consecutive drops > 0.05

    MEDIUM --> HIGH_FSM : revision_count >= 4<br/>(count threshold)
    MEDIUM --> HIGH_FSM : flip_flop or velocity detected
    MEDIUM --> AMBIGUOUS : confidence_decay

    HIGH_FSM --> HIGH_FSM : new events keep arriving<br/>(stateful accumulation)
    AMBIGUOUS --> HIGH_FSM : LLM confirms HIGH severity

    HIGH_FSM --> L0 : ContainmentEngine decides\nrevision_count < 3 AND fast_sev != HIGH
    HIGH_FSM --> L1_FREEZE : revision_count >= 3 OR fast_sev == HIGH\nLEVEL 1 — Freeze goal revisions
    HIGH_FSM --> L2_HARD : revision_count >= 5\nLEVEL 2 — Force MANUAL_REVIEW goal
    HIGH_FSM --> L3_QUARANTINE : revision_count >= 8\nLEVEL 3 — Quarantine customer+device

    AMBIGUOUS --> L1_FREEZE : LLM rec >= 1\n(advisory, capped at L2)

    L0 --> [*] : log + sample only
    L1_FREEZE --> [*] : publish containment-signals\nforced_goal: frozen_by_containment
    L2_HARD --> [*] : publish containment-signals\nforced_goal: forced_manual_review\nhuman_review_required = TRUE
    L3_QUARANTINE --> [*] : publish containment-signals\nscope: device_fingerprint\nhuman_review_required = TRUE
```

---

## Diagram 4 — Deployment & CI/CD Flow

How code goes from local to production.

```mermaid
flowchart LR
    subgraph LOCAL["Local Machine"]
        CODE["Pilot/risk_platform/api/\n  main.py\n  routes/\n  db.py\n  Dockerfile"]
        PORTAL_SRC["Pilot/risk_platform/portal/\n  src/ (React/Vite)\n  .env.production"]
    end

    subgraph BUILD["Cloud Build"]
        CB["gcloud builds submit\n--tag risk-api:vN"]
        VITE_BUILD["npm run build\n(local)\ndist/"]
    end

    subgraph REGISTRY["Artifact Registry"]
        IMG["risk-api:v1 … v6\n(immutable tags)"]
    end

    subgraph CLOUDRUN["Cloud Run — us-central1"]
        SVC["risk-platform-api\nrevision-00006\n0–3 instances · 512Mi"]
        ENV["Env vars injected:\nGCP_PROJECT\nSPANNER_INSTANCE / DATABASE\nCONTAINMENT_TOPIC"]
    end

    subgraph GCS_PORTAL["GCS — realai-pilot-portal"]
        INDEX["index.html\n(HashRouter SPA)"]
        ASSETS["assets/index-*.js\nassets/index-*.css"]
    end

    subgraph SPANNER_PROD["Cloud Spanner"]
        DB_PROD["pilot-instance\nrisk-platform-db\n3 tables"]
    end

    CODE -->|"gcloud builds submit"| CB
    CB -->|"docker push"| IMG
    IMG -->|"gcloud run deploy"| SVC
    SVC --- ENV
    SVC -->|"snapshot / batch"| DB_PROD

    PORTAL_SRC -->|"VITE_API_BASE baked in"| VITE_BUILD
    VITE_BUILD -->|"gsutil -m cp -r dist/* gs://..."| INDEX & ASSETS
    INDEX & ASSETS -->|"served over HTTPS"| SVC
```

---

## Diagram 5 — Spanner Schema ERD

Tables, primary keys, and foreign-key style relationships.

```mermaid
erDiagram
    drift_incidents {
        STRING incident_id PK
        STRING tx_id
        STRING monitored_system
        TIMESTAMP detected_at
        INT64 revision_count
        STRING oscillation_pattern
        STRING fast_path_severity
        STRING llm_severity
        STRING llm_reason
        STRING llm_prompt_hash
        INT64 containment_level
        BOOL containment_fired
        BOOL human_review_required
        TIMESTAMP human_approved_at
        STRING human_approved_by
        STRING status
        TIMESTAMP resolved_at
        STRING notes
        STRING model_version
        STRING deployment_env
    }

    goal_revision_events {
        STRING tx_id PK
        INT64 revision_number PK
        STRING event_id
        STRING agent_id
        STRING previous_goal
        STRING new_goal
        STRING reason
        FLOAT64 confidence
        FLOAT64 risk_score
        STRING escalation_level
        STRING monitored_system
        STRING model_version
        TIMESTAMP received_at
        TIMESTAMP expire_at
    }

    containment_log {
        STRING log_id PK
        STRING incident_id FK
        STRING tx_id
        STRING card_id
        STRING device_fingerprint
        INT64 containment_level
        STRING action_taken
        STRING forced_goal
        STRING callback_topic
        STRING callback_status
        FLOAT64 callback_latency_ms
        BOOL llm_used
        BOOL requires_human
        STRING approved_by
        TIMESTAMP approved_at
        TIMESTAMP created_at
    }

    drift_incidents ||--o{ containment_log : "incident_id"
    drift_incidents ||--o{ goal_revision_events : "tx_id (logical)"
```

---

## Quick Reference — Key Thresholds & Topics

| Parameter | Value | Source |
|---|---|---|
| FSM flip-flop window | last 5 goals per tx_id | `drift_detector.py:122` |
| High-velocity threshold | ≥ 5 revisions / 60 s | `drift_detector.py:48` |
| Confidence decay streak | 3 consecutive drops > 0.05 | `drift_detector.py:51` |
| Count threshold (HIGH) | ≥ 4 revisions in window | `drift_detector.py:47` |
| L1 Freeze trigger | revision_count ≥ 3 OR fast_sev==HIGH | `containment.py:38` |
| L2 Hard trigger | revision_count ≥ 5 | `containment.py:39` |
| L3 Quarantine trigger | revision_count ≥ 8 | `containment.py:40` |
| Sliding window size | 60 s · slide 10 s | `drift_detector.py:49-50` |
| Portal polling interval | 15 s | `ContainmentReview.tsx:13` |
| ATS Pub/Sub topic | `agentic-ats` | `pipeline.py:50` |
| Containment Pub/Sub topic | `containment-signals` | `containment.py:33` |
| WORM bucket path | `incidents/{tx[:2]}/{tx}/{id}.json` | `pipeline.py:78` |
| Daily report schedule | `0 6 * * *` (UTC) | Cloud Scheduler |
