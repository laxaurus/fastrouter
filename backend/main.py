"""
FastAPI Backend for LLM Router
Handles user management, API key generation, billing, and admin functions
"""

from fastapi import FastAPI, Depends, HTTPException, status, Request, BackgroundTasks, Form
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials, OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from contextlib import asynccontextmanager
import httpx
import os
from typing import Optional
from datetime import datetime, timedelta

from database import engine, get_db
from models import Base
from auth import (
    create_access_token,
    get_current_user,
    verify_password,
    get_password_hash,
    UserCreate,
    UserLogin,
    Token,
)
from users import UserManager
from api_keys import APIKeyManager
from billing import BillingManager
from startup import wait_for_litellm
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from payments import PaymentGatewayFactory
from payments.base import WebhookEvent
from schemas import (
    UserResponse,
    APIKeyCreate,
    APIKeyResponse,
    UsageStats,
    ModelInfo,
    ProxyRequest,
    ProxyResponse,
    CheckoutSessionRequest,
    CheckoutSessionResponse,
    SubscriptionResponse,
    InvoiceResponse,
    PaymentMethodResponse,
    BillingPortalRequest,
    BillingPortalResponse,
)
from models import Subscription, Invoice, PaymentMethod, PaymentTransaction

# Create tables
Base.metadata.create_all(bind=engine)

# Rate limiter
limiter = Limiter(key_func=get_remote_address)

scheduler = AsyncIOScheduler()


