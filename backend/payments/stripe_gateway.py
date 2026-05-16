"""
Stripe payment gateway implementation.

Uses the Stripe Python SDK (v11.3.0) for checkout sessions, subscriptions,
customer management, and webhook event handling.
"""

import os
from datetime import datetime
from typing import Any, Dict, Optional, List
import stripe
from .base import PaymentGateway, CheckoutResponse, WebhookEvent, GatewaySubscription


class StripePaymentGateway(PaymentGateway):
    """Stripe payment gateway provider"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        api_key = config.get("api_key") or os.getenv("STRIPE_API_KEY", "")
        webhook_secret = config.get("webhook_secret") or os.getenv("STRIPE_WEBHOOK_SECRET", "")
        stripe.api_key = api_key
        self.webhook_secret = webhook_secret

    async def create_checkout_session(
        self,
        price_id: str,
        success_url: str,
        cancel_url: str,
        customer_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> CheckoutResponse:
        """Create a Stripe Checkout Session"""
        session_params = {
            "mode": "subscription" if price_id.startswith("price_") else "payment",
            "line_items": [{"price": price_id, "quantity": 1}],
            "success_url": success_url or os.getenv("PAYMENT_SUCCESS_URL", "http://localhost:3001/#/billing?success=true"),
            "cancel_url": cancel_url or os.getenv("PAYMENT_CANCEL_URL", "http://localhost:3001/#/billing?canceled=true"),
        }
        if customer_id:
            session_params["customer"] = customer_id
        if metadata:
            session_params["metadata"] = metadata

        session = stripe.checkout.Session.create(**session_params)
        return CheckoutResponse(
            url=session.url or "",
            session_id=session.id,
            provider="stripe",
            metadata={"session": session},
        )

    async def create_portal_session(
        self,
        customer_id: str,
        return_url: str,
    ) -> str:
        """Create a Stripe Customer Portal session"""
        session = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=return_url or os.getenv("PAYMENT_RETURN_URL", "http://localhost:3001/#/billing"),
        )
        return session.url or ""

    async def handle_webhook(self, event: WebhookEvent) -> Dict[str, Any]:
        """Handle a Stripe webhook event"""
        payload = event.raw_event
        sig_header = event.signature or ""

        try:
            stripe_event = stripe.Webhook.construct_event(
                payload, sig_header, self.webhook_secret
            )
        except (ValueError, stripe.error.SignatureVerificationError) as e:
            return {"status": "error", "message": str(e)}

        event_type = stripe_event.type
        data = stripe_event.data.object

        result = {"status": "processed", "type": event_type, "data": {}}

        if event_type == "checkout.session.completed":
            result["data"] = {
                "session_id": data.id,
                "customer_id": data.customer,
                "subscription_id": data.get("subscription"),
                "payment_status": data.payment_status,
                "amount_total": data.amount_total,
            }
        elif event_type == "invoice.paid":
            result["data"] = {
                "invoice_id": data.id,
                "subscription_id": data.get("subscription"),
                "amount_paid": data.amount_paid,
                "currency": data.currency,
                "customer_id": data.customer,
            }
        elif event_type == "invoice.payment_failed":
            result["data"] = {
                "invoice_id": data.id,
                "subscription_id": data.get("subscription"),
                "attempt_count": data.attempt_count,
                "next_attempt": data.next_payment_attempt,
                "customer_id": data.customer,
            }
        elif event_type == "customer.subscription.updated":
            result["data"] = {
                "subscription_id": data.id,
                "status": data.status,
                "cancel_at_period_end": data.cancel_at_period_end,
                "current_period_end": data.current_period_end,
                "customer_id": data.customer,
            }
        elif event_type == "customer.subscription.deleted":
            result["data"] = {
                "subscription_id": data.id,
                "status": "canceled",
                "customer_id": data.customer,
            }

        return result

    async def process_refund(
        self,
        transaction_id: str,
        amount: Optional[float] = None,
        reason: Optional[str] = None,
    ) -> bool:
        """Process a Stripe refund"""
        try:
            params = {"payment_intent": transaction_id}
            if amount is not None:
                params["amount"] = int(amount * 100)  # Convert to cents
            if reason:
                params["reason"] = reason
            stripe.Refund.create(**params)
            return True
        except stripe.error.StripeError:
            return False

    async def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> GatewaySubscription:
        """Create a Stripe subscription"""
        params = {
            "customer": customer_id,
            "items": [{"price": price_id}],
        }
        if metadata:
            params["metadata"] = metadata

        sub = stripe.Subscription.create(**params)
        return GatewaySubscription(
            id=sub.id,
            provider="stripe",
            provider_subscription_id=sub.id,
            status=sub.status,
            plan_id=price_id,
            current_period_start=datetime.fromtimestamp(sub.current_period_start) if sub.current_period_start else None,
            current_period_end=datetime.fromtimestamp(sub.current_period_end) if sub.current_period_end else None,
            cancel_at_period_end=sub.cancel_at_period_end,
            metadata=sub.get("metadata", {}),
        )

    async def cancel_subscription(
        self,
        subscription_id: str,
        at_period_end: bool = True,
    ) -> GatewaySubscription:
        """Cancel a Stripe subscription"""
        sub = stripe.Subscription.modify(
            subscription_id,
            cancel_at_period_end=at_period_end,
        )
        return GatewaySubscription(
            id=sub.id,
            provider="stripe",
            provider_subscription_id=sub.id,
            status=sub.status,
            plan_id=None,
            current_period_start=datetime.fromtimestamp(sub.current_period_start) if sub.current_period_start else None,
            current_period_end=datetime.fromtimestamp(sub.current_period_end) if sub.current_period_end else None,
            cancel_at_period_end=sub.cancel_at_period_end,
        )

    async def get_subscription(self, subscription_id: str) -> Optional[GatewaySubscription]:
        """Retrieve a Stripe subscription"""
        try:
            sub = stripe.Subscription.retrieve(subscription_id)
            return GatewaySubscription(
                id=sub.id,
                provider="stripe",
                provider_subscription_id=sub.id,
                status=sub.status,
                plan_id=None,
                current_period_start=datetime.fromtimestamp(sub.current_period_start) if sub.current_period_start else None,
                current_period_end=datetime.fromtimestamp(sub.current_period_end) if sub.current_period_end else None,
                cancel_at_period_end=sub.cancel_at_period_end,
            )
        except stripe.error.InvalidRequestError:
            return None

    async def create_customer(self, email: str, name: Optional[str] = None) -> str:
        """Create a Stripe customer"""
        params = {"email": email}
        if name:
            params["name"] = name
        customer = stripe.Customer.create(**params)
        return customer.id

    async def list_payment_methods(self, customer_id: str) -> List[Dict[str, Any]]:
        """List payment methods for a Stripe customer"""
        methods = stripe.PaymentMethod.list(
            customer=customer_id,
            type="card",
        )
        return [
            {
                "id": pm.id,
                "brand": pm.card.brand,
                "last4": pm.card.last4,
                "exp_month": pm.card.exp_month,
                "exp_year": pm.card.exp_year,
            }
            for pm in methods.data
        ]

    async def detach_payment_method(self, payment_method_id: str) -> bool:
        """Detach a payment method from a Stripe customer"""
        try:
            stripe.PaymentMethod.detach(payment_method_id)
            return True
        except stripe.error.StripeError:
            return False
