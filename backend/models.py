"""
SQLAlchemy models for LLM Router
"""

from datetime import datetime
from sqlalchemy import Column, String, DateTime, Boolean, Float, Integer, ForeignKey, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
import uuid

Base = declarative_base()


def generate_uuid():
    return str(uuid.uuid4())


class User(Base):
    """User model"""
    __tablename__ = "users"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(255), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Boolean, default=True)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Payment provider fields
    stripe_customer_id = Column(String(255), nullable=True, index=True)
    default_payment_provider = Column(String(50), default="stripe")  # stripe, paypal, coinbase, local
    
    # Relationships
    api_keys = relationship("APIKey", back_populates="user", cascade="all, delete-orphan")
    usage_records = relationship("UsageRecord", back_populates="user", cascade="all, delete-orphan")
    subscriptions = relationship("Subscription", back_populates="user", cascade="all, delete-orphan")
    invoices = relationship("Invoice", back_populates="user", cascade="all, delete-orphan")
    payment_methods = relationship("PaymentMethod", back_populates="user", cascade="all, delete-orphan")
    payment_transactions = relationship("PaymentTransaction", back_populates="user", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<User(id={self.id}, email={self.email})>"


class APIKey(Base):
    """API Key model"""
    __tablename__ = "api_keys"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    name = Column(String(255), nullable=False)
    key_hash = Column(String(255), nullable=False, index=True)  # Hashed key for storage
    key_prefix = Column(String(12), nullable=False)  # First 12 chars for display
    is_active = Column(Boolean, default=True)
    rate_limit = Column(Integer, default=60)  # Requests per minute
    monthly_budget = Column(Float, default=100.0)  # USD
    created_at = Column(DateTime, default=datetime.utcnow)
    last_used_at = Column(DateTime, nullable=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="api_keys")
    usage_records = relationship("UsageRecord", back_populates="api_key")
    
    def __repr__(self):
        return f"<APIKey(id={self.id}, name={self.name})>"


class UsageRecord(Base):
    """Usage tracking model"""
    __tablename__ = "usage_records"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    api_key_id = Column(String(36), ForeignKey("api_keys.id"), nullable=True)
    model_id = Column(String(100), nullable=False)
    request_type = Column(String(50), nullable=False)  # chat, completion, embedding
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    cost_usd = Column(Float, default=0.0)
    latency_ms = Column(Integer, nullable=True)
    status_code = Column(Integer, nullable=True)
    error_message = Column(Text, nullable=True)
    request_id = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="usage_records")
    api_key = relationship("APIKey", back_populates="usage_records")
    
    def __repr__(self):
        return f"<UsageRecord(id={self.id}, model={self.model_id})>"


class BillingRecord(Base):
    """Billing record for invoicing"""
    __tablename__ = "billing_records"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    month = Column(String(7), nullable=False)  # YYYY-MM format
    total_requests = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    total_cost = Column(Float, default=0.0)
    is_paid = Column(Boolean, default=False)
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f"<BillingRecord(user={self.user_id}, month={self.month})>"


class Subscription(Base):
    """Subscription model for recurring billing"""
    __tablename__ = "subscriptions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    provider = Column(String(50), nullable=False)  # stripe, paypal, coinbase, local
    provider_subscription_id = Column(String(255), nullable=True)
    status = Column(String(50), default="active")  # active, canceled, past_due, incomplete, trialing
    plan_id = Column(String(100), nullable=True)  # e.g. "pro-monthly", "enterprise"
    current_period_start = Column(DateTime, nullable=True)
    current_period_end = Column(DateTime, nullable=True)
    cancel_at_period_end = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="subscriptions")
    invoices = relationship("Invoice", back_populates="subscription")

    def __repr__(self):
        return f"<Subscription(id={self.id}, provider={self.provider}, status={self.status})>"


class Invoice(Base):
    """Invoice model for billing cycles"""
    __tablename__ = "invoices"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    subscription_id = Column(String(36), ForeignKey("subscriptions.id"), nullable=True)
    month = Column(String(7), nullable=False)  # YYYY-MM
    amount_due = Column(Float, default=0.0)
    amount_paid = Column(Float, default=0.0)
    currency = Column(String(3), default="USD")
    status = Column(String(50), default="open")  # open, paid, uncollectible, void
    due_date = Column(DateTime, nullable=True)
    paid_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="invoices")
    subscription = relationship("Subscription", back_populates="invoices")
    transactions = relationship("PaymentTransaction", back_populates="invoice")

    def __repr__(self):
        return f"<Invoice(id={self.id}, month={self.month}, status={self.status})>"


class PaymentMethod(Base):
    """Saved payment method model"""
    __tablename__ = "payment_methods"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    provider = Column(String(50), nullable=False)
    provider_payment_method_id = Column(String(255), nullable=True)
    type = Column(String(50), nullable=False)  # card, crypto, wallet, bank
    last4 = Column(String(4), nullable=True)
    is_default = Column(Boolean, default=False)
    billing_details = Column(Text, nullable=True)  # JSON blob for extra info
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="payment_methods")

    def __repr__(self):
        return f"<PaymentMethod(id={self.id}, provider={self.provider}, type={self.type})>"


class PaymentTransaction(Base):
    """Payment transaction record"""
    __tablename__ = "payment_transactions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    invoice_id = Column(String(36), ForeignKey("invoices.id"), nullable=True)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    provider = Column(String(50), nullable=False)
    provider_transaction_id = Column(String(255), nullable=True)
    amount = Column(Float, default=0.0)
    currency = Column(String(3), default="USD")
    status = Column(String(50), default="pending")  # succeeded, pending, failed, refunded
    failure_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    invoice = relationship("Invoice", back_populates="transactions")
    user = relationship("User", back_populates="payment_transactions")

    def __repr__(self):
        return f"<PaymentTransaction(id={self.id}, provider={self.provider}, status={self.status})>"
