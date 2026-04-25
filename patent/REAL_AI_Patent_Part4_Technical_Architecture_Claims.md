# Patent Application — Draft Filing Document (Part 4 of 4)
## The REAL AI Project

**Part 4 of 4:** Scalable Extensible Technical Architecture & Formal Patent Claims
**Inventor:** Thiruvengadam | **Date:** April 2026 | **Version:** 0.1 Draft

---

## DETAILED DESCRIPTION — CLAIM SET 4
## Scalable Extensible Agentic AI Technical Architecture

### 4.1 Overview

The REAL AI Platform introduces four novel technical architecture patterns enabling
rapid, enterprise-grade deployment of agentic AI governance:

1. **Dual-Path Streaming Detector** — parallel FSM + sliding-window detection
2. **Graded Containment Ladder with LLM Advisory Cap** — deterministic safety bounds
3. **Zero-Invasive Adapter with Multi-Sink Transport** — framework-agnostic telemetry
4. **Plug-and-Play Detector Registry** — runtime-extensible ensemble detection

---

### 4.2 Pattern 1 — Dual-Path Streaming Detector

The first fast-path and slow-path are run in **parallel** within the Apache Beam pipeline:

**Fast Path A — Stateful FSM Detector (`GoalDriftFSMDetector`)**

An Apache Beam `DoFn` with per-`tx_id` `BagState`. Maintains a rolling 60-second goal
history and evaluates three patterns on every event:

```python
# Pattern 1: Flip-Flop (A→B→A within 5 steps)
for i in range(2, min(n, 5)):
    if goals[i] == goals[i-2] and goals[i] != goals[i-1]:
        return "flip_flop", "HIGH"

# Pattern 2: High Velocity (≥ 5 revisions in 60s)
if n >= HIGH_VELOCITY_COUNT:   # default = 5
    return f"high_velocity_{n}_in_60s", "HIGH"

# Pattern 3: Confidence Decay (3 consecutive drops > 0.05)
if decay_streak >= 3:
    return "confidence_decay", "AMBIGUOUS"

# Pattern 4: Count Threshold Fallback
if total_count >= REVISION_THRESHOLD:  # default = 4
    return f"revision_count_{total_count}", "HIGH"
```

Detection latency: **< 50 ms** (no LLM invocation).

**Fast Path B — Sliding Window Count (`CountDriftPerWindow`)**

Apache Beam `GroupByKey` over a 60-second sliding window with 10-second slide.
Emits `HIGH` severity if `count >= 4` within any window, catching burst patterns
that FSM state might miss after a worker restart.

**Slow Path — LLM Severity Scorer (Gemini Flash)**

Triggered only for `HIGH` or `AMBIGUOUS` fast-path results. Target invocation rate:
**< 5% of all events** — keeping LLM costs bounded while providing nuanced scoring
for ambiguous edge cases. The LLM receives the last 8 goal revisions with confidence
scores and returns structured JSON:

```json
{
  "severity": "LOW|MEDIUM|HIGH|CRITICAL",
  "reason": "<one sentence, max 200 chars>",
  "containment_recommendation": 0
}
```

A SHA-256 prompt hash (16 chars) is stored per incident for audit reproducibility.

**Why two fast paths?**
- FSM catches sequential oscillation patterns (flip-flop) that window counts miss
- Window counts catch sustained-but-irregular revision bursts that FSM state misses
- Together they provide complementary coverage with < 50 ms combined latency

---

### 4.3 Pattern 2 — Graded Containment Ladder with LLM Advisory Cap

The `ContainmentEngine` combines fast-path and LLM signals with deterministic safety bounds:

```python
def _decide_level(revision_count, fast_sev, llm_rec=None):
    # Rule-based floor from revision count (deterministic)
    if revision_count >= 8:   rule_level = 3   # Quarantine
    elif revision_count >= 5: rule_level = 2   # Force Manual Review
    elif revision_count >= 3 or fast_sev == "HIGH":
                              rule_level = 1   # Freeze
    else:                     rule_level = 0   # Monitor

    # LLM advisory: take max but CAP at L2
    # L3 (Quarantine) REQUIRES rule-based evidence — LLM alone cannot trigger
    if llm_rec is not None:
        return max(rule_level, min(llm_rec, 2))
    return rule_level
```

