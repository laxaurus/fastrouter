"""
Billing and usage tracking module
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from models import UsageRecord, BillingRecord, Subscription, Invoice, PaymentTransaction


# Model pricing (USD per 1K tokens)
MODEL_PRICING = {
    "llama3.2": {"input": 0.0, "output": 0.0},
    "llama3.1": {"input": 0.0, "output": 0.0},
    "qwen2.5": {"input": 0.0, "output": 0.0},
    "mistral": {"input": 0.0, "output": 0.0},
    "gpt-4o": {"input": 0.0025, "output": 0.01},
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    "claude-3-5-sonnet": {"input": 0.003, "output": 0.015},
    "deepseek-chat": {"input": 0.00014, "output": 0.00028},
    "qwen-turbo": {"input": 0.0005, "output": 0.001},
    "moonshot-v1-8k": {"input": 0.001, "output": 0.002},
}


class BillingManager:
    """Manage billing and usage tracking"""
    
    def __init__(self, db: Session):
        self.db = db
    
    def calculate_cost(self, model: str, prompt_tokens: int, completion_tokens: int) -> float:
        """Calculate cost for a request"""
        pricing = MODEL_PRICING.get(model, {"input": 0.0, "output": 0.0})
        
        input_cost = (prompt_tokens / 1000) * pricing["input"]
        output_cost = (completion_tokens / 1000) * pricing["output"]
        
        return round(input_cost + output_cost, 6)
    
    def record_usage(
        self,
        user_id: str,
        api_key_id: Optional[str],
        model: str,
        request_type: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: Optional[int] = None,
        status_code: Optional[int] = None,
        error_message: Optional[str] = None,
        request_id: Optional[str] = None
    ) -> UsageRecord:
        """Record usage for a request"""
        total_tokens = prompt_tokens + completion_tokens
        cost = self.calculate_cost(model, prompt_tokens, completion_tokens)
        
        record = UsageRecord(
            user_id=user_id,
            api_key_id=api_key_id,
            model_id=model,
            request_type=request_type,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=cost,
            latency_ms=latency_ms,
            status_code=status_code,
            error_message=error_message,
            request_id=request_id
        )
        
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        
        return record
    
    def get_usage_stats(self, user_id: str, days: int = 30) -> Dict:
        """Get usage statistics for a user"""
        since = datetime.utcnow() - timedelta(days=days)
        
        # Base query
        query = self.db.query(UsageRecord).filter(
            UsageRecord.user_id == user_id,
            UsageRecord.created_at >= since
        )
        
        # Total requests
        total_requests = query.count()
        
        # Total tokens
        total_tokens = self.db.query(func.sum(UsageRecord.total_tokens)).filter(
            UsageRecord.user_id == user_id,
            UsageRecord.created_at >= since
        ).scalar() or 0
        
        # Total cost
        total_cost = self.db.query(func.sum(UsageRecord.cost_usd)).filter(
            UsageRecord.user_id == user_id,
            UsageRecord.created_at >= since
        ).scalar() or 0.0
        
        # Requests by model
        model_counts = self.db.query(
            UsageRecord.model_id,
            func.count(UsageRecord.id)
        ).filter(
            UsageRecord.user_id == user_id,
            UsageRecord.created_at >= since
        ).group_by(UsageRecord.model_id).all()
        
        requests_by_model = {model: count for model, count in model_counts}
        
        # Daily usage
        daily = self.db.query(
            func.date(UsageRecord.created_at).label('date'),
            func.count(UsageRecord.id).label('requests'),
            func.sum(UsageRecord.total_tokens).label('tokens'),
            func.sum(UsageRecord.cost_usd).label('cost')
        ).filter(
            UsageRecord.user_id == user_id,
            UsageRecord.created_at >= since
        ).group_by(func.date(UsageRecord.created_at)).order_by('date').all()
        
        daily_usage = [
            {
                "date": str(day.date),
                "requests": day.requests,
                "tokens": int(day.tokens or 0),
                "cost": round(float(day.cost or 0), 4)
            }
            for day in daily
        ]
        
        return {
            "total_requests": total_requests,
            "total_tokens": int(total_tokens),
            "estimated_cost": round(total_cost, 4),
            "requests_by_model": requests_by_model,
            "daily_usage": daily_usage
        }
    
    def get_total_requests(self, hours: int = 24) -> int:
        """Get total requests across all users"""
        since = datetime.utcnow() - timedelta(hours=hours)
        return self.db.query(UsageRecord).filter(
            UsageRecord.created_at >= since
        ).count()
    
    def get_total_cost(self, hours: int = 24) -> float:
        """Get total cost across all users"""
        since = datetime.utcnow() - timedelta(hours=hours)
        total = self.db.query(func.sum(UsageRecord.cost_usd)).filter(
            UsageRecord.created_at >= since
        ).scalar() or 0.0
        return round(total, 4)
    
    def get_monthly_bill(self, user_id: str, year: int, month: int) -> Optional[BillingRecord]:
        """Get or create monthly bill for a user"""
        month_str = f"{year}-{month:02d}"
        
        record = self.db.query(BillingRecord).filter(
            BillingRecord.user_id == user_id,
            BillingRecord.month == month_str
        ).first()
        
        return record
    
    def generate_monthly_bill(self, user_id: str, year: int, month: int) -> BillingRecord:
        """Generate monthly bill from usage records"""
        start_date = datetime(year, month, 1)
        if month == 12:
            end_date = datetime(year + 1, 1, 1)
        else:
            end_date = datetime(year, month + 1, 1)
        
        # Aggregate usage
        stats = self.db.query(
            func.count(UsageRecord.id).label('requests'),
            func.sum(UsageRecord.total_tokens).label('tokens'),
            func.sum(UsageRecord.cost_usd).label('cost')
        ).filter(
            UsageRecord.user_id == user_id,
            UsageRecord.created_at >= start_date,
            UsageRecord.created_at < end_date
        ).first()
        
        month_str = f"{year}-{month:02d}"
        
        # Update or create billing record
        record = self.db.query(BillingRecord).filter(
            BillingRecord.user_id == user_id,
            BillingRecord.month == month_str
        ).first()
        
        if record:
            record.total_requests = stats.requests or 0
            record.total_tokens = int(stats.tokens or 0)
            record.total_cost = round(float(stats.cost or 0), 4)
        else:
            record = BillingRecord(
                user_id=user_id,
                month=month_str,
                total_requests=stats.requests or 0,
                total_tokens=int(stats.tokens or 0),
                total_cost=round(float(stats.cost or 0), 4)
            )
            self.db.add(record)
        
        self.db.commit()
        self.db.refresh(record)
        
        return record

    # ----- Payment / Invoice Management -----

    def create_invoice(
        self,
        user_id: str,
        month: str,
        amount_due: float,
        due_date: Optional[datetime] = None,
        currency: str = "USD",
        subscription_id: Optional[str] = None,
    ) -> Invoice:
        """Create an invoice record for a user"""
        invoice = Invoice(
            user_id=user_id,
            subscription_id=subscription_id,
            month=month,
            amount_due=amount_due,
            amount_paid=0.0,
            currency=currency,
            status="open",
            due_date=due_date or (datetime.utcnow() + timedelta(days=30)),
        )
        self.db.add(invoice)
        self.db.commit()
        self.db.refresh(invoice)
        return invoice

    def mark_invoice_paid(
        self,
        invoice_id: str,
        amount: float,
        provider: str,
        provider_tx_id: str,
    ) -> Invoice:
        """Mark an invoice as paid and create a payment transaction"""
        invoice = self.db.query(Invoice).filter(Invoice.id == invoice_id).first()
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found")
        invoice.status = "paid"
        invoice.amount_paid = amount
        invoice.paid_at = datetime.utcnow()
        tx = PaymentTransaction(
            invoice_id=invoice.id,
            user_id=invoice.user_id,
            provider=provider,
            provider_transaction_id=provider_tx_id,
            amount=amount,
            currency=invoice.currency,
            status="succeeded",
        )
        self.db.add(tx)
        self.db.commit()
        self.db.refresh(invoice)
        return invoice

    def get_user_subscription(self, user_id: str) -> Optional[Subscription]:
        """Get the active subscription for a user"""
        return self.db.query(Subscription).filter(
            Subscription.user_id == user_id,
            Subscription.status.in_(["active", "trialing"]),
        ).first()

    @staticmethod
    def check_recurring_billing(db: Session) -> List[Dict]:
        """Find all active subscriptions past period end and create new invoices"""
        results = []
        now = datetime.utcnow()
        subscriptions = db.query(Subscription).filter(
            Subscription.status == "active",
            Subscription.current_period_end <= now,
        ).all()
        for sub in subscriptions:
            next_month = now.strftime("%Y-%m")
            invoice = Invoice(
                user_id=sub.user_id,
                subscription_id=sub.id,
                month=next_month,
                amount_due=0.0,
                amount_paid=0.0,
                currency="USD",
                status="open",
                due_date=now + timedelta(days=30),
            )
            db.add(invoice)
            if sub.current_period_end:
                next_start = sub.current_period_end
                next_end = next_start + timedelta(days=30)
                sub.current_period_start = next_start
                sub.current_period_end = next_end
            sub.updated_at = now
            results.append({
                "subscription_id": sub.id,
                "user_id": sub.user_id,
                "invoice_month": next_month,
            })
        db.commit()
        return results