async def check_due_invoices():
    """Background task: check for due invoices and attempt payment"""
    db = SessionLocal()
    try:
        billing_manager = BillingManager(db)
        due_invoices = db.query(Invoice).filter(
            Invoice.status == "open",
            Invoice.due_date <= datetime.utcnow()
        ).all()
        for inv in due_invoices:
            user = inv.user
            if user and user.default_payment_provider and user.default_payment_provider != "local":
                try:
                    gateway = gateway_factory.get_gateway(user.default_payment_provider)
                    print(f"Processing due invoice {inv.id} for user {user.id} via {user.default_payment_provider}")
                except Exception as e:
                    print(f"Error processing invoice {inv.id}: {e}")
    except Exception as e:
        print(f"Error in check_due_invoices: {e}")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler"""
    # Startup
    print("Starting LLM Router Backend...")
    scheduler.add_job(
        check_due_invoices,
        CronTrigger(hour=2, minute=0),
        id="check_due_invoices",
        replace_existing=True,
    )
    scheduler.start()
    # Note: LiteLLM health check disabled due to container networking issues
    # await wait_for_litellm()
    yield
    # Shutdown
    print("Shutting down...")
    scheduler.shutdown()

app = FastAPI(
    title="LLM Router API",
    description="API for managing LLM Router users, keys, and billing",
    version="1.0.0",
    lifespan=lifespan,
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS - Allow frontend origins
CORS_ALLOW_ALL = os.getenv("CORS_ALLOW_ALL", "false").lower() == "true"
ALLOWED_ORIGINS = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:3000,http://localhost:3001,http://frontend:3000"
).split(",")

if CORS_ALLOW_ALL:
    print("Warning: CORS_ALLOW_ALL is enabled - allowing all origins")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if CORS_ALLOW_ALL else ALLOWED_ORIGINS,
    allow_credentials=not CORS_ALLOW_ALL,  # Must be False when allow_origins=["*"]
    allow_methods=["*"],
    allow_headers=["*"],
)

security = HTTPBearer()

# LiteLLM Proxy URL
LITELLM_PROXY_URL = os.getenv("LITELLM_PROXY_URL", "http://litellm-proxy:4000")
LITELLM_MASTER_KEY = os.getenv("LITELLM_MASTER_KEY", "sk-litellm-master")

# Payment gateway configuration
PAYMENT_CONFIG = {
    "stripe": {
        "api_key": os.getenv("STRIPE_API_KEY", ""),
        "webhook_secret": os.getenv("STRIPE_WEBHOOK_SECRET", ""),
    },
    "coinbase": {
        "api_key": os.getenv("COINBASE_COMMERCE_API_KEY", ""),
        "webhook_secret": os.getenv("COINBASE_COMMERCE_WEBHOOK_SECRET", ""),
    },
    "paypal": {
        "client_id": os.getenv("PAYPAL_CLIENT_ID", ""),
        "client_secret": os.getenv("PAYPAL_CLIENT_SECRET", ""),
        "webhook_id": os.getenv("PAYPAL_WEBHOOK_ID", ""),
        "sandbox": os.getenv("PAYPAL_SANDBOX", "true").lower() == "true",
    },
    "local": {
        "allowed_methods": ["bank_transfer", "manual"],
        "bank_name": os.getenv("LOCAL_BANK_NAME", ""),
        "account_number": os.getenv("LOCAL_ACCOUNT_NUMBER", ""),
        "routing_number": os.getenv("LOCAL_ROUTING_NUMBER", ""),
    },
}
gateway_factory = PaymentGatewayFactory(PAYMENT_CONFIG)


# ========== Health Check ==========

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "name": "LLM Router API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


# ========== Authentication ==========

@app.post("/auth/register", response_model=UserResponse)
async def register(user_data: UserCreate, db=Depends(get_db)):
    """Register a new user"""
    user_manager = UserManager(db)
    
    # Check if user exists
    existing = user_manager.get_by_email(user_data.email)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Create user
    user = user_manager.create(
        email=user_data.email,
        password=get_password_hash(user_data.password),
        name=user_data.name
    )
    
    return UserResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        is_active=user.is_active,
        created_at=user.created_at
    )


@app.post("/auth/login", response_model=Token)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db=Depends(get_db)
):
    """Login and get access token (OAuth2 form data)"""
    user_manager = UserManager(db)

    # form_data.username contains the email
    user = user_manager.get_by_email(form_data.username)
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated"
        )

    access_token = create_access_token(
        data={"sub": user.email, "user_id": user.id},
        expires_delta=timedelta(hours=24)
    )

    return {"access_token": access_token, "token_type": "bearer"}


@app.get("/auth/me", response_model=UserResponse)
async def get_me(current_user=Depends(get_current_user)):
    """Get current user info"""
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        name=current_user.name,
        is_active=current_user.is_active,
        created_at=current_user.created_at
    )


# ========== API Key Management ==========

@app.get("/api-keys", response_model=list[APIKeyResponse])
async def list_api_keys(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """List all API keys for current user"""
    key_manager = APIKeyManager(db)
    keys = key_manager.get_by_user(current_user.id)
    
    return [
        APIKeyResponse(
            id=k.id,
            name=k.name,
            key_preview=f"{k.key_prefix}...",
            is_active=k.is_active,
            rate_limit=k.rate_limit,
            monthly_budget=k.monthly_budget,
            created_at=k.created_at,
            last_used_at=k.last_used_at
        )
        for k in keys
    ]


@app.post("/api-keys", response_model=dict)
async def create_api_key(
    key_data: APIKeyCreate,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Create a new API key"""
    key_manager = APIKeyManager(db)
    
    api_key, key_hash = key_manager.create(
        user_id=current_user.id,
        name=key_data.name,
        rate_limit=key_data.rate_limit,
        monthly_budget=key_data.monthly_budget
    )
    
    # Register key with LiteLLM proxy
    async with httpx.AsyncClient() as client:
        try:
            await client.post(
                f"{LITELLM_PROXY_URL}/key/generate",
                headers={"Authorization": f"Bearer {LITELLM_MASTER_KEY}"},
                json={
                    "key": api_key,
                    "user_id": str(current_user.id),
                    "max_budget": key_data.monthly_budget,
                    "tpm_limit": key_data.rate_limit,
                }
            )
        except Exception as e:
            print(f"Warning: Could not register key with LiteLLM: {e}")
    
    # Return the key only once
    return {
        "id": key_hash,  # Return the ID for reference
        "key": api_key,  # Full key - only shown once!
        "name": key_data.name,
        "message": "Save this key now - it won't be shown again!"
    }