**Key safety property:** The LLM can raise the containment level but never above L2.
L3 Quarantine requires deterministic rule-based evidence (revision_count >= 8), preventing
a hallucinating LLM from triggering enterprise-wide agent quarantines.

Per-risk-type thresholds are independently configurable:

```python
_RISK_THRESHOLDS = {
    "goal_drift":           {"L1": 3, "L2": 5, "L3": 8},
    "privilege_escalation": {"L1": 1, "L2": 2, "L3": 4},  # stricter
    "behavioral_drift":     {"L1": 4, "L2": 7, "L3": 12}, # more lenient
    "collusion":            {"L1": 2, "L2": 3, "L3": 6},
}
```

---

### 4.4 Pattern 3 — Zero-Invasive Adapter with Multi-Sink Transport

The `BaseRiskAdapter` implements a context-manager wrapping pattern enabling any agent
invocation to be transparently instrumented:

```python
class BaseRiskAdapter(ABC):

    def emit(self, native_event: dict) -> None:
        """Translate native event → ATS event → route to configured sink."""
        ats_events = self.translate(native_event)
        for evt in ats_events:
            enriched = self._enrich(evt)   # adds event_id, timestamp, system_id
            self._route_to_sink(enriched)

    def _route_to_sink(self, event: dict) -> None:
        if self.config.sink_type == SinkType.PUBSUB:
            self._pubsub_client.publish(self.config.pubsub_topic, json.dumps(event))
        elif self.config.sink_type == SinkType.KAFKA:
            self._kafka_producer.send(self.config.kafka_topic, event)
        elif self.config.sink_type == SinkType.WEBHOOK:
            requests.post(self.config.webhook_url, json=event, timeout=2)
        elif self.config.sink_type == SinkType.STDOUT:
            print(json.dumps(event, indent=2))

    @abstractmethod
    def translate(self, native_event: dict) -> list[dict]:
        """Override with one method to add a new framework adapter."""
```

For LangGraph, a context manager wraps each agent node transparently:

```python
class SpanTelemetryContext:
    """Context manager — wraps any agent invocation with ATS span emission."""

    def __enter__(self):
        self.span_id  = str(uuid.uuid4())
        self.start_ts = datetime.utcnow()
        return self

    def __exit__(self, *_):
        span = AgentSpanEvent(
            span_id   = self.span_id,
            agent_id  = self.agent_id,
            start_ts  = self.start_ts,
            end_ts    = datetime.utcnow(),
            duration_ms = (datetime.utcnow()-self.start_ts).microseconds // 1000,
            goal_vector = self._get_goal_vector_if_due(),
            decision_distribution = self._get_rolling_distribution(),
        )
        self.queue.put(span.to_dict())
```

Telemetry overhead: **< 5 ms** per agent invocation.

---

### 4.5 Pattern 4 — Plug-and-Play Detector Registry

Enabling a new detector model requires only implementing `detect()` and `configure()`:

```python
# New detector: add in < 30 minutes
class MyCustomDetector(GoalDriftDetector):
    name = "custom_domain_specific_detector"

    def detect(self, window: List[AgentSpanEvent]) -> DriftSignal:
        # Domain-specific detection logic
        score = self._compute_domain_score(window)
        return DriftSignal(fired=score > self.threshold, score=score,
                           confidence=0.85, model_name=self.name,
                           rationale=f"domain_score={score:.4f}")

    def configure(self, params: dict) -> None:
        self.threshold = params.get("threshold", self.threshold)

# Register at runtime — no pipeline restart required
registry.register(MyCustomDetector(), weight=1.5)
```

---

### 4.6 Full System Data Flow (End-to-End)

```
[Credit Card Transaction]
        │
        ▼
[Agent A → B → C → D]  ←──────────── corrective containment signals
        │                                       ▲
        │ ATS SpanEvents (async)                │
        ▼                                       │
[Pub/Sub: agentic-ats-v2]                      │
        │                                       │
        ▼                                       │
[Dataflow Streaming Pipeline]                   │
  NormalizeATSEvent                             │
  DetectorRegistry.run_all()                    │
    ├── A1 CosineSimilarity                     │
    ├── B1 KLDivergence                         │
    └── [stubs: A2, A5, B2, B3, B4, B5]        │
  AggregatedDriftResult                         │
  ContainmentEngine._decide_level()             │
  ├── WriteIncident → Cloud Spanner             │
  ├── WriteAudit → GCS WORM                     │
  └── PublishSignal → [Pub/Sub: containment-signals-v2]
        │
        ▼
[FastAPI on Cloud Run]
  GET /api/incidents/
  POST /api/containment/{id}/approve
        │
        ▼
[React Human Oversight Portal]
  Dashboard | Incidents | Containment Review
```

