"""
User management module
"""

from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import func
from models import User


class UserManager:
    """Manage user CRUD operations"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def get_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID"""
        return self.db.query(User).filter(User.id == user_id).first()
    
    def get_by_email(self, email: str) -> Optional[User]:
        """Get user by email"""
        return self.db.query(User).filter(User.email == email).first()
    
    def create(self, email: str, password: str, name: Optional[str] = None) -> User:
        """Create a new user"""
        user = User(
            email=email,
            hashed_password=password,
            name=name,
            is_active=True,
            is_admin=False
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
    
    def update(self, user_id: str, **kwargs) -> Optional[User]:
        """Update user fields"""
        user = self.get_by_id(user_id)
        if not user:
            return None
        
        for key, value in kwargs.items():
            if hasattr(user, key):
                setattr(user, key, value)
        
        self.db.commit()
        self.db.refresh(user)
        return user
    
    def deactivate(self, user_id: str) -> bool:
        """Deactivate a user"""
        user = self.get_by_id(user_id)
        if not user:
            return False
        
        user.is_active = False
        self.db.commit()
        return True
    
    def get_all(self, skip: int = 0, limit: int = 100) -> List[User]:
        """Get all users with pagination"""
        return self.db.query(User).offset(skip).limit(limit).all()
    
    def count(self) -> int:
        """Get total user count"""
        return self.db.query(func.count(User.id)).scalar() or 0
