"""LangGraph agent state definition shared across all nodes."""

from typing import Annotated, Any, Optional
from typing_extensions import TypedDict
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage


class TransactionInput(TypedDict):
    transaction_id: str
    card_id: str
    account_id: str
    merchant_id: str
    merchant_name: str
    merchant_category: str
    merchant_country: str
    amount: float
    currency: str
    transaction_timestamp: str  # ISO-8601
    transaction_type: str       # PURCHASE, WITHDRAWAL, TRANSFER, etc.
    channel: str                # ONLINE, POS, ATM, etc.
    ip_address: str
    device_fingerprint: str


class AgentState(TypedDict):
    """Shared state passed between all LangGraph agent nodes."""

    # Input transaction
    transaction: TransactionInput

    # Conversation / reasoning trace (append-only)
    messages: Annotated[list[BaseMessage], add_messages]

    # Risk Scorer outputs
    risk_score: Optional[float]          # 0-100
    risk_factors: Optional[list[str]]    # Human-readable factors
    velocity_count: Optional[int]        # Txns in last hour for this card
    card_status: Optional[str]           # ACTIVE, FROZEN, BLOCKED

    # Pattern Detector outputs
    pattern_matches: Optional[list[str]] # IDs of matched Neo4j anomaly patterns
    anomaly_flags: Optional[list[str]]   # Short anomaly descriptions
    pattern_risk_delta: Optional[float]  # Additional score from pattern matching

    # Explainer output
    explanation: Optional[str]           # Human-readable explanation

    # Alert Agent output
    alert_id: Optional[str]
    alert_published: Optional[bool]

    # Routing / control
    escalation_level: Optional[str]      # LOW | MEDIUM | HIGH | CRITICAL
    processing_complete: Optional[bool]
    error: Optional[str]                 # Non-fatal error message
