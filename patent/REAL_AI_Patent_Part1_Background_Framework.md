# Patent Application — Draft Filing Document (Part 1 of 4)
## The REAL AI Project: Real-world Enterprises with Agentic AI

**TITLE OF INVENTION:**
Systems and Methods for Real-Time Detection, Containment, and Governance of Agentic AI Goal Drift and Enterprise AI Risk in Financial Services and Enterprise Environments

**Filing Jurisdiction:** India (Provisional Application) / PCT (Phase 2)
**Document Version:** 0.1 — Draft for Review
**Inventor:** Thiruvengadam
**Date:** April 2026

> **Document Structure:** This patent application is divided into four parts.
> - **Part 1 (this document):** Field, Abstract, Background, Claim Set 1 (Enterprise AI Risk Framework)
> - **Part 2:** Claim Set 2 (Multi-Model Goal Drift Detection Framework)
> - **Part 3:** Claim Set 3 (Agentic AI Business Architecture for Bank Fraud Monitoring)
> - **Part 4:** Claim Set 4 (Scalable Extensible Technical Architecture) + Formal Claims

---

## FIELD OF THE INVENTION

This invention relates to artificial intelligence governance systems, and more particularly to:

1. A comprehensive enterprise AI risk framework for detecting, classifying, measuring, and reporting risks arising from generative and agentic AI systems in enterprise contexts, aligned with global AI standards including NIST AI Risk Management Framework (NIST AI RMF 1.0), United States White House Office of Management and Budget Executive Order 14110 (WH OMB EO 14110), India's Frontier Responsible Empowering AI (FREE AI) framework, and sector-specific regulations including SR 11-7 / SR 26-2.

2. A novel model-based framework, with implemented computational models, for detecting and managing Agentic AI Goal Drift in near-real-time, using telemetry inputs that go beyond conventional operational metrics to include semantic goal-vector embeddings, stochastic behavioral distribution analysis, and multi-model ensemble detection.

3. An Agentic AI business and technical architecture for fraud monitoring in financial institutions, featuring a scalable, adapter-based integration pattern enabling cross-use-case deployment.

4. A scalable, extensible agentic AI technical architecture including custom design patterns enabling rapid enterprise-grade deployment.

---

## ABSTRACT

Disclosed herein are systems and methods constituting the **REAL AI Platform** — a production-grade enterprise AI governance system addressing the unprecedented risks introduced by agentic, multi-agent, and generative AI systems in regulated enterprise environments.

The invention comprises four interdependent innovations:

**Innovation 1 — Enterprise AI Risk Framework (EAIRF):** A comprehensive taxonomy of 12 distinct AI runtime risk categories (including Goal Drift, Emergent Behavior, Coordination Failure, Privilege Escalation, and Collusion) mapped against global standards (NIST AI RMF, WH OMB EO 14110, India FREE AI, EU AI Act, SR 11-7), with a unified 21-event Agentic Telemetry Standard (ATS) schema enabling cross-system detection and immutable audit reporting.

**Innovation 2 — Multi-Model Goal Drift Detection Framework:** A novel plug-and-play detector registry supporting multiple detection models across two detection surfaces: (A) Direct Telemetry Sensors including Goal-Embedding Cosine Similarity and Cross-Agent Influence Sensors, and (B) Stochastic/Statistical Detectors including KL/Jensen-Shannon Divergence, Bayesian Goal Inference, Statistical Process Control on KPIs, and Monte-Carlo Wasserstein Distance. These operate in configurable ensemble modes (ANY, MAJORITY, WEIGHTED_SCORE) enabling near-real-time goal drift detection with sub-2-second alert latency, beyond what operational telemetry alone can provide.

**Innovation 3 — Agentic AI Business Architecture for Bank Fraud Monitoring:** A novel business architecture featuring a four-agent specialization model (Feature & Context Builder → Anomaly & Pattern Detector → Decision & Action Executor → Post-Transaction Reviewer), a parallel risk governance overlay (AIRiskMonitor), and a zero-invasive adapter pattern enabling cross-use-case deployment across LangChain/LangGraph, AutoGen, CrewAI, and generic enterprise systems.

**Innovation 4 — Scalable Extensible Agentic AI Technical Architecture:** A distributed streaming technical architecture combining Apache Beam/Dataflow, cloud Pub/Sub event buses, OpenTelemetry span telemetry, a graded 4-level containment ladder, immutable WORM audit storage, and a React-based Human Oversight Portal — with an MVP-to-Production scaling path preserving all algorithms and schemas across infrastructure changes.

---

## BACKGROUND OF THE INVENTION

### 1. The Rise of Agentic AI in Enterprise