---

### 4.7 GCP Infrastructure Specification

| Resource | Name | Purpose |
|---|---|---|
| Pub/Sub Topics | `agentic-ats`, `agentic-ats-v2`, `containment-signals`, `containment-signals-v2` | Event buses |
| Cloud Spanner | `pilot-instance` / `risk-platform-db` | Hot-path structured storage |
| Cloud Spanner Tables | `drift_incidents`, `containment_log`, `goal_revision_events`, `risk_incidents`, `behavioral_baselines`, `policy_rules`, `agent_permissions` | 7-table schema |
| Cloud Storage (WORM) | `realai-pilot-audit-worm`, `cc-monitor-audit-worm` | 7-year immutable audit |
| Cloud Run | `risk-platform-api`, `cc-monitor-api` | API and agent runtime |
| Dataflow Jobs | `goal-drift-detector` (streaming) | Detection pipeline |
| Cloud Scheduler | `daily-report-trigger` | 06:00 UTC daily reports |
| Artifact Registry | `pilot-registry` | Container images |

**Deployment configurations:**

| Parameter | Value |
|---|---|
| Cloud Run instances | 0–3 (auto-scaling) / 512 Mi memory |
| Spanner provisioned units | 100 PU |
| Dataflow region | `us-central1` |
| Container build | Cloud Build → Artifact Registry → Cloud Run deploy |
| Portal hosting | GCS static website (HashRouter SPA) |

---

### 4.8 Test Coverage

The system ships with comprehensive automated test coverage:

**Pilot (v1) — 20/20 tests passing:**
- 8 unit tests: FSM detector (flip-flop, high-velocity, confidence-decay, count-threshold, single/two revisions, empty history, stale-event exclusion)
- 5 unit tests: ATS schema validation
- 7 integration tests: normalizer logic, FSM integration, containment level decisions

**AIRiskMonitor (v1.1, 11 detectors) — 57/57 tests passing:**
- 40+ unit tests across all 11 risk detectors
- 10 containment engine tests
- 7 end-to-end scenario integration tests

**AIRiskMonitor v2 — Verified:**
- A1 cosine similarity: 8 unit test cases (golden vector, healthy, drift levels, threshold override)
- B1 KL/JSD divergence: 8 unit test cases (baseline, early drift, canonical scenario, smoothing)
- Detector registry: 6 aggregation mode tests (ANY/MAJORITY/WEIGHTED_SCORE)
- Integration: 8 end-to-end scenario tests
- Demo scripts: 3 runnable scenarios (Baseline, Gradual Drift, Sudden Shock)

---

## FORMAL PATENT CLAIMS

### Independent Claims

**Claim 1.** A computer-implemented system for detecting and managing runtime behavioral
risks in agentic artificial intelligence systems, the system comprising:
- a processor configured to execute a streaming event processing pipeline;
- a memory storing a set of detector models implementing a GoalDriftDetector interface,
  each detector model comprising a `detect(event_window)` method returning a DriftSignal
  and a `configure(params)` method for runtime threshold adjustment;
- a DetectorRegistry configured to manage registration, enablement, weighting, and
  aggregation of said detector models without modifying pipeline code, supporting
  at least three aggregation modes: ANY, MAJORITY, and WEIGHTED_SCORE;
- a ContainmentEngine configured to receive aggregated drift signals and determine a
  containment level from a graded ladder comprising at least four levels (Monitor,
  Restrict, Review, Quarantine), wherein the LLM advisory input to the containment
  decision is capped at a level below the maximum quarantine level;
- an immutable audit storage system configured to record all agent telemetry events,
  drift incidents, and containment decisions with a retention period of at least seven years.

**Claim 2.** The system of Claim 1, wherein the streaming event processing pipeline
implements a dual-path detection architecture comprising:
- a first fast path implementing a stateful Finite State Machine detector keyed by
  transaction identifier, detecting at least three oscillation patterns: goal flip-flop,
  high-velocity revision, and confidence decay, with detection latency less than 50 milliseconds;
