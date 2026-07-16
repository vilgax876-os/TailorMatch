"""Stripe payment integration service.

Handles checkout sessions, subscription management, webhooks, and usage tracking.
Uses Stripe's API for payment processing.
"""

import json
import os
from datetime import datetime
from typing import Optional

import stripe
from sqlalchemy.orm import Session

from app.config import settings
from app.models.user import User

# Configure Stripe
stripe.api_key = settings.stripe_secret_key or os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = settings.stripe_webhook_secret or os.environ.get("STRIPE_WEBHOOK_SECRET", "")

# Product/price IDs (set these in .env after creating products in Stripe dashboard)
STARTER_PRICE_ID = settings.starter_price_id or os.environ.get("STARTER_PRICE_ID", "")
PROFESSIONAL_PRICE_ID = settings.professional_price_id or os.environ.get("PROFESSIONAL_PRICE_ID", "")
ENTERPRISE_PRICE_ID = settings.enterprise_price_id or os.environ.get("ENTERPRISE_PRICE_ID", "")

# Pricing tiers
TIERS = {
    "free": {"name": "Starter", "price": 0, "price_id": "", "applications_per_month": 1},
    "professional": {"name": "Professional", "price": 19, "price_id": PROFESSIONAL_PRICE_ID, "applications_per_month": None},  # pay-per-use
    "enterprise": {"name": "Enterprise", "price": 1999, "price_id": ENTERPRISE_PRICE_ID, "applications_per_month": 100},
}


async def create_checkout_session(
    user_id: str,
    price_id: str,
    success_url: str,
    cancel_url: str,
    db: Session,
) -> dict:
    """Create a Stripe Checkout Session for subscription purchase.

    Args:
        user_id: The user's ID
        price_id: Stripe price ID for the subscription
        success_url: URL to redirect on successful payment
        cancel_url: URL to redirect on cancellation
        db: Database session

    Returns:
        Dict with checkout session URL and session ID
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ValueError("User not found")

    # Create or retrieve Stripe customer
    customer_id = user.stripe_customer_id
    if not customer_id:
        customer = stripe.Customer.create(
            email=user.email,
            name=user.full_name or user.email,
            metadata={"user_id": user.id},
        )
        customer_id = customer.id
        user.stripe_customer_id = customer_id
        db.commit()

    # Create checkout session
    session = stripe.checkout.Session.create(
        customer=customer_id,
        mode="subscription",
        line_items=[{"price": price_id, "quantity": 1}],
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={"user_id": user.id},
    )

    return {
        "session_id": session.id,
        "url": session.url,
    }


async def create_payment_intent(user_id: str, amount_cents: int, db: Session) -> dict:
    """Create a payment intent for one-time payments (Professional pay-per-use).

    Args:
        user_id: The user's ID
        amount_cents: Amount in cents (e.g., 1900 = $19.00)
        db: Database session

    Returns:
        Dict with client secret for frontend to confirm payment
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ValueError("User not found")

    customer_id = user.stripe_customer_id
    if not customer_id:
        customer = stripe.Customer.create(
            email=user.email,
            name=user.full_name or user.email,
            metadata={"user_id": user.id},
        )
        customer_id = customer.id
        user.stripe_customer_id = customer_id
        db.commit()

    intent = stripe.PaymentIntent.create(
        customer=customer_id,
        amount=amount_cents,
        currency="usd",
        metadata={"user_id": user.id, "type": "pay_per_use"},
    )

    return {"client_secret": intent.client_secret, "intent_id": intent.id}


async def cancel_subscription(user_id: str, db: Session) -> dict:
    """Cancel a user's active subscription."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ValueError("User not found")

    if not user.stripe_subscription_id:
        raise ValueError("No active subscription found")

    try:
        # Cancel at period end
        subscription = stripe.Subscription.modify(
            user.stripe_subscription_id,
            cancel_at_period_end=True,
        )
        user.subscription_status = "canceling"
        db.commit()

        return {
            "subscription_id": subscription.id,
            "status": subscription.status,
            "cancel_at_period_end": subscription.cancel_at_period_end,
            "current_period_end": datetime.fromtimestamp(subscription.current_period_end).isoformat(),
        }
    except stripe.StripeError as e:
        raise ValueError(f"Failed to cancel subscription: {e}")


async def get_subscription(user_id: str, db: Session) -> Optional[dict]:
    """Get the current subscription details for a user."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise ValueError("User not found")

    if not user.stripe_subscription_id:
        return {
            "tier": user.subscription_tier or "free",
            "status": "active" if user.subscription_tier != "free" else "inactive",
            "subscription_id": None,
            "current_period_end": None,
            "cancel_at_period_end": False,
        }

    try:
        subscription = stripe.Subscription.retrieve(user.stripe_subscription_id)
        return {
            "tier": user.subscription_tier,
            "status": subscription.status,
            "subscription_id": subscription.id,
            "current_period_end": datetime.fromtimestamp(subscription.current_period_end).isoformat(),
            "cancel_at_period_end": subscription.cancel_at_period_end,
            "items": [
                {
                    "price_id": item.price.id,
                    "product_id": item.price.product,
                    "quantity": item.quantity,
                }
                for item in subscription.items.data
            ],
        }
    except stripe.StripeError:
        return {
            "tier": user.subscription_tier or "free",
            "status": "error",
            "subscription_id": user.stripe_subscription_id,
            "current_period_end": None,
            "cancel_at_period_end": False,
        }


