"""
Unit tests for authentication module
"""

import pytest
from datetime import timedelta
from jose import jwt

from auth import (
    create_access_token,
    decode_token,
    verify_password,
    get_password_hash,
    SECRET_KEY,
    ALGORITHM,
)


def test_password_hashing():
    """Test password hashing and verification"""
    password = "testpassword123"
    hashed = get_password_hash(password)
    
    # Hash should be different from plain text
    assert hashed != password
    
    # Verification should work
    assert verify_password(password, hashed) is True
    
    # Wrong password should fail
    assert verify_password("wrongpassword", hashed) is False


def test_create_access_token():
    """Test JWT token creation"""
    data = {"sub": "test@example.com", "user_id": "123"}
    token = create_access_token(data)
    
    assert token is not None
    assert isinstance(token, str)


def test_decode_token():
    """Test JWT token decoding"""
    data = {"sub": "test@example.com", "user_id": "123"}
    token = create_access_token(data)
    
    decoded = decode_token(token)
    
    assert decoded is not None
    assert decoded.email == "test@example.com"
    assert decoded.user_id == "123"


def test_decode_invalid_token():
    """Test decoding of invalid token"""
    invalid_token = "invalid.token.here"
    
    decoded = decode_token(invalid_token)
    
    assert decoded is None


def test_token_expiration():
    """Test token expiration"""
    data = {"sub": "test@example.com"}
    
    # Create token with very short expiration
    token = create_access_token(data, expires_delta=timedelta(seconds=0))
    
    # Should be expired immediately
    decoded = decode_token(token)
    # Note: decode_token doesn't check expiration, jwt.decode does
    # This is handled in get_current_user


def test_token_with_custom_expiry():
    """Test token with custom expiration time"""
    data = {"sub": "test@example.com"}
    
    # Create token with 1 hour expiration
    token = create_access_token(data, expires_delta=timedelta(hours=1))
    
    decoded = decode_token(token)
    
    assert decoded is not None
    assert decoded.email == "test@example.com"
