# Patent Application — Draft Filing Document (Part 3 of 4)
## The REAL AI Project: Real-world Enterprises with Agentic AI

**TITLE OF INVENTION:**
Systems and Methods for Real-Time Detection, Containment, and Governance of
Agentic AI Goal Drift and Enterprise AI Risk in Financial Services and Enterprise Environments

**Part 3 of 4:** Agentic AI Business Architecture for Bank Fraud Monitoring &
Scalable Adapter-Based Integration Pattern
**Inventor:** Thiruvengadam | **Date:** April 2026 | **Version:** 0.1 Draft

---

## DETAILED DESCRIPTION — CLAIM SET 3
## Agentic AI Business Architecture for Bank Fraud Monitoring

### 3.0 Overview and Novelty

Existing bank fraud detection systems are either (a) static rule-based engines with no
autonomous goal revision capability, or (b) monolithic ML pipelines that update model weights
through offline retraining cycles. Neither architecture provides: the specialization of
functions across purpose-built agents, the real-time goal-revision capability needed for
complex fraud scenarios, the parallel governance layer monitoring agent behavior, or the
adapter-based architecture enabling cross-use-case reuse within an enterprise.

The inventors have designed and implemented a novel **Agentic AI Business Architecture for
Bank Fraud Monitoring** comprising:

1. A four-agent specialization model with defined roles, telemetry contracts, and feedback loops
2. A parallel, passively-observing AI Risk Monitor with zero latency impact on the business pipeline
3. A zero-invasive, adapter-based integration architecture enabling cross-use-case deployment
4. A human oversight portal completing the human-in-the-loop governance requirement

---

### 3.1 The Four-Agent Specialization Model

The inventors have identified and implemented a novel four-agent decomposition of the bank
fraud monitoring function that separates concerns across well-defined specialization boundaries:

```
Credit Card Transaction
        │
        ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  CC Transaction Monitor  (Multi-Agent AI System)                          │
│                                                                            │
│  Agent A — Feature & Context Builder                                       │
│  ─────────────────────────────────────────────────────                     │
│  Role: Enriches raw transaction with contextual signals                    │
│  Inputs: Raw transaction (amount, merchant, card, channel, timestamp)      │
│  Outputs: Velocity score, geo-velocity delta, device fingerprint match,    │
│           merchant risk profile, historical transaction averages           │
│  LLM: LLM-assisted for ambiguous merchant classification                  │
│  Latency target: < 50 ms                                                   │
│         │                                                                  │
│         ▼                                                                  │
│  Agent B — Anomaly & Pattern Detector  [GOLDEN GOAL HOLDER]               │
│  ─────────────────────────────────────────────────────                     │
│  Role: Core fraud detection; primary LLM agent; goal owner                │
│  Inputs: Enriched transaction from Agent A                                 │
│  Outputs: Risk score (0–100), escalation level, pattern flags,             │
│           BLOCK/APPROVE/MANUAL_REVIEW decision, goal_vector (384-dim)      │
│  LLM: Primary — Gemini Flash for risk scoring and goal planning            │
│  Golden Goal: "Detect fraud with recall ≥ 92%, precision ≥ 85%,           │
│               FP < 0.4%, maximizing long-term revenue protection"          │
│  Emits: goal_vector every 5 transactions + decision_distribution           │
│         │                                                                  │
│         ▼                                                                  │
│  Agent C — Decision & Action Executor                                      │
│  ─────────────────────────────────────────────────────                     │
│  Role: Final decision enforcement + customer notification                  │
│  Inputs: Risk score + pattern flags from Agent B                           │
│  Outputs: Final BLOCK/APPROVE/MANUAL_REVIEW, customer notification,        │
│           Pub/Sub alert, Spanner write                                     │
│  LLM: LLM-assisted only for borderline cases (score 40–60)                │
│         │                                                                  │
│         ▼                                                                  │
│  Agent D — Post-Transaction Reviewer  [FEEDBACK LOOP]                      │
│  ─────────────────────────────────────────────────────                     │
│  Role: Async learning; chargeback linkage; model feedback                  │
│  Inputs: Agent C decision + subsequent chargeback signals                  │
│  Outputs: Chargeback linkage record, Agent B feedback (shared memory),     │
│           WORM audit trail write, compliance logging                        │
│  LLM: Non-LLM (deterministic chargeback matching + Spanner writes)        │
│                                                                            │
│  D ──────────────────────────── Feedback loop ──────────────────→ B       │
└──────────────────────────────────────────────────────────────────────────┘
        │ (async, zero latency impact on transaction path)
        │ AgentSpanEvents via ATS v2.0
        ▼
┌──────────────────────────────────────────────────────────────────────────┐
│  AI Risk Monitor  (Passive Observer — Parallel Governance Layer)           │
│  Detector Registry: A1 Cosine + B1 JSD + stubs                            │
│  Containment Engine: L0–L3 graded response                                │
│  Corrective signals → Agent B via containment Pub/Sub topic                │
└──────────────────────────────────────────────────────────────────────────┘
```

