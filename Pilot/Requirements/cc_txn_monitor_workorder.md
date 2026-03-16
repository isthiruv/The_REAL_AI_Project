# Implementation Work Orders: Agentic AI Risk Solution

These are **granular tasks** for AI assistants (Cursor/Copilot/Antigravity). Each includes specs, pseudocode, and acceptance criteria from conversation history. Implement in Python (LangGraph for agents, Flink for streaming). Repo structure: `/src/monitored-system`, `/src/risk-platform`, `/tests`, `/docs`.

## Phase 1: Monitored System (Credit Card Tx Monitoring)
### WO-1.1: ATS Event Emitter SDK
- **Description**: Python class for emitting structured ATS events (e.g., `goal.revised`).
- **Inputs**: Agent ID, tx_id, event_type (Enum), payload (dict).
- **Pseudocode**:
  ```python
  from enum import Enum
  from dataclasses import dataclass
  from kafka import KafkaProducer
  import json, time

  class EventType(Enum):
      GOAL_REVISED = "goal.revised"

  @dataclass
  class ATSEvent:
      timestamp: float = time.time()
      agent_id: str = ""
      tx_id: str = ""
      type: EventType = None
      payload: dict = None

  class ATSEmitter:
      def __init__(self, bootstrap_servers=['localhost:9092']):
          self.producer = KafkaProducer(bootstrap_servers=bootstrap_servers, value_serializer=lambda v: json.dumps(v).encode('utf-8'))

      def emit(self, agent_id: str, tx_id: str, event_type: EventType, payload: dict):
          event = ATSEvent(agent_id=agent_id, tx_id=tx_id, type=event_type, payload=payload)
          self.producer.send('agentic-ats', event.__dict__)