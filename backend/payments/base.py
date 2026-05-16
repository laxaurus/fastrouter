"""
Abstract payment gateway interface.

All payment providers (Stripe, PayPal, Coinbase, local) must implement this interface
to provide consistent checkout, subscription, and webhook handling.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass
class CheckoutResponse:
    """Standardized checkout session response from any gateway"""
    url: str
    session_id: str
    provider: str
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class WebhookEvent:
    """Standardized webhook event from any gateway"""
    type: str
    provider: str
    raw_event: Any
    data: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GatewaySubscription:
    """Standardized subscription object from any gateway"""
    id: str
    provider: str
    provider_subscription_id: str
    status: str
    plan_id: Optional[str] = None
    current_period_start: Optional[datetime] = None
    current_period_end: Optional[datetime] = None
    cancel_at_period_end: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


class PaymentGateway(ABC):
    """Abstract base class for payment gateway providers"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config

    @abstractmethod
    async def create_checkout_session(
        self,
        price_id: str,
        success_url: str,
        cancel_url: str,
        customer_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> CheckoutResponse:
        """Create a one-time checkout session"""
        ...

    @abstractmethod
    async def create_portal_session(
        self,
        customer_id: str,
        return_url: str,
    ) -> str:
        """Create a customer portal/manage-billing session URL"""
        ...

    @abstractmethod
    async def handle_webhook(self, event: WebhookEvent) -> Dict[str, Any]:
        """Handle an incoming webhook event from the provider"""
        ...

    @abstractmethod
    async def process_refund(
        self,
        transaction_id: str,
        amount: Optional[float] = None,
        reason: Optional[str] = None,
    ) -> bool:
        """Process a refund for a given transaction"""
        ...

    @abstractmethod
    async def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GatewaySubscription:
        """Create a recurring subscription"""
        ...

    @abstractmethod
    async def cancel_subscription(
        self,
        subscription_id: str,
        at_period_end: bool = True,
    ) -> GatewaySubscription:
        """Cancel a subscription, optionally at period end"""
        ...

    @abstractmethod
    async def get_subscription(self, subscription_id: str) -> Optional[GatewaySubscription]:
        """Retrieve subscription details"""
        ...

    @abstractmethod
    async def create_customer(self, email: str, name: Optional[str] = None) -> str:
        """Create a customer in the payment provider"""
        ...

    async def update_subscription(
        self,
        subscription_id: str,
        price_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GatewaySubscription:
        """Update a subscription (default: raise NotImplementedError)"""
        raise NotImplementedError(
            f"{type(self).__name__} does not support subscription updates"
        )

    async def list_payment_methods(
        self,
        customer_id: str,
    ) -> List[Dict[str, Any]]:
        """List saved payment methods for a customer"""
        return []

    async def detach_payment_method(self, payment_method_id: str) -> bool:
        """Remove a saved payment method"""
        return False