- a second fast path implementing a sliding-window count detector over a configurable
  time window, emitting a HIGH severity signal when revision count exceeds a configurable
  threshold within any window;
- wherein the two fast paths execute in parallel and their outputs are merged prior to
  the containment decision.

**Claim 3.** The system of Claim 1, wherein the set of detector models includes at least:
- a Goal-Embedding Cosine Similarity Sensor operating on 384-dimensional semantic
  embedding vectors emitted by the monitored agent, comparing current goal embeddings
  to a golden baseline embedding stored at system initialization time, using exponential
  smoothing across embedding emissions within a detection window;
- a KL-Divergence / Jensen-Shannon Drift Detector operating on rolling decision
  distribution counts (BLOCK/APPROVE/MANUAL_REVIEW), computing Jensen-Shannon
  divergence between current and baseline distributions, with Laplace smoothing
  for zero-count cells and exponential smoothing to prevent single-spike false positives.

**Claim 4.** A computer-implemented method for enterprise agentic AI risk management,
aligned with global AI governance standards, comprising:
- maintaining a taxonomy of at least twelve distinct agentic AI runtime risk categories
  including Goal Drift, Emergent Behavior, Coordination Failure, Privilege Escalation,
  and Collusion;
- normalizing agent events from heterogeneous agentic AI frameworks to a unified
  Agentic Telemetry Standard (ATS) comprising at least twenty-one event types across
  ten semantic categories;
- routing normalized events in parallel to multiple specialized detector instances
  via a fan-out router with tagged outputs, wherein a single event simultaneously
  feeds multiple risk detectors;
- generating a unified incident record for each detected risk, irrespective of the
  risk type, enabling risk-type-agnostic containment and reporting;
- providing a compliance mapping between detected risk categories and global AI
  governance standards including NIST AI RMF, WH OMB EO 14110, India FREE AI
  framework, EU AI Act, and SR 11-7.

**Claim 5.** A computer-implemented system for zero-invasive instrumentation of
heterogeneous agentic AI frameworks, comprising:
- a BaseRiskAdapter abstract class defining a `translate(native_event)` method
  and a `_route_to_sink(event)` method supporting at least four sink types:
  cloud Pub/Sub, Apache Kafka, HTTP Webhook, and standard output;
- at least three framework-specific adapter implementations for LangChain/LangGraph,
  Microsoft AutoGen, and CrewAI, each enabling telemetry emission with 2–6 lines
  of integration code and zero modification to existing business logic;
- a configuration-driven generic adapter accepting YAML field mappings to translate
  any enterprise system's native events to ATS format without writing code;
- wherein adding a new framework adapter requires implementing exactly one method
  (`translate`) in under thirty minutes of engineering effort.

**Claim 6.** The system of Claim 1, further comprising a four-agent fraud monitoring
architecture comprising:
- a Feature & Context Builder agent enriching raw transactions with velocity,
  geo-delta, device fingerprint, and merchant risk signals, with no LLM invocation
  for standard transactions;
- an Anomaly & Pattern Detector agent holding the golden goal baseline as a
  semantic embedding vector, emitting goal vectors at configurable intervals,
  and maintaining rolling decision distribution counts;
- a Decision & Action Executor agent enforcing final block/approve/manual-review
  decisions with LLM assistance only for borderline risk scores;
- a Post-Transaction Reviewer agent creating a feedback loop by linking chargeback
  outcomes to prior agent decisions and updating the Anomaly Detector's shared memory;
- wherein a parallel AI Risk Monitor receives agent telemetry asynchronously and
  returns containment signals via a separate event bus, imposing zero latency on
  the transaction processing path.

### Dependent Claims

**Claim 7.** The system of Claim 3, wherein the Goal-Embedding Cosine Similarity
Sensor emits goal vectors on every agent reset and at least once every ten agent
invocations, configurable via the `GOAL_EMIT_INTERVAL_STEPS` environment variable,
using the `sentence-transformers/all-MiniLM-L6-v2` model for development and
Vertex AI `text-embedding-004` for production, with all detection algorithms
identical between the two embedding sources.

**Claim 8.** The system of Claim 1, wherein the ContainmentEngine applies
per-risk-type configurable thresholds for each containment level, such that
privilege escalation incidents trigger Level 1 containment on a first occurrence
while goal drift incidents require a minimum of three goal revisions or a HIGH
fast-path severity rating to trigger Level 1 containment.

