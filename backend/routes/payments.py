"""Payment endpoints — Stripe Checkout, PayPal Smart Buttons, deposit refunds.

Server.py wires this up by calling `configure(...)` with the shared DB handle,
Stripe key and notification callback, then `include_router(router)`.
"""
from typing import Optional, Dict, Any
import logging
import asyncio
import os

from fastapi import APIRouter, HTTPException, Request, BackgroundTasks
from pydantic import BaseModel

import httpx
import stripe  # official SDK — used for webhook signature verification

from fastapi import Depends, Header
from typing import List

from emergentintegrations.payments.stripe.checkout import (
    StripeCheckout, CheckoutSessionRequest,
)

import paypal_client
import card_hold as _card_hold


# -- shared state, populated by server.py via configure() -------------------
_db = None
_stripe_api_key: str = ""
_notify = None
_now_iso = None
_clean = None
_require_admin = None


def configure(db, stripe_api_key: str, notify_fn, now_iso_fn, clean_fn, require_admin=None):
    """Called once at app startup so this module gets a handle to shared state."""
    global _db, _stripe_api_key, _notify, _now_iso, _clean, _require_admin
    _db = db
    _stripe_api_key = stripe_api_key
    _notify = notify_fn
    _now_iso = now_iso_fn
    _clean = clean_fn
    _require_admin = require_admin


def _key() -> str:
    """Admin Secrets panel (DB) value wins, then env, then startup default."""
    import secrets_store  # noqa: PLC0415
    return (secrets_store.get_secret("STRIPE_API_KEY", "") or _stripe_api_key or "").strip()


async def _admin_dep(request: Request, authorization: Optional[str] = Header(None),
                     x_csrf_token: Optional[str] = Header(None, alias="X-CSRF-Token")):
    return await _require_admin(request, authorization, x_csrf_token)


router = APIRouter()


# -- request models -----------------------------------------------------------
class CheckoutRequest(BaseModel):
    booking_id: str
    origin_url: str


class PayPalCreateOrderRequest(BaseModel):
    booking_id: str
    origin_url: Optional[str] = None