@app.delete("/api-keys/{key_id}")
async def revoke_api_key(
    key_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Revoke an API key"""
    key_manager = APIKeyManager(db)
    
    success = key_manager.revoke(key_id, current_user.id)
    if not success:
        raise HTTPException(status_code=404, detail="API key not found")
    
    return {"message": "API key revoked successfully"}


# ========== Usage & Billing ==========

@app.get("/usage", response_model=UsageStats)
async def get_usage(
    days: int = 30,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Get usage statistics for current user"""
    billing_manager = BillingManager(db)
    stats = billing_manager.get_usage_stats(current_user.id, days)
    
    return UsageStats(
        total_requests=stats.get("total_requests", 0),
        total_tokens=stats.get("total_tokens", 0),
        estimated_cost_usd=stats.get("estimated_cost", 0.0),
        requests_by_model=stats.get("requests_by_model", {}),
        daily_usage=stats.get("daily_usage", [])
    )


@app.get("/billing/models", response_model=list[ModelInfo])
async def list_models():
    """List available models - fetches from LiteLLM with pricing overlay"""
    
    # Pricing info overlay for known models
    PRICING = {
        "llama3.2": (0.0, 0.0, "ollama", "Meta's Llama 3.2 running locally via Ollama"),
        "llama3.1": (0.0, 0.0, "ollama", "Meta's Llama 3.1 running locally via Ollama"),
        "qwen2.5": (0.0, 0.0, "ollama", "Alibaba's Qwen 2.5 running locally via Ollama"),
        "mistral": (0.0, 0.0, "ollama", "Mistral model running locally via Ollama"),
        "gpt-4o": (0.0025, 0.01, "openai", "OpenAI's GPT-4o model"),
        "gpt-4o-mini": (0.00015, 0.0006, "openai", "OpenAI's faster, cheaper GPT-4o Mini"),
        "claude-3-5-sonnet": (0.003, 0.015, "anthropic", "Anthropic's Claude 3.5 Sonnet"),
        "deepseek-chat": (0.00014, 0.00028, "deepseek", "DeepSeek's chat model"),
        "qwen-turbo": (0.0, 0.0, "openrouter", "Qwen Turbo via OpenRouter"),
        "moonshot-v1-8k": (0.0, 0.0, "openrouter", "Moonshot v1 8K via OpenRouter"),
    }
    
    # Fetch models from LiteLLM proxy
    async with httpx.AsyncClient() as client:
        try:
            response = await client.get(
                f"{LITELLM_PROXY_URL}/models",
                headers={"Authorization": f"Bearer {LITELLM_MASTER_KEY}"}
            )
            litellm_models = response.json().get("data", [])
        except Exception as e:
            print(f"Warning: Could not fetch models from LiteLLM: {e}")
            litellm_models = []
    
    # Build model list from LiteLLM with pricing overlay
    model_info = []
    seen_ids = set()
    
    for model in litellm_models:
        model_id = model.get("id", "")
        if not model_id or model_id in seen_ids:
            continue
        seen_ids.add(model_id)
        
        # Get pricing info if available
        pricing = PRICING.get(model_id, (0.0, 0.0, "unknown", f"Model: {model_id}"))
        input_price, output_price, provider, description = pricing
        
        model_info.append(ModelInfo(
            id=model_id,
            name=model_id.replace("-", " ").title(),
            provider=provider,
            input_price_per_1k=input_price,
            output_price_per_1k=output_price,
            description=description
        ))
    
    # Fallback to hardcoded list if LiteLLM returned nothing
    if not model_info:
        print("Warning: No models from LiteLLM, using fallback list")
        for model_id, (input_price, output_price, provider, description) in PRICING.items():
            model_info.append(ModelInfo(
                id=model_id,
                name=model_id.replace("-", " ").title(),
                provider=provider,
                input_price_per_1k=input_price,
                output_price_per_1k=output_price,
                description=description
            ))
    
    return model_info


# ========== Payment / Billing Endpoints ==========


@app.post("/billing/create-checkout-session", response_model=CheckoutSessionResponse)
async def create_checkout_session(
    req: CheckoutSessionRequest,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Create a checkout session for payment or subscription"""
    gateway = gateway_factory.get_gateway(req.provider)

    # Resolve customer ID for the provider
    customer_id = None
    if req.provider == "stripe":
        if not current_user.stripe_customer_id:
            customer_id = await gateway.create_customer(
                current_user.email, current_user.name
            )
            current_user.stripe_customer_id = customer_id
            db.commit()
        else:
            customer_id = current_user.stripe_customer_id
    elif req.provider in ("paypal", "coinbase", "local"):
        customer_id = current_user.email

    session = await gateway.create_checkout_session(
        price_id=req.price_id,
        success_url=req.success_url or os.getenv("PAYMENT_SUCCESS_URL", "http://localhost:3001/#/billing?success=true"),
        cancel_url=req.cancel_url or os.getenv("PAYMENT_CANCEL_URL", "http://localhost:3001/#/billing?canceled=true"),
        customer_id=customer_id,
        metadata={"user_id": current_user.id},
    )

    # Create a pending transaction record for tracking
    tx = PaymentTransaction(
        user_id=current_user.id,
        provider=req.provider,
        provider_transaction_id=session.session_id,
        amount=0.0,  # Will be updated on webhook confirmation
        currency="USD",
        status="pending",
    )
    db.add(tx)
    db.commit()

    return CheckoutSessionResponse(
        url=session.url,
        session_id=session.session_id,
        provider=session.provider,
    )


@app.post("/billing/create-portal-session", response_model=BillingPortalResponse)
async def create_billing_portal(
    req: BillingPortalRequest,
    current_user=Depends(get_current_user),
):
    """Create a customer portal session for managing subscriptions"""
    gateway = gateway_factory.get_gateway(req.provider)

    customer_id = current_user.stripe_customer_id or current_user.email

    url = await gateway.create_portal_session(
        customer_id,
        req.return_url or os.getenv("PAYMENT_RETURN_URL", "http://localhost:3001/#/billing"),
    )
    return BillingPortalResponse(url=url)


@app.post("/billing/webhook/{provider}")
async def payment_webhook(
    provider: str,
    request: Request,
    db=Depends(get_db)
):
    """Handle incoming payment webhooks from providers"""
    gateway = gateway_factory.get_gateway(provider)
    payload = await request.body()
    signature = (
        request.headers.get("stripe-signature")
        or request.headers.get("X-CC-Webhook-Signature")
        or request.headers.get("Paypal-Transmission-Id")
        or ""
    )

    event = WebhookEvent(
        type=request.headers.get("X-Event-Type", "unknown"),
        provider=provider,
        raw_event=payload,
        data={},
    )
    result = await gateway.handle_webhook(event)
    process_webhook_result(db, result, provider)

    return {"status": "ok", "event": result}


@app.get("/billing/subscriptions", response_model=list[SubscriptionResponse])
async def list_subscriptions(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """List subscriptions for current user"""
    subs = db.query(Subscription).filter(
        Subscription.user_id == current_user.id
    ).order_by(Subscription.created_at.desc()).all()
    return [
        SubscriptionResponse(
            id=s.id,
            provider=s.provider,
            status=s.status,
            plan_id=s.plan_id,
            current_period_start=s.current_period_start,
            current_period_end=s.current_period_end,
            cancel_at_period_end=s.cancel_at_period_end,
            created_at=s.created_at,
        )
        for s in subs
    ]


@app.post("/billing/subscriptions/{sub_id}/cancel")
async def cancel_subscription_endpoint(
    sub_id: str,
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Cancel a subscription"""
    sub = db.query(Subscription).filter(
        Subscription.id == sub_id,
        Subscription.user_id == current_user.id
    ).first()
    if not sub:
        raise HTTPException(status_code=404, detail="Subscription not found")

    gateway = gateway_factory.get_gateway(sub.provider)
    result = await gateway.cancel_subscription(
        sub.provider_subscription_id, at_period_end=True
    )

    sub.status = result.status
    sub.cancel_at_period_end = result.cancel_at_period_end
    sub.updated_at = datetime.utcnow()
    db.commit()

    return {"message": "Subscription canceled", "status": sub.status}


@app.get("/billing/invoices", response_model=list[InvoiceResponse])
async def list_invoices(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """List invoices for current user"""
    invoices = db.query(Invoice).filter(
        Invoice.user_id == current_user.id
    ).order_by(Invoice.created_at.desc()).all()
    return [
        InvoiceResponse(
            id=inv.id,
            month=inv.month,
            amount_due=inv.amount_due,
            amount_paid=inv.amount_paid,
            currency=inv.currency,
            status=inv.status,
            due_date=inv.due_date,
            paid_at=inv.paid_at,
            created_at=inv.created_at,
        )
        for inv in invoices
    ]


@app.get("/billing/payment-methods", response_model=list[PaymentMethodResponse])
async def list_payment_methods_endpoint(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """List saved payment methods for current user"""
    methods = db.query(PaymentMethod).filter(
        PaymentMethod.user_id == current_user.id
    ).order_by(PaymentMethod.is_default.desc(), PaymentMethod.created_at.desc()).all()
    return [
        PaymentMethodResponse(
            id=m.id,
            provider=m.provider,
            type=m.type,
            last4=m.last4,
            is_default=m.is_default,
            created_at=m.created_at,
        )
        for m in methods
    ]


def process_webhook_result(db, result: dict, provider: str) -> None:
    """Process a webhook event result and update database records"""
    event_type = result.get("type", "")
    data = result.get("data", {})

    if event_type == "checkout.session.completed" or event_type == "charge:confirmed":
        session_id = data.get("session_id", "") or data.get("charge_id", "")
        if session_id:
            tx = db.query(PaymentTransaction).filter(
                PaymentTransaction.provider_transaction_id == session_id
            ).first()
            if tx:
                tx.status = "succeeded"
                if tx.invoice:
                    tx.invoice.status = "paid"
                    tx.invoice.paid_at = datetime.utcnow()
                    tx.invoice.amount_paid = tx.amount
                db.commit()

    elif event_type == "invoice.paid":
        subscription_id = data.get("subscription_id", "")
        if subscription_id:
            sub = db.query(Subscription).filter(
                Subscription.provider_subscription_id == subscription_id
            ).first()
            if sub:
                inv = Invoice(
                    user_id=sub.user_id,
                    subscription_id=sub.id,
                    month=datetime.utcnow().strftime("%Y-%m"),
                    amount_due=data.get("amount_paid", 0) / 100,
                    amount_paid=data.get("amount_paid", 0) / 100,
                    currency=data.get("currency", "usd"),
                    status="paid",
                    paid_at=datetime.utcnow(),
                )
                db.add(inv)
                db.commit()

    elif event_type == "invoice.payment_failed":
        subscription_id = data.get("subscription_id", "")
        if subscription_id:
            sub = db.query(Subscription).filter(
                Subscription.provider_subscription_id == subscription_id
            ).first()
            if sub:
                sub.status = "past_due"
                db.commit()

    elif event_type in ("customer.subscription.deleted", "BILLING.SUBSCRIPTION.CANCELLED"):
        subscription_id = data.get("subscription_id", "")
        if subscription_id:
            sub = db.query(Subscription).filter(
                Subscription.provider_subscription_id == subscription_id
            ).first()
            if sub:
                sub.status = "canceled"
                db.commit()


# ========== Proxy Requests ==========

@app.api_route("/v1/{path:path}", methods=["GET", "POST", "PUT", "DELETE"])
@limiter.limit("60/minute")
async def proxy_to_litellm(
    request: Request,
    path: str,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db=Depends(get_db)
):
    """Proxy requests to LiteLLM with API key validation and usage tracking"""
    import json
    import time

    # Validate API key
    api_key = credentials.credentials
    key_manager = APIKeyManager(db)
    billing_manager = BillingManager(db)

    if not key_manager.validate_key(api_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )

    # Get user ID from API key
    user_id = key_manager.get_key_owner(api_key)
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )

    # Update last used timestamp
    key_manager.update_last_used(api_key)

    # Parse request body for model info
    body = await request.body()
    model_name = None
    request_type = path
    is_streaming = False

    if body:
        try:
            body_json = json.loads(body)
            model_name = body_json.get("model", "unknown")
            is_streaming = body_json.get("stream", False)
            if "chat" in path:
                request_type = "chat_completion"
            elif "embeddings" in path:
                request_type = "embeddings"
            elif "completions" in path:
                request_type = "completion"
        except:
            pass

    # Forward request to LiteLLM
    start_time = time.time()
    async with httpx.AsyncClient() as client:
        try:
            # Create clean headers - don't forward client's auth header
            headers = {
                "Authorization": f"Bearer {LITELLM_MASTER_KEY}",
                "Content-Type": "application/json",
            }

            # Handle streaming requests differently
            if is_streaming:
                from fastapi.responses import StreamingResponse

                async def stream_generator():
                    async with httpx.AsyncClient() as stream_client:
                        async with stream_client.stream(
                            method=request.method,
                            url=f"{LITELLM_PROXY_URL}/v1/{path}",
                            headers=headers,
                            content=body,
                            timeout=120.0
                        ) as stream_response:
                            async for chunk in stream_response.aiter_raw():
                                yield chunk

                # Start streaming response immediately
                return StreamingResponse(
                    stream_generator(),
                    media_type="text/event-stream",
                    headers={
                        "Cache-Control": "no-cache",
                        "Connection": "keep-alive",
                    }
                )

            response = await client.request(
                method=request.method,
                url=f"{LITELLM_PROXY_URL}/v1/{path}",
                headers=headers,
                content=body,
                timeout=120.0
            )

            latency_ms = int((time.time() - start_time) * 1000)

            # Parse response data safely
            response_data = {}
            if response.content:
                try:
                    response_data = response.json()
                except json.JSONDecodeError as e:
                    print(f"Warning: Failed to parse JSON response from LiteLLM: {e}")
                    print(f"Response status: {response.status_code}")
                    print(f"Response headers: {dict(response.headers)}")
                    print(f"Response content preview: {response.text[:1000]}")
                    # Return the raw response if it's not JSON
                    return JSONResponse(
                        content={
                            "detail": "Invalid response from upstream",
                            "status_code": response.status_code,
                            "content_preview": response.text[:500]
                        },
                        status_code=502
                    )

            # Record usage for successful chat/completion requests
            if response.status_code == 200 and request_type in ["chat_completion", "completion"]:
                usage = response_data.get("usage", {})
                prompt_tokens = usage.get("prompt_tokens", 0)
                completion_tokens = usage.get("completion_tokens", 0)
                response_model = response_data.get("model", model_name or "unknown")
                request_id = response_data.get("id")

                try:
                    billing_manager.record_usage(
                        user_id=user_id,
                        api_key_id=None,  # Could look up key_id if needed
                        model=response_model,
                        request_type=request_type,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        latency_ms=latency_ms,
                        status_code=response.status_code,
                        request_id=request_id
                    )
                except Exception as e:
                    print(f"Warning: Failed to record usage: {e}")

            return JSONResponse(
                content=response_data,
                status_code=response.status_code,
                headers=dict(response.headers)
            )
        except httpx.TimeoutException:
            raise HTTPException(
                status_code=504,
                detail="Request to LLM service timed out"
            )
        except Exception as e:
            raise HTTPException(
                status_code=502,
                detail=f"Error proxying request: {str(e)}"
            )


# ========== Admin Endpoints ==========

@app.get("/admin/users")
async def list_users(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """List all users (admin only)"""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    user_manager = UserManager(db)
    users = user_manager.get_all()
    
    return [
        {
            "id": u.id,
            "email": u.email,
            "name": u.name,
            "is_active": u.is_active,
            "is_admin": u.is_admin,
            "created_at": u.created_at.isoformat() if u.created_at else None
        }
        for u in users
    ]


@app.get("/admin/stats")
async def get_admin_stats(
    current_user=Depends(get_current_user),
    db=Depends(get_db)
):
    """Get system-wide statistics (admin only)"""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    billing_manager = BillingManager(db)
    user_manager = UserManager(db)
    key_manager = APIKeyManager(db)
    
    return {
        "total_users": user_manager.count(),
        "total_api_keys": key_manager.count(),
        "active_api_keys": key_manager.count_active(),
        "total_requests_24h": billing_manager.get_total_requests(hours=24),
        "estimated_cost_24h": billing_manager.get_total_cost(hours=24),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
