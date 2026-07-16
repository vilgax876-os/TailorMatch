"""Payment routes — Stripe checkout, subscription management, webhooks."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.routes.auth import get_current_user
from app.services.payment_service import (
    TIERS,
    cancel_subscription,
    check_usage_limit,
    create_checkout_session,
    create_payment_intent,
    get_subscription,
    handle_webhook,
    process_subscription_event,
)

router = APIRouter(prefix="/api/payments", tags=["payments"])


class CheckoutRequest(BaseModel):
    price_id: str
    success_url: str
    cancel_url: str


class CheckoutResponse(BaseModel):
    session_id: str
    url: str


class PaymentIntentRequest(BaseModel):
    amount_cents: int


class PaymentIntentResponse(BaseModel):
    client_secret: str
    intent_id: str


class SubscriptionResponse(BaseModel):
    tier: str
    status: str
    subscription_id: str | None = None
    current_period_end: str | None = None
    cancel_at_period_end: bool = False


class UsageResponse(BaseModel):
    allowed: bool
    usage: int = 0
    tier: str = "free"
    limit: int | None = None
    reason: str | None = None


@router.get("/plans")
async def list_plans():
    """List available subscription plans with pricing."""
    return {
        "plans": [
            {
                "id": "free",
                "name": TIERS["free"]["name"],
                "price": TIERS["free"]["price"],
                "price_id": "",
                "applications_per_month": TIERS["free"]["applications_per_month"],
                "features": ["1 application/month", "Basic resume parsing", "Email support"],
            },
            {
                "id": "professional",
                "name": TIERS["professional"]["name"],
                "price": TIERS["professional"]["price"],
                "price_id": TIERS["professional"]["price_id"],
                "applications_per_month": "Unlimited (pay-per-use)",
                "features": ["Pay $19 per application", "AI resume tailoring", "Cover letter generation", "ATS keyword optimization", "Priority support"],
            },
            {
                "id": "enterprise",
                "name": TIERS["enterprise"]["name"],
                "price": TIERS["enterprise"]["price"],
                "price_id": TIERS["enterprise"]["price_id"],
                "applications_per_month": TIERS["enterprise"]["applications_per_month"],
                "features": ["100 applications/month", "Bulk candidate scoring", "ATS integration", "API access", "Dedicated support", "Custom integrations"],
            },
        ]
    }


@router.post("/create-checkout", response_model=CheckoutResponse)
async def create_checkout(
    request: CheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a Stripe checkout session for subscription purchase."""
    try:
        result = await create_checkout_session(
            user_id=current_user.id,
            price_id=request.price_id,
            success_url=request.success_url,
            cancel_url=request.cancel_url,
            db=db,
        )
        return CheckoutResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to create checkout session: {e}",
        )


@router.post("/create-payment-intent", response_model=PaymentIntentResponse)
async def create_intent(
    request: PaymentIntentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a payment intent for pay-per-use (Professional tier)."""
    try:
        result = await create_payment_intent(
            user_id=current_user.id,
            amount_cents=request.amount_cents,
            db=db,
        )
        return PaymentIntentResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/subscription", response_model=SubscriptionResponse)
async def get_user_subscription(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get the current user's subscription details."""
    try:
        result = await get_subscription(current_user.id, db)
        return SubscriptionResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/cancel")
async def cancel_user_subscription(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancel the current user's subscription (cancels at period end)."""
    try:
        result = await cancel_subscription(current_user.id, db)
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/usage", response_model=UsageResponse)
async def get_usage(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Check usage limits and remaining credits for the current user."""
    result = check_usage_limit(current_user.id, db)
    return UsageResponse(**result)


@router.post("/webhook")
async def stripe_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    """Handle incoming Stripe webhook events."""
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    try:
        event_data = await handle_webhook(payload, sig_header)
        result = await process_subscription_event(event_data, db)
        return result
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))