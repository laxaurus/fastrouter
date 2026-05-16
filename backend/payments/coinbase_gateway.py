"""
Coinbase Commerce payment gateway implementation.

Handles crypto payments via Coinbase Commerce API for one-time charges
and webhook-based payment confirmation.
"""

import os
import hashlib
import hmac
import json
from datetime import datetime
from typing import Any, Dict, Optional, List

import httpx

from .base import PaymentGateway, CheckoutResponse, WebhookEvent, GatewaySubscription


COINBASE_API_BASE = "https://api.commerce.coinbase.com"


class CoinbaseCommercePaymentGateway(PaymentGateway):
    """Coinbase Commerce payment gateway for crypto payments"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.api_key = config.get("api_key") or os.getenv("COINBASE_COMMERCE_API_KEY", "")
        self.webhook_secret = config.get("webhook_secret") or os.getenv("COINBASE_COMMERCE_WEBHOOK_SECRET", "")

    async def _request(self, method: str, path: str, data: Optional[Dict] = None) -> Dict:
        """Make an authenticated request to Coinbase Commerce API"""
        url = f"{COINBASE_API_BASE}{path}"
        headers = {
            "X-CC-Api-Key": self.api_key,
            "X-CC-Version": "2018-03-22",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient() as client:
            response = await client.request(method, url, headers=headers, json=data)
            response.raise_for_status()
            return response.json()

    async def create_checkout_session(
        self,
        price_id: str,
        success_url: str,
        cancel_url: str,
        customer_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> CheckoutResponse:
        """Create a Coinbase Commerce charge (crypto checkout)"""
        # price_id expected format: "amount:currency" e.g. "29.99:USD"
        try:
            amount_str, currency = price_id.split(":")
            amount = float(amount_str)
        except (ValueError, AttributeError):
            amount = float(price_id)
            currency = "USD"

        charge_data = {
            "name": "LLM Router Credits",
            "description": "API usage credits for LLM Router",
            "local_price": {"amount": str(amount), "currency": currency},
            "pricing_type": "fixed_price",
            "redirect_url": success_url or os.getenv("PAYMENT_SUCCESS_URL", "http://localhost:3001/#/billing?success=true"),
            "cancel_url": cancel_url or os.getenv("PAYMENT_CANCEL_URL", "http://localhost:3001/#/billing?canceled=true"),
        }
        if metadata:
            charge_data["metadata"] = metadata

        result = await self._request("POST", "/charges", charge_data)
        charge = result.get("data", {})

        return CheckoutResponse(
            url=charge.get("hosted_url", ""),
            session_id=charge.get("id", ""),
            provider="coinbase",
            metadata={"charge": charge},
        )

    async def create_portal_session(self, customer_id: str, return_url: str) -> str:
        """Coinbase Commerce does not have a customer portal; redirect to return_url"""
        return return_url

    async def handle_webhook(self, event: WebhookEvent) -> Dict[str, Any]:
        """Handle a Coinbase Commerce webhook event"""
        payload = event.raw_event
        raw_body = payload if isinstance(payload, str) else json.dumps(payload)
        sig_header = event.signature or ""

        # Verify webhook signature
        if self.webhook_secret and sig_header:
            expected_sig = hmac.new(
                self.webhook_secret.encode(),
                raw_body.encode(),
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected_sig, sig_header):
                return {"status": "error", "message": "Invalid signature"}

        event_data = event.data or {}
        event_type = event_data.get("event", {}).get("type", event.type) if isinstance(event.data, dict) else event.type

        result = {"status": "processed", "type": event_type, "data": {}}

        if event_type == "charge:confirmed":
            charge = event_data.get("event", {}).get("data", {}) if isinstance(event_data, dict) else {}
            result["data"] = {
                "charge_id": charge.get("id", ""),
                "code": charge.get("code", ""),
                "timeline_status": "completed",
                "pricing": charge.get("pricing", {}),
            }
        elif event_type == "charge:failed":
            charge = event_data.get("event", {}).get("data", {}) if isinstance(event_data, dict) else {}
            result["data"] = {
                "charge_id": charge.get("id", ""),
                "code": charge.get("code", ""),
                "timeline_status": "failed",
            }

        return result

    async def process_refund(
        self,
        transaction_id: str,
        amount: Optional[float] = None,
        reason: Optional[str] = None,
    ) -> bool:
        """Coinbase Commerce does not support API refunds"""
        return False

    async def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GatewaySubscription:
        """Coinbase Commerce does not support subscriptions natively"""
        raise NotImplementedError("Coinbase Commerce does not support subscriptions")

    async def cancel_subscription(
        self,
        subscription_id: str,
        at_period_end: bool = True,
    ) -> GatewaySubscription:
        """Coinbase Commerce does not support subscriptions"""
        raise NotImplementedError("Coinbase Commerce does not support subscriptions")

    async def get_subscription(self, subscription_id: str) -> Optional[GatewaySubscription]:
        """Coinbase Commerce does not support subscriptions"""
        return None

    async def create_customer(self, email: str, name: Optional[str] = None) -> str:
        """Coinbase Commerce does not have a customer object; return email as ID"""
        return email