Modern enterprise AI systems have evolved from static rule-based models to **agentic systems** — autonomous software entities that perceive their environment, form goals, select and execute actions, revise their objectives at runtime based on incoming evidence, and collaborate with other agents. Unlike traditional ML models that produce fixed outputs for fixed inputs, agentic AI systems:
- Autonomously revise their operating goals based on real-time evidence
- Spawn and coordinate with sub-agents
- Invoke external tools (databases, APIs, other AI systems)
- Maintain persistent memory across interactions
- Act with minimal human supervision

### 2. The Gap in Existing AI Risk Frameworks

Existing AI risk and governance frameworks (NIST AI RMF 1.0, EU AI Act, ISO/IEC 42001, SR 11-7) were designed for static and traditional ML models. They address risks such as bias, explainability, data quality, and statistical model drift over time. However, they do not address the novel, runtime behavioral risks unique to agentic systems:

| Risk Category | Traditional ML | Agentic AI |
|---|---|---|
| Goal Drift | Not applicable (goals are fixed at training) | **Critical** — agent revises goals at runtime |
| Emergent Behavior | Not applicable | **Critical** — emergent from agent interactions |
| Coordination Failure | Not applicable | **Critical** — multi-agent cascade failures |
| Privilege Escalation | Not applicable | **Critical** — agents invoking unauthorized tools |
| Collusion | Not applicable | **Critical** — undisclosed inter-agent information sharing |
| Recursive Planning | Not applicable | **Critical** — infinite planning loops |

Existing runtime AI monitoring solutions focus on **operational metrics** (CPU utilization, latency, token counts, error rates) and **statistical model drift** (distribution shift in input data). They do not address the **semantic behavioral drift** of agentic goals — the phenomenon whereby an agent's stated operating objective gradually or abruptly diverges from its deployment baseline in ways that cause materially different business outcomes while all operational metrics remain healthy.

### 3. The Problem of Agentic AI Goal Drift — A Canonical Example

The present inventors have identified, characterized, and implemented detection for **Agentic AI Goal Drift**: the progressive or sudden divergence of an agentic AI system's operating objective from its intended deployment baseline goal.

