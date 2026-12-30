"""Post-trip tip top-up flow.

Cron fires 15 min after `status=completed` → sends SMS with a signed link.
Guest lands on `/tip-topup?id=X&t=Y`, hits POST to add a tip amount.
No new payment infra — the additional tip is treated as a "pledge" that
the admin/driver reconciles on their side (cash / Venmo / Zelle).
Admin gets a real-time SMS whenever a top-up is submitted.
"""
import hmac
import hashlib
import os
from datetime import datetime, timezone, timedelta
from typing import Callable, Optional

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from pydantic import BaseModel, Field


# ---- shared state populated by server.py -----------------------------------
_db = None
_now_iso: Callable = lambda: datetime.now(timezone.utc).isoformat()
_public_base_url: str = "https://roxtaxi.com"


def configure(*, db, now_iso, public_base_url: Optional[str] = None):
    global _db, _now_iso, _public_base_url
    _db = db
    _now_iso = now_iso
    if public_base_url:
        _public_base_url = public_base_url.rstrip("/")


router = APIRouter()


# ── Tokens ──────────────────────────────────────────────────────────────────
def _tip_token(booking_id: str) -> str:
    """Deterministic 16-char HMAC token so the SMS link is unforgeable
    but no session/DB lookup is needed to verify. Rotating the secret
    invalidates every outstanding link."""
    secret = (
        os.environ.get("BOOKING_LINK_SECRET")
        or os.environ.get("WEBHOOK_CRON_SECRET")
        or "rox-tip-fallback"
    ).strip()
    return hmac.new(
        secret.encode("utf-8"),
        f"tip-topup:{booking_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:16]


def _verify_tip_token(booking_id: str, token: str) -> bool:
    return bool(token) and hmac.compare_digest(_tip_token(booking_id), token.strip())


# ── Public lookup — guest looks up their booking by number + contact ───
class TipLookupRequest(BaseModel):
    booking_id: str
    contact: str  # email OR last 4 digits of phone


async def _verify_guest(bid: str, contact: str) -> dict:
    """Shared verifier used by both the tip lookup and the broader
    booking lookup. Raises HTTPException on mismatch; returns the raw
    booking doc on success."""
    bid = (bid or "").strip().upper()
    contact = (contact or "").strip().lower()
    if len(bid) < 4 or len(contact) < 4:
        raise HTTPException(400, "Booking ID and contact are both required")
    b = await _db.bookings.find_one({"id": bid})
    if not b:
        raise HTTPException(404, "No booking matches that number")
    email_ok = contact == (b.get("customer_email") or "").strip().lower()
    phone_digits = "".join(ch for ch in (b.get("customer_phone") or "") if ch.isdigit())
    phone_ok = len(contact) == 4 and contact.isdigit() and phone_digits.endswith(contact)
    if not (email_ok or phone_ok):
        raise HTTPException(401, "Could not verify your booking — double-check the email or last-4-digit phone")
    return b


@router.post("/bookings/tip-lookup")
async def tip_lookup(req: TipLookupRequest):
    """Guest-facing lookup: enter booking number + the email you booked
    with (or the last 4 digits of your phone) and we hand you back a
    signed tip link so you can top up without needing the original SMS.
    Only returns a token for completed OR picked_up trips."""
    if _db is None:
        raise HTTPException(500, "DB not configured")
    b = await _verify_guest(req.booking_id, req.contact)
    if b.get("status") not in {"completed", "picked_up"}:
        raise HTTPException(409, "Tip lookup is available after your driver has picked you up or completed the trip")
    bid = b["id"]
    token = _tip_token(bid)
    return {
        "booking_id": bid,
        "token": token,
        "tip_url": f"{_public_base_url}/tip-topup?id={bid}&t={token}",
        "driver_name": b.get("driver_name") or b.get("assigned_driver") or "",
        "trip": b.get("item_name") or "",
    }


@router.post("/bookings/guest-lookup")
async def booking_guest_lookup(req: TipLookupRequest):
    """Public "find my booking" — enter booking number + email (or last 4
    phone) to pull a redacted summary. Guest can then re-pay, upload a
    Zelle proof, add a tip, or download their invoice from one page.
    Returns ONLY the fields a guest already knows about their own trip,
    plus action URLs for each thing they can do right now based on
    current status + payment status."""
    if _db is None:
        raise HTTPException(500, "DB not configured")
    b = await _verify_guest(req.booking_id, req.contact)
    bid = b["id"]
    base = _public_base_url
    status = b.get("status") or "pending"
    pay_status = b.get("payment_status") or "unpaid"

    actions: dict = {"pay_url": None, "tip_url": None, "zelle_proof_url": None,
                     "invoice_url": None, "track_url": None}
    if pay_status != "paid":
        actions["pay_url"] = f"{base}/pay/{bid}"
        actions["zelle_proof_url"] = f"{base}/pay/{bid}#zelle-proof"
    if status in {"completed", "picked_up"}:
        actions["tip_url"] = f"{base}/tip-topup?id={bid}&t={_tip_token(bid)}"
    if pay_status == "paid":
        actions["invoice_url"] = f"{base}/api/bookings/{bid}/receipt.pdf"
    if status not in {"completed", "cancelled", "no_show"}:
        actions["track_url"] = f"{base}/track?booking={bid}"

    return {
        "booking_id": bid,
        "customer_name": b.get("customer_name"),
        "customer_email": b.get("customer_email"),
        "customer_phone": b.get("customer_phone"),
        "status": status,
        "payment_status": pay_status,
        "payment_method": b.get("payment_method"),
        "service_type": b.get("service_type"),
        "item_name": b.get("item_name"),
        "booking_date": b.get("booking_date"),
        "pickup_location": b.get("pickup_location"),
        "dropoff_location": b.get("dropoff_location"),
        "passengers": b.get("passengers"),
        "flight_number": b.get("flight_number"),
        "subtotal": b.get("subtotal"),
        "total": b.get("total"),
        "tip_amount": b.get("tip_amount") or 0,
        "customer_rating": b.get("customer_rating"),
        "driver_name": b.get("driver_name") or b.get("assigned_driver"),
        "zelle_proof_status": b.get("zelle_proof_status"),
        "actions": actions,
    }


# ── Public endpoints ────────────────────────────────────────────────────────
class TipTopupSubmit(BaseModel):
    amount: float = Field(..., ge=1, le=500)
    method: Optional[str] = Field(default="cash", max_length=20)  # cash|zelle|venmo|card|paypal
    note: Optional[str] = Field(default=None, max_length=200)


@router.get("/bookings/{booking_id}/tip-topup-info")
async def tip_topup_info(booking_id: str, t: str):
    if _db is None:
        raise HTTPException(500, "DB not configured")
    if not _verify_tip_token(booking_id, t):
        raise HTTPException(401, "Invalid link")
    b = await _db.bookings.find_one({"id": booking_id})
    if not b:
        raise HTTPException(404, "Booking not found")
    return {
        "id": b["id"],
        "customer_name": b.get("customer_name", ""),
        "item_name": b.get("item_name", ""),
        "booking_date": b.get("booking_date", ""),
        "current_tip": round(float(b.get("tip_amount") or 0), 2),
        "current_topup": round(float(b.get("tip_topup_pledged") or 0), 2),
        "current_topup_paid": round(float(b.get("tip_topup_paid") or 0), 2),
        "service_type": b.get("service_type"),
        "driver_name": b.get("driver_name") or b.get("assigned_driver") or "",
        "status": b.get("status"),
    }
class TipCheckoutIn(BaseModel):
    amount: float = Field(..., ge=1, le=500)
    origin_url: str = Field(..., max_length=300)
    note: Optional[str] = Field(default=None, max_length=200)


def _stripe(request_base: str):
    import secrets_store  # noqa: PLC0415
    from emergentintegrations.payments.stripe.checkout import StripeCheckout  # noqa: PLC0415
    key = secrets_store.get_secret("STRIPE_API_KEY", "")
    if not key:
        raise HTTPException(503, "Card payments aren't set up yet. Please choose cash or Zelle.")
    return StripeCheckout(api_key=key, webhook_url=f"{request_base.rstrip('/')}/api/webhook/stripe")


@router.post("/bookings/{booking_id}/tip-checkout")
async def tip_checkout(booking_id: str, t: str, req: TipCheckoutIn, request: Request):
    """Guest pays a post-trip tip by card (Stripe Checkout). The booking itself is untouched."""
    if not _verify_tip_token(booking_id, t):
        raise HTTPException(401, "Invalid link")
    b = await _db.bookings.find_one({"id": booking_id})
    if not b:
        raise HTTPException(404, "Booking not found")
    if (b.get("service_type") or "").lower() == "rental":
        raise HTTPException(400, "Tips aren't available for rentals")
    from emergentintegrations.payments.stripe.checkout import CheckoutSessionRequest  # noqa: PLC0415
    sc = _stripe(str(request.base_url))
    amount = round(float(req.amount), 2)
    page = f"{req.origin_url.rstrip('/')}/tip-topup?id={b['id']}&t={t}"
    s = await sc.create_checkout_session(CheckoutSessionRequest(
        amount=amount, currency="usd", success_url=f"{page}&tip_session={{CHECKOUT_SESSION_ID}}", cancel_url=page,
        metadata={"type": "tip_topup", "tip_booking_id": b["id"], "amount": f"{amount:.2f}"},
    ))
    await _db.tip_payments.insert_one({"session_id": s.session_id, "booking_id": b["id"], "amount": amount,
                                       "note": (req.note or "").strip(), "status": "pending", "created_at": _now_iso()})
    return {"checkout_url": s.url, "session_id": s.session_id}


async def apply_tip_paid(session_id: str) -> Optional[dict]:
    """Idempotently credit a paid card tip to its booking (webhook or return-page poll)."""
    tp = await _db.tip_payments.find_one_and_update({"session_id": session_id, "status": "pending"},
                                                    {"$set": {"status": "paid", "paid_at": _now_iso()}})
    if not tp:
        return None
    b = await _db.bookings.find_one_and_update(
        {"id": tp["booking_id"]},
        {"$inc": {"tip_topup_paid": tp["amount"]}, "$set": {"tip_topup_paid_at": _now_iso()},
         "$push": {"tip_topup_payments": {"session_id": session_id, "amount": tp["amount"], "at": _now_iso(), "note": tp.get("note")}}},
        return_document=True)
    try:
        from notifications import send_owner_sms  # noqa: PLC0415
        send_owner_sms(f"Rox tip paid by card: {(b or {}).get('customer_name', 'Guest')} tipped ${tp['amount']:.2f} "
                       f"for {(b or {}).get('driver_name') or 'the driver'} on booking {tp['booking_id']}.")
    except Exception:  # noqa: BLE001
        pass
    return tp


@router.get("/bookings/{booking_id}/tip-checkout/{session_id}")
async def tip_checkout_status(booking_id: str, session_id: str, t: str, request: Request):
    if not _verify_tip_token(booking_id, t):
        raise HTTPException(401, "Invalid link")
    tp = await _db.tip_payments.find_one({"session_id": session_id, "booking_id": booking_id})
    if not tp:
        raise HTTPException(404, "Tip payment not found")
    if tp["status"] != "paid":
        st = await _stripe(str(request.base_url)).get_checkout_status(session_id)
        if st.payment_status == "paid":
            await apply_tip_paid(session_id)
            tp["status"] = "paid"
    b = await _db.bookings.find_one({"id": booking_id}, {"tip_topup_paid": 1})
    return {"status": tp["status"], "amount": tp["amount"], "paid_total": round(float((b or {}).get("tip_topup_paid") or 0), 2)}





@router.post("/bookings/{booking_id}/tip-topup")
async def tip_topup_submit(booking_id: str, t: str, req: TipTopupSubmit):
    if _db is None:
        raise HTTPException(500, "DB not configured")
    if not _verify_tip_token(booking_id, t):
        raise HTTPException(401, "Invalid link")
    b = await _db.bookings.find_one({"id": booking_id})
    if not b:
        raise HTTPException(404, "Booking not found")
    new_total = round(float(b.get("tip_topup_pledged") or 0) + float(req.amount), 2)
    if new_total > 500:
        raise HTTPException(400, "Total top-up cannot exceed $500")
    await _db.bookings.update_one(
        {"id": booking_id},
        {"$set": {
            "tip_topup_pledged": new_total,
            "tip_topup_method": (req.method or "cash").lower(),
            "tip_topup_note": (req.note or "").strip(),
            "tip_topup_submitted_at": _now_iso(),
        }},
    )
    # Fire-and-forget owner SMS fan-out so every owner cellphone in
    # ADMIN_SMS_NUMBER hears about the top-up. Errors swallowed — pledge
    # succeeds regardless.
    try:
        from notifications import send_owner_sms
        send_owner_sms(
            f"Rox tip top-up: {b.get('customer_name','Guest')} pledged +${req.amount:.2f} "
            f"({req.method or 'cash'}) on booking {booking_id}. Pledged total: ${new_total:.2f}",
        )
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "pledged_total": new_total}