# -- Stripe Checkout ----------------------------------------------------------
@router.post("/payments/checkout")
async def create_checkout(req: CheckoutRequest, request: Request):
    booking = await _db.bookings.find_one({"id": req.booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if not _key():
        logging.error("Stripe checkout blocked: STRIPE_API_KEY is not configured")
        raise HTTPException(503, "Card payments are not set up yet. Please contact us on WhatsApp +1 (242) 432-2587 or pay by Zelle.")

    host_url = str(request.base_url)
    webhook_url = f"{host_url.rstrip('/')}/api/webhook/stripe"
    stripe_checkout = StripeCheckout(api_key=_key(), webhook_url=webhook_url)

    success_url = f"{req.origin_url}/payment/success?session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{req.origin_url}/payment/cancel?booking_id={booking['id']}"

    amount = float(booking.get("total") or booking.get("total_price") or 0)
    # Deposit-first (group / quote deposit) bookings: charge the deposit now, the balance later.
    if booking.get("is_group_booking") and float(booking.get("balance_due") or 0) > 0:
        amount = round(amount - float(booking["balance_due"]), 2)
    # Rentals: authorise (hold) the card now, charge after the trip. Needs a real Stripe key.
    if (booking.get("service_type") or "").lower() == "rental" and _real_key():
        try:
            s = await _card_hold.create_hold_checkout(_key(), booking, int(round(amount * 100)), success_url, cancel_url)
        except Exception as e:  # noqa: BLE001
            logging.warning("rental hold checkout failed for %s: %s", booking["id"], e)
            raise HTTPException(502, "Card checkout is temporarily unavailable. Please try again in a minute.") from e
        await _db.payment_transactions.insert_one({
            "session_id": s["id"], "booking_id": booking["id"], "amount": amount, "currency": "usd",
            "status": "initiated", "payment_status": "pending", "pay_mode": "hold",
            "created_at": _now_iso(), "updated_at": _now_iso(),
        })
        return {"checkout_url": s.get("url"), "session_id": s["id"], "hold": True}

    checkout_req = CheckoutSessionRequest(
        amount=amount,
        currency="usd",
        success_url=success_url,
        cancel_url=cancel_url,
        metadata={"booking_id": booking["id"], "customer_email": booking["customer_email"]},
    )
    try:
        session = await stripe_checkout.create_checkout_session(checkout_req)
    except Exception as e:  # noqa: BLE001
        logging.warning("stripe checkout create failed for %s: %s", booking["id"], e)
        await _db.payment_transactions.insert_one({
            "session_id": None,
            "booking_id": booking["id"],
            "amount": float(booking.get("total") or booking.get("total_price") or 0),
            "currency": "usd",
            "status": "error",
            "payment_status": "failed",
            "failure_reason": "checkout_error",
            "created_at": _now_iso(),
            "updated_at": _now_iso(),
        })
        from routes.payment_digest import send_payment_retry  # noqa: PLC0415
        await send_payment_retry(booking["id"], reason="checkout_error")
        raise HTTPException(502, "Card checkout is temporarily unavailable. We've emailed you a link to retry.") from e

    await _db.payment_transactions.insert_one({
        "session_id": session.session_id,
        "booking_id": booking["id"],
        "amount": amount,
        "currency": "usd",
        "status": "initiated",
        "payment_status": "pending",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    })
    return {"checkout_url": session.url, "session_id": session.session_id}


async def _fire_paid_in_full(booking_id: str, *, deposit_paid: float, balance_paid: float) -> None:
    """Fire the branded 'paid in full' receipt email+SMS exactly once per
    booking. Idempotent via `paid_in_full_emailed_at` — safe to call from
    both the balance-payment path and the full-pay upfront path."""
    res = await _db.bookings.update_one(
        {"id": booking_id, "paid_in_full_emailed_at": {"$exists": False}},
        {"$set": {"paid_in_full_emailed_at": _now_iso()}},
    )
    if not res.modified_count:
        return  # already fired for this booking
    booking = await _db.bookings.find_one({"id": booking_id})
    if not booking:
        return
    try:
        from notifications import notify_paid_in_full  # noqa: PLC0415
        from routes.secondary_contacts import get_consented_cc_emails  # noqa: PLC0415
        prefs = await _db.site_config.find_one({"_id": "main"}) or {}
        cc_emails = await get_consented_cc_emails(booking_id)
        pays = await _db.payment_transactions.find({"booking_id": booking_id}, {"_id": 0}).sort("created_at", 1).to_list(50)
        report = notify_paid_in_full(
            _clean(dict(booking)),
            deposit_paid=deposit_paid, balance_paid=balance_paid, prefs=prefs,
            cc_emails=cc_emails, payments=pays,
        )
        await _db.bookings.update_one(
            {"id": booking_id},
            {"$set": {"paid_in_full_notification": report}},
        )
    except Exception as e:  # noqa: BLE001
        logging.warning("paid-in-full notify err: %s", e)


async def _mark_paid(session_id: str, booking_id: Optional[str]):
    await _db.payment_transactions.update_one(
        {"session_id": session_id, "payment_status": {"$ne": "paid"}},
        {"$set": {"status": "completed", "payment_status": "paid", "updated_at": _now_iso()}},
    )
    # Rental extension short-circuit: apply the extension against the parent
    # booking and STOP. We don't want to trip the normal "booking confirmed"
    # notification pipeline for the parent — the parent was already paid.
    try:
        from server import apply_rental_extension_if_paid  # noqa: PLC0415
        applied = await apply_rental_extension_if_paid(session_id)
        if applied:
            return
    except Exception as e:  # noqa: BLE001
        logging.warning("rental extension apply err: %s", e)

    if not booking_id:
        return
    try:
        from routes.dayof_reminders import credit_parent_for_request  # noqa: PLC0415
        await credit_parent_for_request(booking_id)
    except Exception as e:  # noqa: BLE001
        logging.warning("payment request credit err: %s", e)
    try:
        from routes.dayof_reminders import thank_pay_link_recipients  # noqa: PLC0415
        await thank_pay_link_recipients(booking_id)
    except Exception as e:  # noqa: BLE001
        logging.warning("pay-link thank-you err: %s", e)

    # Resolve the originating transaction to detect balance-payment flow.
    # `pay_mode=="balance"` means this charge was created by the
    # `/pay-balance` endpoint for the outstanding `balance_due` on a
    # deposit-first group booking — handle it SEPARATELY from a normal
    # first-payment so we don't short-circuit on `payment_status==paid`.
    tx = await _db.payment_transactions.find_one({"session_id": session_id}) or {}
    pay_mode = (tx.get("pay_mode") or "").lower()
    provider = tx.get("provider", "stripe")

    if pay_mode == "balance":
        # Close the deposit → balance → confirmation loop. Clear the
        # outstanding balance and fire the paid-in-full receipt.
        existing = await _db.bookings.find_one({"id": booking_id}) or {}
        bal = round(float(existing.get("balance_due") or tx.get("amount") or 0.0), 2)
        deposit = round(float(existing.get("deposit_amount") or (float(existing.get("total") or 0.0) - bal)), 2)
        await _db.bookings.update_one(
            {"id": booking_id},
            {"$set": {
                "balance_due": 0.0,
                "balance_status": "paid",
                "balance_paid_at": _now_iso(),
                "payment_status": "paid",
                "status": "confirmed",
                "updated_at": _now_iso(),
            }},
        )
        try:
            from notifications import notify_owner_payment_received  # noqa: PLC0415
            notify_owner_payment_received(_clean(dict(existing)), provider=provider)
        except Exception as e:  # noqa: BLE001
            logging.warning("owner balance-paid alert err: %s", e)
        await _fire_paid_in_full(booking_id, deposit_paid=deposit, balance_paid=bal)
        return
    res = await _db.bookings.update_one(
        {"id": booking_id, "payment_status": {"$ne": "paid"}},
        {"$set": {"payment_status": "paid", "status": "confirmed", "payment_method": provider or "stripe", "updated_at": _now_iso()}},
    )
    if res.modified_count:
        booking = await _db.bookings.find_one({"id": booking_id})
        # Hook the referral conversion — no-op if the referee has no
        # referred_by or already had a paid booking. Silent fail is safe.
        try:
            from server import _apply_referral_conversion_if_paid  # noqa: PLC0415
            await _apply_referral_conversion_if_paid(booking_id)
        except Exception as e:  # noqa: BLE001
            logging.warning("referral conversion err: %s", e)
        try:
            prefs = await _db.site_config.find_one({"_id": "main"}) or {}
            report = _notify(_clean(dict(booking)), prefs)
            await _db.bookings.update_one(
                {"id": booking_id},
                {"$set": {"notification_status": report, "notified_at": _now_iso()}},
            )
        except Exception as e:  # noqa: BLE001
            logging.warning("notify err: %s", e)
        if booking.get("is_gift"):
            try:
                from routes.growth import send_bundle_gift  # noqa: PLC0415
                await send_bundle_gift(booking)
            except Exception as e:  # noqa: BLE001
                logging.warning("bundle gift err: %s", e)
        # Owner SMS: "payment received" alert (independent of customer notify)
        try:
            from notifications import notify_owner_payment_received
            notify_owner_payment_received(_clean(dict(booking)), provider=provider)
        except Exception as e:  # noqa: BLE001
            logging.warning("owner payment alert err: %s", e)
        # Full-pay upfront: no balance_due pending → fire paid-in-full
        # receipt once alongside the standard confirmation. For deposit
        # flows (balance_due > 0), this is skipped and will only fire
        # when the balance payment lands.
        bal_remaining = round(float((booking or {}).get("balance_due") or 0.0), 2)
        if bal_remaining < 0.01:
            total_amt = round(float((booking or {}).get("total") or 0.0), 2)
            await _fire_paid_in_full(booking_id, deposit_paid=0.0, balance_paid=total_amt)


def _real_key() -> bool:
    return _key().lower() not in ("", "sk_test_emergent")


async def _sync_hold(session_id: str, booking_id: Optional[str]) -> str:
    """Rental hold session: when Stripe says the card is authorised, mark the booking held + confirmed."""
    s = await _card_hold.retrieve_session_with_intent(_key(), session_id)
    pi = s.get("payment_intent") or {}
    if not isinstance(pi, dict) or pi.get("status") != "requires_capture" or not booking_id:
        return "pending"
    card = ((pi.get("payment_method") or {}).get("card") or {}) if isinstance(pi.get("payment_method"), dict) else {}
    from datetime import datetime, timedelta, timezone  # noqa: PLC0415
    auth = {
        "status": "held", "payment_intent": pi["id"], "session_id": session_id,
        "amount": round(int(pi.get("amount_capturable") or pi.get("amount") or 0) / 100, 2),
        "card_brand": card.get("brand"), "card_last4": card.get("last4"),
        "authorized_at": _now_iso(),
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(),
    }
    await _db.payment_transactions.update_one({"session_id": session_id}, {"$set": {
        "status": "completed", "payment_status": "authorized", "updated_at": _now_iso()}})
    res = await _db.bookings.update_one(
        {"id": booking_id, "payment_status": {"$nin": ["paid", "authorized"]}},
        {"$set": {"payment_status": "authorized", "status": "confirmed", "card_auth": auth,
                  "stripe_session_id": session_id, "updated_at": _now_iso()}},
    )
    if res.modified_count:
        booking = await _db.bookings.find_one({"id": booking_id})
        try:
            prefs = await _db.site_config.find_one({"_id": "main"}) or {}
            report = _notify(_clean(dict(booking)), prefs)
            await _db.bookings.update_one({"id": booking_id}, {"$set": {"notification_status": report, "notified_at": _now_iso()}})
        except Exception as e:  # noqa: BLE001
            logging.warning("hold notify err: %s", e)
        try:
            from notifications import notify_owner_activity  # noqa: PLC0415
            notify_owner_activity("card_hold", f"Card held ${auth['amount']:.2f} for rental {booking_id} "
                                  f"({booking.get('customer_name', '')}). Charge it in admin within 7 days.")
        except Exception as e:  # noqa: BLE001
            logging.warning("hold owner alert err: %s", e)
    return "authorized"


@router.get("/payments/status/{session_id}")
async def payment_status(session_id: str, request: Request):
    record = await _db.payment_transactions.find_one({"session_id": session_id})
    if not record:
        raise HTTPException(404, "Transaction not found")

    if record.get("pay_mode") == "hold":
        if record.get("payment_status") != "authorized":
            try:
                await _sync_hold(session_id, record["booking_id"])
            except Exception as e:  # noqa: BLE001
                logging.warning("hold status err: %s", e)
            record = await _db.payment_transactions.find_one({"session_id": session_id})
        return {"session_id": session_id, "booking_id": record["booking_id"],
                "status": record["status"], "payment_status": record["payment_status"], "hold": True}

    if record.get("payment_status") != "paid":
        host_url = str(request.base_url)
        webhook_url = f"{host_url.rstrip('/')}/api/webhook/stripe"
        sc = StripeCheckout(api_key=_key(), webhook_url=webhook_url)
        try:
            status = await sc.get_checkout_status(session_id)
            if status.payment_status == "paid" or status.status == "complete":
                await _mark_paid(session_id, record["booking_id"])
                record = await _db.payment_transactions.find_one({"session_id": session_id})
            elif status.status == "expired":
                from routes.payment_digest import send_payment_retry  # noqa: PLC0415
                await send_payment_retry(record["booking_id"], session_id=session_id, reason="expired")
                record = await _db.payment_transactions.find_one({"session_id": session_id})
        except Exception as e:  # noqa: BLE001
            logging.warning("stripe status err: %s", e)

    return {
        "session_id": record["session_id"],
        "booking_id": record["booking_id"],
        "status": record["status"],
        "payment_status": record["payment_status"],
    }


@router.post("/webhook/stripe")
async def stripe_webhook(request: Request):
    host_url = str(request.base_url)
    webhook_url = f"{host_url.rstrip('/')}/api/webhook/stripe"
    sc = StripeCheckout(api_key=_key(), webhook_url=webhook_url)
    body = await request.body()
    sig = request.headers.get("Stripe-Signature", "")
    try:
        result = await sc.handle_webhook(body, sig)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Webhook error: {e}") from e
    if result.payment_status == "paid":
        booking_id = (result.metadata or {}).get("booking_id")
        await _mark_paid(result.session_id, booking_id)
        # Gift-card activation on the legacy webhook path too.
        if ((result.metadata or {}).get("type") == "gift_card"):
            try:
                from server import _activate_gift_if_paid  # noqa: PLC0415
                await _activate_gift_if_paid(result.session_id)
            except Exception as e:  # noqa: BLE001
                logging.warning("gift activation (legacy) err: %s", e)
        if (result.metadata or {}).get("type") == "casino_extend":
            from routes.casino_wait import handle_stripe_paid  # noqa: PLC0415
            await handle_stripe_paid(result.session_id, result.metadata)
        if (result.metadata or {}).get("type") == "tip_topup":
            from routes.tip_topup import apply_tip_paid  # noqa: PLC0415
            await apply_tip_paid(result.session_id)
        if (result.metadata or {}).get("type") == "trip_plan":
            from routes.trip_plans import mark_plan_paid  # noqa: PLC0415
            await mark_plan_paid(result.session_id)
    return {"status": "ok"}


# ─── Official Stripe SDK webhook — recommended endpoint ───────────────
# Replaces the emergentintegrations handler above for new installs. Uses
# `stripe.Webhook.construct_event` against the RAW request body (the only
# way to validate `Stripe-Signature`) and returns 200 immediately — all
# provisioning work is pushed into `BackgroundTasks` so Stripe's 30 s
# timeout can never fail retries on a slow DB.
#
# Idempotency: we `insert_one` the event id into `stripe_webhook_events`
# first; a duplicate key means we've already handled it, so we early-200.
# This matches Stripe's "at-least-once" delivery guarantee.
async def _process_stripe_event(event: dict) -> None:
    """Background task: provision whatever the event implies.

    Keep this handler SHORT and SAFE — any raised exception is logged and
    swallowed so Stripe doesn't retry forever on a bad booking state.
    """
    etype = event.get("type", "")
    data = (event.get("data") or {}).get("object") or {}
    event_id = event.get("id", "")
    try:
        if etype == "checkout.session.completed":
            # Primary provisioning signal — subscription / booking / user.
            session_id = data.get("id")
            payment_status = (data.get("payment_status") or "").lower()
            metadata = data.get("metadata") or {}
            booking_id = metadata.get("booking_id")
            if metadata.get("purpose") == "rental_hold":
                await _sync_hold(session_id, booking_id)
            elif payment_status == "paid":
                await _mark_paid(session_id, booking_id)
                # Gift-card provisioning — activates the card + sends the
                # branded voucher PDF to the recipient (or schedules it).
                if (metadata.get("type") == "gift_card") and metadata.get("gift_code"):
                    try:
                        from server import _activate_gift_if_paid  # noqa: PLC0415
                        await _activate_gift_if_paid(session_id)
                    except Exception as e:  # noqa: BLE001
                        logging.warning("gift activation err: %s", e)
                if metadata.get("type") == "casino_extend":
                    from routes.casino_wait import handle_stripe_paid  # noqa: PLC0415
                    await handle_stripe_paid(session_id, metadata)
                if metadata.get("type") == "tip_topup":
                    from routes.tip_topup import apply_tip_paid  # noqa: PLC0415
                    await apply_tip_paid(session_id)
                if metadata.get("type") == "trip_plan":
                    from routes.trip_plans import mark_plan_paid  # noqa: PLC0415
                    await mark_plan_paid(session_id)
        elif etype in ("checkout.session.expired", "checkout.session.async_payment_failed"):
            from routes.payment_digest import send_payment_retry  # noqa: PLC0415
            reason = "expired" if etype.endswith("expired") else "failed"
            await send_payment_retry((data.get("metadata") or {}).get("booking_id"),
                                     session_id=data.get("id"), reason=reason)
        elif etype == "payment_intent.payment_failed":
            from routes.payment_digest import send_payment_retry  # noqa: PLC0415
            await send_payment_retry((data.get("metadata") or {}).get("booking_id"), reason="failed")
        elif etype == "payment_intent.succeeded":
            # Covers direct PaymentIntents (no Checkout — card-on-file charges).
            pi_id = data.get("id")
            booking_id = (data.get("metadata") or {}).get("booking_id")
            if booking_id:
                await _db.payment_transactions.update_one(
                    {"booking_id": booking_id, "stripe_payment_intent": pi_id},
                    {"$set": {"status": "paid", "payment_status": "paid",
                              "updated_at": _now_iso()}},
                )
                await _db.bookings.update_one(
                    {"id": booking_id},
                    {"$set": {"payment_status": "paid", "updated_at": _now_iso()}},
                )
        elif etype.startswith("charge.dispute."):
            await _handle_dispute(etype, data)
        elif etype == "charge.refunded":
            # Mirror Stripe-side refunds (eg. refunds issued directly in
            # the Stripe dashboard) back onto our booking + tx ledger.
            charge = data
            amt_refunded = float(charge.get("amount_refunded", 0) or 0) / 100.0
            refund_state = "refunded" if charge.get("refunded") else "partially_refunded"
            pi_id = charge.get("payment_intent")
            if pi_id:
                tx = await _db.payment_transactions.find_one({"stripe_payment_intent": pi_id})
                if tx:
                    await _db.payment_transactions.update_one(
                        {"_id": tx["_id"]},
                        {"$set": {"status": refund_state, "payment_status": refund_state,
                                  "refund_amount": amt_refunded,
                                  "updated_at": _now_iso()}},
                    )
                    await _db.bookings.update_one(
                        {"id": tx["booking_id"]},
                        {"$set": {"refunded_amount": amt_refunded,
                                  "refunded_at": _now_iso(),
                                  "payment_status": refund_state,
                                  "updated_at": _now_iso()}},
                    )
        # Any other event type — just acked and recorded. Add branches as
        # new provisioning rules come online.
    except Exception as e:  # noqa: BLE001
        logging.exception("stripe webhook handler failed for %s: %s", event_id, e)


@router.post("/webhooks/stripe")
async def stripe_webhook_v2(request: Request, background: BackgroundTasks):
    """Official-SDK Stripe webhook.

    - Reads the RAW request body via `await request.body()` BEFORE any
      JSON middleware would consume it — mandatory for signature check.
    - Verifies `Stripe-Signature` with the SDK's `construct_event` using
      `STRIPE_WEBHOOK_SECRET` from env.
    - Deduplicates on event id via Mongo unique index.
    - Returns `{"received": true}` 200 immediately; provisioning runs in
      a FastAPI BackgroundTask so Stripe's 30 s timeout is never hit.
    """
    import secrets_store  # noqa: PLC0415
    webhook_secret = (secrets_store.get_secret("STRIPE_WEBHOOK_SECRET", "") or "").strip()

    # Raw bytes — DO NOT decode-and-re-encode; signature is over the exact bytes.
    payload = await request.body()
    sig_header = request.headers.get("Stripe-Signature") or request.headers.get("stripe-signature") or ""

    if not webhook_secret:
        # No signing secret: trust only the copy of the event fetched back from Stripe with our API key.
        event = await _fetch_verified_event(payload)
        if not event:
            raise HTTPException(400, "Unverifiable event")
        return await _ack_event(event, background)

    try:
        event = stripe.Webhook.construct_event(payload, sig_header, webhook_secret)
    except ValueError as e:
        # Malformed payload (not JSON) — Stripe treats non-2xx as retry.
        logging.warning("stripe webhook bad payload: %s", e)
        raise HTTPException(400, "Invalid payload") from e
    except stripe.error.SignatureVerificationError as e:
        # Signature didn't match — reject so a bad actor can't poison state.
        logging.warning("stripe webhook signature mismatch: %s", e)
        raise HTTPException(400, "Invalid signature") from e
    return await _ack_event(event, background)


async def _fetch_verified_event(payload: bytes) -> Optional[dict]:
    import json  # noqa: PLC0415
    try:
        event_id = (json.loads(payload or b"{}") or {}).get("id") or ""
    except ValueError:
        return None
    if not event_id.startswith("evt_") or not _key():
        return None
    async with httpx.AsyncClient(timeout=15.0) as c:
        r = await c.get(f"https://api.stripe.com/v1/events/{event_id}", auth=(_key(), ""))
    if r.status_code != 200:
        logging.warning("stripe event verify failed %s: %s", event_id, r.status_code)
        return None
    return r.json()


async def _ack_event(event, background: BackgroundTasks):
    # Idempotent record — a unique index on event_id makes replays no-ops.
    try:
        await _db.stripe_webhook_events.insert_one({
            "event_id": event["id"],
            "type": event.get("type"),
            "received_at": _now_iso(),
        })
    except Exception as e:  # noqa: BLE001
        # Duplicate key means Stripe retried a payload we've already acked.
        if "duplicate key" in str(e).lower() or "E11000" in str(e):
            return {"received": True, "idempotent_replay": True}
        # Any other DB error — log but still fire the handler so we don't
        # miss a provisioning signal because of a transient Mongo blip.
        logging.warning("stripe webhook idempotency write failed: %s", e)

    # Return 200 BEFORE doing provisioning work — Stripe only wants a fast
    # ack; everything slow goes into the background task queue.
    background.add_task(_process_stripe_event, event)
    return {"received": True}


async def _handle_dispute(etype: str, d: dict) -> None:
    """Disputes: store on booking + urgent owner SMS/email with the evidence deadline."""
    import asyncio  # noqa: PLC0415
    from datetime import datetime, timezone  # noqa: PLC0415
    from zoneinfo import ZoneInfo  # noqa: PLC0415
    pi_id = d.get("payment_intent")
    tx = await _db.payment_transactions.find_one({"stripe_payment_intent": pi_id}) if pi_id else None
    booking_id = (tx or {}).get("booking_id") or (d.get("metadata") or {}).get("booking_id")
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0}) if booking_id else None
    amount = float(d.get("amount") or 0) / 100.0
    due_ts = (d.get("evidence_details") or {}).get("due_by")
    due = (datetime.fromtimestamp(due_ts, timezone.utc).astimezone(ZoneInfo("America/Nassau")).strftime("%a %b %-d %-I:%M %p")
           if due_ts else "see Stripe")
    status = d.get("status") or ""
    reason = (d.get("reason") or "general").replace("_", " ")
    record = {"dispute_id": d.get("id"), "amount": amount, "reason": reason, "status": status,
              "evidence_due": due, "event": etype, "at": _now_iso()}
    if b:
        await _db.bookings.update_one({"id": booking_id}, {"$set": {"dispute": record, "updated_at": _now_iso()}})
    guest = f"{(b or {}).get('customer_name') or 'Guest'} · booking {booking_id}" if booking_id else "unknown booking"
    link = f"https://dashboard.stripe.com/disputes/{d.get('id')}"
    if etype == "charge.dispute.created":
        sms = f"Rox ⚠ CARD DISPUTE ${amount:.2f} — {guest}. Reason: {reason}. Respond by {due}: {link}"
    elif etype == "charge.dispute.closed":
        sms = f"Rox: dispute on {guest} closed — {'WON' if status == 'won' else status.upper()} (${amount:.2f})."
    elif etype == "charge.dispute.funds_withdrawn":
        sms = f"Rox: Stripe withdrew ${amount:.2f} for the dispute on {guest}. Respond by {due}: {link}"
    else:
        return
    from notifications import send_owner_sms, send_email  # noqa: PLC0415
    await asyncio.to_thread(send_owner_sms, sms, "payment_dispute", True)
    from routes.payment_digest import _admin_emails  # noqa: PLC0415
    for e in _admin_emails():
        await asyncio.to_thread(send_email, e, f"Card dispute — {booking_id or d.get('id')}",
                                f"<p>{sms}</p><p><a href='{link}'>Open in Stripe</a></p>", sms, category="admin")


