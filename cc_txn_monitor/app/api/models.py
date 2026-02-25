"""Pydantic request/response models for the CC Monitor API."""

from typing import Optional
from pydantic import BaseModel, Field


class TransactionRequest(BaseModel):
    transaction_id: str = Field(..., description="Unique transaction identifier")
    card_id: str = Field(..., description="Card identifier")
    account_id: str = Field(..., description="Account identifier")
    merchant_id: str = Field(default="", description="Merchant identifier")
    merchant_name: str = Field(..., description="Merchant name")
    merchant_category: str = Field(..., description="Merchant category code / name")
    merchant_country: str = Field(default="US", description="Two-letter country code")
    amount: float = Field(..., gt=0, description="Transaction amount")
    currency: str = Field(default="USD", description="ISO 4217 currency code")
    transaction_timestamp: str = Field(..., description="ISO-8601 timestamp")
    transaction_type: str = Field(default="PURCHASE", description="PURCHASE | WITHDRAWAL | TRANSFER | etc.")
    channel: str = Field(default="POS", description="ONLINE | POS | ATM | MOBILE | etc.")
    ip_address: str = Field(default="", description="Client IP address (for online transactions)")
    device_fingerprint: str = Field(default="", description="Device fingerprint hash")


class AnalysisResponse(BaseModel):
    transaction_id: str
    risk_score: float
    escalation_level: str                   # LOW | MEDIUM | HIGH | CRITICAL
    is_flagged: bool                         # True if score >= alert_threshold
    pattern_matches: list[str]               # Matched anomaly pattern IDs
    anomaly_flags: list[str]                 # Human-readable flags
    risk_factors: list[str]                  # Scored risk factors
    explanation: Optional[str] = None        # LLM-generated explanation
    alert_id: Optional[str] = None           # Spanner alert ID (if created)
    alert_published: bool = False


class BatchRequest(BaseModel):
    transactions: list[TransactionRequest] = Field(..., min_length=1, max_length=100)


class BatchResponse(BaseModel):
    total: int
    flagged: int
    results: list[AnalysisResponse]


class HealthResponse(BaseModel):
    status: str
    version: str
    services: dict[str, str]