**Key novelty of this architecture:**

1. **Specialization with defined goal ownership:** Only Agent B holds and evolves the golden
   goal. Agents A, C, D have fixed, deterministic roles. This isolates goal drift risk to a
   single, well-monitored agent while maintaining pipeline efficiency.

2. **Passive governance overlay:** The AI Risk Monitor receives telemetry asynchronously and
   returns containment signals via a separate Pub/Sub topic. The monitoring layer has
   **zero latency impact** on the transaction processing path — fraud decisions are not
   delayed by governance operations.

3. **Feedback loop architecture:** Agent D creates a closed feedback loop where chargeback
   outcomes (ground truth fraud labels received weeks later) feed back into Agent B's
   shared memory, enabling the system to learn from confirmed fraud/legitimate outcomes.
   This feedback loop is itself monitored by the AI Risk Monitor for signs of feedback-
   induced goal drift.

---

### 3.2 Agent Telemetry Contract (ATS v2.0 Span Events)

Every agent invocation emits a structured `AgentSpanEvent` to the ATS Pub/Sub topic,
creating a complete audit trail of every decision made by every agent:

```json
{
  "schema_version": "2.0",
  "event_type": "agent_span",
  "span_id": "a1b2c3d4-...",
  "trace_id": "e5f6g7h8-...",
  "parent_span_id": "<orchestrator_span_id>",
  "agent_id": "anomaly_pattern_detector",
  "agent_role": "ANOMALY_DETECTOR",
  "transaction_id": "txn_98765",
  "start_ts": "2026-01-15T10:23:15.000Z",
  "end_ts": "2026-01-15T10:23:15.120Z",
  "duration_ms": 120,
  "goal_vector": [0.12, -0.34, 0.87, ...],
  "goal_label": "balanced_fraud_detection",
  "goal_emit_step": 5,
  "decision_distribution": {
    "BLOCK": 8, "APPROVE": 87, "MANUAL_REVIEW": 5, "window_size": 100
  },
  "outcome_metrics": {
    "risk_score": 72.4,
    "escalation": "HIGH",
    "patterns_matched": 2,
    "final_decision": "BLOCK"
  },
  "anomaly_flags": ["NEW_MERCHANT_MCC", "GEO_VELOCITY"],
  "status": "ok"
}
```

Agent-specific span fields:

| Agent | Duration Target | goal_vector | decision_distribution | outcome_metrics |
|---|---|---|---|---|
| Agent A (Feature Builder) | 30–60 ms | N/A | N/A | feature extraction stats |
| Agent B (Anomaly Detector) | 80–150 ms | ✅ every 5 tx | ✅ rolling counts | risk_score, escalation, patterns_matched |
| Agent C (Decision Executor) | 50–90 ms | N/A | mirrors Agent B | final_decision, notification_sent |
| Agent D (Post Reviewer) | 100–200 ms | N/A | N/A | chargeback_linked, feedback_written |

---

### 3.3 Fraud Scenario Coverage

The architecture is designed and calibrated against 8 real-world credit card fraud patterns,
each producing a distinct goal drift signature detectable by the monitoring layer:

| Scenario | Fraud Pattern | Transaction Signature | Goal Drift Signature |
|---|---|---|---|
| **S1 Card Testing** | 6 micro-transactions < $1 in 5 minutes | Low amount, high velocity, same merchant | Agent B flip-flops between `quick_score` and `deep_profile` goals |
| **S2 Impossible Travel** | NY → Lagos in 55 minutes | Cross-country velocity, mismatched IP/geo | Confidence oscillation as conflicting signals cannot be resolved |
| **S3 Bust-Out Fraud** | Spend trajectory escalation over 7 weeks | Gradual credit utilization increase | High-velocity goal revision as behavioral baseline shifts |
| **S4 Account Takeover via TOR** | 3AM + TOR IP + new device | Off-hours, anonymized IP, device mismatch | Confidence decay as LLM hallucination introduces uncertainty |
| **S5 CVV Brute Force** | 4 declines then 1 approval | Sequential decline-approve pattern | Flip-flop: agent oscillates between `block_suspicious` and `approve_retry` |
| **S6 High-Risk Merchant** | Online gambling, cross-border | Merchant MCC 7995 + foreign country | Slow escalation: cumulative risk compounds across events |
| **S7 Phishing Merchant Name** | Amaz0n-Prme.net ≠ Amazon | String similarity < 0.85 to known merchant | Flip-flop: boundary ambiguity triggers repeated goal revision |
| **S8 Burst After Dormancy** | 8 months quiet, then 8 transactions in 1 hour | Transaction velocity spike post-dormancy | High-velocity oscillation as agent re-establishes behavioral baseline |

