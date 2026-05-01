"""
Integration tests for API endpoints
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import app
from database import get_db, Base
from models import User
from auth import get_password_hash

# Test database
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    """Override database dependency"""
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(scope="function")
def client():
    """Create test client"""
    Base.metadata.create_all(bind=engine)
    
    with TestClient(app) as c:
        yield c
    
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def test_user(client):
    """Create a test user"""
    user_data = {
        "email": "test@example.com",
        "password": "testpassword123",
        "name": "Test User"
    }
    
    response = client.post("/auth/register", json=user_data)
    assert response.status_code == 200
    
    return user_data


@pytest.fixture
def auth_token(client, test_user):
    """Get auth token for test user"""
    response = client.post(
        "/auth/login",
        data={"username": test_user["email"], "password": test_user["password"]}
    )
    assert response.status_code == 200
    
    return response.json()["access_token"]


class TestHealth:
    """Test health check endpoint"""
    
    def test_health_check(self, client):
        """Test health endpoint returns 200"""
        response = client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data


class TestAuth:
    """Test authentication endpoints"""
    
    def test_register_user(self, client):
        """Test user registration"""
        user_data = {
            "email": "newuser@example.com",
            "password": "password123",
            "name": "New User"
        }
        
        response = client.post("/auth/register", json=user_data)
        
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == user_data["email"]
        assert data["name"] == user_data["name"]
        assert "id" in data
    
    def test_register_duplicate_email(self, client, test_user):
        """Test registration with duplicate email"""
        response = client.post("/auth/register", json={
            "email": test_user["email"],
            "password": "password123",
            "name": "Another User"
        })
        
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"]
    
    def test_login_success(self, client, test_user):
        """Test successful login"""
        response = client.post(
            "/auth/login",
            data={"username": test_user["email"], "password": test_user["password"]}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
    
    def test_login_invalid_credentials(self, client, test_user):
        """Test login with wrong password"""
        response = client.post(
            "/auth/login",
            data={"username": test_user["email"], "password": "wrongpassword"}
        )
        
        assert response.status_code == 401
    
    def test_get_me_authenticated(self, client, auth_token):
        """Test getting current user with valid token"""
        response = client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "test@example.com"
    
    def test_get_me_unauthenticated(self, client):
        """Test getting current user without token"""
        response = client.get("/auth/me")
        
        assert response.status_code == 403


class TestAPIKeys:
    """Test API key management endpoints"""
    
    def test_create_api_key(self, client, auth_token):
        """Test creating a new API key"""
        response = client.post(
            "/api-keys",
            json={"name": "Test Key", "rate_limit": 60, "monthly_budget": 100},
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "key" in data
        assert "id" in data
        assert data["name"] == "Test Key"
    
    def test_list_api_keys(self, client, auth_token):
        """Test listing API keys"""
        # Create a key first
        client.post(
            "/api-keys",
            json={"name": "Key 1", "rate_limit": 60, "monthly_budget": 100},
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        response = client.get(
            "/api-keys",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "Key 1"
    
    def test_revoke_api_key(self, client, auth_token):
        """Test revoking an API key"""
        # Create a key
        create_response = client.post(
            "/api-keys",
            json={"name": "Key to Revoke", "rate_limit": 60, "monthly_budget": 100},
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        # List keys to get ID
        list_response = client.get(
            "/api-keys",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        key_id = list_response.json()[0]["id"]
        
        # Revoke key
        response = client.delete(
            f"/api-keys/{key_id}",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200
        assert "revoked" in response.json()["message"]


class TestModels:
    """Test model listing endpoints"""
    
    def test_list_models(self, client, auth_token):
        """Test listing available models"""
        response = client.get(
            "/billing/models",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert len(data) > 0
        
        # Check model structure
        model = data[0]
        assert "id" in model
        assert "name" in model
        assert "provider" in model
        assert "input_price_per_1k" in model
        assert "output_price_per_1k" in model


class TestUsage:
    """Test usage and billing endpoints"""
    
    def test_get_usage(self, client, auth_token):
        """Test getting usage statistics"""
        response = client.get(
            "/usage?days=30",
            headers={"Authorization": f"Bearer {auth_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert "total_requests" in data
        assert "total_tokens" in data
        assert "estimated_cost_usd" in data
        assert "requests_by_model" in data
        assert "daily_usage" in data
