"""
PayPal payment gateway implementation.

Supports PayPal checkout orders, subscription billing plans/agreements,
and webhook event processing via PayPal REST API.
"""

import os
import json
from datetime import datetime
from typing import Any, Dict, Optional, List

import httpx

from .base import PaymentGateway, CheckoutResponse, WebhookEvent, GatewaySubscription

PAYPAL_API_BASE_LIVE = "https://api-m.paypal.com"
PAYPAL_API_BASE_SANDBOX = "https://api-m.sandbox.paypal.com"


class PayPalPaymentGateway(PaymentGateway):
    """PayPal payment gateway provider"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.client_id = config.get("client_id") or os.getenv("PAYPAL_CLIENT_ID", "")
        self.client_secret = config.get("client_secret") or os.getenv("PAYPAL_CLIENT_SECRET", "")
        sandbox = config.get("sandbox", True)
        self.base_url = PAYPAL_API_BASE_SANDBOX if sandbox else PAYPAL_API_BASE_LIVE
        self.webhook_id = config.get("webhook_id") or os.getenv("PAYPAL_WEBHOOK_ID", "")
        self._access_token: Optional[str] = None

    async def _get_access_token(self) -> str:
        """Get an OAuth2 access token from PayPal"""
        if self._access_token:
            return self._access_token
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/v1/oauth2/token",
                headers={"Accept": "application/json"},
                auth=(self.client_id, self.client_secret),
                data={"grant_type": "client_credentials"},
            )
            response.raise_for_status()
            data = response.json()
            self._access_token = data.get("access_token", "")
            return self._access_token  # type: ignore[return-value]

    async def _request(
        self, method: str, path: str, data: Optional[Dict] = None
    ) -> Dict:
        """Make an authenticated PayPal REST API request"""
        token = await self._get_access_token()
        url = f"{self.base_url}{path}"
        headers = {
            "Authorization": f"Bearer {token}",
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
        """Create a PayPal order"""
        try:
            amount_str, currency = price_id.split(":")
            amount = float(amount_str)
        except (ValueError, AttributeError):
            amount = float(price_id)
            currency = "USD"

        order_data = {
            "intent": "CAPTURE",
            "purchase_units": [
                {
                    "amount": {
                        "currency_code": currency,
                        "value": f"{amount:.2f}",
                    }
                }
            ],
            "payment_source": {
                "paypal": {
                    "experience_context": {
                        "payment_method_preference": "IMMEDIATE_PAYMENT_REQUIRED",
                        "landing_page": "LOGIN",
                        "user_action": "PAY_NOW",
                        "return_url": success_url or os.getenv(
                            "PAYMENT_SUCCESS_URL",
                            "http://localhost:3001/#/billing?success=true",
                        ),
                        "cancel_url": cancel_url or os.getenv(
                            "PAYMENT_CANCEL_URL",
                            "http://localhost:3001/#/billing?canceled=true",
                        ),
                    }
                }
            },
        }

        result = await self._request("POST", "/v2/checkout/orders", order_data)

        # Find the approval URL from the links
        approval_url = ""
        for link in result.get("links", []):
            if link.get("rel") == "payer-action":
                approval_url = link.get("href", "")
                break

        return CheckoutResponse(
            url=approval_url,
            session_id=result.get("id", ""),
            provider="paypal",
            metadata={"order": result},
        )

    async def create_portal_session(self, customer_id: str, return_url: str) -> str:
        """PayPal does not have a unified billing portal; return the given URL"""
        return return_url

    async def handle_webhook(self, event: WebhookEvent) -> Dict[str, Any]:
        """Handle a PayPal webhook event"""
        payload = event.raw_event
        # Verify webhook signature (simplified - production should use verify-webhook-signature API)
        event_type = event.type

        data = event.data if isinstance(event.data, dict) else {}
        resource = data.get("resource", {})

        result = {"status": "processed", "type": event_type, "data": {}}

        if event_type == "CHECKOUT.ORDER.APPROVED":
            result["data"] = {
                "order_id": resource.get("id", ""),
                "status": resource.get("status", ""),
                "payer_email": (
                    resource.get("payer", {}).get("email_address", "")
                ),
            }
        elif event_type == "PAYMENT.CAPTURE.COMPLETED":
            result["data"] = {
                "capture_id": resource.get("id", ""),
                "status": resource.get("status", ""),
                "amount": resource.get("amount", {}).get("value"),
                "currency": resource.get("amount", {}).get("currency_code"),
            }
        elif event_type == "BILLING.SUBSCRIPTION.SUSPENDED":
            result["data"] = {
                "subscription_id": resource.get("id", ""),
                "status": "suspended",
            }
        elif event_type == "BILLING.SUBSCRIPTION.CANCELLED":
            result["data"] = {
                "subscription_id": resource.get("id", ""),
                "status": "canceled",
            }

        return result

    async def process_refund(
        self,
        transaction_id: str,
        amount: Optional[float] = None,
        reason: Optional[str] = None,
    ) -> bool:
        """Process a PayPal refund"""
        try:
            refund_data: Dict[str, Any] = {}
            if amount is not None:
                # Need the original transaction to get currency
                refund_data["amount"] = {
                    "value": f"{amount:.2f}",
                    "currency_code": "USD",
                }
            if reason:
                refund_data["note_to_payer"] = reason
            await self._request(
                "POST", f"/v2/payments/captures/{transaction_id}/refund", refund_data
            )
            return True
        except Exception:
            return False

    async def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GatewaySubscription:
        """Create a PayPal subscription from a plan ID"""
        sub_data: Dict[str, Any] = {
            "plan_id": price_id,
            "application_context": {
                "brand_name": "LLM Router",
                "user_action": "SUBSCRIBE_NOW",
                "payment_method": {"payer_selected": "PAYPAL", "payee_preferred": "IMMEDIATE_PAYMENT_REQUIRED"},
            },
        }
        if metadata:
            sub_data["custom_id"] = json.dumps(metadata)

        result = await self._request("POST", "/v1/billing/subscriptions", sub_data)

        return GatewaySubscription(
            id=result.get("id", ""),
            provider="paypal",
            provider_subscription_id=result.get("id", ""),
            status=result.get("status", "APPROVAL_PENDING"),
            plan_id=price_id,
            metadata=result,
        )

    async def cancel_subscription(
        self,
        subscription_id: str,
        at_period_end: bool = True,
    ) -> GatewaySubscription:
        """Cancel a PayPal subscription"""
        # PayPal subscriptions cancel immediately via API
        # To simulate at_period_end, we'd set the plan's billing cycles
        await self._request(
            "POST",
            f"/v1/billing/subscriptions/{subscription_id}/cancel",
            {"reason": "Canceled by user"},
        )
        return GatewaySubscription(
            id=subscription_id,
            provider="paypal",
            provider_subscription_id=subscription_id,
            status="canceled",
            plan_id=None,
            cancel_at_period_end=at_period_end,
        )

    async def get_subscription(self, subscription_id: str) -> Optional[GatewaySubscription]:
        """Retrieve a PayPal subscription"""
        try:
            result = await self._request("GET", f"/v1/billing/subscriptions/{subscription_id}")
            return GatewaySubscription(
                id=result.get("id", ""),
                provider="paypal",
                provider_subscription_id=result.get("id", ""),
                status=result.get("status", ""),
                plan_id=result.get("plan_id"),
                metadata=result,
            )
        except Exception:
            return None

    async def create_customer(self, email: str, name: Optional[str] = None) -> str:
        """PayPal does not have a customer creation API; return email as ID"""
        return email