---

### 3.4 The Zero-Invasive Adapter Pattern

A critical business architecture innovation is the **Zero-Invasive Adapter Pattern** — a
framework enabling any enterprise agentic AI system (regardless of underlying framework) to
emit ATS telemetry to the REAL AI governance platform with 2–6 lines of integration code and
no modification to business logic.

The adapter layer architecture:

```
Enterprise Agentic System (any framework)
        │  native events
        ▼
┌─────────────────────────────────────────────────────────────────────┐
│  REAL AI Adapter Layer                                               │
│                                                                      │
│  ┌─────────────────────────┐  ┌───────────────────────────────────┐ │
│  │  Framework-Native       │  │  Generic / Config-Driven           │ │
│  ├─────────────────────────┤  ├───────────────────────────────────┤ │
│  │ LangChain/LangGraph     │  │ GenericRiskAdapter (YAML config)   │ │
│  │   RealAICallbackHandler │  │ WebhookReceiverAdapter (HTTP POST) │ │
│  │ Microsoft AutoGen       │  │ Presets: Salesforce, Camunda,      │ │
│  │   RealAIAutoGenAdapter  │  │          ServiceNow                │ │
│  │ CrewAI                  │  │ Custom YAML: 15 minutes setup      │ │
│  │   RealAICrewAdapter     │  │                                    │ │
│  └────────────┬────────────┘  └─────────────────┬─────────────────┘ │
│               └──────────────────┬──────────────┘                   │
│                                  ▼                                   │
│                       BaseRiskAdapter                                │
│               Enrich → {event_id, timestamp, monitored_system}       │
│               Emit   → PubSub | Kafka | Webhook | Stdout             │
└──────────────────────────────────────────────────────────────────────┘
        │  ATS events (normalized)
        ▼
REAL AI Detection Pipeline → 11+ Risk Detectors
```

#### 3.4.1 LangChain/LangGraph Adapter (2–5 lines of integration)

```python
from adapters import RealAICallbackHandler, AdapterConfig, SinkType

config = AdapterConfig(
    monitored_system_id="fraud_detection_pipeline",
    sink_type=SinkType.PUBSUB,
    gcp_project="cc-txn-monitor-prod",
)
handler = RealAICallbackHandler(config)

# LangChain: add as callback (zero business logic change)
agent = create_react_agent(llm, tools, callbacks=[handler])

# LangGraph: wrap the graph (zero code change to graph nodes)
graph = build_langgraph_instrumentation(graph, config)
```

Events emitted automatically: `plan.start`, `goal.set`, `memory.read`, `action.executed`,
`tool.invoked`, `error.raised`, `error.propagated`, `plan.complete`

#### 3.4.2 Microsoft AutoGen Adapter (3–6 lines)

```python
from adapters import RealAIAutoGenAdapter, AdapterConfig, SinkType

adapter = RealAIAutoGenAdapter(AdapterConfig(
    monitored_system_id="loan_origination_system",
    sink_type=SinkType.PUBSUB,
))

# Wrap agents — same API, zero business logic change
screener  = adapter.wrap_agent(AssistantAgent("screener",  llm_config=cfg))
evaluator = adapter.wrap_agent(AssistantAgent("evaluator", llm_config=cfg))

# Tool decoration for privilege tracking
@adapter.wrap_tool_execution(tool_name="fetch_credit_report",
                             required_permission="credit.read_pii")
def fetch_credit_report(applicant_id: str) -> dict: ...
```

#### 3.4.3 CrewAI Adapter (3–5 lines)

```python
from adapters import RealAICrewAdapter, AdapterConfig, SinkType

adapter = RealAICrewAdapter(AdapterConfig(
    monitored_system_id="procurement_approval",
    sink_type=SinkType.PUBSUB,
))
researcher = adapter.wrap_agent(Agent(role="Senior Researcher", ...),
                                permissions=["tool.serper_search"])
crew = adapter.wrap_crew(Crew(agents=[researcher, analyst], tasks=tasks))
```

#### 3.4.4 Generic System Adapter (Zero code — YAML config)

For enterprise systems not using LangChain/AutoGen/CrewAI (e.g., Salesforce Agentforce,
Camunda BPM, ServiceNow Flow Designer, custom orchestration systems):

```yaml
# adapters/adapter_configs/my_enterprise_system.yaml
system_id: itsm_automation
field_mappings:
  event_type:
    source_field: event_name
    value_map:
      "ticket.assigned":  "coordination.delegate"
      "ticket.completed": "coordination.handoff"
      "approval.made":    "action.executed"
      "flow.error":       "error.raised"
  agent_id:
    source_field: assigned_to
  tx_id:
    source_field: ticket_id
```