async def handle_webhook(payload: bytes, sig_header: str) -> dict:
    """Handle Stripe webhook events.

    Processes subscription lifecycle events:
    - checkout.session.completed
    - customer.subscription.created
    - customer.subscription.updated
    - customer.subscription.deleted
    - invoice.payment_succeeded
    - invoice.payment_failed

    Returns:
        Dict with event type and status
    """
    if not STRIPE_WEBHOOK_SECRET:
        # In development, we can skip verification
        event = json.loads(payload)
    else:
        try:
            event = stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)
        except stripe.error.SignatureVerificationError as e:
            raise ValueError(f"Webhook signature verification failed: {e}")

    event_type = event["type"]
    data = event["data"]["object"]

    # We need a DB session — this function is called from the route which provides it
    return {"event_type": event_type, "data": data, "processed": True}


async def process_subscription_event(event_data: dict, db: Session) -> dict:
    """Process a subscription event and update the user's subscription in the database."""
    event_type = event_data["event_type"]
    data = event_data["data"]

    # Extract user_id from metadata
    user_id = data.get("metadata", {}).get("user_id")
    if not user_id and event_type == "checkout.session.completed":
        user_id = data.get("client_reference_id") or data.get("metadata", {}).get("user_id")

    if not user_id:
        return {"status": "skipped", "reason": "no user_id in metadata"}

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return {"status": "skipped", "reason": "user not found"}

    if event_type == "checkout.session.completed":
        # Get the subscription ID from the session
        subscription_id = data.get("subscription")
        if subscription_id:
            user.stripe_subscription_id = subscription_id
            user.subscription_status = "active"

            # Determine tier from the price
            try:
                subscription = stripe.Subscription.retrieve(subscription_id)
                for item in subscription.items.data:
                    price_id = item.price.id
                    if price_id == PROFESSIONAL_PRICE_ID:
                        user.subscription_tier = "professional"
                    elif price_id == ENTERPRISE_PRICE_ID:
                        user.subscription_tier = "enterprise"
            except Exception:
                pass

            db.commit()

    elif event_type == "customer.subscription.created":
        user.stripe_subscription_id = data.get("id")
        user.subscription_status = data.get("status", "active")
        db.commit()

    elif event_type == "customer.subscription.updated":
        user.subscription_status = data.get("status", "active")
        if data.get("cancel_at_period_end"):
            user.subscription_status = "canceling"
        db.commit()

    elif event_type == "customer.subscription.deleted":
        user.subscription_tier = "free"
        user.subscription_status = "canceled"
        user.stripe_subscription_id = None
        db.commit()

    elif event_type == "invoice.payment_succeeded":
        # Reset usage if it's a new billing period
        pass  # Usage tracking handled separately

    return {"status": "processed", "event_type": event_type, "user_id": user_id}


# Usage tracking (stored in user's metadata/credits field)
def get_usage_count(user_id: str, db: Session) -> int:
    """Get the number of tailoring jobs done by a user in the current period."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.credits_remaining:
        return 0
    try:
        credits = json.loads(user.credits_remaining)
        return credits.get("applications_used", 0)
    except (json.JSONDecodeError, TypeError):
        return 0


def increment_usage(user_id: str, db: Session) -> int:
    """Increment the usage count for a user."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return 0

    try:
        credits = json.loads(user.credits_remaining) if user.credits_remaining else {}
    except (json.JSONDecodeError, TypeError):
        credits = {}

    current = credits.get("applications_used", 0)
    credits["applications_used"] = current + 1
    user.credits_remaining = json.dumps(credits)
    db.commit()
    return current + 1


def check_usage_limit(user_id: str, db: Session) -> dict:
    """Check if a user can perform a tailoring action based on their plan."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return {"allowed": False, "reason": "User not found"}

    tier = user.subscription_tier or "free"
    tier_config = TIERS.get(tier, TIERS["free"])
    usage = get_usage_count(user_id, db)

    if tier == "free" and usage >= tier_config["applications_per_month"]:
        return {"allowed": False, "reason": "Free tier limit reached", "limit": tier_config["applications_per_month"]}

    if tier == "enterprise" and usage >= tier_config["applications_per_month"]:
        return {"allowed": False, "reason": "Monthly limit reached", "limit": tier_config["applications_per_month"]}

    # Professional (pay-per-use) has no hard limit, just needs payment
    return {"allowed": True, "usage": usage, "tier": tier}