# ── Cron ────────────────────────────────────────────────────────────────────
async def _send_tip_bump_bg() -> None:
    """Background worker — finds bookings where:
      • status == "completed"
      • service_type in taxi/tour (rentals have no driver)
      • completed_at is between 15 minutes and 24 hours ago
      • tip_bump_sms_sent_at is not set (idempotent)
      • customer_phone is present
    …and sends the SMS with a signed link.
    """
    if _db is None:
        return
    try:
        from notifications import send_sms  # local: only when actually sending
    except Exception:  # noqa: BLE001
        return
    now = datetime.now(timezone.utc)
    cutoff_max = (now - timedelta(minutes=15)).isoformat()
    cutoff_min = (now - timedelta(hours=24)).isoformat()
    query = {
        "status": "completed",
        "service_type": {"$in": ["taxi", "tour"]},
        "customer_phone": {"$exists": True, "$nin": [None, ""]},
        "completed_at": {"$gte": cutoff_min, "$lte": cutoff_max},
        "tip_bump_sms_sent_at": {"$exists": False},
    }
    async for b in _db.bookings.find(query).limit(50):
        try:
            bid = b["id"]
            token = _tip_token(bid)
            link = f"{_public_base_url}/tip-topup?id={bid}&t={token}"
            driver = b.get("driver_name") or b.get("assigned_driver") or "your driver"
            sms = (
                f"Rox Taxi: hope you loved your ride! If {driver} went above and beyond, "
                f"top up their tip in 30 seconds: {link}"
            )
            result = send_sms(b["customer_phone"], sms)
            await _db.bookings.update_one(
                {"id": bid},
                {"$set": {
                    "tip_bump_sms_sent_at": _now_iso(),
                    "tip_bump_sms_result": result if isinstance(result, dict) else {"ok": bool(result)},
                }},
            )
        except Exception as ex:  # noqa: BLE001
            try:
                await _db.bookings.update_one(
                    {"id": b.get("id")},
                    {"$set": {"tip_bump_sms_error": str(ex)[:200]}},
                )
            except Exception:  # noqa: BLE001
                pass


def _check_cron_auth(authorization: Optional[str]) -> None:
    secret = (os.environ.get("WEBHOOK_CRON_SECRET") or "").strip()
    if not secret:
        raise HTTPException(500, "Cron secret not configured on backend")
    presented = ""
    if authorization and authorization.startswith("Bearer "):
        presented = authorization[7:].strip()
    if not presented or not hmac.compare_digest(presented, secret):
        raise HTTPException(401, "Invalid cron auth")


@router.post("/cron/send-tip-bump-sms")
async def cron_send_tip_bump(
    background: BackgroundTasks,
    authorization: Optional[str] = Header(None),
    x_webhook_id: Optional[str] = Header(None),
):
    _check_cron_auth(authorization)
    background.add_task(_send_tip_bump_bg)
    return {"accepted": True, "kind": "tip_bump_sms", "run_id": x_webhook_id}