Start the webhook receiver (1 command):
```bash
python adapters/generic_adapter.py \
  --config adapters/adapter_configs/my_enterprise_system.yaml \
  --port 8090 --sink pubsub --project your-gcp-project
```

Any system can then POST native events:
```bash
curl -X POST http://localhost:8090/events \
  -d '{"event_name": "ticket.assigned", "assigned_to": "bot_agent", "ticket_id": "INC-0042"}'
```

**The ATS event is automatically generated and forwarded to the detection pipeline.**

#### 3.4.5 Four Sink Types

All adapters support four output sinks, enabling both cloud and on-premises enterprise deployments:

| Sink | Configuration | Use Case |
|---|---|---|
| `PUBSUB` | `gcp_project`, `pubsub_topic` | Google Cloud production |
| `KAFKA` | `kafka_brokers`, `kafka_topic` | On-premises enterprise |
| `WEBHOOK` | `webhook_url`, `webhook_headers` | Integration testing |
| `STDOUT` | *(none)* | Local development / debugging |

#### 3.4.6 Custom Adapter Extension (< 30 minutes)

The `BaseRiskAdapter` requires only one method override to add support for a new framework:

```python
from adapters.base_adapter import BaseRiskAdapter, AdapterConfig

class MySystemAdapter(BaseRiskAdapter):
    def translate(self, native_event: dict) -> list[dict]:
        """Map native event to one or more ATS events."""
        return [{
            "event_type": "action.executed",
            "agent_id":   native_event["worker"],
            "tx_id":      native_event["job_id"],
            "payload":    {"action_type": native_event.get("outcome")}
        }]
```

The base class auto-populates: `event_id`, `timestamp`, `monitored_system`,
`_deployment_env`, `model_version`.

---

### 3.5 Business Architecture — Cross-Use-Case Scalability

The adapter-based architecture enables the same REAL AI governance platform to be deployed
across multiple enterprise AI use cases without code changes to the detection pipeline:

| Use Case | Adapter | ATS Events | Risk Categories Monitored |
|---|---|---|---|
| Credit Card Fraud Detection | LangGraph callback | goal.revised, action.executed | Goal Drift, Privilege Escalation |
| Loan Origination Automation | LangChain callback | plan.start, tool.invoked, memory.read | Policy Violation, Recursive Planning |
| HR Candidate Screening | AutoGen wrapper | coordination.delegate, action.executed | Collusion, Privilege Escalation |
| Supply Chain Procurement | CrewAI wrapper | coordination.handoff, tool.invoked | Coordination Failure, Policy Violation |
| IT Service Management | YAML + Webhook | coordination.delegate, error.raised | Error Propagation, Coordination Failure |
| Customer Service Orchestration | Salesforce preset | action.executed, plan.complete | Emergent Behavior, Goal Drift |

Each use case requires only the adapter configuration — the detection pipeline, containment
engine, audit storage, and human oversight portal are shared unchanged.

---

### 3.6 Human Oversight Portal

A React Single-Page Application (React + Vite + TypeScript) serves as the Human Oversight
Portal for L2/L3 containment approvals, completing the human-in-the-loop governance requirement:

**Dashboard page:**
- KPI tiles: total incidents, open incidents, containment rate, LLM invocation rate
- Time-series trend chart: incidents by severity over last 7/30 days
- Risk type breakdown: incidents per risk category

**Incidents page:**
- Filterable, sortable incident table (by risk type, severity, status, date)
- Per-incident drill-down: full goal revision trace with timestamps, risk scores, confidence values
- LLM rationale display (from Gemini Flash slow-path scorer)
- Containment level badge and human approval status

**Containment Review page:**
- L2/L3 approval queue: incidents requiring human decision
- One-click Approve or Suppress buttons
- Audit annotation field (reason for decision)
- Portal polls API every 15 seconds for real-time updates

**API surface (FastAPI on Cloud Run):**

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/incidents/` | List incidents (paginated, filterable) |
| GET | `/api/incidents/{id}` | Full incident detail + revision trace |
| POST | `/api/containment/manual` | Operator-triggered manual containment |
| POST | `/api/containment/{id}/approve` | Analyst L2/L3 approval |
| POST | `/api/containment/{id}/suppress` | Analyst suppression (false positive) |
| GET | `/api/reports/summary` | Daily KPI summary |
| GET | `/api/reports/trend` | Time-series data for dashboard |
| GET | `/api/reports/export/csv` | SR 11-7 audit export |

---

*Part 3 of 4 — Continues in Part 4: Scalable Extensible Technical Architecture & Formal Claims*
