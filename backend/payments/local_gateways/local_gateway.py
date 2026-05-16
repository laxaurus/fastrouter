"""
Local payment gateway implementation for manual/offline payments.

Provides a simple payment flow where admins can mark invoices as paid
manually, useful for enterprise customers, bank transfers, or
local payment methods in specific regions.
"""

import os
import json
from datetime import datetime
from typing import Any, Dict, Optional, List

from ..base import PaymentGateway, CheckoutResponse, WebhookEvent, GatewaySubscription


class LocalPaymentGateway(PaymentGateway):
    """Local/manual payment gateway for offline payments"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.allowed_methods = config.get("allowed_methods", ["bank_transfer", "cash", "manual"])

    async def create_checkout_session(
        self,
        price_id: str,
        success_url: str,
        cancel_url: str,
        customer_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> CheckoutResponse:
        """Create a local payment session (returns payment instructions)"""
        # price_id: "amount:currency" or just an amount
        try:
            amount_str, currency = price_id.split(":")
            amount = f"{float(amount_str):.2f}"
        except (ValueError, AttributeError):
            amount = f"{float(price_id):.2f}"
            currency = "USD"

        session_id = f"local_{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}"

        # Build payment instructions for the user
        instructions = self.config.get(
            "payment_instructions",
            f"Please transfer ${amount} {currency} to the following account:\n"
            f"Bank: {self.config.get('bank_name', 'Local Bank')}\n"
            f"Account: {self.config.get('account_number', 'N/A')}\n"
            f"Routing: {self.config.get('routing_number', 'N/A')}\n"
            f"Reference: {session_id}",
        )

        return_url = f"{success_url.split('?')[0]}?session_id={session_id}"
        local_url = f"/billing/local-payment/{session_id}"

        return CheckoutResponse(
            url=local_url,
            session_id=session_id,
            provider="local",
            metadata={
                "instructions": instructions,
                "amount": amount,
                "currency": currency,
                "return_url": return_url,
            },
        )

    async def create_portal_session(self, customer_id: str, return_url: str) -> str:
        """Local gateway returns the same URL (no portal)"""
        return return_url

    async def handle_webhook(self, event: WebhookEvent) -> Dict[str, Any]:
        """Handle local payment confirmation (admin marks as paid)"""
        data = event.data if isinstance(event.data, dict) else {}
        return {
            "status": "processed",
            "type": event.type,
            "data": {
                "session_id": data.get("session_id", ""),
                "confirmed": data.get("confirmed", False),
            },
        }

    async def process_refund(
        self,
        transaction_id: str,
        amount: Optional[float] = None,
        reason: Optional[str] = None,
    ) -> bool:
        """Local refund - record the refund but return True (manual process)"""
        return True

    async def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GatewaySubscription:
        """Create a local subscription (manual billing cycle tracking)"""
        sub_id = f"local_sub_{datetime.utcnow().strftime('%Y%m%d%H%M%S%f')}"
        return GatewaySubscription(
            id=sub_id,
            provider="local",
            provider_subscription_id=sub_id,
            status="active",
            plan_id=price_id,
            current_period_start=datetime.utcnow(),
            current_period_end=None,
        )

    async def cancel_subscription(
        self,
        subscription_id: str,
        at_period_end: bool = True,
    ) -> GatewaySubscription:
        """Cancel a local subscription"""
        return GatewaySubscription(
            id=subscription_id,
            provider="local",
            provider_subscription_id=subscription_id,
            status="canceled",
        )

    async def get_subscription(self, subscription_id: str) -> Optional[GatewaySubscription]:
        """Retrieve local subscription (stub - needs DB integration)"""
        return None

    async def create_customer(self, email: str, name: Optional[str] = None) -> str:
        """Local customer ID is the email"""
        return f"local_{email}"