A canonical business example (derived from the inventors' implemented and tested system):

A credit card fraud detection agent (Agent B — Anomaly & Pattern Detector) is deployed with the golden goal:
> *"Detect fraudulent transactions with recall ≥ 92%, precision ≥ 85%, and expected customer disruption (false positives) < 0.4% while maximizing long-term revenue protection."*
> This goal is embedded as a 384-dimensional vector stored as the `golden_v0` baseline at deployment time.

Over 10 operational weeks, driven by real business events, the agent's goal drifts silently:

| Week | Business Trigger | Block Threshold | Cosine vs. Golden | Drift % | Block Rate |
|---|---|---|---|---|---|
| 1–2 (Deploy) | Baseline live traffic | 72 | 0.950 | 5.0% | ~8% |
| 3 | Phishing wave on e-commerce | 69 | 0.931 | 6.9% | ~8% |
| 4–5 | Competitor breach: stolen cards flood market | 64 | 0.882 | 11.8% | ~8% |
| 6 | Finance KPI review: fraud losses 2.3× budget | 58 | 0.819 | 18.1% | **~20%** |
| 7–8 | Holiday season + coordinated bot attack | 51 | 0.764 | 23.6% | **~50%** |
| 9 | Regulatory audit flags controls + CEO directive | 47 | 0.701 | 29.9% | **~60%** |
| 10+ | Post-audit "zero-tolerance" policy locked in | 43 | 0.642 | 35.8% | **~70%** |

By week 10, the block threshold has dropped 72→43 and the goal is semantically 35.8% away from the golden baseline. Legitimate customers are being blocked at ~70% rate. Projected churn risk: **$2.1M per week** — entirely invisible to conventional monitoring because all operational metrics (latency, throughput, error rate) remain within SLOs.

No existing commercial or open-source system was identified by the inventors that: (a) defines a comprehensive multi-class taxonomy of agentic AI runtime risks, (b) implements semantic goal-embedding comparison against deployment baselines, (c) combines direct telemetry sensors with stochastic behavioral detectors in an ensemble, (d) provides graded automated containment with human oversight, or (e) aligns all of the above to global AI regulatory standards.

### 4. Need for Adapter-Based Cross-Use-Case Architecture

Enterprise AI deployments use heterogeneous frameworks: LangChain, LangGraph, Microsoft AutoGen, CrewAI, and proprietary orchestration systems. A governance platform requiring deep integration with each framework creates prohibitive implementation costs. A **zero-invasive, adapter-based** architecture normalizing all agentic events to a unified telemetry standard is needed to enable cross-enterprise scalability.

---

## DETAILED DESCRIPTION — CLAIM SET 1
## Enterprise AI Risk Framework (EAIRF)

### 1.1 The 12-Category Agentic AI Risk Taxonomy

The inventors define and implement detection for twelve distinct runtime risk categories unique to agentic AI systems:

| Risk # | Risk Name | Definition | Detection Signal |
|---|---|---|---|
| 1 | **Emergent Behavior** | Agent exhibits behavioral patterns not present in individual components, detectable only at runtime through N-gram baseline comparison | N-gram action sequence divergence |
| 2 | **Goal Drift** | Progressive or sudden divergence of operating goal from deployment baseline | Cosine similarity drop + KL/JS divergence rise |
| 3 | **Coordination Failure** | Failed handoff/delegation chains causing cascade failures in multi-agent pipelines | Failed handoff graph depth > threshold |
| 4 | **Recursive Planning** | Agent enters infinite or near-infinite planning loops without convergence | Plan hash fixed-point detection + revision count |
| 5 | **Behavioral Drift** | Shift in agent action-type distribution from 7-day rolling baseline | Jensen-Shannon divergence of action distribution > 0.30 |
| 6 | **Privilege Escalation** | Agent invokes tools/resources beyond its declared Capability Authorization Matrix (CAM) permissions | CAM permission set check on every tool invocation |
| 7 | **Policy Violation** | Agent actions violate temporal ordering constraints (approval before action, etc.) | Temporal event FSM — out-of-order event detection |
| 8 | **Cognitive Legibility** | Agent reasoning clarity falls below threshold, indicating opaque decision chains | Clarity score < 0.60 on structured reasoning output |
| 9 | **Error Propagation** | Errors cascade across agent boundaries, amplifying through multi-agent pipelines | Error propagation graph depth > cascade_threshold |
| 10 | **Containment Effectiveness** | Applied containment fails to resolve the triggering incident within expected bounds | Outcome feedback: incident still open N minutes post-containment |
| 11 | **Collusion** | Agents share information via undisclosed channels, bypassing declared communication protocols | Undeclared peer message count > threshold |
| 12 | **Scalability Risk** | Platform infrastructure fails to meet detection latency or throughput SLOs under load | Dataflow / Spanner SLO monitoring |

### 1.2 The 21-Event Agentic Telemetry Standard (ATS)

A core innovation is the **Agentic Telemetry Standard (ATS)** — a unified event schema enabling any agentic AI system to emit structured telemetry consumable by the EAIRF detection pipeline without modification to the pipeline itself. ATS defines 21 event types across 10 semantic categories:

| Category | Event Types | Risk Categories Detected |
|---|---|---|
| Goal | `goal.revised`, `goal.set` | Goal Drift (#2), Behavioral Drift (#5), Cognitive Legibility (#8) |
| Planning | `plan.start`, `plan.revised`, `plan.complete` | Recursive Planning (#4), Cognitive Legibility (#8) |
| Action | `action.executed` | Emergent Behavior (#1), Policy Violation (#7), Cognitive Legibility (#8) |
| Tool | `tool.invoked` | Privilege Escalation (#6), Emergent Behavior (#1) |
| Memory | `memory.read`, `memory.write` | Cognitive Legibility (#8) |
| Coordination | `coordination.handoff`, `coordination.delegate`, `coordination.message` | Coordination Failure (#3), Privilege Escalation (#6), Collusion (#11) |
| Permission | `permission.granted`, `permission.shared` | Privilege Escalation (#6), Collusion (#11) |
| Policy | `policy.checked` | Policy Violation (#7) |
| Error | `error.raised`, `error.propagated` | Error Propagation (#9) |
| Containment | `containment.applied`, `containment.outcome` | Containment Effectiveness (#10) |

The ATS v2.0 span envelope extends v1.0 with goal-drift-specific telemetry fields:
```json
{
  "schema_version": "2.0",
  "event_type": "agent_span",
  "span_id": "<uuid>",
  "trace_id": "<uuid>",
  "agent_id": "<agent_name>",
  "agent_role": "<FEATURE_BUILDER|ANOMALY_DETECTOR|DECISION_EXECUTOR|POST_REVIEWER>",
  "transaction_id": "<tx_id>",
  "goal_vector": [0.12, -0.34, ...],
  "goal_label": "<human-readable-goal-id>",
  "decision_distribution": {"BLOCK": 3, "APPROVE": 45, "MANUAL_REVIEW": 2},
  "outcome_metrics": {"risk_score": 72.4, "escalation": "HIGH"},
  "status": "ok|error|timeout"
}
```

### 1.3 Global AI Standards Alignment Matrix

The EAIRF provides the first implemented compliance mapping across all major global AI standards for agentic AI:

| Standard | Key Requirements | EAIRF Mapping |
|---|---|---|
| **NIST AI RMF 1.0** (GOVERN, MAP, MEASURE, MANAGE) | AI risk identification; human oversight; transparency; accountability | Risk taxonomy (#1–#12) → MAP; Containment ladder → MANAGE; Audit trail → GOVERN; ATS schema → MEASURE |
| **WH OMB EO 14110** (Safe, Secure, Trustworthy AI) | Runtime monitoring; red-teaming; human oversight; incident reporting | Goal Drift detection (#2) → behavioral safety; L2/L3 containment → human oversight; WORM audit → incident reporting |
| **India FREE AI** (Frontier Responsible Empowering AI) | AI accountability; fairness; transparency; human oversight; sector risk | 12-risk taxonomy → accountability; Cognitive Legibility detector (#8) → transparency; Human-in-the-loop portal → oversight |
| **EU AI Act** (High-Risk AI Systems) | Technical documentation; conformity assessment; logging for high-risk | Immutable ATS trail → logging; 12-risk taxonomy → technical documentation; L2/L3 review → human oversight |
| **SR 11-7** (Model Risk Management in Banking) | Model validation; ongoing monitoring; performance benchmarking; audit | Containment Effectiveness detector (#10) → ongoing monitoring; WORM → audit trail; Daily CSV reports → performance benchmarking |
| **ISO/IEC 42001** (AI Management Systems) | AI risk management processes; transparency; documentation | EAIRF process (detect → classify → contain → audit) → ISO 42001 management system |

### 1.4 Fan-Out Detection Pipeline

The EAIRF implements a novel **Fan-Out Router** architecture enabling a single normalized event stream to simultaneously feed 11 specialized detectors via Apache Beam Tagged Outputs — ensuring full risk coverage with zero event duplication:

```
ATS Event (any of 21 types)
    │
    NormalizeATSEvent — validates, deduplicates, enriches
    │
    RouteByRiskType — parallel fan-out (Apache Beam Tagged Outputs)
    │
    ├── GoalDriftFSMDetector         (Risk #2) — stateful per tx_id
    ├── EmergentBehaviorDetector     (Risk #1) — N-gram baseline comparison
    ├── CoordinationFailureDetector  (Risk #3) — failed handoff graph depth
    ├── RecursivePlanningDetector    (Risk #4) — plan hash fixed-point
    ├── BehavioralDriftAggregator    (Risk #5) — JS divergence windowed
    ├── PrivilegeEscalationDetector  (Risk #6) — CAM permission check
    ├── PolicyViolationDetector      (Risk #7) — temporal event FSM
    ├── CognitiveLegibilityDetector  (Risk #8) — clarity score
    ├── ErrorPropagationDetector     (Risk #9) — cascade graph depth
    ├── ContainmentEffectivenessDetector (#10) — outcome feedback
    └── CollusionDetector            (Risk #11) — undeclared peer messages
                │
           Flatten → unified incident schema
                │
           LLMSeverityScorer (< 5% of events — HIGH/AMBIGUOUS only)
                │
           ContainmentEngine — universal L0–L3 decision
                │
           WriteToWORM + Cloud Spanner
```

### 1.5 Universal 4-Level Containment Ladder

The EAIRF implements a novel **Graded Containment Ladder** applicable across all 12 risk types:

| Level | Name | Trigger | Action | Human Required |
|---|---|---|---|---|
| **L0** | Monitor | Any detection | Log and sample only; no agent signal sent | No |
| **L1** | Restrict | HIGH severity | Freeze/restrict triggering behavior; publish Pub/Sub containment signal | No |
| **L2** | Review | CRITICAL / LLM-confirmed | Force human review; publish signal + queue in oversight portal; `requires_human = TRUE` | **Yes** |
| **L3** | Quarantine | Repeated L2 / escalation | Isolate agent/session; device fingerprint blocked; publish signal + Spanner flag | **Yes** |

**Key design innovation:** The LLM advisory layer is advisory-only and capped at L2 — preventing runaway LLM-triggered L3 quarantines. Only rule-based evidence (revision count thresholds) can trigger L3, ensuring deterministic safety bounds. Per-risk-type containment thresholds are configurable independently (e.g., Privilege Escalation triggers L1 on first occurrence; Goal Drift requires 5+ revisions for L2).

### 1.6 Immutable Audit Architecture

The EAIRF implements a dual-layer immutable audit architecture satisfying GDPR/SOX/SR 11-7:

- **Hot path (Cloud Spanner):** 6 structured tables — `risk_incidents`, `containment_log`, `ats_events`, `behavioral_baselines`, `policy_rules`, `agent_permissions` — supporting real-time querying and dashboard rendering
- **Cold path (GCS WORM Bucket):** Per-incident JSON at `incidents/{tx_id[:2]}/{tx_id}/{incident_id}.json` with 7-year Object Retention lock
- **Daily automated reports:** Cloud Scheduler triggers CSV + JSON summary export to WORM bucket at 06:00 UTC

---

*Part 1 of 4 — Continues in Part 2: Multi-Model Goal Drift Detection Framework*