# -- Reconciler: catch paid sessions the webhook missed ---------------------
RECONCILE_SECONDS = 600


async def reconcile_pending_sessions() -> int:
    """Ask Stripe about every pending checkout from the last 48h; mark paid / send retry."""
    key = _key()
    if not key or key == "sk_test_emergent":
        return 0
    from datetime import datetime, timezone, timedelta  # noqa: PLC0415
    since = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    fixed = 0
    cur = _db.payment_transactions.find({
        "payment_status": {"$nin": ["paid", "failed", "refunded", "partially_refunded"]},
        "session_id": {"$regex": "^cs_"}, "created_at": {"$gte": since},
    })
    async with httpx.AsyncClient(timeout=20.0) as c:
        async for tx in cur:
            try:
                r = await c.get(f"https://api.stripe.com/v1/checkout/sessions/{tx['session_id']}", auth=(key, ""))
                if r.status_code != 200:
                    continue
                s = r.json()
                if s.get("payment_status") == "paid":
                    if s.get("payment_intent"):
                        await _db.payment_transactions.update_one(
                            {"session_id": tx["session_id"]}, {"$set": {"stripe_payment_intent": s["payment_intent"]}})
                    await _mark_paid(tx["session_id"], tx.get("booking_id"))
                    fixed += 1
                elif s.get("status") == "expired":
                    from routes.payment_digest import send_payment_retry  # noqa: PLC0415
                    await send_payment_retry(tx.get("booking_id"), session_id=tx["session_id"], reason="expired")
            except Exception as e:  # noqa: BLE001
                logging.warning("reconcile %s err: %s", tx.get("session_id"), e)
    if fixed:
        logging.info("stripe reconcile: marked %s session(s) paid", fixed)
    return fixed


