"""
Pydantic schemas for API requests/responses
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


# User schemas
class UserResponse(BaseModel):
    id: str
    email: str
    name: Optional[str]
    is_active: bool
    created_at: Optional[datetime]
    
    class Config:
        from_attributes = True


# API Key schemas
class APIKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    rate_limit: int = Field(default=60, ge=1, le=10000)
    monthly_budget: float = Field(default=100.0, ge=0)


class APIKeyResponse(BaseModel):
    id: str
    name: str
    key_preview: str
    is_active: bool
    rate_limit: int
    monthly_budget: float
    created_at: datetime
    last_used_at: Optional[datetime]
    
    class Config:
        from_attributes = True


# Usage & Billing schemas
class UsageStats(BaseModel):
    total_requests: int
    total_tokens: int
    estimated_cost_usd: float
    requests_by_model: Dict[str, int]
    daily_usage: List[Dict[str, Any]]


class ModelInfo(BaseModel):
    id: str
    name: str
    provider: str
    input_price_per_1k: float
    output_price_per_1k: float
    description: Optional[str] = None


# Proxy schemas
class ProxyRequest(BaseModel):
    model: str
    messages: List[Dict[str, str]]
    temperature: Optional[float] = 0.7
    max_tokens: Optional[int] = None
    stream: Optional[bool] = False


class ProxyResponse(BaseModel):
    id: str
    object: str
    created: int
    model: str
    choices: List[Dict[str, Any]]
    usage: Dict[str, int]


# Payment schemas
class CheckoutSessionRequest(BaseModel):
    price_id: str
    success_url: Optional[str] = None
    cancel_url: Optional[str] = None
    provider: Optional[str] = "stripe"


class CheckoutSessionResponse(BaseModel):
    url: str
    session_id: str
    provider: str


class SubscriptionResponse(BaseModel):
    id: str
    provider: str
    status: str
    plan_id: Optional[str]
    current_period_start: Optional[datetime]
    current_period_end: Optional[datetime]
    cancel_at_period_end: bool
    created_at: datetime

    class Config:
        from_attributes = True


class InvoiceResponse(BaseModel):
    id: str
    month: str
    amount_due: float
    amount_paid: float
    currency: str
    status: str
    due_date: Optional[datetime]
    paid_at: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class PaymentMethodResponse(BaseModel):
    id: str
    provider: str
    type: str
    last4: Optional[str]
    is_default: bool
    created_at: datetime

    class Config:
        from_attributes = True


class BillingPortalRequest(BaseModel):
    return_url: str
    provider: Optional[str] = "stripe"


class BillingPortalResponse(BaseModel):
    url: str


class PaymentWebhookEvent(BaseModel):
    provider: str
    payload: Any
    signature: Optional[str] = None


# Error response
class ErrorResponse(BaseModel):
    detail: str
    error_code: Optional[str] = None