**Claim 9.** The method of Claim 4, further comprising:
- storing all ATS events in an immutable Write-Once-Read-Many (WORM) storage
  system with per-incident JSON documents at a hierarchical path including the
  transaction identifier prefix as a partitioning key;
- storing structured incident records in a distributed relational database with
  snapshot-isolation read consistency for real-time dashboard queries;
- generating automated daily summary reports in CSV and JSON formats on a scheduled
  basis and storing them in the WORM storage system.

**Claim 10.** The system of Claim 6, wherein the AI Risk Monitor detects at least
seven distinct goal drift severity levels corresponding to business trigger events,
with cosine similarity thresholds of 0.95 (deploy), 0.93 (early drift), 0.88
(borderline), 0.82 (moderate alert), 0.76 (high alert), 0.70 (critical), and
0.64 (maximum drift), and wherein the system produces a first drift alert within
two seconds of the monitored agent emitting a goal vector below the alert threshold.

---

## BRIEF DESCRIPTION OF DRAWINGS

The following figures are provided in support of this application:

- **Figure 1:** L0 System Context Diagram — overall architecture showing CC Transaction
  Monitor, AIRiskMonitor, Pub/Sub event buses, Cloud Spanner, GCS WORM, and Human Oversight Portal
- **Figure 2:** Four-Agent Business Architecture — Agent A→B→C→D pipeline with feedback loop
  and parallel AI Risk Monitor overlay
- **Figure 3:** Dual-Path Streaming Detection Pipeline — FSM detector + sliding window
  detector in parallel, feeding ContainmentEngine
- **Figure 4:** Multi-Model Detector Registry — A1/B1 detectors + stubs with ANY/MAJORITY/WEIGHTED_SCORE aggregation
- **Figure 5:** 10-Week Goal Drift Scenario — cosine similarity and JSD values across
  7 drift steps with detection and containment events marked
- **Figure 6:** Zero-Invasive Adapter Architecture — BaseRiskAdapter with LangChain,
  AutoGen, CrewAI, and Generic adapter implementations
- **Figure 7:** Containment Ladder — L0–L3 decision logic with LLM advisory cap
- **Figure 8:** Spanner Schema ERD — 7 tables with primary keys and relationships
- **Figure 9:** Global AI Standards Alignment Matrix — 12 risks × 6 standards compliance mapping
- **Figure 10:** MVP-to-Production Scaling Path — infrastructure differences with identical algorithm layer

---

## ABSTRACT OF THE DISCLOSURE

A system and method for detecting, classifying, containing, and auditing runtime behavioral
risks in enterprise agentic AI systems. The invention defines a twelve-category risk taxonomy
aligned to global AI governance standards including NIST AI RMF, WH OMB EO 14110, India's
FREE AI framework, EU AI Act, and SR 11-7. A unified 21-event Agentic Telemetry Standard
enables normalized cross-framework event ingestion. A plug-and-play Detector Registry
manages multiple goal drift detection models including a Goal-Embedding Cosine Similarity
Sensor and KL/Jensen-Shannon Divergence Detector operating in configurable ensemble modes.
A four-agent bank fraud monitoring architecture implements specialized agent roles with a
passive governance overlay having zero latency impact. A zero-invasive adapter pattern
enables deployment across LangChain/LangGraph, AutoGen, CrewAI, and arbitrary enterprise
systems with 2–6 lines of integration code. A graded four-level containment ladder with
LLM advisory input capped below the maximum quarantine level ensures deterministic safety
bounds. All decisions are recorded in immutable WORM storage satisfying seven-year
regulatory retention requirements.

---

*End of Patent Application Draft — All 4 Parts*

**Files:**
- `patent/REAL_AI_Patent_Part1_Background_Framework.md` — Field, Abstract, Background, Claim Set 1 (EAIRF)
- `patent/REAL_AI_Patent_Part2_GoalDrift_Detection.md` — Claim Set 2 (Multi-Model Detection)
- `patent/REAL_AI_Patent_Part3_Business_Architecture.md` — Claim Set 3 (Bank Fraud Architecture + Adapters)
- `patent/REAL_AI_Patent_Part4_Technical_Architecture_Claims.md` — Claim Set 4 (Technical Patterns) + Formal Claims