async def reconcile_loop() -> None:
    import asyncio  # noqa: PLC0415
    await asyncio.sleep(90)
    while True:
        try:
            await reconcile_pending_sessions()
        except Exception as e:  # noqa: BLE001
            logging.warning("reconcile loop err: %s", e)
        await asyncio.sleep(RECONCILE_SECONDS)


# -- PayPal Checkout (Smart Buttons) -----------------------------------------
@router.get("/paypal/config")
async def paypal_config():
    """Public config for the frontend PayPalScriptProvider."""
    return paypal_client.public_config()


@router.post("/paypal/create-order")
async def paypal_create_order(req: PayPalCreateOrderRequest):
    if not paypal_client.is_configured():
        raise HTTPException(503, "PayPal is not configured on the server")
    booking = await _db.bookings.find_one({"id": req.booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.get("payment_status") == "paid":
        raise HTTPException(409, "Booking already paid")

    origin = (req.origin_url or "").rstrip("/")
    amount = float(booking.get("total") or booking.get("total_price") or 0)
    # Deposit-first group booking: PayPal charges the deposit now, balance later.
    if booking.get("is_group_booking") and float(booking.get("balance_due") or 0) > 0:
        amount = round(amount - float(booking["balance_due"]), 2)
    try:
        order = await paypal_client.create_order(
            amount=amount,
            booking_id=booking["id"],
            description=f"{booking.get('item_name','Rox Taxi booking')} — {booking['id']}",
            return_url=f"{origin}/payment/success?provider=paypal&booking_id={booking['id']}" if origin else "",
            cancel_url=f"{origin}/payment/cancel?booking_id={booking['id']}" if origin else "",
        )
    except Exception as e:  # noqa: BLE001
        logging.exception("PayPal create-order failed")
        raise HTTPException(502, f"PayPal error: {e}") from e

    await _db.payment_transactions.insert_one({
        "provider": "paypal",
        "session_id": order["id"],
        "booking_id": booking["id"],
        "amount": amount,
        "currency": "usd",
        "status": order.get("status", "CREATED"),
        "payment_status": "pending",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    })
    approve_url = next((l.get("href") for l in order.get("links", []) if l.get("rel") in ("approve", "payer-action")), None)
    return {"order_id": order["id"], "status": order.get("status"), "approve_url": approve_url}


@router.post("/paypal/capture-order/{order_id}")
async def paypal_capture_order(order_id: str):
    if not paypal_client.is_configured():
        raise HTTPException(503, "PayPal is not configured on the server")

    tx = await _db.payment_transactions.find_one({"session_id": order_id, "provider": "paypal"})
    if not tx:
        raise HTTPException(404, "PayPal order not found")

    try:
        result = await paypal_client.capture_order(order_id)
    except Exception as e:  # noqa: BLE001
        logging.exception("PayPal capture failed")
        raise HTTPException(502, f"PayPal capture error: {e}") from e

    status = (result.get("status") or "").upper()
    if status != "COMPLETED":
        await _db.payment_transactions.update_one(
            {"session_id": order_id},
            {"$set": {"status": status or "UNKNOWN", "updated_at": _now_iso()}},
        )
        raise HTTPException(402, f"PayPal capture not completed (status={status})")

    capture_id = paypal_client.extract_capture_id(result)
    await _db.payment_transactions.update_one(
        {"session_id": order_id},
        {"$set": {"paypal_capture_id": capture_id, "updated_at": _now_iso()}},
    )
    if capture_id:
        await _db.bookings.update_one(
            {"id": tx["booking_id"]},
            {"$set": {"paypal_capture_id": capture_id, "payment_provider": "paypal", "payment_method": "paypal"}},
        )
    await _mark_paid(order_id, tx["booking_id"])
    booking = await _db.bookings.find_one({"id": tx["booking_id"]}, {"_id": 0})
    return {
        "order_id": order_id,
        "status": status,
        "booking_id": tx["booking_id"],
        "payment_status": "paid",
        "booking": _clean(dict(booking)) if booking else None,
    }


# -- Refund helpers (used by the admin deposit-release endpoint) --------------
async def _stripe_refund(payment_intent: str, amount_cents: int, reason: str) -> Dict[str, Any]:
    """Issue a Stripe refund via REST API (works with test + live keys)."""
    async with httpx.AsyncClient(timeout=30.0) as _client:
        r = await _client.post(
            "https://api.stripe.com/v1/refunds",
            auth=(_key(), ""),
            data={
                "payment_intent": payment_intent,
                "amount": str(amount_cents),
                "reason": "requested_by_customer",
                "metadata[deposit_reason]": (reason or "Deposit released")[:500],
            },
        )
    if r.status_code >= 400:
        raise RuntimeError(f"Stripe refund failed ({r.status_code}): {r.text}")
    return r.json()


async def _resolve_stripe_payment_intent(booking_id: str) -> Optional[str]:
    """Look up the payment_intent from payment_transactions; retrieve from Stripe if not cached."""
    tx = await _db.payment_transactions.find_one({"booking_id": booking_id, "provider": {"$ne": "paypal"}})
    if not tx:
        tx = await _db.payment_transactions.find_one({"booking_id": booking_id})
    if not tx:
        return None
    if tx.get("stripe_payment_intent"):
        return tx["stripe_payment_intent"]

    session_id = tx.get("session_id")
    if not session_id or tx.get("provider") == "paypal":
        return None

    async with httpx.AsyncClient(timeout=20.0) as _client:
        r = await _client.get(
            f"https://api.stripe.com/v1/checkout/sessions/{session_id}",
            auth=(_key(), ""),
        )
    if r.status_code >= 400:
        logging.warning("Stripe session lookup failed: %s %s", r.status_code, r.text)
        return None
    pi = r.json().get("payment_intent")
    if pi:
        await _db.payment_transactions.update_one(
            {"_id": tx["_id"]}, {"$set": {"stripe_payment_intent": pi}},
        )
    return pi


async def attempt_deposit_refund(booking: Dict[str, Any], amount: float, reason: str) -> Dict[str, Any]:
    """Refund `amount` USD via the same payment provider used for the original booking.

    Public helper called by the admin deposit-release endpoint in server.py.
    """
    if booking.get("payment_status") != "paid":
        return {"refunded": False, "provider": None, "error": "Booking not paid — no funds to refund"}

    if booking.get("paypal_capture_id"):
        try:
            refund = await paypal_client.refund_capture(
                capture_id=booking["paypal_capture_id"],
                amount=amount,
                note=f"Deposit released: {reason[:200]}",
            )
            return {
                "refunded": (refund.get("status", "").upper() == "COMPLETED"),
                "refund_id": refund.get("id"),
                "provider": "paypal",
                "status": refund.get("status"),
            }
        except Exception as e:  # noqa: BLE001
            logging.exception("PayPal deposit refund failed")
            return {"refunded": False, "provider": "paypal", "error": str(e)}

    pi = await _resolve_stripe_payment_intent(booking["id"])
    if pi:
        try:
            refund = await _stripe_refund(pi, int(round(amount * 100)), reason)
            return {
                "refunded": (refund.get("status") == "succeeded"),
                "refund_id": refund.get("id"),
                "provider": "stripe",
                "status": refund.get("status"),
            }
        except Exception as e:  # noqa: BLE001
            logging.exception("Stripe deposit refund failed")
            return {"refunded": False, "provider": "stripe", "error": str(e)}

    return {"refunded": False, "provider": booking.get("payment_method", "manual"), "error": "Manual payment method — issue refund by hand"}


# ─── Card-on-File (Stripe SetupIntents via Checkout `setup` mode) ─────────
# Lets admins email/SMS a guest a one-time Stripe link to securely store
# a card. Later, admin can charge that card off-session for incidentals,
# rental damage, or late-return fees. Uses raw Stripe REST so we don't
# depend on `emergentintegrations` supporting setup mode.
class CardHoldCreateRequest(BaseModel):
    origin_url: str
    send_sms: bool = True
    send_email: bool = True


class CardHoldChargeRequest(BaseModel):
    amount: float
    reason: str


class CardAuthCapture(BaseModel):
    amount: Optional[float] = None


async def capture_card_auth(b: Dict[str, Any], amount: Optional[float], admin: str) -> Dict[str, Any]:
    auth = b.get("card_auth") or {}
    if auth.get("status") != "held":
        raise HTTPException(400, "There's no card hold on this booking")
    amt = round(float(amount if amount is not None else auth["amount"]), 2)
    if amt <= 0 or amt > auth["amount"] + 0.001:
        raise HTTPException(400, f"Charge between $0.01 and ${auth['amount']:.2f}")
    try:
        pi = await _card_hold.capture_intent(_key(), auth["payment_intent"], int(round(amt * 100)))
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    upd = {"card_auth.status": "captured", "card_auth.captured_amount": amt, "card_auth.captured_at": _now_iso(),
           "card_auth.captured_by": admin, "payment_status": "paid", "amount_paid": amt, "updated_at": _now_iso()}
    await _db.bookings.update_one({"id": b["id"]}, {"$set": upd})
    await _db.payment_transactions.update_one({"session_id": auth.get("session_id")},
                                              {"$set": {"payment_status": "paid", "amount": amt, "updated_at": _now_iso()}})
    from notifications import notify_guest_update  # noqa: PLC0415
    first = (b.get("customer_name") or "there").split(" ")[0]
    released = round(auth["amount"] - amt, 2)
    note = f" The remaining ${released:.2f} hold has been released." if released > 0 else ""
    await asyncio.to_thread(lambda: notify_guest_update(
        b, subject=f"Payment of ${amt:.2f} — Rox booking {b['id']}", kicker="Payment received",
        headline=f"{first}, we've charged ${amt:.2f} for {b.get('item_name', 'your rental')}",
        lines=[f"Your held card was charged ${amt:.2f} for booking {b['id']}.{note}",
               "Released holds can take up to 10-14 business days to drop off your statement, depending on your bank." if released > 0 else "Thank you for riding with Rox."],
        sms=f"Rox: Hi {first}, your card was charged ${amt:.2f} for booking {b['id']}.{note} Thank you!"))
    return {"ok": True, "captured": amt, "status": pi.get("status")}


async def release_card_auth(b: Dict[str, Any], admin: str) -> Dict[str, Any]:
    auth = b.get("card_auth") or {}
    if auth.get("status") != "held":
        raise HTTPException(400, "There's no card hold on this booking")
    try:
        await _card_hold.cancel_intent(_key(), auth["payment_intent"])
    except RuntimeError as e:
        raise HTTPException(502, str(e)) from e
    await _db.bookings.update_one({"id": b["id"]}, {"$set": {
        "card_auth.status": "released", "card_auth.released_at": _now_iso(), "card_auth.released_by": admin,
        "payment_status": "hold_released", "updated_at": _now_iso()}})
    from notifications import notify_guest_update  # noqa: PLC0415
    first = (b.get("customer_name") or "there").split(" ")[0]
    await asyncio.to_thread(lambda: notify_guest_update(
        b, subject=f"Card hold released — Rox booking {b['id']}", kicker="Card hold released",
        headline=f"{first}, your ${auth['amount']:.2f} hold has been released",
        lines=[f"You haven't been charged for booking {b['id']}.",
               "Released holds can take up to 10-14 business days to drop off your statement, depending on your bank."],
        sms=f"Rox: Hi {first}, the ${auth['amount']:.2f} hold for booking {b['id']} is released, so no charge. It can take up to 10-14 business days to drop off your statement."))
    return {"ok": True, "released": auth["amount"]}


@router.post("/admin/bookings/{booking_id}/card-auth/capture")
async def admin_capture_card_auth(booking_id: str, req: CardAuthCapture, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    return await capture_card_auth(b, req.amount, admin)


@router.post("/admin/bookings/{booking_id}/card-auth/release")
async def admin_release_card_auth(booking_id: str, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    return await release_card_auth(b, admin)


@router.post("/admin/bookings/{booking_id}/card-hold/create")
async def card_hold_create(
    booking_id: str,
    req: CardHoldCreateRequest,
    _: str = Depends(_admin_dep),
):
    """Create a Stripe Checkout Session in `setup` mode and (optionally)
    text/email the link to the guest so they can securely save a card
    on file for later admin-triggered charges."""
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")

    # The shared `sk_test_emergent` key is a proxied sandbox — it only works
    # through the emergentintegrations library, not raw Stripe REST. Setup
    # mode requires a real Stripe key (claimable sandbox or live).
    if (_key() or "").strip().lower() in ("sk_test_emergent", ""):
        raise HTTPException(
            503,
            "Card-on-file needs a real Stripe key. Claim your Stripe sandbox from the "
            "Payments tab, or use Zelle request for now.",
        )

    origin = req.origin_url.rstrip("/")
    success_url = f"{origin}/card-hold/success?session_id={{CHECKOUT_SESSION_ID}}"
    cancel_url = f"{origin}/card-hold/cancel?booking_id={booking['id']}"
    try:
        session = await _card_hold.create_setup_checkout(
            stripe_key=_key(),
            booking=booking,
            success_url=success_url,
            cancel_url=cancel_url,
        )
    except Exception as e:  # noqa: BLE001
        logging.exception("card-hold create failed")
        raise HTTPException(502, f"Stripe error: {e}") from e

    hold_doc = {
        "session_id": session["id"],
        "status": session.get("status") or "open",
        "payment_method_id": None,
        "customer_id": None,
        "card_brand": None,
        "card_last4": None,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "charges": [],
    }
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": {"card_hold": hold_doc}},
    )

    # Fire optional SMS + email with the secure link.
    link = session.get("url") or ""
    notification = {"sms": {"sent": False}, "email": {"sent": False}}
    guest_first = (booking.get("customer_name") or "Guest").split(" ")[0]
    if req.send_sms and booking.get("customer_phone") and link:
        try:
            from notifications import send_sms  # noqa: PLC0415
            sms_body = (
                f"Hi {guest_first}, Rox Taxi here. Please securely save a card "
                f"on file for your booking {booking['id']}: {link} "
                f"(no charge now — only if damage/incidentals apply)."
            )
            notification["sms"] = send_sms(booking["customer_phone"], sms_body)
        except Exception as e:  # noqa: BLE001
            notification["sms"] = {"sent": False, "error": str(e)}
    if req.send_email and booking.get("customer_email") and link:
        try:
            from notifications import send_email  # noqa: PLC0415
            html = (
                f"<p>Hi {guest_first},</p>"
                f"<p>Please securely save a card on file for your Rox Taxi booking "
                f"<strong>{booking['id']}</strong>. You will <strong>not be charged</strong> now — "
                f"the card is only used if incidental charges apply (damage, late return, extra cleaning).</p>"
                f"<p><a href='{link}' style='display:inline-block;padding:12px 20px;background:#0B3B5C;"
                f"color:#fff;border-radius:8px;text-decoration:none;'>Save card securely</a></p>"
                f"<p style='font-size:12px;color:#64748B;'>Powered by Stripe. Rox Taxi never sees your card number.</p>"
            )
            notification["email"] = send_email(
                booking["customer_email"],
                f"Save a card on file for booking {booking['id']}",
                html,
            )
        except Exception as e:  # noqa: BLE001
            notification["email"] = {"sent": False, "error": str(e)}

    return {
        "booking_id": booking["id"],
        "session_id": session["id"],
        "checkout_url": link,
        "status": hold_doc["status"],
        "notification": notification,
    }


async def _refresh_card_hold(booking: Dict[str, Any]) -> Dict[str, Any]:
    """Fetches the latest status from Stripe, extracts payment_method +
    customer when the setup completed, and persists the result on the
    booking. Returns the refreshed `card_hold` sub-doc."""
    hold = booking.get("card_hold") or {}
    session_id = hold.get("session_id")
    if not session_id:
        return hold
    session = await _card_hold.retrieve_setup_session(_key(), session_id)
    hold["status"] = session.get("status") or hold.get("status")
    hold["customer_id"] = session.get("customer") or hold.get("customer_id")
    setup_intent_id = session.get("setup_intent")
    if setup_intent_id and not hold.get("payment_method_id"):
        si = await _card_hold.retrieve_setup_intent(_key(), setup_intent_id)
        pm_id = si.get("payment_method")
        if pm_id:
            hold["payment_method_id"] = pm_id
            try:
                pm = await _card_hold.retrieve_payment_method(_key(), pm_id)
                card = (pm.get("card") or {})
                hold["card_brand"] = card.get("brand")
                hold["card_last4"] = card.get("last4")
                hold["card_exp_month"] = card.get("exp_month")
                hold["card_exp_year"] = card.get("exp_year")
            except Exception:  # noqa: BLE001
                pass
    hold["updated_at"] = _now_iso()
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": {"card_hold": hold}},
    )
    return hold


@router.get("/admin/bookings/{booking_id}/card-hold/status")
async def card_hold_status(booking_id: str, _: str = Depends(_admin_dep)):
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if not (booking.get("card_hold") or {}).get("session_id"):
        return {"booking_id": booking["id"], "card_hold": None}
    try:
        hold = await _refresh_card_hold(booking)
    except Exception as e:  # noqa: BLE001
        logging.warning("card-hold status refresh failed: %s", e)
        raise HTTPException(502, f"Stripe error: {e}") from e
    return {"booking_id": booking["id"], "card_hold": hold}


@router.get("/card-hold/status/{session_id}")
async def card_hold_public_status(session_id: str):
    """Public, unauthenticated poll used by the guest's success page.
    Returns only `{status, saved}` — never the payment_method id."""
    booking = await _db.bookings.find_one({"card_hold.session_id": session_id})
    if not booking:
        raise HTTPException(404, "Session not found")
    try:
        hold = await _refresh_card_hold(booking)
    except Exception as e:  # noqa: BLE001
        logging.warning("card-hold public refresh failed: %s", e)
        hold = booking.get("card_hold") or {}
    return {
        "status": hold.get("status"),
        "saved": bool(hold.get("payment_method_id")),
        "booking_id": booking["id"],
    }


# ─── PayPal Vault (incidental card-hold alternative to Stripe) ──────────
class PayPalVaultCreateRequest(BaseModel):
    origin_url: str


class PayPalVaultChargeRequest(BaseModel):
    amount: float
    reason: str


@router.post("/admin/bookings/{booking_id}/paypal-vault/create")
async def paypal_vault_create(
    booking_id: str,
    req: PayPalVaultCreateRequest,
    _: str = Depends(_admin_dep),
):
    if not paypal_client.is_configured():
        raise HTTPException(503, "PayPal is not configured on the server")
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")

    origin = req.origin_url.rstrip("/")
    return_url = f"{origin}/card-hold/success?via=paypal&booking_id={booking['id']}"
    cancel_url = f"{origin}/card-hold/cancel?booking_id={booking['id']}"
    try:
        token_data = await paypal_client.create_vault_setup_token(
            booking_id=booking["id"],
            return_url=return_url,
            cancel_url=cancel_url,
        )
    except Exception as e:  # noqa: BLE001
        logging.exception("paypal vault setup failed")
        raise HTTPException(502, f"PayPal error: {e}") from e

    vault_doc = {
        "setup_token_id": token_data["id"],
        "approve_url": token_data.get("approve_url"),
        "payment_token_id": None,
        "status": "pending",
        "charges": [],
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": {"paypal_vault": vault_doc}},
    )
    return {
        "booking_id": booking["id"],
        "setup_token_id": token_data["id"],
        "approve_url": token_data.get("approve_url"),
    }


@router.post("/admin/bookings/{booking_id}/paypal-vault/finalize")
async def paypal_vault_finalize(booking_id: str, _: str = Depends(_admin_dep)):
    """Exchange the approved setup token for a permanent payment token.
    Idempotent — safe to call repeatedly from an admin poll button."""
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    vault = booking.get("paypal_vault") or {}
    setup_token = vault.get("setup_token_id")
    if not setup_token:
        raise HTTPException(409, "No PayPal vault setup pending")
    if vault.get("payment_token_id"):
        return {"booking_id": booking["id"], "paypal_vault": vault}
    try:
        pm = await paypal_client.exchange_vault_setup_token(setup_token)
    except Exception as e:  # noqa: BLE001
        logging.exception("paypal vault exchange failed")
        raise HTTPException(502, f"PayPal error: {e}") from e

    source = (pm.get("payment_source") or {}).get("paypal") or {}
    vault.update({
        "payment_token_id": pm.get("id"),
        "customer_id": (pm.get("customer") or {}).get("id"),
        "payer_email": source.get("email_address"),
        "payer_name": (source.get("name") or {}).get("given_name"),
        "status": "saved",
        "updated_at": _now_iso(),
    })
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": {"paypal_vault": vault}},
    )
    return {"booking_id": booking["id"], "paypal_vault": vault}


@router.get("/admin/bookings/{booking_id}/paypal-vault/status")
async def paypal_vault_status(booking_id: str, _: str = Depends(_admin_dep)):
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    return {"booking_id": booking["id"], "paypal_vault": booking.get("paypal_vault")}


@router.post("/admin/bookings/{booking_id}/paypal-vault/charge")
async def paypal_vault_charge(
    booking_id: str,
    req: PayPalVaultChargeRequest,
    _: str = Depends(_admin_dep),
):
    if req.amount <= 0:
        raise HTTPException(400, "Amount must be greater than zero")
    reason = (req.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(400, "Reason is required (min 3 chars)")
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    vault = booking.get("paypal_vault") or {}
    vault_id = vault.get("payment_token_id")
    if not vault_id:
        raise HTTPException(409, "No PayPal payment method vaulted yet for this booking")
    try:
        order = await paypal_client.charge_vaulted(
            vault_id=vault_id,
            amount=float(req.amount),
            booking_id=booking["id"],
            description=reason,
        )
    except Exception as e:  # noqa: BLE001
        logging.exception("paypal vault charge failed")
        raise HTTPException(502, f"PayPal error: {e}") from e

    status = (order.get("status") or "").upper()
    charge_record = {
        "order_id": order.get("id"),
        "amount": float(req.amount),
        "reason": reason,
        "status": status,
        "created_at": _now_iso(),
    }
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$push": {"paypal_vault.charges": charge_record},
         "$set": {"paypal_vault.updated_at": _now_iso()}},
    )
    return {"booking_id": booking["id"], "charge": charge_record, "order_status": status}


