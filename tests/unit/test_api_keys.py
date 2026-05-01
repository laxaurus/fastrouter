"""
Unit tests for API key management
"""

import pytest
from unittest.mock import MagicMock, patch

from api_keys import APIKeyManager


@pytest.fixture
def mock_db():
    """Create mock database session"""
    return MagicMock()


@pytest.fixture
def key_manager(mock_db):
    """Create API key manager with mock db"""
    return APIKeyManager(mock_db)


def test_generate_key_format(key_manager):
    """Test API key generation format"""
    key = key_manager._generate_key()
    
    # Should start with prefix
    assert key.startswith(key_manager.KEY_PREFIX)
    
    # Should be long enough
    assert len(key) > len(key_manager.KEY_PREFIX) + 20


def test_hash_key_consistency(key_manager):
    """Test key hashing is consistent"""
    key = "test-key-123"
    hash1 = key_manager._hash_key(key)
    hash2 = key_manager._hash_key(key)
    
    assert hash1 == hash2
    
    # Different keys should have different hashes
    different_hash = key_manager._hash_key("different-key")
    assert hash1 != different_hash


def test_create_key(mock_db, key_manager):
    """Test API key creation"""
    user_id = "user-123"
    name = "Test Key"
    
    api_key, key_id = key_manager.create(
        user_id=user_id,
        name=name,
        rate_limit=100,
        monthly_budget=50.0
    )
    
    # Should return key and id
    assert api_key is not None
    assert key_id is not None
    
    # Key should be added to db
    mock_db.add.assert_called_once()
    mock_db.commit.assert_called_once()
    mock_db.refresh.assert_called_once()


def test_validate_key_format(key_manager):
    """Test key validation for different formats"""
    # Invalid format (no prefix)
    assert key_manager.validate_key("invalid-key") is False
    
    # Invalid format (wrong prefix)
    assert key_manager.validate_key("sk-wrong-prefix") is False


def test_get_key_owner_not_found(mock_db, key_manager):
    """Test getting owner of non-existent key"""
    mock_db.query.return_value.filter.return_value.first.return_value = None
    
    owner = key_manager.get_key_owner("sk-lr-nonexistent")
    
    assert owner is None


def test_revoke_key_success(mock_db, key_manager):
    """Test successful key revocation"""
    mock_key = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = mock_key
    
    result = key_manager.revoke("key-123", "user-123")
    
    assert result is True
    assert mock_key.is_active is False
    mock_db.commit.assert_called_once()


def test_revoke_key_not_found(mock_db, key_manager):
    """Test revocation of non-existent key"""
    mock_db.query.return_value.filter.return_value.first.return_value = None
    
    result = key_manager.revoke("key-123", "user-123")
    
    assert result is False


def test_update_last_used(mock_db, key_manager):
    """Test updating last used timestamp"""
    mock_key = MagicMock()
    mock_db.query.return_value.filter.return_value.first.return_value = mock_key
    
    key_manager.update_last_used("sk-lr-testkey")
    
    assert mock_key.last_used_at is not None
    mock_db.commit.assert_called_once()
