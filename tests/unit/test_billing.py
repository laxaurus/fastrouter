"""
Unit tests for billing module
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

from billing import BillingManager, MODEL_PRICING


@pytest.fixture
def mock_db():
    """Create mock database session"""
    return MagicMock()


@pytest.fixture
def billing_manager(mock_db):
    """Create billing manager with mock db"""
    return BillingManager(mock_db)


def test_calculate_cost_local_model(billing_manager):
    """Test cost calculation for free local models"""
    cost = billing_manager.calculate_cost("llama3.2", 1000, 500)
    
    # Local models should be free
    assert cost == 0.0


def test_calculate_cost_paid_model(billing_manager):
    """Test cost calculation for paid models"""
    cost = billing_manager.calculate_cost("gpt-4o", 2000, 1000)
    
    # Should have positive cost
    assert cost > 0
    
    # Verify calculation
    # Input: 2000 tokens at $0.0025/1K = $0.005
    # Output: 1000 tokens at $0.01/1K = $0.01
    # Total: $0.015
    expected = (2000 / 1000) * 0.0025 + (1000 / 1000) * 0.01
    assert cost == round(expected, 6)


def test_calculate_cost_unknown_model(billing_manager):
    """Test cost calculation for unknown model"""
    cost = billing_manager.calculate_cost("unknown-model", 1000, 500)
    
    # Unknown models should default to free
    assert cost == 0.0


def test_record_usage(billing_manager, mock_db):
    """Test usage recording"""
    record = billing_manager.record_usage(
        user_id="user-123",
        api_key_id="key-123",
        model="gpt-4o",
        request_type="chat",
        prompt_tokens=1000,
        completion_tokens=500,
        latency_ms=1500,
        status_code=200,
    )
    
    # Should create record
    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once()


def test_get_usage_stats_no_data(billing_manager, mock_db):
    """Test usage stats when no data exists"""
    mock_db.query.return_value.filter.return_value.count.return_value = 0
    mock_db.query.return_value.filter.return_value.scalar.return_value = 0
    
    stats = billing_manager.get_usage_stats("user-123", 30)
    
    assert stats["total_requests"] == 0
    assert stats["total_tokens"] == 0
    assert stats["estimated_cost"] == 0.0


def test_model_pricing_exists():
    """Test that pricing is defined for common models"""
    required_models = ["llama3.2", "gpt-4o", "claude-3-5-sonnet"]
    
    for model in required_models:
        assert model in MODEL_PRICING, f"Pricing not defined for {model}"
        assert "input" in MODEL_PRICING[model]
        assert "output" in MODEL_PRICING[model]


def test_get_total_requests(billing_manager, mock_db):
    """Test getting total requests"""
    mock_db.query.return_value.filter.return_value.count.return_value = 150
    
    total = billing_manager.get_total_requests(hours=24)
    
    assert total == 150


def test_get_total_cost(billing_manager, mock_db):
    """Test getting total cost"""
    mock_db.query.return_value.filter.return_value.scalar.return_value = 45.50
    
    total = billing_manager.get_total_cost(hours=24)
    
    assert total == 45.50