@router.post("/admin/bookings/{booking_id}/card-hold/charge")
async def card_hold_charge(
    booking_id: str,
    req: CardHoldChargeRequest,
    _: str = Depends(_admin_dep),
):
    """Off-session charge against a previously saved card. Reason + amount
    are stored under `card_hold.charges` for audit."""
    if req.amount <= 0:
        raise HTTPException(400, "Amount must be greater than zero")
    reason = (req.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(400, "Reason is required (min 3 chars)")

    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    hold = booking.get("card_hold") or {}
    if not hold.get("payment_method_id") or not hold.get("customer_id"):
        raise HTTPException(409, "No card on file for this booking yet")

    amount_cents = int(round(float(req.amount) * 100))
    try:
        pi = await _card_hold.charge_saved_card(
            stripe_key=_key(),
            customer_id=hold["customer_id"],
            payment_method_id=hold["payment_method_id"],
            amount_cents=amount_cents,
            reason=reason,
            booking_id=booking["id"],
        )
    except Exception as e:  # noqa: BLE001
        logging.exception("card-hold charge failed")
        raise HTTPException(502, f"Stripe charge error: {e}") from e

    charge_record = {
        "payment_intent_id": pi.get("id"),
        "amount": float(req.amount),
        "amount_cents": amount_cents,
        "reason": reason,
        "status": pi.get("status"),
        "created_at": _now_iso(),
    }
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$push": {"card_hold.charges": charge_record},
         "$set": {"card_hold.updated_at": _now_iso()}},
    )
    return {
        "booking_id": booking["id"],
        "charge": charge_record,
        "payment_intent_status": pi.get("status"),
    }
