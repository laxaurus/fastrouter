"""
Payment gateway factory.

Selects and configures the appropriate payment gateway provider
based on the provider name string or user preference.
"""

from typing import Any, Dict, Optional

from .base import PaymentGateway
from .stripe_gateway import StripePaymentGateway
from .coinbase_gateway import CoinbaseCommercePaymentGateway
from .paypal_gateway import PayPalPaymentGateway
from .local_gateways import LocalPaymentGateway


class PaymentGatewayFactory:
    """Factory for creating payment gateway instances by provider name"""

    _providers: Dict[str, type] = {
        "stripe": StripePaymentGateway,
        "coinbase": CoinbaseCommercePaymentGateway,
        "paypal": PayPalPaymentGateway,
        "local": LocalPaymentGateway,
    }

    _instances: Dict[str, PaymentGateway] = {}

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

    @classmethod
    def register_provider(cls, name: str, gateway_class: type) -> None:
        """Register a custom payment gateway provider"""
        cls._providers[name] = gateway_class

    def get_gateway(self, provider: str = "stripe") -> PaymentGateway:
        """Get a payment gateway instance for the given provider"""
        provider = provider.lower()
        if provider in self._instances:
            return self._instances[provider]

        gateway_class = self._providers.get(provider)
        if not gateway_class:
            raise ValueError(
                f"Unknown payment provider: '{provider}'. "
                f"Available providers: {', '.join(self._providers.keys())}"
            )

        provider_config = self.config.get(provider, {})
        instance = gateway_class(provider_config)
        self._instances[provider] = instance
        return instance

    @classmethod
    def get_available_providers(cls) -> list[str]:
        """List all registered provider names"""
        return list(cls._providers.keys())

    @classmethod
    def clear_instances(cls) -> None:
        """Clear cached gateway instances (useful for testing)"""
        cls._instances.clear()
