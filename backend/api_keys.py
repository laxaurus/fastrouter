"""
API Key management module
"""

import hashlib
import secrets
from datetime import datetime
from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import func
from models import APIKey


class APIKeyManager:
    """Manage API key CRUD operations"""
    
    KEY_PREFIX = "sk-lr-"  # LLM Router prefix
    
    def __init__(self, db: Session):
        self.db = db
    
    def _hash_key(self, api_key: str) -> str:
        """Hash an API key for storage"""
        return hashlib.sha256(api_key.encode()).hexdigest()
    
    def _generate_key(self) -> str:
        """Generate a new API key"""
        random_part = secrets.token_urlsafe(32)
        return f"{self.KEY_PREFIX}{random_part}"
    
    def create(
        self,
        user_id: str,
        name: str,
        rate_limit: int = 60,
        monthly_budget: float = 100.0,
        expires_at: Optional[datetime] = None
    ) -> tuple[str, str]:
        """
        Create a new API key
        Returns: (api_key, key_id) - api_key is shown only once!
        """
        api_key = self._generate_key()
        key_hash = self._hash_key(api_key)
        key_prefix = api_key[:12]
        
        db_key = APIKey(
            user_id=user_id,
            name=name,
            key_hash=key_hash,
            key_prefix=key_prefix,
            is_active=True,
            rate_limit=rate_limit,
            monthly_budget=monthly_budget,
            expires_at=expires_at
        )
        
        self.db.add(db_key)
        self.db.commit()
        self.db.refresh(db_key)
        
        return api_key, db_key.id
    
    def get_by_id(self, key_id: str) -> Optional[APIKey]:
        """Get API key by ID"""
        return self.db.query(APIKey).filter(APIKey.id == key_id).first()
    
    def get_by_user(self, user_id: str) -> List[APIKey]:
        """Get all API keys for a user"""
        return self.db.query(APIKey).filter(
            APIKey.user_id == user_id
        ).order_by(APIKey.created_at.desc()).all()
    
    def validate_key(self, api_key: str) -> bool:
        """Validate an API key"""
        if not api_key.startswith(self.KEY_PREFIX):
            return False
        
        key_hash = self._hash_key(api_key)
        db_key = self.db.query(APIKey).filter(
            APIKey.key_hash == key_hash,
            APIKey.is_active == True
        ).first()
        
        if not db_key:
            return False
        
        # Check expiration
        if db_key.expires_at and db_key.expires_at < datetime.utcnow():
            return False
        
        return True
    
    def get_key_owner(self, api_key: str) -> Optional[str]:
        """Get the user ID that owns this API key"""
        key_hash = self._hash_key(api_key)
        db_key = self.db.query(APIKey).filter(
            APIKey.key_hash == key_hash,
            APIKey.is_active == True
        ).first()
        
        return db_key.user_id if db_key else None
    
    def update_last_used(self, api_key: str):
        """Update last used timestamp"""
        key_hash = self._hash_key(api_key)
        db_key = self.db.query(APIKey).filter(
            APIKey.key_hash == key_hash
        ).first()
        
        if db_key:
            db_key.last_used_at = datetime.utcnow()
            self.db.commit()
    
    def revoke(self, key_id: str, user_id: str) -> bool:
        """Revoke an API key (must belong to user)"""
        db_key = self.db.query(APIKey).filter(
            APIKey.id == key_id,
            APIKey.user_id == user_id
        ).first()
        
        if not db_key:
            return False
        
        db_key.is_active = False
        self.db.commit()
        return True
    
    def count(self) -> int:
        """Get total API key count"""
        return self.db.query(func.count(APIKey.id)).scalar() or 0
    
    def count_active(self) -> int:
        """Get active API key count"""
        return self.db.query(func.count(APIKey.id)).filter(
            APIKey.is_active == True
        ).scalar() or 0
