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


# Error response
class ErrorResponse(BaseModel):
    detail: str
    error_code: Optional[str] = None
