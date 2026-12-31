"""Admin router — booking management, catalog CRUD, deposits, notifications.

Wired up by server.py via `configure()` + `include_router()`. Follows the same
factory-configure pattern as routes/payments.py to keep imports one-directional
and avoid circular deps.
"""
from typing import Optional, Dict, Any, List
from pathlib import Path
import asyncio
import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Depends, Header, UploadFile, File, Body, Form, Request
from fastapi import Path as FPath  # alias to avoid clash with pathlib.Path imported below
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from phone_utils import Phone


# ---- shared state populated by server.py ------------------------------------
_db = None
_now_iso = None
_clean = None
_require_admin = None
_notify_fn = None
_attempt_deposit_refund = None
_upload_dir: Path = Path("/tmp")


def configure(*, db, now_iso, clean, require_admin, notify_fn, attempt_deposit_refund, upload_dir):
    """Called once at app startup."""
    global _db, _now_iso, _clean, _require_admin, _notify_fn, _attempt_deposit_refund, _upload_dir
    _db = db
    _now_iso = now_iso
    _clean = clean
    _require_admin = require_admin
    _notify_fn = notify_fn
    _attempt_deposit_refund = attempt_deposit_refund
    _upload_dir = upload_dir


router = APIRouter()


# Placeholder Depends target — swapped for the real `_require_admin` at
# runtime by `configure()` in this same module. Using a real function
# (rather than a lambda) so FastAPI can introspect the Authorization
# header dependency correctly.
async def _require_admin_placeholder(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_csrf_token: Optional[str] = Header(None, alias="X-CSRF-Token"),
):
    # Forwards every FastAPI-resolved param to server.py's require_admin
    # so cookie-session + CSRF validation + revocation check work.
    if not callable(_require_admin):
        return None
    return await _require_admin(request, authorization, x_csrf_token)


# ── Referral Analytics (admin) ──────────────────────────────────────────────
@router.get("/admin/referrals/leaderboard")
async def referral_leaderboard(
    _: str = Depends(_require_admin_placeholder),
    month: Optional[str] = None,
):
    """Aggregates public /refer conversions by sharer name for a given
    calendar month (defaults to current). Excludes cancelled bookings.
    Returns top 20 sharers sorted by conversions then revenue."""
    now = datetime.now(timezone.utc)
    if month:
        try:
            year, mo = [int(x) for x in month.split("-")]
            if not (1 <= mo <= 12) or year < 2020 or year > 2100:
                raise ValueError
        except Exception:  # noqa: BLE001
            raise HTTPException(status_code=400, detail="month must be YYYY-MM")
    else:
        year, mo = now.year, now.month
    start = datetime(year, mo, 1, tzinfo=timezone.utc)
    end = datetime(year + (1 if mo == 12 else 0), (1 if mo == 12 else mo + 1), 1, tzinfo=timezone.utc)

    pipeline = [
        {"$match": {
            "referral_code": {"$exists": True, "$nin": [None, ""]},
            "created_at": {"$gte": start.isoformat(), "$lt": end.isoformat()},
            "status": {"$nin": ["cancelled"]},
        }},
        {"$group": {
            "_id": "$referred_by_name",
            "conversions": {"$sum": 1},
            "total_revenue": {"$sum": "$total"},
            "total_discount_given": {"$sum": "$referral_discount"},
            "unique_codes": {"$addToSet": "$referral_code"},
            "last_at": {"$max": "$created_at"},
        }},
        {"$project": {
            "_id": 0,
            "name": {"$ifNull": ["$_id", "a friend"]},
            "conversions": 1,
            "total_revenue": {"$round": ["$total_revenue", 2]},
            "total_discount_given": {"$round": ["$total_discount_given", 2]},
            "codes_used": {"$size": "$unique_codes"},
            "last_at": 1,
        }},
        {"$sort": {"conversions": -1, "total_revenue": -1}},
        {"$limit": 20},
    ]
    rows = await _db.bookings.aggregate(pipeline).to_list(20)
    return {
        "month": f"{year:04d}-{mo:02d}",
        "leaderboard": rows,
        "total_conversions": sum(r.get("conversions", 0) for r in rows),
        "total_revenue": round(sum(float(r.get("total_revenue") or 0) for r in rows), 2),
    }



# ═══ Payments panel + Content panel endpoints ═════════════════════════════
# Added for the /admin/manage "Payments" and "Content" tabs. Kept in this
# module so all admin surface area stays under one router.

@router.get("/admin/payments")
async def list_payments(_: str = Depends(_require_admin_placeholder)):
    """Aggregate ALL payments across Stripe, PayPal, and Zelle for the admin
    Payments panel. Zelle bookings live in `bookings` (they never write a
    `payment_transactions` row), so we merge both sources and normalise the
    shape. Returns latest first, plus revenue totals."""
    txs = await _db.payment_transactions.find({}).sort("created_at", -1).to_list(500)
    zelle_bookings = await _db.bookings.find({"payment_method": "zelle"}).sort("created_at", -1).to_list(500)

    rows = []
    for t in txs:
        b = await _db.bookings.find_one({"id": t.get("booking_id")}) if t.get("booking_id") else None
        rows.append({
            "id": t.get("session_id") or t.get("_id"),
            "provider": t.get("provider") or "stripe",
            "booking_id": t.get("booking_id"),
            "amount": float(t.get("amount") or 0),
            "currency": (t.get("currency") or "usd").upper(),
            "status": t.get("payment_status") or t.get("status") or "pending",
            "created_at": t.get("created_at"),
            "customer_name": (b or {}).get("customer_name"),
            "customer_email": (b or {}).get("customer_email"),
            "item_name": (b or {}).get("item_name"),
        })
    seen_bids = {r["booking_id"] for r in rows if r["booking_id"]}
    for b in zelle_bookings:
        if b.get("id") in seen_bids:
            continue
        rows.append({
            "id": f"zelle-{b['id']}",
            "provider": "zelle",
            "booking_id": b.get("id"),
            "amount": float(b.get("total") or 0),
            "currency": "USD",
            "status": b.get("payment_status") or "pending",
            "created_at": b.get("created_at"),
            "customer_name": b.get("customer_name"),
            "customer_email": b.get("customer_email"),
            "item_name": b.get("item_name"),
        })
    rows.sort(key=lambda x: x.get("created_at") or "", reverse=True)

    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)
    day_ago  = (now - timedelta(days=1)).isoformat()
    week_ago = (now - timedelta(days=7)).isoformat()
    month_ago = (now - timedelta(days=30)).isoformat()
    paid = [r for r in rows if str(r["status"]).lower() == "paid"]
    def _sum(gt): return round(sum(r["amount"] for r in paid if (r.get("created_at") or "") >= gt), 2)
    totals = {
        "paid_count": len(paid),
        "today_usd":  _sum(day_ago),
        "week_usd":   _sum(week_ago),
        "month_usd":  _sum(month_ago),
        "total_usd":  round(sum(r["amount"] for r in paid), 2),
    }
    return {"rows": rows, "totals": totals}


class ZelleMark(BaseModel):
    booking_id: str


class ZelleRequest(BaseModel):
    amount: float
    reason: str
    send_sms: bool = True
    send_email: bool = True


@router.post("/admin/bookings/{booking_id}/zelle-request")
async def send_zelle_request(
    booking_id: str,
    req: ZelleRequest,
    _: str = Depends(_require_admin_placeholder),
):
    """Send the guest a Zelle payment request (SMS + email) for an
    incidental amount tied to a booking — damage, late-return, extra
    cleaning, or any off-booking charge. Admin reconciles later with the
    existing `zelle-mark-paid` endpoint once funds land."""
    if req.amount <= 0:
        raise HTTPException(400, "Amount must be greater than zero")
    reason = (req.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(400, "Reason is required (min 3 chars)")

    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")

    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    zelle_email = (cfg.get("zelle_email") or os.environ.get("ZELLE_EMAIL") or "").strip()
    zelle_phone = (cfg.get("zelle_phone") or os.environ.get("ZELLE_PHONE") or "").strip()
    if not zelle_email and not zelle_phone:
        raise HTTPException(503, "No Zelle recipient configured — add one in Site Config.")

    guest_first = (booking.get("customer_name") or "Guest").split(" ")[0]
    memo = f"{booking['id']} · {reason[:60]}"
    recipient_line = " / ".join([x for x in (zelle_email, zelle_phone) if x])
    amount_str = f"${req.amount:.2f}"

    notification = {"sms": {"sent": False}, "email": {"sent": False}}
    if req.send_sms and booking.get("customer_phone"):
        try:
            from notifications import send_sms  # noqa: PLC0415
            sms_body = (
                f"Hi {guest_first}, Rox Taxi: please send {amount_str} via Zelle "
                f"for '{reason[:80]}' on booking {booking['id']}. "
                f"Recipient: {recipient_line}. Memo: {memo}. Thank you!"
            )
            notification["sms"] = send_sms(booking["customer_phone"], sms_body)
        except Exception as e:  # noqa: BLE001
            notification["sms"] = {"sent": False, "error": str(e)}
    if req.send_email and booking.get("customer_email"):
        try:
            from notifications import send_email  # noqa: PLC0415
            html = (
                f"<p>Hi {guest_first},</p>"
                f"<p>Rox Taxi has requested a <strong>{amount_str}</strong> Zelle payment on "
                f"booking <strong>{booking['id']}</strong> for <em>{reason}</em>.</p>"
                f"<div style='padding:14px;background:#FBF7EF;border:1px solid #D4A94A33;border-radius:12px;'>"
                f"<div style='font-size:11px;letter-spacing:0.15em;text-transform:uppercase;color:#64748B;'>Send Zelle to</div>"
                + (f"<div style='font-family:monospace;color:#0B3B5C;font-weight:600;'>{zelle_email}</div>" if zelle_email else "")
                + (f"<div style='font-family:monospace;color:#0B3B5C;font-weight:600;'>{zelle_phone}</div>" if zelle_phone else "")
                + f"<div style='margin-top:10px;font-size:11px;letter-spacing:0.15em;text-transform:uppercase;color:#64748B;'>Memo (important)</div>"
                f"<div style='font-family:monospace;color:#0B3B5C;font-weight:600;'>{memo}</div>"
                f"</div>"
                f"<p style='font-size:12px;color:#64748B;'>Reply to this email once sent — we'll confirm the moment it lands.</p>"
            )
            notification["email"] = send_email(
                booking["customer_email"],
                f"Zelle request · {amount_str} · booking {booking['id']}",
                html,
            )
        except Exception as e:  # noqa: BLE001
            notification["email"] = {"sent": False, "error": str(e)}

    request_record = {
        "amount": float(req.amount),
        "reason": reason,
        "memo": memo,
        "zelle_email": zelle_email,
        "zelle_phone": zelle_phone,
        "created_at": _now_iso(),
        "notification": notification,
    }
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$push": {"zelle_requests": request_record},
         "$set": {"zelle_requests_updated_at": _now_iso()}},
    )
    return {
        "booking_id": booking["id"],
        "request": request_record,
    }


# ─── Zelle Payment Proof — guest upload + admin review workflow ──────────
@router.post("/bookings/{booking_id}/zelle-proof")
async def submit_zelle_proof(
    booking_id: str,
    file: UploadFile = File(...),
    memo: str = Form(""),
):
    """PUBLIC endpoint — guest uploads a Zelle screenshot (bank receipt)
    proving they sent payment. Admin approves/rejects on `/admin`."""
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.get("payment_status") == "paid":
        raise HTTPException(409, "Booking is already paid")

    content = await file.read()
    if len(content) == 0 or len(content) > 10 * 1024 * 1024:
        raise HTTPException(400, "Image must be between 1 byte and 10 MB")

    ext = (file.filename or "").rsplit(".", 1)[-1].lower()
    if ext not in {"png", "jpg", "jpeg", "webp", "gif", "pdf"}:
        ext = "png"
    filename = f"zelleproof_{booking['id']}_{uuid.uuid4().hex[:12]}.{ext}"
    content_type_map = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                         "webp": "image/webp", "gif": "image/gif", "pdf": "application/pdf"}
    ctype = content_type_map.get(ext, "application/octet-stream")
    # Store in Emergent Object Storage so the proof survives deploys and
    # is served through /api/uploads/{filename} (storage.get_object).
    try:
        from storage import put_object  # noqa: PLC0415
        stored = put_object(filename, content, ctype)
    except Exception as e:  # noqa: BLE001
        logging.exception("zelle-proof object-store put failed")
        raise HTTPException(500, f"Could not save proof: {e}") from e
    if not stored:
        raise HTTPException(503, "Object storage is not available — try again in a moment.")

    proof = {
        "id": uuid.uuid4().hex[:12],
        "url": f"/api/uploads/{filename}",
        "filename": filename,
        "memo": (memo or "")[:300],
        "size": len(content),
        "status": "pending",
        "submitted_at": _now_iso(),
    }
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$push": {"zelle_proofs": proof},
         "$set": {"zelle_proof_status": "pending",
                  "zelle_proof_submitted_at": _now_iso()}},
    )
    # Owner alert — bypass quiet hours since it's a payment event
    try:
        from notifications import send_owner_sms  # noqa: PLC0415
        send_owner_sms(
            body=(
                f"🧾 Zelle proof uploaded for {booking['id']} by "
                f"{booking.get('customer_name','guest')} — review in /admin."
            ),
            kind="payment",
            force_priority=True,
        )
    except Exception as e:  # noqa: BLE001
        logging.warning("zelle-proof owner alert err: %s", e)
    return {"booking_id": booking["id"], "proof": proof}


class ZelleProofDecision(BaseModel):
    proof_id: str
    reason: Optional[str] = None


@router.get("/admin/zelle-proofs/pending")
async def list_pending_zelle_proofs(_: str = Depends(_require_admin_placeholder)):
    """Returns every booking with a pending Zelle proof awaiting admin review."""
    cursor = _db.bookings.find({
        "zelle_proof_status": "pending",
        "payment_status": {"$ne": "paid"},
    }).sort("zelle_proof_submitted_at", -1).limit(100)
    rows = []
    async for b in cursor:
        pending = [p for p in (b.get("zelle_proofs") or []) if p.get("status") == "pending"]
        if not pending:
            continue
        rows.append({
            "id": b["id"],
            "customer_name": b.get("customer_name"),
            "customer_email": b.get("customer_email"),
            "customer_phone": b.get("customer_phone"),
            "item_name": b.get("item_name"),
            "total": b.get("total"),
            "submitted_at": b.get("zelle_proof_submitted_at"),
            "proofs": pending,
        })
    return rows


@router.post("/admin/bookings/{booking_id}/zelle-proof/approve")
async def approve_zelle_proof(
    booking_id: str,
    req: ZelleProofDecision,
    _: str = Depends(_require_admin_placeholder),
):
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    proofs = booking.get("zelle_proofs") or []
    if not any(p.get("id") == req.proof_id for p in proofs):
        raise HTTPException(404, "Proof not found on this booking")
    now = _now_iso()
    await _db.bookings.update_one(
        {"id": booking["id"], "zelle_proofs.id": req.proof_id},
        {"$set": {
            "zelle_proofs.$.status": "approved",
            "zelle_proofs.$.decided_at": now,
            "zelle_proofs.$.decision_reason": req.reason or "Approved",
            "zelle_proof_status": "approved",
            "payment_status": "paid",
            "status": "confirmed",
            "updated_at": now,
        }},
    )
    await _db.payment_transactions.insert_one({
        "session_id": f"zelle-proof-{req.proof_id}",
        "provider": "zelle",
        "booking_id": booking["id"],
        "amount": float(booking.get("total") or 0),
        "currency": "usd",
        "status": "completed",
        "payment_status": "paid",
        "proof_id": req.proof_id,
        "approved_by": "admin",
        "created_at": now,
        "updated_at": now,
    })
    fresh = await _db.bookings.find_one({"id": booking["id"]})
    try:
        prefs = await _db.site_config.find_one({"_id": "main"}) or {}
        _notify_fn(_clean(dict(fresh)), prefs)
        from notifications import notify_owner_payment_received  # noqa: PLC0415
        notify_owner_payment_received(_clean(dict(fresh)), provider="zelle")
    except Exception as e:  # noqa: BLE001
        logging.warning("zelle-proof approve notify err: %s", e)
    from routes.dayof_reminders import credit_parent_for_request, thank_pay_link_recipients  # noqa: PLC0415
    await credit_parent_for_request(booking["id"])
    await thank_pay_link_recipients(booking["id"])
    return {"ok": True, "booking_id": booking["id"], "payment_status": "paid"}


@router.post("/admin/bookings/{booking_id}/zelle-proof/reject")
async def reject_zelle_proof(
    booking_id: str,
    req: ZelleProofDecision,
    _: str = Depends(_require_admin_placeholder),
):
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    now = _now_iso()
    reason = (req.reason or "Could not verify the transfer").strip()
    res = await _db.bookings.update_one(
        {"id": booking["id"], "zelle_proofs.id": req.proof_id},
        {"$set": {
            "zelle_proofs.$.status": "rejected",
            "zelle_proofs.$.decided_at": now,
            "zelle_proofs.$.decision_reason": reason,
            "zelle_proof_status": "rejected",
            "updated_at": now,
        }},
    )
    if not res.modified_count:
        raise HTTPException(404, "Proof not found")
    try:
        from notifications import send_sms, send_email  # noqa: PLC0415
        if booking.get("customer_phone"):
            send_sms(
                booking["customer_phone"],
                f"Rox Taxi: your Zelle proof on {booking['id']} wasn't verified. {reason} — please check amount + memo and re-upload at /pay/{booking['id']}.",
            )
    except Exception as e:  # noqa: BLE001
        logging.warning("zelle-proof reject notify err: %s", e)
    return {"ok": True, "booking_id": booking["id"], "payment_status": booking.get("payment_status")}


# ─── Payment Recovery / Dunning — email + SMS for bookings whose payment
# never actually reached our Stripe account (common when the preview env
# was pointing at the shared `sk_test_emergent` sandbox) ────────────────
class DunningRequest(BaseModel):
    scope: str = "stripe_test"  # 'stripe_test' | 'unpaid' | 'custom'
    booking_ids: Optional[List[str]] = None
    send_sms: bool = True
    send_email: bool = True
    note: Optional[str] = None  # extra line admin wants to prepend


async def _dunning_filter(scope: str, booking_ids: Optional[List[str]]) -> dict:
    """Translate a dunning scope into a Mongo filter.
    - stripe_test → bookings marked paid via a cs_test_ Stripe session (never hit live Stripe)
    - unpaid     → every booking that is still unpaid
    - custom     → whichever booking_ids the admin ticked
    All filters exclude cancelled bookings.
    """
    base = {"status": {"$ne": "cancelled"}}
    if scope == "custom":
        ids = [bid.upper() for bid in (booking_ids or []) if bid]
        if not ids:
            return {**base, "id": {"$in": []}}  # empty filter → zero rows
        return {**base, "id": {"$in": ids}}
    if scope == "unpaid":
        base["payment_status"] = {"$ne": "paid"}
        return base
    # stripe_test — find bookings whose only payment transaction is a
    # cs_test_* session (shared sandbox never hit the owner's real Stripe)
    tx_cursor = _db.payment_transactions.find(
        {"session_id": {"$regex": "^cs_test_"}, "payment_status": {"$in": ["paid", "completed"]}},
        projection={"booking_id": 1},
    )
    bids = []
    async for t in tx_cursor:
        if t.get("booking_id"):
            bids.append(t["booking_id"])
    if not bids:
        return {**base, "id": {"$in": []}}
    return {**base, "id": {"$in": list(set(bids))}}


@router.get("/admin/dunning/candidates")
async def dunning_candidates(scope: str = "stripe_test", limit: int = 200,
                              _: str = Depends(_require_admin_placeholder)):
    """Preview who will receive a payment-recovery nudge before firing it."""
    filt = await _dunning_filter(scope, None)
    cur = _db.bookings.find(filt).sort("booking_date", -1).limit(max(1, min(int(limit), 500)))
    rows = []
    async for b in cur:
        rows.append({
            "id": b["id"],
            "customer_name": b.get("customer_name"),
            "customer_email": b.get("customer_email"),
            "customer_phone": b.get("customer_phone"),
            "item_name": b.get("item_name"),
            "booking_date": b.get("booking_date"),
            "total": b.get("total"),
            "payment_status": b.get("payment_status"),
            "payment_method": b.get("payment_method"),
            "dunning_sent_at": b.get("dunning_sent_at"),
            "dunning_count": b.get("dunning_count", 0),
        })
    return {"scope": scope, "count": len(rows), "candidates": rows}


@router.post("/admin/dunning/send-payment-reminder")
async def send_dunning(req: DunningRequest,
                        _: str = Depends(_require_admin_placeholder)):
    """Send a payment-recovery email (+ optional SMS) to every matching
    booking. Each message contains a fresh /pay/{bookingId} link that
    routes through the CURRENT Stripe key, plus Zelle + PayPal fallbacks."""
    filt = await _dunning_filter(req.scope, req.booking_ids)
    cur = _db.bookings.find(filt).limit(500)
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    base_url = (os.environ.get("SITE_BASE_URL") or "https://roxtaxi.com").rstrip("/")
    zelle_email = (cfg.get("zelle_email") or os.environ.get("ZELLE_EMAIL") or "").strip()
    zelle_phone = (cfg.get("zelle_phone") or os.environ.get("ZELLE_PHONE") or "").strip()
    note = (req.note or "").strip()

    results = {"attempted": 0, "email_sent": 0, "sms_sent": 0, "skipped": 0, "rows": []}
    now = _now_iso()
    async for b in cur:
        results["attempted"] += 1
        row = {"id": b["id"], "email": None, "sms": None}
        if not b.get("customer_email") and not b.get("customer_phone"):
            results["skipped"] += 1
            row["skipped"] = "no contact channel"
            results["rows"].append(row)
            continue
        guest_first = (b.get("customer_name") or "there").split(" ")[0]
        pay_url = f"{base_url}/pay/{b['id']}"
        total = float(b.get("total") or 0)

        # ── Email ────────────────────────────────────────────────
        if req.send_email and b.get("customer_email"):
            subject = f"Action needed: payment not received for booking {b['id']}"
            html = f"""
            <div style="font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;padding:28px;background:#FAF9F6;">
              <div style="font-size:11px;letter-spacing:.28em;text-transform:uppercase;color:#DC2626;font-weight:800;">Payment Not Received</div>
              <h1 style="font-family:Georgia,serif;color:#0B3B5C;margin:8px 0 4px;font-size:26px;line-height:1.15;">Hi {guest_first}, we need to collect on booking {b['id']}.</h1>
              <p style="color:#64748B;font-size:14.5px;margin:14px 0 0;line-height:1.6;">
                A reconciliation of our Stripe account shows your payment of
                <strong>${total:.2f}</strong> for <em>{b.get('item_name') or 'your trip'}</em>
                never actually settled on our end. Our checkout was briefly routed through a test
                sandbox during a platform migration, so the charge may not have left your bank
                either — but <strong>we never received the money</strong>.
              </p>
              {f'<p style="color:#64748B;font-size:14px;margin:12px 0 0;line-height:1.6;background:#FFF7E6;border-left:3px solid #D4A94A;padding:12px 14px;border-radius:6px;">{note}</p>' if note else ''}
              <p style="color:#64748B;font-size:14.5px;margin:14px 0 0;line-height:1.6;">
                Please re-send payment using any option below. Your booking is <strong>held</strong>,
                not cancelled — once we see it, you're confirmed and nothing else is needed.
              </p>
              <div style="margin:22px 0;text-align:center;">
                <a href="{pay_url}" style="display:inline-block;background:#0B3B5C;color:#fff;text-decoration:none;font-weight:800;padding:14px 28px;border-radius:999px;font-size:15px;">Pay ${total:.2f} securely →</a>
                <div style="color:#94a3b8;font-size:11px;margin-top:10px;">Opens card checkout · Stripe · encrypted</div>
              </div>
              {f'''<div style="background:#fff;border:1px solid #E2E8F0;border-radius:14px;padding:16px;margin-top:8px;">
                <div style="font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:#64748B;font-weight:700;">Or Zelle (no fees)</div>
                {f'<div style="font-family:monospace;color:#0B3B5C;font-weight:600;margin-top:4px;">{zelle_email}</div>' if zelle_email else ''}
                {f'<div style="font-family:monospace;color:#0B3B5C;font-weight:600;">{zelle_phone}</div>' if zelle_phone else ''}
                <div style="font-size:11px;letter-spacing:.15em;text-transform:uppercase;color:#64748B;margin-top:10px;">Memo</div>
                <div style="font-family:monospace;color:#0B3B5C;font-weight:600;">{b['id']}</div>
                <div style="font-size:11px;color:#94a3b8;margin-top:8px;">Upload your transfer screenshot at <a href="{pay_url}" style="color:#0B3B5C;">{pay_url}</a> after sending.</div>
              </div>''' if zelle_email or zelle_phone else ''}
              <p style="color:#94a3b8;font-size:12px;margin-top:22px;">
                Questions? Reply to this email — I read every one personally.<br/>
                — Rox Taxi Service &amp; Tours · Nassau · Booking <span style="font-family:monospace;">{b['id']}</span>
              </p>
            </div>
            """
            try:
                from notifications import send_email  # noqa: PLC0415
                r = send_email(b["customer_email"], subject, html, category="dunning")
                if r.get("sent"):
                    results["email_sent"] += 1
                row["email"] = r
            except Exception as e:  # noqa: BLE001
                row["email"] = {"sent": False, "error": str(e)}

        # ── SMS ──────────────────────────────────────────────────
        if req.send_sms and b.get("customer_phone"):
            sms = (
                f"Rox Taxi: payment of ${total:.2f} for booking {b['id']} "
                f"wasn't received on our end. Please re-pay: {pay_url} "
                f"(booking still held — not cancelled)."
            )
            try:
                from notifications import send_sms  # noqa: PLC0415
                r = send_sms(b["customer_phone"], sms)
                if r.get("sent"):
                    results["sms_sent"] += 1
                row["sms"] = r
            except Exception as e:  # noqa: BLE001
                row["sms"] = {"sent": False, "error": str(e)}

        await _db.bookings.update_one(
            {"id": b["id"]},
            {"$set": {"dunning_sent_at": now, "dunning_last_scope": req.scope},
             "$inc": {"dunning_count": 1}},
        )
        results["rows"].append(row)
    return results


# ─── Reopen a completed / cancelled booking so admin can assess a
# post-trip penalty (damage, late return, no-show fee, etc.). The
# status flips back to `confirmed` + an audit entry is appended to
# `status_history[]` so the full lifecycle is preserved. ─────────────
class ReopenRequest(BaseModel):
    reason: str
    reset_payment: bool = False  # True → also flip payment_status back to unpaid


@router.post("/admin/bookings/{booking_id}/reopen")
async def reopen_booking(booking_id: str, req: ReopenRequest,
                          _: str = Depends(_require_admin_placeholder)):
    reason = (req.reason or "").strip()
    if len(reason) < 3:
        raise HTTPException(400, "Reason is required (min 3 chars)")
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    prev = booking.get("status", "unknown")
    if prev not in {"completed", "cancelled", "no_show"}:
        raise HTTPException(409, f"Booking is already open (status={prev})")

    now = _now_iso()
    history_entry = {
        "from": prev,
        "to": "confirmed",
        "reason": reason,
        "actor": "admin",
        "at": now,
        "intent": "reopen_for_penalty",
    }
    update = {
        "$set": {
            "status": "confirmed",
            "reopened_at": now,
            "reopened_reason": reason,
            "updated_at": now,
        },
        "$push": {"status_history": history_entry},
    }
    if req.reset_payment:
        update["$set"]["payment_status"] = "unpaid"
    await _db.bookings.update_one({"id": booking["id"]}, update)
    # Audit SMS to owner — this is a payment-adjacent event
    try:
        from notifications import send_owner_sms  # noqa: PLC0415
        send_owner_sms(
            body=(
                f"🔓 Reopened {booking['id']} ({prev} → confirmed) for penalty — "
                f"'{reason[:80]}'."
            ),
            kind="payment",
            force_priority=True,
        )
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "booking_id": booking["id"], "previous_status": prev}


# ─── Mark a booking complete from the admin dashboard ─────────────────
# The driver mobile app already flips bookings to `completed`, but admin
# often needs to close out a ride the driver forgot to tap (or a Zelle
# booking paid on-site). Idempotent: no-op if already completed.
class CompleteRequest(BaseModel):
    note: Optional[str] = None  # optional free-text ("Paid cash on site", "No show converted", etc.)


@router.post("/admin/bookings/{booking_id}/complete")
async def admin_complete_booking(booking_id: str, req: CompleteRequest,
                                   _: str = Depends(_require_admin_placeholder)):
    """Admin shortcut: mark a booking as completed. Appends to the
    status_history audit trail and triggers the trip-complete guest ping
    exactly once (matches the driver-mobile flow). No-op if already
    completed so repeat taps don't double-notify."""
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    prev = booking.get("status", "unknown")
    if prev == "completed":
        return {"ok": True, "already_completed": True, "booking_id": booking["id"]}

    now = _now_iso()
    history_entry = {
        "from": prev,
        "to": "completed",
        "reason": (req.note or "").strip()[:200] or "Admin marked complete",
        "actor": "admin",
        "at": now,
        "intent": "admin_complete",
    }
    update_set: Dict[str, Any] = {
        "status": "completed",
        "completed_at": now,
        "updated_at": now,
    }
    if req.note:
        update_set["admin_note"] = req.note.strip()[:200]
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": update_set, "$push": {"status_history": history_entry}},
    )

    # Fire the trip-complete guest ping (1-tap rating + driver tip top-up)
    # best-effort; failures don't block the admin action.
    fresh = await _db.bookings.find_one({"id": booking["id"]})
    try:
        if not booking.get("trip_complete_notified_at"):
            prefs = await _db.site_config.find_one({"_id": "main"}) or {}
            from notifications import notify_guest_trip_complete  # noqa: PLC0415
            report = notify_guest_trip_complete(_clean(dict(fresh)), prefs)
            await _db.bookings.update_one(
                {"id": booking["id"]},
                {"$set": {
                    "trip_complete_notified_at": now,
                    "trip_complete_notification": report,
                }},
            )
    except Exception as e:  # noqa: BLE001
        logging.warning("admin complete trip-ping failed for %s: %s", booking["id"], e)

    return {"ok": True, "booking_id": booking["id"], "previous_status": prev}


# ─── Email a payment-request link to the guest ────────────────────────
# For bookings created via phone / in-person where payment is still
# outstanding (Zelle pending, held card, etc.). Sends a one-tap pay link
# so the guest doesn't have to log in. Also usable to re-send the PDF
# invoice as an attachment when the guest claims they lost the email.
class SendPaymentEmailRequest(BaseModel):
    message: Optional[str] = None  # optional owner note shown above the pay button
    extra_emails: Optional[List[str]] = Field(None, max_length=5)  # also send to these (saved on the booking for later resends)
    include_guest: bool = True  # False → only the other emails get it


_EMAIL_OK = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$")


def clean_extra_emails(items) -> list:
    out = []
    for raw in items or []:
        e = str(raw or "").strip().lower()
        if not e:
            continue
        if not _EMAIL_OK.match(e) or len(e) > 200:
            raise HTTPException(422, f"'{e}' isn't a valid email address")
        if e not in out:
            out.append(e)
    return out[:5]


@router.post("/admin/bookings/{booking_id}/send-payment-email")
async def admin_send_payment_email(booking_id: str, req: SendPaymentEmailRequest,
                                     _: str = Depends(_require_admin_placeholder)):
    """Send a `please pay` email to the guest with a one-click Stripe
    checkout URL + the invoice PDF attached. Works whether or not the
    booking is already paid — if paid, the email becomes a thank-you
    receipt reprint. Rate-limited to once per 60s per booking to prevent
    accidental double-sends from a trigger-happy admin."""
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    to_email = (booking.get("customer_email") or "").strip()
    extras = clean_extra_emails(booking.get("payment_extra_emails")) if req.extra_emails is None else clean_extra_emails(req.extra_emails)
    recipients = [x for x in dict.fromkeys(([to_email.lower()] if req.include_guest else []) + extras) if x]
    if not recipients:
        raise HTTPException(400, "No email to send to — add another email address")

    # Rate limit — reject if sent within the last 60s.
    last_sent = booking.get("payment_email_last_sent_at")
    if last_sent:
        try:
            delta = (datetime.now(timezone.utc) - datetime.fromisoformat(last_sent.replace("Z", "+00:00"))).total_seconds()
            if delta < 60:
                raise HTTPException(429, f"Payment email already sent {int(delta)}s ago — try again in {60-int(delta)}s")
        except (ValueError, TypeError):
            pass  # malformed timestamp — allow the send

    paid = (booking.get("payment_status") or "").lower() == "paid"
    bid = booking["id"]
    total = float(booking.get("total") or booking.get("total_price") or 0)
    guest_name = booking.get("customer_name") or "there"
    item_name = booking.get("item_name") or "your booking"
    owner_note = (req.message or "").strip()[:600]

    base = "https://roxtaxi.com"
    track_url = f"{base}/track?id={bid}"
    pay_url = f"{base}/pay?id={bid}" if not paid else ""
    invoice_url = f"{base}/api/bookings/{bid}/receipt.pdf"

    subject = (
        f"Your Rox invoice {bid} — paid in full ✓"
        if paid else
        f"Complete your Rox payment — Booking {bid} · ${total:,.2f}"
    )

    pay_cta_html = "" if paid else (
        f'<a href="{pay_url}" style="display:inline-block;background:#D4A94A;color:#0B3B5C;'
        f'text-decoration:none;font-weight:800;padding:14px 28px;border-radius:999px;font-size:15px;'
        f'box-shadow:0 8px 24px rgba(212,169,74,0.35);">Pay ${total:,.2f} securely →</a>'
    )
    note_html = (
        f'<div style="background:#FBF7EF;border-left:3px solid #D4A94A;padding:12px 14px;'
        f'margin:14px 0;border-radius:8px;font-size:13px;color:#0B3B5C;">'
        f'<strong>Note from your driver:</strong> {owner_note}</div>'
        if owner_note else ""
    )

    from pdf_docs import email_letterhead, holiday_email_banner  # noqa: PLC0415
    html = f"""
    <div style="font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;padding:32px;background:#FAF9F6;">
      {email_letterhead()}{holiday_email_banner()}
      <div style="font-size:11px;letter-spacing:.28em;text-transform:uppercase;color:#D4A94A;font-weight:800;">
        {"Paid in full" if paid else "Payment pending"}
      </div>
      <h1 style="font-family:Georgia,serif;color:#0B3B5C;margin:8px 0 4px;font-size:26px;line-height:1.15;">
        Hi {guest_name.split(" ")[0]}, {"here's your receipt" if paid else "please finish your Rox booking"}.
      </h1>
      <p style="color:#64748B;font-size:14px;margin:12px 0 0;">
        {"Thanks for choosing Rox — your invoice is attached and also available online below." if paid else f"Tap the button below to pay <strong>${total:,.2f}</strong> for <strong>{item_name}</strong> (Booking {bid}). Takes about 20 seconds and uses your card securely via Stripe."}
      </p>
      {note_html}
      {'<p style="color:#0B3B5C;font-size:13px;margin:14px 0 0;background:#F0FDF4;border-radius:8px;padding:10px 14px;">&#128150; Want to thank your driver? You can add a tip on the payment page &mdash; 100% goes to your driver.</p>' if (not paid and booking.get("tip_enabled")) else ""}
      <div style="background:#fff;border:1px solid #E2E8F0;border-radius:16px;padding:22px;margin-top:18px;text-align:center;">
        <div style="font-size:11px;letter-spacing:.24em;text-transform:uppercase;color:#64748B;font-weight:700;">Booking</div>
        <div style="font-family:'JetBrains Mono',monospace;font-size:22px;color:#0B3B5C;margin-top:4px;">{bid}</div>
        <div style="color:#64748B;font-size:13px;margin-top:4px;">{item_name}</div>
        <div style="margin-top:18px;">{pay_cta_html}</div>
      </div>
      <div style="margin:22px 0 4px;">
        <a href="{invoice_url}" style="display:inline-block;background:#0B3B5C;color:#fff;text-decoration:none;font-weight:700;padding:10px 18px;border-radius:999px;font-size:13px;">Download invoice PDF</a>
        <a href="{track_url}" style="display:inline-block;margin-left:8px;background:#F1F5F9;color:#0B3B5C;text-decoration:none;font-weight:700;padding:10px 18px;border-radius:999px;font-size:13px;">Track booking</a>
      </div>
      <p style="color:#94a3b8;font-size:11px;margin-top:22px;">
        Questions? Call or WhatsApp +1 (242) 432-2587 · Rox Taxi Service &amp; Tours · Nassau, Bahamas
      </p>
    </div>
    """
    text = (
        f"Hi {guest_name},\n\n"
        + (f"Thanks for choosing Rox — your invoice for booking {bid} is attached and online: {invoice_url}\n" if paid else
           f"Please complete your Rox payment of ${total:,.2f} for booking {bid}.\n"
           f"Pay here: {pay_url}\n"
           f"Invoice: {invoice_url}\n")
        + (f"\nNote from your driver: {owner_note}\n" if owner_note else "")
        + f"\nTrack booking: {track_url}\n"
        f"Questions? WhatsApp +1 (242) 432-2587\n\n"
        f"— Rox Taxi Service & Tours"
    )

    # Attach the branded invoice PDF so the guest has an offline copy.
    attachments = []
    try:
        from pdf_utils import build_receipt_pdf  # noqa: PLC0415
        pdf_bytes = build_receipt_pdf(dict(booking))
        attachments.append({
            "filename": f"Rox-Invoice-{bid}.pdf",
            "content": pdf_bytes,
            "mime_type": "application/pdf",
        })
    except Exception as e:  # noqa: BLE001
        logging.warning("payment-email invoice attach failed for %s: %s", bid, e)

    from notifications import send_email  # noqa: PLC0415
    results = {r: send_email(r, subject, html, text, category="payment", attachments=attachments or None) for r in recipients}
    result = next((v for v in results.values() if v.get("sent")), next(iter(results.values())))
    to_email = ", ".join(recipients)

    now = _now_iso()
    await _db.bookings.update_one(
        {"id": bid},
        {"$set": {
            "payment_email_last_sent_at": now,
            "payment_email_last_result": result,
            "payment_extra_emails": extras,
        }, "$push": {
            "payment_email_log": {
                "sent_at": now,
                "to": to_email,
                "subject": subject,
                "paid_at_send": paid,
                "note": owner_note or None,
                "result": result,
                "results": {k: {"sent": bool(v.get("sent")), "error": v.get("error")} for k, v in results.items()},
            },
        }},
    )
    return {
        "ok": True,
        "booking_id": bid,
        "sent": result.get("sent", False),
        "provider": result.get("provider"),
        "error": result.get("error"),
        "to": to_email,
        "failed": [r for r, v in results.items() if not v.get("sent")],
    }


@router.post("/admin/payments/zelle-mark-paid")
async def mark_zelle_paid(req: ZelleMark, admin: str = Depends(_require_admin_placeholder)):
    """Manually mark a Zelle-paid booking as received. Updates booking status,
    logs a payment record, and fires customer + owner notifications."""
    b = await _db.bookings.find_one({"id": req.booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.get("payment_status") == "paid":
        return {"ok": True, "already_paid": True, "booking_id": b["id"]}
    now = _now_iso()
    await _db.bookings.update_one(
        {"id": b["id"]},
        {"$set": {"payment_status": "paid", "status": "confirmed", "updated_at": now}},
    )
    await _db.payment_transactions.insert_one({
        "session_id": f"zelle-{b['id']}",
        "provider": "zelle",
        "booking_id": b["id"],
        "amount": float(b.get("total") or 0),
        "currency": "usd",
        "status": "completed",
        "payment_status": "paid",
        "created_at": now,
        "updated_at": now,
    })
    fresh = await _db.bookings.find_one({"id": b["id"]})
    try:
        prefs = await _db.site_config.find_one({"_id": "main"}) or {}
        _notify_fn(_clean(dict(fresh)), prefs)
        from notifications import notify_owner_payment_received
        notify_owner_payment_received(_clean(dict(fresh)), provider="zelle")
    except Exception as e:  # noqa: BLE001
        logging.warning("notify err: %s", e)
    from routes.dayof_reminders import credit_parent_for_request, thank_pay_link_recipients  # noqa: PLC0415
    await credit_parent_for_request(b["id"])
    await thank_pay_link_recipients(b["id"])
    return {"ok": True, "booking_id": b["id"], "payment_status": "paid"}


@router.post("/admin/payments/{payment_id}/refund")
async def refund_payment(
    payment_id: str,
    body: Optional[Dict[str, Any]] = Body(None),
    admin: str = Depends(_require_admin_placeholder),
):
    """Trigger a full-or-partial refund for a Stripe or PayPal transaction.

    Request body (all optional):
      - `amount`: USD float. When omitted, refunds the full remaining
        balance (`total - already_refunded`). When present, must be
        > 0 and ≤ the remaining balance.
      - `reason`: short admin note (<= 240 chars). Lands verbatim on the
        audit entry AND on the guest's receipt email.
    """
    body = body or {}
    reason = (body.get("reason") or "").strip()[:240]
    tx = await _db.payment_transactions.find_one({"session_id": payment_id})
    if not tx:
        raise HTTPException(404, "Payment not found")
    booking = await _db.bookings.find_one({"id": tx.get("booking_id")})
    if not booking:
        raise HTTPException(404, "Related booking not found")

    already = float(booking.get("refunded_amount") or 0.0)
    amt = float(booking.get("total") or tx.get("amount") or 0.0)
    amt = round(amt - float(booking.get("processing_fee") or 0.0) - float(booking.get("tip_amount") or 0.0), 2)  # fee + tip non-refundable
    remaining = round(max(0.0, amt - already), 2)
    if remaining < 0.01:
        raise HTTPException(409, "Nothing left to refund on this booking")

    requested = body.get("amount")
    if requested is None:
        refund_amount = remaining
    else:
        try:
            refund_amount = round(float(requested), 2)
        except (TypeError, ValueError):
            raise HTTPException(400, "Invalid refund amount")
        if refund_amount <= 0:
            raise HTTPException(400, "Refund amount must be greater than zero")
        if refund_amount > remaining + 0.001:
            raise HTTPException(
                400,
                f"Refund amount ${refund_amount:.2f} exceeds remaining ${remaining:.2f}",
            )

    try:
        result = await _attempt_deposit_refund(
            booking,
            refund_amount,
            reason or "Admin-initiated refund via Payments panel",
        )
    except Exception as e:  # noqa: BLE001
        logging.exception("admin refund dispatch failed for %s", payment_id)
        raise HTTPException(502, f"Refund provider error: {e}") from e

    now = _now_iso()
    refunded_ok = bool(result.get("refunded"))
    new_already = round(already + refund_amount, 2) if refunded_ok else already
    is_now_fully_refunded = refunded_ok and (abs(amt - new_already) < 0.01)
    if refunded_ok:
        new_status = "refunded" if is_now_fully_refunded else "partially_refunded"
    else:
        new_status = booking.get("payment_status") or tx.get("payment_status") or "paid"  # failed refund: money not moved

    await _db.payment_transactions.update_one(
        {"session_id": payment_id},
        {"$set": {
            "status": new_status,
            "payment_status": new_status,
            "updated_at": now,
            "refund_info": result,
            "refund_amount": refund_amount,
            "refund_reason": reason,
        }},
    )
    booking_update: Dict[str, Any] = {
        "payment_status": new_status,
        "updated_at": now,
    }
    if refunded_ok:
        booking_update["refunded_amount"] = new_already
        booking_update["refunded_at"] = now
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": booking_update,
         "$push": {"refund_history": {
             "at": now, "amount": refund_amount,
             "actor": admin, "provider": result.get("provider"),
             "refund_id": result.get("refund_id"),
             "status": result.get("status"), "ok": refunded_ok,
             "error": result.get("error"),
             "reason": reason,
         }}},
    )

    try:
        from notifications import notify_refund_issued  # noqa: PLC0415
        prefs = await _db.site_config.find_one({"_id": "main"}) or {}
        fresh = await _db.bookings.find_one({"id": booking["id"]}) or booking
        notify_refund_issued(
            _clean(dict(fresh)),
            amount=refund_amount,
            provider=result.get("provider"),
            refund_id=result.get("refund_id"),
            ok=refunded_ok,
            error=result.get("error"),
            prefs=prefs,
            reason=reason,
        )
    except Exception as e:  # noqa: BLE001
        logging.warning("refund email dispatch failed for %s: %s", payment_id, e)

    return {
        "ok": True,
        "payment_id": payment_id,
        "amount": refund_amount,
        "reason": reason,
        "remaining_after": round(max(0.0, amt - new_already), 2),
        "refund": result,
        "payment_status": new_status,
    }


@router.post("/admin/payments/{payment_id}/resend-refund-email")
async def resend_refund_email(
    payment_id: str,
    body: Optional[Dict[str, Any]] = Body(None),
    admin: str = Depends(_require_admin_placeholder),
):
    """Re-fire the refund receipt email using the booking's most recent
    refund entry. Optional body `{reason: str}` overrides the stored
    reason on this one-off send (useful if the original was blank or
    the operator wants to clarify)."""
    override_reason = ((body or {}).get("reason") or "").strip()[:240]
    tx = await _db.payment_transactions.find_one({"session_id": payment_id})
    if not tx:
        raise HTTPException(404, "Payment not found")
    booking = await _db.bookings.find_one({"id": tx.get("booking_id")})
    if not booking:
        raise HTTPException(404, "Related booking not found")

    history = booking.get("refund_history") or []
    if not history:
        raise HTTPException(409, "No refund has been issued yet for this booking")
    last_ok = next((h for h in reversed(history) if h.get("ok")), None)
    last = last_ok or history[-1]
    reason = override_reason or (last.get("reason") or "").strip()

    try:
        from notifications import notify_refund_issued  # noqa: PLC0415
        prefs = await _db.site_config.find_one({"_id": "main"}) or {}
        report = notify_refund_issued(
            _clean(dict(booking)),
            amount=float(last.get("amount") or 0.0),
            provider=last.get("provider"),
            refund_id=last.get("refund_id"),
            ok=bool(last.get("ok")),
            error=last.get("error"),
            prefs=prefs,
            reason=reason,
        )
    except Exception as e:  # noqa: BLE001
        logging.exception("refund email resend failed for %s", payment_id)
        raise HTTPException(502, f"Email send failed: {e}") from e

    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": {"refund_email_last_resent_at": _now_iso(),
                  "refund_email_last_resent_by": admin,
                  "refund_email_last_resent_reason": reason}},
    )
    return {"ok": True, "payment_id": payment_id, "report": report,
            "amount": last.get("amount"), "reason": reason}


# ─── Bulk blackout for maintenance / hurricane / insurance days ───────
# Pick a date range + optional category filter → every matching rental
# gets the range added to (or removed from) its `blackout_dates` array.

class BulkBlackoutRequest(BaseModel):
    start_date: str  # YYYY-MM-DD inclusive
    end_date: str    # YYYY-MM-DD inclusive
    category: Optional[str] = None    # e.g. "compact" — filters rentals by exact match
    rental_ids: Optional[List[str]] = None  # explicit override; ignores category if set
    action: str = "add"  # "add" or "remove"
    reason: Optional[str] = None


@router.post("/admin/rentals/{rental_id}/blackout-reasons-bulk")
async def set_blackout_reasons_bulk(
    rental_id: str,
    payload: dict = Body(...),
    _: str = Depends(_require_admin_placeholder),
):
    """Set (or clear) the same reason across many blackout dates at once.

    Used by the collapsed-range chips in the Edit modal so admins can
    edit one reason and have every day in the visual range pick it up.
    Body: { "dates": ["YYYY-MM-DD", ...], "reason": "…" } — empty reason
    clears the reasons instead of setting them.
    """
    dates = payload.get("dates") or []
    if not isinstance(dates, list) or not dates:
        raise HTTPException(400, "dates must be a non-empty list")
    for d in dates:
        if not isinstance(d, str) or len(d) != 10 or d[4] != "-" or d[7] != "-":
            raise HTTPException(400, f"invalid ISO date: {d}")
    reason = (payload.get("reason") or "").strip()

    rental = await _db.rentals.find_one({"id": rental_id})
    if not rental:
        raise HTTPException(404, "Rental not found")
    blocked = set(rental.get("blackout_dates") or [])
    missing = [d for d in dates if d not in blocked]
    if missing:
        raise HTTPException(400, f"not in blackout list: {missing[:3]}{'…' if len(missing) > 3 else ''}")

    if reason:
        await _db.rentals.update_one(
            {"id": rental_id},
            {"$set": {f"blackout_reasons.{d}": reason for d in dates}},
        )
    else:
        await _db.rentals.update_one(
            {"id": rental_id},
            {"$unset": {f"blackout_reasons.{d}": "" for d in dates}},
        )
    return {"ok": True, "rental_id": rental_id, "dates": dates, "reason": reason or None}


@router.post("/admin/rentals/{rental_id}/blackout-reason")
async def set_blackout_reason(
    rental_id: str,
    payload: dict = Body(...),
    _: str = Depends(_require_admin_placeholder),
):
    """Set (or clear) the audit-note reason for a single blackout date on
    one rental. Enables inline reason edits from the Edit-vehicle modal
    without forcing admins to unblock + re-block just to fix a typo.

    Body: { "date": "YYYY-MM-DD", "reason": "…" }  # empty reason ⇒ clear
    """
    date = (payload.get("date") or "").strip()
    if not date or len(date) != 10 or date[4] != "-" or date[7] != "-":
        raise HTTPException(400, "date must be an ISO YYYY-MM-DD string")
    reason = (payload.get("reason") or "").strip()

    rental = await _db.rentals.find_one({"id": rental_id})
    if not rental:
        raise HTTPException(404, "Rental not found")
    # Only allow reasons on dates that are actually blocked — prevents
    # ghost reasons on unblocked days.
    if date not in (rental.get("blackout_dates") or []):
        raise HTTPException(400, f"{date} is not in this vehicle's blackout list")

    if reason:
        await _db.rentals.update_one({"id": rental_id}, {"$set": {f"blackout_reasons.{date}": reason}})
    else:
        await _db.rentals.update_one({"id": rental_id}, {"$unset": {f"blackout_reasons.{date}": ""}})
    return {"ok": True, "rental_id": rental_id, "date": date, "reason": reason or None}


@router.post("/admin/rentals/bulk-blackout")
async def rentals_bulk_blackout(req: BulkBlackoutRequest, _: str = Depends(_require_admin_placeholder)):
    from datetime import date, timedelta as _td
    try:
        start = date.fromisoformat(req.start_date)
        end = date.fromisoformat(req.end_date)
    except Exception as e:
        raise HTTPException(400, f"Invalid date: {e}") from e
    if end < start:
        raise HTTPException(400, "end_date must be on or after start_date")
    if (end - start).days > 365:
        raise HTTPException(400, "Range too large (max 365 days per bulk action)")

    dates = [(start + _td(days=i)).isoformat() for i in range((end - start).days + 1)]
    action = (req.action or "add").lower()
    if action not in {"add", "remove"}:
        raise HTTPException(400, "action must be 'add' or 'remove'")

    # Build filter — explicit ids win; else category equality; else all rentals.
    match: dict = {}
    if req.rental_ids:
        match["id"] = {"$in": req.rental_ids}
    elif req.category:
        # Category on rentals is stored on the `body`/`category` field varies;
        # match both to keep the UX forgiving.
        match["$or"] = [{"category": req.category}, {"body": req.category}]

    rentals = await _db.rentals.find(match).to_list(500)
    if not rentals:
        return {"ok": True, "affected": 0, "dates": dates, "action": action, "note": "No matching rentals."}

    update: dict = {}
    if action == "add":
        update["$addToSet"] = {"blackout_dates": {"$each": dates}}
        # Also stamp the reason (audit note) against every date in the range
        # so admins can hover a blocked date later and see WHY. Stored as a
        # `blackout_reasons` map on each rental keyed by ISO date.
        if req.reason and (req.reason or "").strip():
            update["$set"] = {
                f"blackout_reasons.{d}": (req.reason or "").strip()
                for d in dates
            }
    else:
        update["$pull"] = {"blackout_dates": {"$in": dates}}
        # Wipe the associated reasons so unblocked days don't leave orphan
        # audit notes behind. `$unset` uses dotted keys just like the $set
        # in the add-branch above.
        update["$unset"] = {f"blackout_reasons.{d}": "" for d in dates}
    result = await _db.rentals.update_many({"id": {"$in": [r["id"] for r in rentals]}}, update)

    return {
        "ok": True,
        "affected": result.modified_count,
        "target_count": len(rentals),
        "dates": dates,
        "action": action,
        "reason": req.reason,
    }


# ─── Website content panel ─────────────────────────────────────────────
class ContentUpdate(BaseModel):
    hero_taglines: Optional[List[str]] = None
    about_copy: Optional[str] = None
    cancellation_policy_text: Optional[str] = None
    faq: Optional[List[Dict[str, str]]] = None  # [{q, a}, ...]


@router.get("/admin/content")
async def get_content(admin: str = Depends(_require_admin_placeholder)):
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    return cfg.get("content") or {
        "hero_taglines": [],
        "about_copy": "",
        "cancellation_policy_text": "Cancel 48+ hours before service to receive a refund minus a 15% cancellation fee. Within 48 hours: non-refundable.",
        "faq": [],
    }


@router.patch("/admin/content")
async def update_content(patch: ContentUpdate, admin: str = Depends(_require_admin_placeholder)):
    updates = {k: v for k, v in patch.dict(exclude_unset=True).items() if v is not None}
    if not updates:
        raise HTTPException(400, "No fields to update")
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    content = cfg.get("content") or {}
    content.update(updates)
    await _db.site_config.update_one({"_id": "main"}, {"$set": {"content": content, "updated_at": _now_iso()}}, upsert=True)
    return content


# ═══ end Payments + Content panel endpoints ═══════════════════════════════


# ---- request models ---------------------------------------------------------
class BookingStatusUpdate(BaseModel):
    status: str


class DepositUpdate(BaseModel):
    status: str  # 'released' | 'forfeited' | 'held'
    reason: Optional[str] = None
    auto_refund: bool = True


class ItemUpsert(BaseModel):
    name: str
    description: str
    price: float
    duration: Optional[str] = None
    image_url: Optional[str] = None
    category: Optional[str] = None
    seats: Optional[int] = None
    active: bool = True
    # Rental-specific fields — surfaced on rental cards.
    year: Optional[int] = None
    make: Optional[str] = None
    model: Optional[str] = None
    color: Optional[str] = None
    body: Optional[str] = None
    # Taxi-specific
    route: Optional[str] = None
    # Tour-specific
    location: Optional[str] = None
    featured: Optional[bool] = None
    # Optional external booking link — surfaces a "Book on official site ↗"
    # secondary CTA on the public tour card. Useful for excursions run by
    # third-party operators (Atlantis Aquaventure, Blue Lagoon, etc.).
    external_booking_url: Optional[str] = None
    # Per-vehicle blackout dates (rentals only). Each entry is a YYYY-MM-DD
    # string; booking creation refuses any day in this list, blocking the car
    # while it's in maintenance / already reserved by an offline customer.
    blackout_dates: Optional[List[str]] = None
    # ── Per-person tour pricing (kids/toddlers) ──────────────────────────
    # When child_price > 0 the booking modal shows Adults / Kids / Toddlers
    # inputs and totals as (adults × price) + (kids × child_price). Toddlers
    # under `child_free_under` ride free; kids up to `child_age_max` pay the
    # child rate. Only relevant for kind="tours".
    child_price: Optional[float] = None
    child_age_max: Optional[int] = None
    child_free_under: Optional[int] = None
    # ── Optional taxi add-on (tours only) ────────────────────────────────
    # Per-tour toggle to offer round-trip taxi as an optional add-on at
    # checkout. When `taxi_addon_forced` is true the fee is auto-included
    # (no guest choice); otherwise the guest sees a checkbox.
    # `taxi_addon_price_mode`: "flat" (price applied once) or "per_person"
    # (price × total passengers).
    city_tour: Optional[bool] = None  # True = processing fee instead of VAT
    taxi_addon_enabled: Optional[bool] = None
    taxi_addon_price: Optional[float] = None
    taxi_addon_price_mode: Optional[str] = None  # "flat" | "per_person"
    taxi_addon_forced: Optional[bool] = None
    taxi_addon_label: Optional[str] = None
    # A/B test — when `taxi_addon_ab_enabled` is True the booking flow rolls
    # a 50/50 coin per session and shows either `taxi_addon_label` (variant A)
    # or `taxi_addon_label_b` (variant B). The chosen variant is recorded on
    # the booking so the analytics dashboard can pick the winner.
    taxi_addon_ab_enabled: Optional[bool] = None
    taxi_addon_label_b: Optional[str] = None


class HomeSlideUpsert(BaseModel):
    title: str
    subtitle: Optional[str] = ""
    image_url: str
    order: int = 0
    active: bool = True
    # Optional external booking / info link surfaced as a per-slide CTA on
    # the home hero. Empty string hides the CTA.
    link_url: Optional[str] = None
    link_label: Optional[str] = None


class PriceUpdate(BaseModel):
    price: float
    reason: Optional[str] = None


class SiteConfigUpdate(BaseModel):
    dolphin_slides: Optional[List[str]] = Field(None, max_length=12)
    online_discount_enabled: Optional[bool] = None
    online_discount_usd: Optional[float] = Field(None, ge=0, le=500)
    online_discount_pct: Optional[float] = Field(None, ge=0, le=50)
    online_discount_min_usd: Optional[float] = Field(None, ge=0, le=5000)
    processing_fee_pct: Optional[float] = Field(None, ge=0, le=30)
    vat_pct: Optional[float] = Field(None, ge=0, le=30)
    zelle_email: Optional[str] = None
    zelle_phone: Optional[str] = None
    facebook_url: Optional[str] = None
    messenger_url: Optional[str] = None
    phone: Optional[str] = None
    whatsapp_number: Optional[str] = None
    paypal_me_url: Optional[str] = None
    tripadvisor_url: Optional[str] = None
    google_reviews_url: Optional[str] = None
    logo_url: Optional[str] = None
    holiday_mode: Optional[str] = Field(None, pattern="^(auto|on|off)$")
    holiday_promo_code: Optional[str] = Field(None, max_length=24)
    holiday_promo_pct: Optional[float] = Field(None, ge=0, le=50)
    notify_email_enabled: Optional[bool] = None
    notify_sms_enabled: Optional[bool] = None
    # Global master switch — when False, the per-tour taxi add-on is hidden
    # everywhere on the booking flow (per-tour toggle is still respected but
    # requires this master switch to actually surface the option).
    taxi_addon_master_enabled: Optional[bool] = None
    # Admin-editable preset list of common blackout reasons (Hurricane,
    # Maintenance, Insurance renewal, Sold, Detailing…) surfaced as a
    # datalist on the inline reason editor so staff don't have to retype
    # the same string across dozens of ranges.
    blackout_reason_presets: Optional[list] = None
    # ─── Search-engine verification codes (SEO) ──────────────────────
    # Pasted by the owner from each webmaster console. Injected as
    # <meta name="…" content="…"> by frontend/src/components/SeoVerification.jsx.
    google_verification: Optional[str] = None
    bing_verification: Optional[str] = None
    yandex_verification: Optional[str] = None
    pinterest_verification: Optional[str] = None
    facebook_verification: Optional[str] = None
    norton_verification: Optional[str] = None
    # ─── Google Places API (real-reviews auto-sync) ──────────────────
    # Populated by the owner. The 6-hourly cron only fires when BOTH are
    # set; otherwise the sync path stays dormant with no upstream call.
    google_places_api_key: Optional[str] = None
    google_places_server_key: Optional[str] = None
    google_place_id: Optional[str] = None
    google_review_url: Optional[str] = None
    # ─── Warm-lead discount nudge (returning-visitor promo) ──────────
    # Surfaced inside the chat panel when a visitor's session count is 3+
    # (see ChatWidget.jsx warm-lead logic). All four fields are optional;
    # when `warm_lead_promo_enabled` is False (or the code is blank), the
    # card is hidden client-side and no impression is tracked.
    warm_lead_promo_enabled: Optional[bool] = None
    warm_lead_promo_code: Optional[str] = None
    warm_lead_promo_discount_pct: Optional[int] = None
    warm_lead_promo_description: Optional[str] = None
    # ─── Backup driver roster (fleet reassign roster) ────────────────
    # List of {name, phone} entries. The Admin "Reassign to backup"
    # button reads this list, lets the owner pick one on the spot, and
    # texts the chosen driver a fresh dispatch SMS. Scales the fleet
    # without any code changes when new drivers join or leave.
    backup_drivers: Optional[List[Dict[str, str]]] = None


class ContactMessageStatusUpdate(BaseModel):
    status: str  # 'new' | 'replied' | 'archived'


class GroupInquiryStatusUpdate(BaseModel):
    status: str


# ---- Dependency shim so this router can reuse server.py's require_admin ----
# Defined UP HERE (before any endpoint) so `Depends(_admin_dep)` in
# decorator signatures further down resolves at module import time.
async def _admin_dep(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_csrf_token: Optional[str] = Header(None, alias="X-CSRF-Token"),
) -> str:
    if _require_admin is None:
        raise HTTPException(500, "Admin dependency not configured")
    return await _require_admin(request, authorization, x_csrf_token)


@router.get("/admin/analytics/addon-attach-rate")
async def admin_addon_attach_rate(days: int = 30, _: str = Depends(_admin_dep)):
    """Which popular add-ons are actually converting?

    For every taxi service that ships an `addons` catalog, groups the
    last N days of taxi bookings by service and counts how many of them
    ticked each add-on. Attach rate = attached / total_bookings for
    that service. `recommended: true` fires when attach_rate >= 25 and
    at least 4 guests picked it (guards against noise from tiny
    samples). Sorted by attach-rate desc so the winners bubble up.
    """
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    since = (_dt.now(_tz.utc) - _td(days=max(1, days))).isoformat()

    # Fetch the full taxi-service catalog once so we can label rows +
    # emit zero-attach rows for add-ons no one has picked yet.
    services = await _db.taxi_services.find({}).to_list(300)
    svc_by_id = {s.get("id"): s for s in services}

    # Aggregate bookings by service_id
    pipeline = [
        {"$match": {"service_type": "taxi", "created_at": {"$gte": since}}},
        {"$group": {
            "_id": "$item_id",
            "total_bookings": {"$sum": 1},
            "addons_lists": {"$push": {"$ifNull": ["$addons_selected", []]}},
        }},
    ]
    rows = []
    async for row in _db.bookings.aggregate(pipeline):
        item_id = row["_id"]
        svc = svc_by_id.get(item_id) or {}
        catalog_addons = svc.get("addons") or []
        # flatten attach counts + revenue per addon_id
        counts = {}
        revenue = {}
        for lst in row.get("addons_lists") or []:
            for a in (lst or []):
                aid = a.get("id")
                if not aid:
                    continue
                counts[aid] = counts.get(aid, 0) + 1
                revenue[aid] = revenue.get(aid, 0.0) + float(a.get("fee") or 0)
        total = int(row["total_bookings"])
        for a in catalog_addons:
            aid = a.get("id")
            attaches = counts.get(aid, 0)
            rate = round((attaches / total) * 100, 1) if total > 0 else 0.0
            rows.append({
                "addon_id": aid,
                "addon_label": a.get("label", aid),
                "addon_price": float(a.get("price") or 0),
                "addon_price_mode": (a.get("price_mode") or "flat"),
                "service_id": item_id,
                "service_name": svc.get("name") or item_id,
                "total_bookings": total,
                "attaches": attaches,
                "attach_rate_pct": rate,
                "revenue": round(revenue.get(aid, 0.0), 2),
                "recommended": rate >= 25.0 and attaches >= 4,
            })

    # Also surface add-ons whose parent service has ZERO bookings in
    # the window so admins see the full catalog + a 0% row instead of
    # "did I break something?"
    seen = {(r["service_id"], r["addon_id"]) for r in rows}
    for s in services:
        addons = s.get("addons") or []
        for a in addons:
            key = (s.get("id"), a.get("id"))
            if key in seen:
                continue
            rows.append({
                "addon_id": a.get("id"),
                "addon_label": a.get("label", a.get("id")),
                "addon_price": float(a.get("price") or 0),
                "addon_price_mode": (a.get("price_mode") or "flat"),
                "service_id": s.get("id"),
                "service_name": s.get("name") or s.get("id"),
                "total_bookings": 0,
                "attaches": 0,
                "attach_rate_pct": 0.0,
                "revenue": 0.0,
                "recommended": False,
            })

    rows.sort(key=lambda r: (-r["attach_rate_pct"], -r["attaches"], -r["revenue"]))
    total_attaches = sum(r["attaches"] for r in rows)
    total_revenue = round(sum(r["revenue"] for r in rows), 2)
    winners = [r for r in rows if r["recommended"]]
    return {
        "days": days,
        "rows": rows,
        "totals": {
            "attaches": total_attaches,
            "revenue": total_revenue,
            "winners": len(winners),
        },
        "generated_at": _now_iso(),
    }


@router.post("/admin/reviews/{review_id}/reply-draft/regenerate")
async def admin_regenerate_reply_draft(review_id: str, _: str = Depends(_admin_dep)):
    """Re-draft the owner-reply for a Google review — useful when the
    first draft feels off or after the owner tweaks their tone. Delegates
    to the shared helper defined in routes/cron.py to keep the prompt
    logic in one place."""
    from routes.cron import generate_review_reply_draft
    doc = await _db.reviews.find_one({"id": review_id})
    if not doc:
        raise HTTPException(404, "Review not found")
    draft = await generate_review_reply_draft(doc)
    await _db.reviews.update_one(
        {"id": review_id},
        {"$set": {
            "owner_reply_draft": draft,
            "owner_reply_generated_at": _now_iso(),
        }},
    )
    return {"review_id": review_id, "owner_reply_draft": draft}


class ReplyDraftUpdate(BaseModel):
    owner_reply_draft: str


def _name_regex(author: str) -> Optional[str]:
    parts = [p for p in re.split(r"\s+", (author or "").strip()) if p.isalpha() or len(p) > 1]
    if not parts:
        return None
    first = re.escape(parts[0].strip("."))
    if len(parts) == 1:
        return f"^{first}\\b"
    last = parts[-1].strip(".")
    return f"^{first}\\b.*\\b{re.escape(last[0])}" if len(last) == 1 else f"^{first}\\b.*\\b{re.escape(last)}\\b"


@router.get("/admin/reviews/{review_id}/thank-you/matches")
async def admin_thank_you_matches(review_id: str, q: Optional[str] = None, _: str = Depends(_admin_dep)):
    rev = await _db.reviews.find_one({"id": review_id}, {"_id": 0, "author_name": 1})
    if not rev:
        raise HTTPException(404, "Review not found")
    q = (q or "").strip()[:60]
    if q:
        digits = re.sub(r"\D", "", q)
        who = ({"customer_phone": {"$regex": re.escape(digits[-7:])}} if len(digits) >= 4
               else {"$or": [{"customer_name": {"$regex": re.escape(q), "$options": "i"}}, {"id": q.upper()}]})
    else:
        rx = _name_regex(rev.get("author_name") or "")
        if not rx:
            return {"matches": []}
        who = {"customer_name": {"$regex": rx, "$options": "i"}}
    rows = await _db.bookings.find(
        {**who, "customer_phone": {"$nin": [None, ""]}, "status": {"$ne": "cancelled"}},
        {"_id": 0, "id": 1, "customer_name": 1, "customer_phone": 1, "item_name": 1, "booking_date": 1},
    ).sort("booking_date", -1).to_list(5)
    return {"matches": rows}


class ThankYouReq(BaseModel):
    booking_id: str
    message: Optional[str] = Field(None, max_length=600)


async def _thank_you_ctx(review_id: str, booking_id: str):
    rev = await _db.reviews.find_one({"id": review_id}, {"_id": 0})
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0})
    if not rev or not b:
        raise HTTPException(404, "Review or booking not found")
    if not (b.get("customer_phone") or "").strip():
        raise HTTPException(400, "That booking has no phone number")
    return rev, b


@router.post("/admin/reviews/{review_id}/thank-you/draft")
async def admin_thank_you_draft(review_id: str, req: ThankYouReq, _: str = Depends(_admin_dep)):
    from routes.cron import generate_thank_you_text  # noqa: PLC0415
    rev, b = await _thank_you_ctx(review_id, req.booking_id)
    return {"message": await generate_thank_you_text(rev, b)}


@router.post("/admin/reviews/{review_id}/thank-you/send")
async def admin_thank_you_send(review_id: str, req: ThankYouReq, admin: str = Depends(_admin_dep)):
    msg = (req.message or "").strip()
    if not msg:
        raise HTTPException(400, "Message is empty")
    rev, b = await _thank_you_ctx(review_id, req.booking_id)
    if rev.get("thank_you_sent_at"):
        raise HTTPException(409, "A thank-you was already texted for this review")
    from notifications import send_sms  # noqa: PLC0415
    r = await asyncio.to_thread(send_sms, b["customer_phone"], msg)
    if not r.get("sent"):
        raise HTTPException(502, f"Text failed: {r.get('error') or 'unknown'}")
    await _db.reviews.update_one({"id": review_id}, {"$set": {
        "thank_you_sent_at": _now_iso(), "thank_you_booking_id": b["id"],
        "thank_you_to": b.get("customer_name"), "thank_you_text": msg, "thank_you_by": admin}})
    return {"sent": True, "to": b["customer_phone"]}


@router.put("/admin/reviews/{review_id}/reply-draft")
async def admin_save_reply_draft(review_id: str, req: ReplyDraftUpdate, _: str = Depends(_admin_dep)):
    """Persist manual owner edits to a reply draft so the copy button
    always paints the latest tweaked version."""
    res = await _db.reviews.update_one(
        {"id": review_id},
        {"$set": {
            "owner_reply_draft": (req.owner_reply_draft or "")[:1200],
            "owner_reply_edited_at": _now_iso(),
        }},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Review not found")
    return {"review_id": review_id, "saved": True}


@router.get("/admin/reviews/inbox")
async def admin_reviews_inbox(_: str = Depends(_admin_dep)):
    """5-star reviews that haven't been replied to on Google yet.

    Powers the "Reviews Inbox" landing card on /admin — turns the
    reply-to-Google ritual into a 30-second-a-morning chore instead
    of a "when I remember" one. Sorted by most-recent first so today's
    reviewers get their thank-you first."""
    cursor = _db.reviews.find({
        "active": {"$ne": False},
        "source": "google",
        "rating": {"$gte": 5},
        "owner_reply_posted_at": {"$in": [None, ""]},
    }).sort("created_at", -1)
    docs = await cursor.to_list(20)
    reviews = [_clean(d) for d in docs]
    return {
        "count": len(reviews),
        "reviews": reviews,
        "generated_at": _now_iso(),
    }


# ============================================================================
# Booking management — MUST be registered BEFORE the /admin/{kind} catch-all
# ============================================================================

@router.get("/admin/bookings")
async def admin_list_bookings(_: str = Depends(_admin_dep)):
    docs = await _db.bookings.find({}).sort("created_at", -1).to_list(1000)
    return [_clean(d) for d in docs]


@router.patch("/admin/bookings/{booking_id}/status")
async def admin_update_status(booking_id: str, req: BookingStatusUpdate, _: str = Depends(_admin_dep)):
    res = await _db.bookings.update_one(
        {"id": booking_id.upper()},
        {"$set": {"status": req.status, "updated_at": _now_iso()}},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Booking not found")
    doc = await _db.bookings.find_one({"id": booking_id.upper()})
    # Fire the trip-complete guest ping when admins flip status to
    # `completed` from the desktop — same logic as the driver mobile app.
    if req.status == "completed" and not doc.get("trip_complete_notified_at"):
        try:
            from server import _fire_trip_complete_ping  # avoid circular import at module load
            await _fire_trip_complete_ping(doc)
            doc = await _db.bookings.find_one({"id": booking_id.upper()})
        except Exception:  # noqa: BLE001
            pass
    return _clean(doc)


@router.patch("/admin/bookings/{booking_id}/deposit")
async def admin_update_deposit(booking_id: str, req: DepositUpdate, admin_email: str = Depends(_admin_dep)):
    """Release the deposit back to the customer, or forfeit it (damage/late/etc.).

    When auto_refund=True on release we call payments_module.attempt_deposit_refund
    to send the money back via the same provider used for the original booking.
    """
    valid = {"held", "released", "forfeited"}
    if req.status not in valid:
        raise HTTPException(422, f"status must be one of {sorted(valid)}")
    doc = await _db.bookings.find_one({"id": booking_id.upper()})
    if not doc:
        raise HTTPException(404, "Booking not found")
    if not doc.get("deposit_amount"):
        raise HTTPException(400, "This booking has no security deposit")

    now = _now_iso()
    update: Dict[str, Any] = {
        "deposit_status": req.status,
        "deposit_updated_at": now,
        "deposit_updated_by": admin_email,
        "updated_at": now,
    }
    if req.reason:
        update["deposit_reason"] = req.reason
    if req.status == "released":
        update["deposit_released_at"] = now
    elif req.status == "forfeited":
        update["deposit_forfeited_at"] = now

    refund_info: Dict[str, Any] = {}
    if req.status == "released" and req.auto_refund:
        refund_info = await _attempt_deposit_refund(
            booking=doc,
            amount=float(doc["deposit_amount"]),
            reason=req.reason or "Deposit released — vehicle returned in good condition",
        )
        update["deposit_refund_provider"] = refund_info.get("provider")
        update["deposit_refund_status"] = "succeeded" if refund_info.get("refunded") else "failed"
        if refund_info.get("refund_id"):
            update["deposit_refund_id"] = refund_info["refund_id"]
        if refund_info.get("error"):
            update["deposit_refund_error"] = refund_info["error"]

    await _db.bookings.update_one({"id": booking_id.upper()}, {"$set": update})
    doc = await _db.bookings.find_one({"id": booking_id.upper()})
    result = _clean(doc)
    if refund_info:
        result["refund_info"] = refund_info
    return result


@router.post("/admin/bookings/{booking_id}/resend-invoice")
async def admin_resend_invoice(booking_id: str, _: str = Depends(_admin_dep)):
    """One-tap resend of just the paid invoice (not the full confirmation).

    Only valid for `payment_status == "paid"` bookings. Reuses
    `notify_booking_confirmed` so the attached PDF is the same branded
    invoice guests get on first payment. Stamps `invoice_resent_at` so
    admins can see when the last manual resend fired.
    """
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if (booking.get("payment_status") or "").lower() != "paid":
        raise HTTPException(400, "Invoice is only available after payment is confirmed.")
    prefs = {"notify_email_enabled": True, "notify_sms_enabled": True}
    try:
        report = _notify_fn(_clean(dict(booking)), prefs)
    except Exception as e:  # noqa: BLE001
        logging.warning("resend invoice err: %s", e)
        raise HTTPException(500, f"Invoice send error: {e}") from e
    sent_at = _now_iso()
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": {"invoice_resent_at": sent_at, "invoice_resent_report": report}},
    )
    return {"booking_id": booking["id"], "report": report, "sent_at": sent_at}


@router.post("/admin/bookings/{booking_id}/resend-notification")
async def admin_resend_notification(booking_id: str, body: Optional[Dict[str, Any]] = None, _: str = Depends(_admin_dep)):
    """Manually re-send the booking-confirmation email + SMS.

    Body: `{ "force": bool }` — bypasses the notify_email_enabled/notify_sms_enabled
    site-config toggles when true.
    """
    booking = await _db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    force = bool((body or {}).get("force"))
    if force:
        prefs = {"notify_email_enabled": True, "notify_sms_enabled": True}
    else:
        prefs = await _db.site_config.find_one({"_id": "main"}) or {}
    try:
        report = _notify_fn(_clean(dict(booking)), prefs)
    except Exception as e:  # noqa: BLE001
        logging.warning("resend notify err: %s", e)
        raise HTTPException(500, f"Notification error: {e}") from e
    notified_at = _now_iso()
    await _db.bookings.update_one(
        {"id": booking["id"]},
        {"$set": {"notification_status": report, "notified_at": notified_at}},
    )
    return {"booking_id": booking["id"], "notification_status": report, "notified_at": notified_at, "forced": force}


@router.get("/admin/stats")
async def admin_stats(_: str = Depends(_admin_dep)):
    total = await _db.bookings.count_documents({})
    paid = await _db.bookings.count_documents({"payment_status": "paid"})
    pending = await _db.bookings.count_documents({"status": {"$in": ["pending_payment", "confirmed"]}})
    active = await _db.bookings.count_documents({"status": {"$in": ["driver_assigned", "en_route"]}})
    revenue_cursor = _db.bookings.aggregate([
        {"$match": {"payment_status": "paid"}},
        {"$group": {"_id": None, "sum": {"$sum": "$total"}}},
    ])
    revenue_docs = await revenue_cursor.to_list(1)
    revenue = revenue_docs[0]["sum"] if revenue_docs else 0

    deposits_held = await _db.bookings.count_documents({"deposit_status": "held", "deposit_amount": {"$gt": 0}})
    deposits_released = await _db.bookings.count_documents({"deposit_status": "released"})
    deposits_forfeited = await _db.bookings.count_documents({"deposit_status": "forfeited"})
    held_cursor = _db.bookings.aggregate([
        {"$match": {"deposit_status": "held", "deposit_amount": {"$gt": 0}}},
        {"$group": {"_id": None, "sum": {"$sum": "$deposit_amount"}}},
    ])
    held_docs = await held_cursor.to_list(1)
    deposits_held_amount = held_docs[0]["sum"] if held_docs else 0

    return {
        "total": total, "paid": paid, "pending": pending, "active": active,
        "revenue": revenue,
        "deposits_held": deposits_held,
        "deposits_released": deposits_released,
        "deposits_forfeited": deposits_forfeited,
        "deposits_held_amount": deposits_held_amount,
    }


@router.get("/admin/auth/methods-summary")
async def admin_auth_methods_summary(_: str = Depends(_admin_dep)):
    """
    Login-method breakdown for the Admin Dashboard.

    Returns lifetime user counts by signup provider (google / email / both)
    plus a 30-day active-login breakdown from `user_sessions`. This lets the
    owner see which auth method actually converts and drives return visits —
    e.g. "60% of my logins this month came via Google, so keep that tab first".
    """
    # ── Lifetime signup breakdown by provider on the users doc ────────
    pipeline_users = [
        {"$group": {"_id": {"$ifNull": ["$provider", "email"]}, "count": {"$sum": 1}}}
    ]
    provider_docs = await _db.users.aggregate(pipeline_users).to_list(None)
    by_provider = {d["_id"]: d["count"] for d in provider_docs}
    total_users = sum(by_provider.values())
    google_only = by_provider.get("google", 0)
    email_only = by_provider.get("email", 0)
    both_users = by_provider.get("both", 0)
    # Anyone who CAN log in via Google (Google-only signups + linked-both accounts)
    google_users = google_only + both_users
    email_users = email_only + both_users

    # ── 30-day active login breakdown from user_sessions ──────────────
    cutoff = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    pipeline_sessions = [
        {"$match": {"created_at": {"$gte": cutoff}}},
        {"$group": {"_id": {"$ifNull": ["$auth_method", "unknown"]}, "count": {"$sum": 1}}},
    ]
    session_docs = await _db.user_sessions.aggregate(pipeline_sessions).to_list(None)
    sessions_by_method = {d["_id"]: d["count"] for d in session_docs}
    sessions_30d_total = sum(sessions_by_method.values())

    # ── New signups in the last 30 days (activity trend) ──────────────
    new_signups_30d = await _db.users.count_documents({"created_at": {"$gte": cutoff}})

    return {
        "total_users": total_users,
        "google_users": google_users,
        "email_users": email_users,
        "google_only": google_only,
        "email_only": email_only,
        "both_users": both_users,
        "sessions_30d": {
            "total": sessions_30d_total,
            "google": sessions_by_method.get("google", 0),
            "email": sessions_by_method.get("email", 0),
        },
        "new_signups_30d": new_signups_30d,
    }


async def _ab_test_stats() -> list[dict]:
    """Compute the last-30d A/B variant stats block shared by
    /admin/photo-nudge-stats and its lightweight recompute sibling."""
    cutoff_30d = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()

    def _pct(part, whole):
        return round((part / whole) * 100, 1) if whole > 0 else 0.0

    async def _variant_stats(v: str):
        nudges = await _db.bookings.count_documents({
            "photo_nudge_sent_at": {"$gte": cutoff_30d},
            "photo_nudge_variant": v,
        })
        attributed = await _db.gallery_submissions.count_documents({
            "attributed_nudge_sent_at": {"$gte": cutoff_30d},
            "attributed_nudge_variant": v,
        })
        return {
            "variant": v,
            "label": "24h send" if v == "A" else "3-day send",
            "nudges_sent": nudges,
            "attributed_submissions": attributed,
            "conversion_pct": _pct(attributed, nudges),
        }

    return [await _variant_stats("A"), await _variant_stats("B")]


@router.get("/admin/photo-nudge-stats/ab-significance")
async def admin_ab_significance_recompute(_: str = Depends(_admin_dep)):
    """Live re-compute of the A/B test's variant conversion + statistical
    significance. Called by the admin dashboard when the owner taps a
    variant card so the "Ship the winner" hint updates without a full page
    reload. Returns only the ab_test + ab_significance blocks so it's fast
    (< 30ms) even with hundreds of thousands of bookings."""
    ab = await _ab_test_stats()
    return {
        "ab_test": ab,
        "ab_significance": _compute_ab_significance(ab),
        "recomputed_at": _now_iso(),
    }


@router.get("/admin/photo-nudge-stats")
async def admin_photo_nudge_stats(_: str = Depends(_admin_dep)):
    """Post-trip photo-nudge funnel stats.

    Counts how many `photo_nudge_sent_at` timestamps landed on bookings vs
    how many `gallery_submissions` came back attributed to a nudge (via the
    submitter_email → booking match window recorded at submit-time).

    Windows:
      - lifetime: all-time counts + conversion %
      - last_30d: rolling 30-day counts + conversion %
    """
    now = datetime.now(timezone.utc)
    cutoff_30d = (now - timedelta(days=30)).isoformat()

    lifetime_nudges = await _db.bookings.count_documents({"photo_nudge_sent_at": {"$exists": True}})
    lifetime_attributed = await _db.gallery_submissions.count_documents({"attributed_nudge_booking_id": {"$exists": True}})

    recent_nudges = await _db.bookings.count_documents({"photo_nudge_sent_at": {"$gte": cutoff_30d}})
    recent_attributed = await _db.gallery_submissions.count_documents({"attributed_nudge_sent_at": {"$gte": cutoff_30d}})

    total_submissions_30d = await _db.gallery_submissions.count_documents({"created_at": {"$gte": cutoff_30d}})

    def _pct(part, whole):
        return round((part / whole) * 100, 1) if whole > 0 else 0.0

    # ── A/B variant breakdown (last 30 days) ──────────────────────────
    # Variant A = 24h send window (control), Variant B = 3-day send window.
    # Shared helper — also used by /admin/photo-nudge-stats/ab-significance
    # so the live-recompute endpoint returns identical numbers.
    ab = await _ab_test_stats()

    # ── Statistical significance for the A/B test ─────────────────────
    # Two-proportion z-test at 95% confidence, plus a sample-size estimate
    # for 80% power at the currently-observed effect size. Gives the owner a
    # concrete "wait until you have N more nudges per arm" hint instead of a
    # vague "keep going".
    ab_significance = _compute_ab_significance(ab)

    return {
        "lifetime": {
            "nudges_sent": lifetime_nudges,
            "attributed_submissions": lifetime_attributed,
            "conversion_pct": _pct(lifetime_attributed, lifetime_nudges),
        },
        "last_30d": {
            "nudges_sent": recent_nudges,
            "attributed_submissions": recent_attributed,
            "total_submissions": total_submissions_30d,
            "conversion_pct": _pct(recent_attributed, recent_nudges),
            "attributed_share_pct": _pct(recent_attributed, total_submissions_30d),
        },
        "ab_test": ab,
        "ab_significance": ab_significance,
    }


def _compute_ab_significance(ab: list[dict]) -> dict:
    """Two-proportion z-test + minimum-sample-size estimator.

    Returns:
        {
          "is_significant": bool,
          "confidence": 0.95,
          "z_score": float or None,
          "leader": "A"|"B"|None,
          "needed_per_arm": int (extra nudges needed to reach significance at
                                 the currently-observed effect size),
          "message": human-readable hint for the owner.
        }
    Guards against tiny samples (< 30 per arm) with a "gather more data" msg.
    """
    import math
    if len(ab) != 2:
        return {"is_significant": False, "message": "Waiting for both variants to record data."}
    a, b = ab
    na, xa = int(a.get("nudges_sent", 0)), int(a.get("attributed_submissions", 0))
    nb, xb = int(b.get("nudges_sent", 0)), int(b.get("attributed_submissions", 0))

    MIN_PER_ARM = 30
    if na < MIN_PER_ARM or nb < MIN_PER_ARM:
        needed_min = max(0, MIN_PER_ARM - min(na, nb))
        return {
            "is_significant": False,
            "confidence": 0.95,
            "z_score": None,
            "leader": None,
            "needed_per_arm": needed_min,
            "message": f"Need {needed_min} more nudges in the smaller arm before we can measure significance.",
        }

    pa, pb = xa / na, xb / nb
    # Pooled proportion for the null z-test
    p_pool = (xa + xb) / (na + nb)
    denom = math.sqrt(p_pool * (1 - p_pool) * (1 / na + 1 / nb)) if p_pool > 0 else 0
    z = (pa - pb) / denom if denom > 0 else 0.0
    is_sig = abs(z) >= 1.96
    leader = "A" if pa > pb else ("B" if pb > pa else None)

    if is_sig:
        return {
            "is_significant": True,
            "confidence": 0.95,
            "z_score": round(z, 2),
            "leader": leader,
            "needed_per_arm": 0,
            "message": f"Variant {leader} is a statistically-significant winner at 95% confidence.",
        }

    # Minimum sample size per arm for 80% power at the observed effect size:
    # n = (z_a/2 + z_b)^2 * (p1*q1 + p2*q2) / (p1-p2)^2
    diff = abs(pa - pb)
    if diff < 0.005:  # < 0.5 pp — practically indistinguishable
        return {
            "is_significant": False,
            "confidence": 0.95,
            "z_score": round(z, 2),
            "leader": leader,
            "needed_per_arm": None,
            "message": "The two variants are performing near-identically — no meaningful difference to declare.",
        }
    needed = math.ceil((2.8 ** 2) * (pa * (1 - pa) + pb * (1 - pb)) / (diff ** 2))
    extra_per_arm = max(0, needed - min(na, nb))
    return {
        "is_significant": False,
        "confidence": 0.95,
        "z_score": round(z, 2),
        "leader": leader,
        "needed_per_arm": extra_per_arm,
        "message": f"Need ~{extra_per_arm} more nudges per arm to call Variant {leader} the winner at 95% confidence.",
    }


# ============================================================================
# Group inquiries admin — also literal routes, registered before catch-all
# ============================================================================

@router.get("/admin/group-inquiries")
async def admin_list_group_inquiries(_: str = Depends(_admin_dep)):
    docs = await _db.group_inquiries.find({}).sort("created_at", -1).to_list(500)
    return [_clean(d) for d in docs]


@router.patch("/admin/group-inquiries/{inquiry_id}/status")
async def admin_update_group_status(inquiry_id: str, req: GroupInquiryStatusUpdate, _: str = Depends(_admin_dep)):
    res = await _db.group_inquiries.update_one(
        {"id": inquiry_id.upper()},
        {"$set": {"status": req.status, "updated_at": _now_iso()}},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Inquiry not found")
    doc = await _db.group_inquiries.find_one({"id": inquiry_id.upper()})
    return _clean(doc)


# ---- Admin: contact-form messages ------------------------------------------

@router.get("/admin/contact-messages")
async def admin_list_contact_messages(_: str = Depends(_admin_dep)):
    docs = await _db.contact_messages.find({}).sort("created_at", -1).to_list(500)
    return [_clean(d) for d in docs]


@router.patch("/admin/contact-messages/{msg_id}/status")
async def admin_update_contact_status(msg_id: str, req: ContactMessageStatusUpdate, _: str = Depends(_admin_dep)):
    if req.status not in {"new", "replied", "archived"}:
        raise HTTPException(422, "status must be new | replied | archived")
    res = await _db.contact_messages.update_one(
        {"id": msg_id.upper()},
        {"$set": {"status": req.status, "updated_at": _now_iso()}},
    )
    if res.matched_count == 0:
        raise HTTPException(404, "Message not found")
    doc = await _db.contact_messages.find_one({"id": msg_id.upper()})
    return _clean(doc)


@router.delete("/admin/contact-messages/{msg_id}")
async def admin_delete_contact_message(msg_id: str, _: str = Depends(_admin_dep)):
    res = await _db.contact_messages.delete_one({"id": msg_id.upper()})
    if res.deleted_count == 0:
        raise HTTPException(404, "Message not found")
    return {"deleted": True, "id": msg_id.upper()}


# ---- Admin: notification delivery report (CSV export) ---------------------

@router.get("/admin/notifications/report.csv")
async def admin_notifications_report(
    days: int = 30,
    _: str = Depends(_admin_dep),
):
    """Stream a CSV of every booking's notification delivery status.

    Query param `days` filters to bookings created in the last N days (default 30).
    Columns: booking_id, customer_name, customer_email, customer_phone,
    booking_service, booking_date, booking_total, payment_method, payment_status,
    booking_status, created_at, notified_at, email_enabled, email_sent,
    email_provider, email_error, sms_enabled, sms_sent, sms_provider, sms_error.
    """
    import csv, io
    from datetime import datetime, timedelta, timezone

    cutoff = (datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 365)))).isoformat()
    cursor = _db.bookings.find({"created_at": {"$gte": cutoff}}).sort("created_at", -1)
    docs = await cursor.to_list(5000)

    def rows():
        buf = io.StringIO()
        writer = csv.writer(buf)
        header = [
            "booking_id", "customer_name", "customer_email", "customer_phone",
            "booking_service", "booking_date", "booking_total",
            "payment_method", "payment_status", "booking_status",
            "created_at", "notified_at",
            "email_enabled", "email_sent", "email_provider", "email_error",
            "sms_enabled", "sms_sent", "sms_provider", "sms_error",
        ]
        writer.writerow(header)
        yield buf.getvalue()
        buf.seek(0); buf.truncate(0)

        for d in docs:
            ns = d.get("notification_status") or {}
            em = ns.get("email") or {}
            sm = ns.get("sms") or {}
            writer.writerow([
                d.get("id", ""),
                d.get("customer_name", ""),
                d.get("customer_email", ""),
                d.get("customer_phone", ""),
                d.get("item_name", ""),
                d.get("booking_date", ""),
                d.get("total", ""),
                d.get("payment_method", ""),
                d.get("payment_status", ""),
                d.get("status", ""),
                d.get("created_at", ""),
                d.get("notified_at", ""),
                em.get("enabled", ""),
                em.get("sent", ""),
                em.get("provider", ""),
                em.get("error", ""),
                sm.get("enabled", ""),
                sm.get("sent", ""),
                sm.get("provider", ""),
                sm.get("error", ""),
            ])
            yield buf.getvalue()
            buf.seek(0); buf.truncate(0)

    filename = f"rox-notifications-{days}d-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M')}.csv"
    return StreamingResponse(
        rows(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/admin/messaging-health")
async def admin_messaging_health(_: str = Depends(_admin_dep)):
    """Checks the text (Twilio) account and the email (SMTP) login right now."""
    import asyncio  # noqa: PLC0415
    from secrets_store import get_secret  # noqa: PLC0415

    def _twilio():
        from notifications import texts_enabled  # noqa: PLC0415
        if not texts_enabled():
            return {"ok": True, "off": True, "note": "Automatic texts are off — pay links go by WhatsApp from your phone."}
        sid, tok = get_secret("TWILIO_ACCOUNT_SID", "").strip(), get_secret("TWILIO_AUTH_TOKEN", "").strip()
        if not (sid and tok):
            return {"ok": False, "error": "Text messaging isn't set up (no Twilio account keys)."}
        try:
            from twilio.rest import Client  # noqa: PLC0415
            acct = Client(sid, tok).api.accounts(sid).fetch()
            ok = acct.status == "active"
            return {"ok": ok, "status": acct.status, "error": None if ok else f"Twilio account is {acct.status}."}
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if "20003" in msg or "not active" in msg:
                return {"ok": False, "error": "Twilio account is not active (suspended or closed) — no texts can be sent. Log in to Twilio to reactivate it or add funds."}
            return {"ok": False, "error": msg[:200]}

    def _smtp():
        import smtplib, ssl  # noqa: E401, PLC0415
        host, user, pw = get_secret("SMTP_HOST", ""), get_secret("SMTP_USER", ""), get_secret("SMTP_PASSWORD", "")
        if not (host and user and pw):
            return {"ok": False, "error": "Email isn't set up (no SMTP login)."}
        port = int(get_secret("SMTP_PORT", "587") or 587)
        try:
            if port == 465:
                with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=12) as s:
                    s.login(user, pw)
            else:
                with smtplib.SMTP(host, port, timeout=12) as s:
                    s.starttls(context=ssl.create_default_context())
                    s.login(user, pw)
            return {"ok": True, "sender": user}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": f"Email login failed: {str(e)[:160]}"}

    def _sendgrid():
        key, sender = get_secret("SENDGRID_API_KEY", "").strip(), get_secret("SENDGRID_FROM_EMAIL", "").strip()
        if not key:
            return {"ok": False, "configured": False, "error": "Backup email (SendGrid) isn't set up."}
        if not sender:
            return {"ok": False, "configured": True, "error": "Backup email needs a verified SendGrid sender address."}
        try:
            import httpx  # noqa: PLC0415
            r = httpx.get("https://api.sendgrid.com/v3/scopes", headers={"Authorization": f"Bearer {key}"}, timeout=12)
            if r.status_code != 200:
                return {"ok": False, "configured": True, "error": f"SendGrid key rejected (HTTP {r.status_code})."}
            if "mail.send" not in (r.json().get("scopes") or []):
                return {"ok": False, "configured": True, "error": "SendGrid key lacks the Mail Send permission."}
            return {"ok": True, "configured": True, "sender": sender}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "configured": True, "error": str(e)[:160]}

    sms, email, backup = await asyncio.gather(asyncio.to_thread(_twilio), asyncio.to_thread(_smtp), asyncio.to_thread(_sendgrid))
    return {"sms": sms, "email": email, "email_backup": backup}



@router.get("/admin/notifications/summary")
async def admin_notifications_summary(days: int = 30, _: str = Depends(_admin_dep)):
    """Rolling stats — used by the admin dashboard 'Deliverability' widget."""
    from datetime import datetime, timedelta, timezone
    cutoff = (datetime.now(timezone.utc) - timedelta(days=max(1, min(days, 365)))).isoformat()
    docs = await _db.bookings.find({"created_at": {"$gte": cutoff}, "notification_status": {"$exists": True}}).to_list(5000)

    total = len(docs)
    email_sent = sum(1 for d in docs if (d.get("notification_status") or {}).get("email", {}).get("sent"))
    email_failed = sum(1 for d in docs if not (d.get("notification_status") or {}).get("email", {}).get("sent") and (d.get("notification_status") or {}).get("email", {}).get("enabled"))
    sms_sent = sum(1 for d in docs if (d.get("notification_status") or {}).get("sms", {}).get("sent"))
    sms_failed = sum(1 for d in docs if not (d.get("notification_status") or {}).get("sms", {}).get("sent") and (d.get("notification_status") or {}).get("sms", {}).get("enabled"))
    return {
        "days": days,
        "bookings_with_notifications": total,
        "email_sent": email_sent,
        "email_failed": email_failed,
        "sms_sent": sms_sent,
        "sms_failed": sms_failed,
        "email_success_rate": round(100 * email_sent / max(1, email_sent + email_failed), 1),
        "sms_success_rate": round(100 * sms_sent / max(1, sms_sent + sms_failed), 1),
    }


# ---- Weekly sales & transactions report ----------------------------------

async def _compute_weekly_report(days: int = 7) -> dict:
    """Aggregate the last N days of paid bookings + notification health so
    the admin dashboard card and the Monday-morning email share the same
    numbers. Broken out into a helper so the cron worker doesn't
    duplicate the aggregation."""
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    since = (now - timedelta(days=days)).isoformat()
    prev_since = (now - timedelta(days=days * 2)).isoformat()

    # Paid bookings this window
    paid_cursor = _db.bookings.find({
        "payment_status": "paid",
        "created_at": {"$gte": since},
    }).sort("created_at", -1)
    paid = await paid_cursor.to_list(1000)

    # Prior period for delta comparison
    prev_paid = await _db.bookings.count_documents({
        "payment_status": "paid",
        "created_at": {"$gte": prev_since, "$lt": since},
    })

    revenue = round(sum(float(b.get("total") or 0) for b in paid), 2)
    tips = round(sum(float(b.get("tip_amount") or 0) for b in paid), 2)
    tips_topup = round(sum(float(b.get("tip_topup_pledged") or 0) + float(b.get("tip_topup_paid") or 0) for b in paid), 2)

    # Split by service_type
    by_service: Dict[str, Dict[str, Any]] = {}
    for b in paid:
        stype = b.get("service_type") or "other"
        bucket = by_service.setdefault(stype, {"count": 0, "revenue": 0.0})
        bucket["count"] += 1
        bucket["revenue"] += float(b.get("total") or 0)
    for bucket in by_service.values():
        bucket["revenue"] = round(bucket["revenue"], 2)

    # Split by payment method
    by_method: Dict[str, Dict[str, Any]] = {}
    for b in paid:
        pm = (b.get("payment_method") or "other").lower()
        bucket = by_method.setdefault(pm, {"count": 0, "revenue": 0.0})
        bucket["count"] += 1
        bucket["revenue"] += float(b.get("total") or 0)
    for bucket in by_method.values():
        bucket["revenue"] = round(bucket["revenue"], 2)

    # Daily breakdown for the sparkline
    from collections import defaultdict
    daily = defaultdict(lambda: {"count": 0, "revenue": 0.0})
    for b in paid:
        day = (b.get("created_at") or "")[:10]
        daily[day]["count"] += 1
        daily[day]["revenue"] += float(b.get("total") or 0)
    days_list = []
    for i in range(days - 1, -1, -1):
        d = (now - timedelta(days=i)).date().isoformat()
        row = daily.get(d) or {"count": 0, "revenue": 0.0}
        days_list.append({"date": d, "count": row["count"], "revenue": round(row["revenue"], 2)})

    # Top services this week
    top_services: Dict[str, Dict[str, Any]] = {}
    for b in paid:
        name = b.get("item_name") or "Unknown"
        row = top_services.setdefault(name, {"name": name, "count": 0, "revenue": 0.0})
        row["count"] += 1
        row["revenue"] += float(b.get("total") or 0)
    top_services_list = sorted(top_services.values(), key=lambda r: -r["revenue"])[:5]
    for row in top_services_list:
        row["revenue"] = round(row["revenue"], 2)

    # Notification deliverability
    with_notif = [b for b in paid if b.get("notification_status")]
    email_sent = sum(1 for b in with_notif if (b.get("notification_status") or {}).get("email", {}).get("sent"))
    email_fail = sum(1 for b in with_notif if (b.get("notification_status") or {}).get("email", {}).get("enabled") and not (b.get("notification_status") or {}).get("email", {}).get("sent"))
    sms_sent = sum(1 for b in with_notif if (b.get("notification_status") or {}).get("sms", {}).get("sent"))
    sms_fail = sum(1 for b in with_notif if (b.get("notification_status") or {}).get("sms", {}).get("enabled") and not (b.get("notification_status") or {}).get("sms", {}).get("sent"))

    prev_rev_docs = await _db.bookings.aggregate([
        {"$match": {"payment_status": "paid", "created_at": {"$gte": prev_since, "$lt": since}}},
        {"$group": {"_id": None, "sum": {"$sum": "$total"}}},
    ]).to_list(1)
    prev_revenue = round(prev_rev_docs[0]["sum"], 2) if prev_rev_docs else 0.0

    def _pct_delta(cur, prev):
        if not prev:
            return None
        return round(((cur - prev) / prev) * 100, 1)

    return {
        "days": days,
        "period_start": since,
        "period_end": now.isoformat(),
        "totals": {
            "paid_bookings": len(paid),
            "revenue": revenue,
            "avg_ticket": round(revenue / len(paid), 2) if paid else 0.0,
            "tips_collected": tips,
            "tips_topup_pledged": tips_topup,
        },
        "prev_period": {
            "paid_bookings": prev_paid,
            "revenue": prev_revenue,
        },
        "delta": {
            "paid_bookings_pct": _pct_delta(len(paid), prev_paid),
            "revenue_pct": _pct_delta(revenue, prev_revenue),
        },
        "by_service": by_service,
        "by_payment_method": by_method,
        "daily": days_list,
        "top_services": top_services_list,
        "deliverability": {
            "with_notifications": len(with_notif),
            "email_sent": email_sent,
            "email_failed": email_fail,
            "sms_sent": sms_sent,
            "sms_failed": sms_fail,
        },
        "generated_at": _now_iso(),
    }


@router.get("/admin/analytics/weekly-report")
async def admin_weekly_report(days: int = 7, _: str = Depends(_admin_dep)):
    """Live weekly sales & transactions report — powers the dashboard card
    AND the Monday-morning email. Change `days` to preview other windows
    (e.g. days=30 for a monthly view)."""
    return await _compute_weekly_report(max(1, min(days, 90)))


def _render_weekly_report_html(report: dict) -> str:
    """Format the aggregate dict into a friendly HTML email. Kept simple
    so the same numbers render cleanly in Gmail, Outlook, and Apple Mail."""
    totals = report["totals"]
    deliverability = report["deliverability"]
    delta = report.get("delta") or {}
    prev = report.get("prev_period") or {}
    days = report["days"]

    def _delta_span(pct):
        if pct is None:
            return '<span style="color:#94a3b8;font-size:12px;">—</span>'
        color = "#059669" if pct >= 0 else "#DC2626"
        arrow = "▲" if pct >= 0 else "▼"
        return f'<span style="color:{color};font-size:12px;font-weight:700;">{arrow} {abs(pct)}%</span>'

    daily_rows = "".join(
        f'<tr><td style="padding:4px 8px;font-size:12px;color:#64748B;">{d["date"]}</td>'
        f'<td style="padding:4px 8px;text-align:right;font-size:12px;">{d["count"]}</td>'
        f'<td style="padding:4px 8px;text-align:right;font-size:12px;font-family:\'JetBrains Mono\',monospace;">${d["revenue"]:.2f}</td></tr>'
        for d in report.get("daily", [])
    )
    top_rows = "".join(
        f'<tr><td style="padding:4px 8px;font-size:12px;color:#0B3B5C;font-weight:600;">{s["name"][:40]}</td>'
        f'<td style="padding:4px 8px;text-align:right;font-size:12px;">{s["count"]}</td>'
        f'<td style="padding:4px 8px;text-align:right;font-size:12px;font-family:\'JetBrains Mono\',monospace;">${s["revenue"]:.2f}</td></tr>'
        for s in report.get("top_services", [])
    ) or '<tr><td colspan="3" style="padding:12px 8px;color:#94a3b8;font-size:12px;text-align:center;">No paid bookings this window.</td></tr>'

    method_rows = "".join(
        f'<tr><td style="padding:4px 8px;font-size:12px;color:#64748B;">{m.upper()}</td>'
        f'<td style="padding:4px 8px;text-align:right;font-size:12px;">{v["count"]}</td>'
        f'<td style="padding:4px 8px;text-align:right;font-size:12px;font-family:\'JetBrains Mono\',monospace;">${v["revenue"]:.2f}</td></tr>'
        for m, v in (report.get("by_payment_method") or {}).items()
    ) or '<tr><td colspan="3" style="padding:8px;font-size:12px;color:#94a3b8;text-align:center;">—</td></tr>'

    return f"""
    <div style="font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:640px;margin:0 auto;padding:32px;background:#FAF9F6;">
      <div style="font-size:11px;letter-spacing:.28em;text-transform:uppercase;color:#D4A94A;font-weight:700;">Rox Weekly Report</div>
      <h1 style="font-family:Georgia,serif;color:#0B3B5C;margin:8px 0 4px;font-size:28px;line-height:1.15;">Your last {days} days at a glance</h1>
      <p style="color:#64748B;font-size:14px;margin:8px 0 0;">Automatic recap of paid bookings, revenue trends, and notification health.</p>

      <div style="display:flex;gap:12px;margin-top:24px;flex-wrap:wrap;">
        <div style="flex:1;min-width:180px;background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:16px;">
          <div style="font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.16em;font-weight:700;">Revenue</div>
          <div style="font-size:28px;color:#0B3B5C;font-weight:800;margin-top:4px;font-family:'JetBrains Mono',monospace;">${totals['revenue']:.2f}</div>
          <div style="margin-top:6px;">{_delta_span(delta.get('revenue_pct'))} <span style="color:#94a3b8;font-size:11px;">vs prev ${prev.get('revenue',0):.2f}</span></div>
        </div>
        <div style="flex:1;min-width:180px;background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:16px;">
          <div style="font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.16em;font-weight:700;">Paid bookings</div>
          <div style="font-size:28px;color:#0B3B5C;font-weight:800;margin-top:4px;">{totals['paid_bookings']}</div>
          <div style="margin-top:6px;">{_delta_span(delta.get('paid_bookings_pct'))} <span style="color:#94a3b8;font-size:11px;">vs prev {prev.get('paid_bookings',0)}</span></div>
        </div>
        <div style="flex:1;min-width:180px;background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:16px;">
          <div style="font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.16em;font-weight:700;">Avg ticket</div>
          <div style="font-size:28px;color:#0B3B5C;font-weight:800;margin-top:4px;font-family:'JetBrains Mono',monospace;">${totals['avg_ticket']:.2f}</div>
          <div style="margin-top:6px;color:#94a3b8;font-size:11px;">Tips: ${totals['tips_collected']:.2f} · Top-ups: ${totals['tips_topup_pledged']:.2f}</div>
        </div>
      </div>

      <h3 style="color:#0B3B5C;font-family:Georgia,serif;margin-top:28px;">Top services</h3>
      <table style="width:100%;background:#fff;border:1px solid #E2E8F0;border-radius:12px;border-collapse:separate;border-spacing:0;overflow:hidden;">
        <thead><tr style="background:#F8F5EC;"><th style="padding:8px;text-align:left;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Service</th>
        <th style="padding:8px;text-align:right;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Bookings</th>
        <th style="padding:8px;text-align:right;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Revenue</th></tr></thead>
        <tbody>{top_rows}</tbody>
      </table>

      <h3 style="color:#0B3B5C;font-family:Georgia,serif;margin-top:28px;">Daily trend</h3>
      <table style="width:100%;background:#fff;border:1px solid #E2E8F0;border-radius:12px;border-collapse:separate;border-spacing:0;overflow:hidden;">
        <thead><tr style="background:#F8F5EC;"><th style="padding:8px;text-align:left;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Date</th>
        <th style="padding:8px;text-align:right;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Bookings</th>
        <th style="padding:8px;text-align:right;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Revenue</th></tr></thead>
        <tbody>{daily_rows}</tbody>
      </table>

      <h3 style="color:#0B3B5C;font-family:Georgia,serif;margin-top:28px;">Payment methods</h3>
      <table style="width:100%;background:#fff;border:1px solid #E2E8F0;border-radius:12px;border-collapse:separate;border-spacing:0;overflow:hidden;">
        <thead><tr style="background:#F8F5EC;"><th style="padding:8px;text-align:left;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Method</th>
        <th style="padding:8px;text-align:right;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Bookings</th>
        <th style="padding:8px;text-align:right;font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.1em;">Revenue</th></tr></thead>
        <tbody>{method_rows}</tbody>
      </table>

      <div style="margin-top:24px;background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:16px;">
        <div style="font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:.16em;font-weight:700;">Notification deliverability</div>
        <div style="margin-top:8px;color:#0B3B5C;font-size:13px;">
          Email — <strong>{deliverability['email_sent']}</strong> sent · <span style="color:#DC2626;font-weight:700;">{deliverability['email_failed']}</span> failed<br>
          SMS — <strong>{deliverability['sms_sent']}</strong> sent · <span style="color:#DC2626;font-weight:700;">{deliverability['sms_failed']}</span> failed
        </div>
      </div>

      <p style="color:#94a3b8;font-size:11px;margin-top:32px;">Rox Taxi Service &amp; Tours · Nassau, Bahamas · <a href="https://roxtaxi.com/admin" style="color:#0B3B5C;font-weight:600;text-decoration:none;">Open admin →</a></p>
    </div>
    """


async def _send_weekly_report_bg() -> None:
    """Background worker — computes the last 7 days, formats an email,
    and dispatches it to ADMIN_EMAIL. No-op if the email isn't configured."""
    try:
        from notifications import send_email as _send_email
        from secrets_store import get_secret as _get_secret

        owner_email = (_get_secret("ADMIN_EMAIL", "") or "").strip()
        if not owner_email:
            return
        report = await _compute_weekly_report(7)
        html = _render_weekly_report_html(report)
        totals = report["totals"]
        subject = f"Rox weekly report · ${totals['revenue']:.0f} · {totals['paid_bookings']} bookings"
        text = (
            f"Rox weekly report — last 7 days\n\n"
            f"Revenue: ${totals['revenue']:.2f}\n"
            f"Paid bookings: {totals['paid_bookings']}\n"
            f"Avg ticket: ${totals['avg_ticket']:.2f}\n"
            f"Tips: ${totals['tips_collected']:.2f}\n\n"
            f"Open the dashboard for the full breakdown: https://roxtaxi.com/admin\n"
        )
        result = _send_email(owner_email, subject, html, text, category="admin")
        # Log to cron_runs so admin can verify delivery
        await _db.cron_runs.update_one(
            {"kind": "weekly_report"},
            {"$set": {
                "last_run_at": _now_iso(),
                "last_result": result,
                "last_revenue": totals["revenue"],
                "last_bookings": totals["paid_bookings"],
            }},
            upsert=True,
        )
    except Exception as ex:  # noqa: BLE001
        logging.warning("weekly report err: %s", ex)


@router.post("/cron/send-weekly-report")
async def cron_send_weekly_report(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_webhook_id: Optional[str] = Header(None),
):
    """Weekly cron — dispatches the weekly report email to the owner.
    Bearer-auth against WEBHOOK_CRON_SECRET (same pattern as tip-bump)."""
    import hmac as _hmac
    secret = (os.environ.get("WEBHOOK_CRON_SECRET") or "").strip()
    presented = ""
    if authorization and authorization.startswith("Bearer "):
        presented = authorization[7:].strip()
    if not secret or not presented or not _hmac.compare_digest(presented, secret):
        raise HTTPException(401, "Invalid cron auth")
    import asyncio
    asyncio.create_task(_send_weekly_report_bg())
    return {"accepted": True, "kind": "weekly_report", "run_id": x_webhook_id}


@router.post("/admin/analytics/weekly-report/send-now")
async def admin_weekly_report_send_now(_: str = Depends(_admin_dep)):
    """Admin-triggered weekly email — same delivery path as the cron so
    the owner can test the pipeline any time from the dashboard card."""
    import asyncio
    asyncio.create_task(_send_weekly_report_bg())
    return {"accepted": True, "kind": "weekly_report_manual"}


@router.get("/admin/analytics/weekly-report/preview")
async def admin_weekly_report_preview(days: int = 7, _: str = Depends(_admin_dep)):
    """Return the exact HTML the Monday-morning email uses, so the owner
    can eyeball the layout before it ships. Rendered inline as
    text/html — the frontend opens it in a new tab via a Blob URL."""
    from fastapi.responses import HTMLResponse
    report = await _compute_weekly_report(max(1, min(days, 90)))
    html = _render_weekly_report_html(report)
    return HTMLResponse(content=html)


# ─── Deliverability failure alerts ───────────────────────────────────────
async def _compute_deliverability_health(hours: int = 24) -> dict:
    """Rolling failure-rate snapshot used by both the alert cron and the
    admin dashboard badge. Returns per-channel counts and pct so callers
    can render + threshold in one place."""
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=max(1, hours))).isoformat()
    docs = await _db.bookings.find({
        "created_at": {"$gte": cutoff},
        "notification_status": {"$exists": True},
    }).to_list(2000)

    def _rate(sent, failed):
        total = sent + failed
        if total == 0:
            return 0.0
        return round((failed / total) * 100, 2)

    email_sent = sum(1 for d in docs if (d.get("notification_status") or {}).get("email", {}).get("sent"))
    email_fail = sum(1 for d in docs if (d.get("notification_status") or {}).get("email", {}).get("enabled") and not (d.get("notification_status") or {}).get("email", {}).get("sent"))
    sms_sent = sum(1 for d in docs if (d.get("notification_status") or {}).get("sms", {}).get("sent"))
    sms_fail = sum(1 for d in docs if (d.get("notification_status") or {}).get("sms", {}).get("enabled") and not (d.get("notification_status") or {}).get("sms", {}).get("sent"))

    return {
        "window_hours": hours,
        "email": {"sent": email_sent, "failed": email_fail, "fail_rate_pct": _rate(email_sent, email_fail)},
        "sms":   {"sent": sms_sent,   "failed": sms_fail,   "fail_rate_pct": _rate(sms_sent, sms_fail)},
    }


@router.get("/admin/analytics/delivery-health")
async def admin_delivery_health(hours: int = 24, _: str = Depends(_admin_dep)):
    """Live deliverability failure-rate snapshot for the alert card."""
    snap = await _compute_deliverability_health(hours)
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    threshold_pct = float(cfg.get("delivery_alert_threshold_pct") or 5)
    last_fired = cfg.get("delivery_alert_last_fired_at")
    return {
        **snap,
        "threshold_pct": threshold_pct,
        "email_over_threshold": snap["email"]["fail_rate_pct"] > threshold_pct,
        "sms_over_threshold": snap["sms"]["fail_rate_pct"] > threshold_pct,
        "last_alert_at": last_fired,
    }


class DeliveryAlertConfig(BaseModel):
    threshold_pct: float = Field(..., ge=0, le=100)


@router.put("/admin/analytics/delivery-health/threshold")
async def admin_delivery_health_set_threshold(req: DeliveryAlertConfig, _: str = Depends(_admin_dep)):
    """Owner-editable failure-rate threshold (default 5%)."""
    await _db.site_config.update_one(
        {"_id": "main"},
        {"$set": {"delivery_alert_threshold_pct": float(req.threshold_pct), "updated_at": _now_iso()}},
        upsert=True,
    )
    return {"threshold_pct": float(req.threshold_pct)}


async def _check_delivery_alerts_bg() -> None:
    """Rolling 24-hour deliverability check. When either channel's failure
    rate exceeds the configured threshold, sends the owner an SMS+email
    alert — but at most once per 6 hours so a bad Twilio region doesn't
    spam the inbox every cron tick."""
    try:
        from notifications import send_sms as _send_sms, send_email as _send_email
        from secrets_store import get_secret as _get_secret

        cfg = await _db.site_config.find_one({"_id": "main"}) or {}
        threshold_pct = float(cfg.get("delivery_alert_threshold_pct") or 5)
        snap = await _compute_deliverability_health(24)
        breached = []
        if snap["email"]["fail_rate_pct"] > threshold_pct and (snap["email"]["failed"] + snap["email"]["sent"]) >= 5:
            breached.append(("Email", snap["email"]))
        if snap["sms"]["fail_rate_pct"] > threshold_pct and (snap["sms"]["failed"] + snap["sms"]["sent"]) >= 5:
            breached.append(("SMS", snap["sms"]))
        if not breached:
            await _db.cron_runs.update_one(
                {"kind": "delivery_alerts"},
                {"$set": {"last_run_at": _now_iso(), "last_status": "ok",
                          "last_snapshot": snap, "last_threshold_pct": threshold_pct}},
                upsert=True,
            )
            return

        # Cooldown — 6h so we don't spam the owner every cron tick.
        last_fired = cfg.get("delivery_alert_last_fired_at")
        if last_fired:
            try:
                last_dt = datetime.fromisoformat(last_fired.replace("Z", "+00:00"))
                if (datetime.now(timezone.utc) - last_dt) < timedelta(hours=6):
                    await _db.cron_runs.update_one(
                        {"kind": "delivery_alerts"},
                        {"$set": {"last_run_at": _now_iso(),
                                  "last_status": "cooling_down",
                                  "last_snapshot": snap,
                                  "last_threshold_pct": threshold_pct}},
                        upsert=True,
                    )
                    return
            except Exception:  # noqa: BLE001
                pass

        owner_sms = (_get_secret("ADMIN_SMS_NUMBER") or _get_secret("WHATSAPP_NUMBER") or "").strip()
        owner_email = (_get_secret("ADMIN_EMAIL") or "").strip()

        parts = "; ".join(
            f"{ch} {v['fail_rate_pct']}% ({v['failed']}/{v['failed'] + v['sent']})"
            for ch, v in breached
        )
        sms_body = (
            f"⚠️ Rox deliverability alert — last 24h {parts}. "
            f"Threshold: {threshold_pct}%. Check Site Config → Tokens."
        )
        html = f"""
        <div style="font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;padding:32px;background:#FAF9F6;">
          <div style="font-size:11px;letter-spacing:.28em;text-transform:uppercase;color:#DC2626;font-weight:700;">Rox Deliverability Alert</div>
          <h1 style="font-family:Georgia,serif;color:#0B3B5C;margin:8px 0 4px;font-size:24px;">Notification failure rate spike</h1>
          <p style="color:#64748B;font-size:14px;margin-top:12px;">One or more channels crossed the <strong>{threshold_pct}%</strong> failure threshold in the last 24 hours:</p>
          <ul style="color:#0B3B5C;font-size:14px;line-height:1.7;">
            {''.join(f'<li><strong>{ch}</strong> — {v["fail_rate_pct"]}% failed ({v["failed"]}/{v["failed"]+v["sent"]} attempts)</li>' for ch, v in breached)}
          </ul>
          <p style="color:#64748B;font-size:13px;">Common causes: Twilio region not enabled, expired SendGrid key, SMTP domain mismatch. Open Admin → Site Config → Tokens to check credentials.</p>
          <a href="https://roxtaxi.com/admin" style="display:inline-block;background:#DC2626;color:#fff;text-decoration:none;font-weight:700;padding:10px 18px;border-radius:999px;margin-top:12px;font-size:13px;">Open Admin →</a>
          <p style="color:#94a3b8;font-size:11px;margin-top:20px;">Alerts are throttled to at most one every 6 hours per breach.</p>
        </div>
        """
        alert_report = {"sms": None, "email": None}
        if owner_sms:
            alert_report["sms"] = _send_sms(owner_sms, sms_body)
        if owner_email:
            alert_report["email"] = _send_email(owner_email, "⚠️ Rox deliverability alert — failures over threshold", html, sms_body, category="admin")

        now = _now_iso()
        await _db.site_config.update_one(
            {"_id": "main"},
            {"$set": {"delivery_alert_last_fired_at": now}},
            upsert=True,
        )
        await _db.cron_runs.update_one(
            {"kind": "delivery_alerts"},
            {"$set": {"last_run_at": now, "last_status": "fired",
                      "last_snapshot": snap, "last_threshold_pct": threshold_pct,
                      "last_alert_report": alert_report}},
            upsert=True,
        )
    except Exception as ex:  # noqa: BLE001
        logging.warning("delivery alert err: %s", ex)


@router.post("/cron/check-delivery-alerts")
async def cron_check_delivery_alerts(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_webhook_id: Optional[str] = Header(None),
):
    """Hourly cron — scans last 24h notification failures and alerts the
    owner when either channel exceeds the threshold (default 5%)."""
    import hmac as _hmac
    secret = (os.environ.get("WEBHOOK_CRON_SECRET") or "").strip()
    presented = ""
    if authorization and authorization.startswith("Bearer "):
        presented = authorization[7:].strip()
    if not secret or not presented or not _hmac.compare_digest(presented, secret):
        raise HTTPException(401, "Invalid cron auth")
    import asyncio
    asyncio.create_task(_check_delivery_alerts_bg())
    return {"accepted": True, "kind": "delivery_alerts", "run_id": x_webhook_id}


@router.post("/admin/analytics/delivery-health/check-now")
async def admin_delivery_alerts_check_now(_: str = Depends(_admin_dep)):
    """Fire the alert scan on-demand so the owner can verify wiring."""
    import asyncio
    asyncio.create_task(_check_delivery_alerts_bg())
    return {"accepted": True, "kind": "delivery_alerts_manual"}


# ─── Owner SMS recipients — per-phone subscriptions + quiet-hours ───────
class OwnerSmsRecipient(BaseModel):
    phone: Phone = Field(..., min_length=6, max_length=20)
    label: Optional[str] = Field(None, max_length=60)
    subscriptions: List[str] = Field(default_factory=lambda: ["*"])
    quiet_hours: bool = True


class OwnerSmsRecipientsUpdate(BaseModel):
    recipients: List[OwnerSmsRecipient]


OWNER_SMS_EVENT_KINDS = [
    "all_bookings", "booking", "payment", "contact_form", "tip_topup",
    "group_inquiry", "gallery_submission", "customer_signup",
    "referral_conversion", "activity",
]


@router.get("/admin/owner-sms/recipients")
async def admin_get_owner_sms_recipients(_: str = Depends(_admin_dep)):
    """Return the per-phone SMS routing table + priority-kinds override
    list. Falls back to ADMIN_SMS_NUMBER env so a fresh install has
    sensible defaults on first render."""
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    recipients = cfg.get("owner_sms_recipients") or []
    if not recipients:
        raw = (os.environ.get("ADMIN_SMS_NUMBER") or "").strip()
        for part in raw.split(","):
            phone = part.strip()
            if not phone:
                continue
            recipients.append({"phone": phone, "label": phone, "subscriptions": ["*"], "quiet_hours": True})
    priority = cfg.get("owner_sms_priority_kinds") or ["payment"]
    high_value = cfg.get("owner_sms_high_value_threshold")
    if high_value is None:
        high_value = 500.0
    return {
        "recipients": recipients,
        "kinds": OWNER_SMS_EVENT_KINDS,
        "priority_kinds": priority,
        "high_value_threshold_usd": float(high_value),
        "quiet_hours_window": {"start_local": "22:00", "end_local": "04:00", "tz": "America/Nassau"},
        "digest_delivery_local": "05:00",
    }


class OwnerSmsHighValueUpdate(BaseModel):
    threshold_usd: float = Field(..., ge=0, le=100000)


@router.put("/admin/owner-sms/high-value-threshold")
async def admin_put_owner_sms_high_value_threshold(req: OwnerSmsHighValueUpdate, _: str = Depends(_admin_dep)):
    """USD threshold above which a booking auto-promotes to priority
    (bypasses quiet-hours regardless of per-recipient preference).
    Set to 0 to disable."""
    val = float(req.threshold_usd)
    await _db.site_config.update_one(
        {"_id": "main"},
        {"$set": {"owner_sms_high_value_threshold": val, "updated_at": _now_iso()}},
        upsert=True,
    )
    try:
        from notifications import set_high_value_threshold
        set_high_value_threshold(val)
    except Exception:  # noqa: BLE001
        pass
    return {"threshold_usd": val}


class OwnerSmsPriorityUpdate(BaseModel):
    priority_kinds: List[str]


@router.put("/admin/owner-sms/priority-kinds")
async def admin_put_owner_sms_priority(req: OwnerSmsPriorityUpdate, _: str = Depends(_admin_dep)):
    """Overwrite the list of event kinds that break through quiet-hours
    for every recipient. Empty list ⇒ resets to the default `["payment"]`
    so the owner never accidentally silences payment alerts."""
    cleaned = []
    for k in (req.priority_kinds or []):
        k = str(k).strip()
        if not k:
            continue
        if k != "*" and k not in OWNER_SMS_EVENT_KINDS:
            raise HTTPException(400, f"Unknown priority kind '{k}'. Valid: {OWNER_SMS_EVENT_KINDS}")
        cleaned.append(k)
    if not cleaned:
        cleaned = ["payment"]
    await _db.site_config.update_one(
        {"_id": "main"},
        {"$set": {"owner_sms_priority_kinds": cleaned, "updated_at": _now_iso()}},
        upsert=True,
    )
    try:
        from notifications import set_owner_priority_kinds
        set_owner_priority_kinds(cleaned)
    except Exception:  # noqa: BLE001
        pass
    return {"priority_kinds": cleaned}


@router.put("/admin/owner-sms/recipients")
async def admin_put_owner_sms_recipients(req: OwnerSmsRecipientsUpdate, _: str = Depends(_admin_dep)):
    """Overwrite the SMS routing table. The notifications module picks
    up the new roster within 60 seconds via the background refresher —
    or immediately if the caller uses the reload endpoint below."""
    normalised = []
    for r in req.recipients:
        p = r.phone.strip()
        if not p.startswith("+"):
            raise HTTPException(400, f"Phone {p} must be E.164 (start with +).")
        subs = [s.strip() for s in (r.subscriptions or []) if s and s.strip()]
        if not subs:
            subs = ["*"]
        for s in subs:
            if s != "*" and s not in OWNER_SMS_EVENT_KINDS:
                raise HTTPException(400, f"Unknown subscription '{s}'. Valid: * or {OWNER_SMS_EVENT_KINDS}")
        normalised.append({
            "phone": p,
            "label": (r.label or "").strip() or p,
            "subscriptions": subs,
            "quiet_hours": bool(r.quiet_hours),
        })
    await _db.site_config.update_one(
        {"_id": "main"},
        {"$set": {"owner_sms_recipients": normalised, "updated_at": _now_iso()}},
        upsert=True,
    )
    # Refresh the in-process cache immediately so the new routing is
    # live before the next event fires.
    try:
        from notifications import set_owner_recipients_cache
        set_owner_recipients_cache(normalised)
    except Exception:  # noqa: BLE001
        pass
    return {"recipients": normalised}


async def _flush_owner_sms_digest_bg(force: bool = False) -> None:
    """Drain the `owner_sms_queue` collection and send a digest SMS +
    email to each recipient. Idempotent per-day via
    `site_config.owner_sms_digest_last_fired_at`. When `force=True`, the
    idempotency + time-gate is bypassed (used by the manual admin button)."""
    try:
        from notifications import send_sms as _send_sms, send_email as _send_email, _NASSAU_TZ
        cfg = await _db.site_config.find_one({"_id": "main"}) or {}
        # Time-gate — only fire between 04:30 and 05:30 Nassau time from
        # the cron. Admin manual invocation passes force=True.
        if not force and _NASSAU_TZ is not None:
            from datetime import datetime as _dt
            local_hr = _dt.now(_NASSAU_TZ).hour
            local_min = _dt.now(_NASSAU_TZ).minute
            slot = local_hr == 4 and local_min >= 30 or local_hr == 5 and local_min < 30
            if not slot:
                return
        # Idempotency — one digest per Nassau-local day.
        if not force and _NASSAU_TZ is not None:
            from datetime import datetime as _dt
            today = _dt.now(_NASSAU_TZ).date().isoformat()
            last = cfg.get("owner_sms_digest_last_day")
            if last == today:
                return

        docs = await _db.owner_sms_queue.find({"sent_at": None}).sort("queued_at", 1).to_list(1000)
        if not docs:
            return

        # Group by phone
        by_phone: dict = {}
        for d in docs:
            by_phone.setdefault(d["phone"], []).append(d)

        owner_email = (os.environ.get("ADMIN_EMAIL") or "").strip()

        # ── Deliverability tail for the digest email (last 7 days) ───────
        deliv7 = await _compute_deliverability_health(24 * 7)

        for phone, items in by_phone.items():
            label = items[0].get("label", phone)
            # SMS digest — line-per-item, capped to ~1400 chars (3 segments).
            header = f"🌅 Rox overnight digest ({len(items)} events):\n"
            lines = [f"• {it['body'][:120]}" for it in items]
            body = header + "\n".join(lines)
            if len(body) > 1400:
                body = body[:1380] + f"\n(+{len(items)} total)"
            r = _send_sms(phone, body)

            # Mark items as sent for this phone
            ids = [d["_id"] for d in items]
            await _db.owner_sms_queue.update_many(
                {"_id": {"$in": ids}},
                {"$set": {"sent_at": _now_iso(), "digest_result": r, "digest_phone": phone}},
            )

        # Optional email to owner with the full digest + deliverability tail.
        if owner_email:
            html_items = "".join(
                f'<li style="margin:6px 0;font-size:13px;color:#0B3B5C;"><strong>{d.get("kind","activity")}</strong> · <span style="color:#64748B;">{d["body"][:180]}</span></li>'
                for d in docs
            )
            deliv_line = (
                f'<div style="margin-top:16px;padding:12px 16px;background:#F8F5EC;border:1px solid #E2E8F0;border-radius:12px;font-size:12px;color:#0B3B5C;">'
                f'<strong>Last 7 days delivery health</strong><br>'
                f'Email — <strong>{deliv7["email"]["sent"]}</strong> sent · <span style="color:#DC2626;">{deliv7["email"]["failed"]}</span> failed ({deliv7["email"]["fail_rate_pct"]}%) · '
                f'SMS — <strong>{deliv7["sms"]["sent"]}</strong> sent · <span style="color:#DC2626;">{deliv7["sms"]["failed"]}</span> failed ({deliv7["sms"]["fail_rate_pct"]}%)'
                f'</div>'
            )
            html = (
                '<div style="font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;padding:32px;background:#FAF9F6;">'
                '<div style="font-size:11px;letter-spacing:.28em;text-transform:uppercase;color:#D4A94A;font-weight:700;">Overnight Digest · 5am</div>'
                f'<h1 style="font-family:Georgia,serif;color:#0B3B5C;margin:8px 0 4px;font-size:24px;">{len(docs)} events landed overnight</h1>'
                '<p style="color:#64748B;font-size:14px;">Every ping that was captured while quiet-hours (10pm-4am Nassau) was active.</p>'
                f'<ul style="margin-top:16px;padding-left:18px;">{html_items}</ul>'
                f'{deliv_line}'
                '<p style="color:#94a3b8;font-size:11px;margin-top:24px;">Rox Taxi Service &amp; Tours · Nassau · Configure recipients in Admin → Site Config</p></div>'
            )
            text = f"Rox overnight digest — {len(docs)} events\n\n" + "\n".join(
                f"- [{d.get('kind','activity')}] {d['body'][:200]}" for d in docs
            ) + f"\n\nLast 7d: Email {deliv7['email']['sent']}/{deliv7['email']['failed']} fail · SMS {deliv7['sms']['sent']}/{deliv7['sms']['failed']} fail\n"
            _send_email(owner_email, f"🌅 Rox overnight digest — {len(docs)} events", html, text, category="admin")

        # Stamp the digest date so the cron doesn't double-fire today.
        stamp_day = None
        if _NASSAU_TZ is not None:
            from datetime import datetime as _dt
            stamp_day = _dt.now(_NASSAU_TZ).date().isoformat()
        await _db.site_config.update_one(
            {"_id": "main"},
            {"$set": {"owner_sms_digest_last_day": stamp_day, "owner_sms_digest_last_fired_at": _now_iso()}},
            upsert=True,
        )
        await _db.cron_runs.update_one(
            {"kind": "owner_sms_digest"},
            {"$set": {"last_run_at": _now_iso(),
                      "events_flushed": len(docs),
                      "recipients_pinged": len(by_phone)}},
            upsert=True,
        )
    except Exception as ex:  # noqa: BLE001
        logging.warning("owner sms digest err: %s", ex)


@router.post("/cron/flush-owner-sms-digest")
async def cron_flush_owner_sms_digest(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_webhook_id: Optional[str] = Header(None),
):
    """Fires every hour; internal Nassau-time gate ensures it only
    actually drains once per day at ~5am local. Bearer-auth against
    WEBHOOK_CRON_SECRET."""
    import hmac as _hmac
    secret = (os.environ.get("WEBHOOK_CRON_SECRET") or "").strip()
    presented = ""
    if authorization and authorization.startswith("Bearer "):
        presented = authorization[7:].strip()
    if not secret or not presented or not _hmac.compare_digest(presented, secret):
        raise HTTPException(401, "Invalid cron auth")
    import asyncio
    asyncio.create_task(_flush_owner_sms_digest_bg())
    return {"accepted": True, "kind": "owner_sms_digest", "run_id": x_webhook_id}


@router.post("/admin/owner-sms/flush-digest-now")
async def admin_flush_digest_now(_: str = Depends(_admin_dep)):
    """Force-drain the queue and send the digest right now (bypasses the
    5am-local time gate and per-day idempotency)."""
    import asyncio
    asyncio.create_task(_flush_owner_sms_digest_bg(force=True))
    return {"accepted": True, "forced": True}


@router.get("/admin/owner-sms/queue")
async def admin_owner_sms_queue_peek(_: str = Depends(_admin_dep)):
    """Live peek at the overnight queue so admins can see what's waiting
    before the 5am digest fires."""
    docs = await _db.owner_sms_queue.find({"sent_at": None}).sort("queued_at", 1).to_list(200)
    return {"pending": len(docs), "items": [_clean(d) for d in docs]}


@router.get("/admin/drivers")
async def admin_list_driver_spotlights(_: str = Depends(_admin_dep)):
    """Return the full driver_spotlights roster from site_config so
    the admin panel can list every driver + edit any of them."""
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    roster = cfg.get("driver_spotlights") or {}
    # Also surface `reagan` even before it's saved so admins see a
    # starter row for the built-in fallback profile.
    if "reagan" not in roster:
        roster = {
            "reagan": {
                "canonical": "Reagan",
                "tagline": "The reason 4 out of 5 Google reviews mention his name.",
                "bio": (
                    "Reagan grew up on New Providence and has been driving the Nassau taxi "
                    "circuit for over a decade. Guests routinely call him their favourite part "
                    "of the trip — patient with families, playful with kids, and a walking "
                    "history book for the Bay Street strip."
                ),
                "specialties": [
                    "Airport transfers", "Cruise-port meet-and-greet",
                    "Queen's Staircase + Fort Fincastle historical loop",
                ],
                "headshot_url": "",
                "years_experience": 10,
                "languages": ["English"],
                "_starter": True,
            },
            **roster,
        }
    return {"drivers": roster}


class DriverSpotlightIn(BaseModel):
    canonical: Optional[str] = None
    tagline: Optional[str] = None
    bio: Optional[str] = None
    specialties: Optional[list] = None
    headshot_url: Optional[str] = None
    years_experience: Optional[int] = None
    languages: Optional[list] = None


@router.put("/admin/drivers/{slug}")
async def admin_save_driver_spotlight(slug: str, req: DriverSpotlightIn, _: str = Depends(_admin_dep)):
    """Save/create a driver spotlight profile. Merges provided fields
    into `site_config.driver_spotlights.<slug>` so partial updates
    (e.g. just the headshot) don't blow away the bio."""
    key = slug.strip().lower()
    if not key:
        raise HTTPException(400, "Missing slug")
    update = {f"driver_spotlights.{key}.{k}": v for k, v in req.dict(exclude_none=True).items()}
    if not update:
        raise HTTPException(400, "Nothing to update")
    await _db.site_config.update_one({"_id": "main"}, {"$set": update}, upsert=True)
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    return {"slug": key, "profile": (cfg.get("driver_spotlights") or {}).get(key) or {}}


@router.post("/admin/drivers/{slug}/upload-headshot")
async def admin_upload_driver_headshot(slug: str, file: UploadFile = File(...), _: str = Depends(_admin_dep)):
    """Upload a driver headshot. Reuses the shared uploads dir so the
    URL is served through /api/uploads/*. Resizes down to 512×512 max
    to keep the payload trim on the public spotlight page."""
    key = slug.strip().lower()
    if not key:
        raise HTTPException(400, "Missing slug")
    allowed = {".png", ".jpg", ".jpeg", ".webp"}
    ext = Path(file.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type. Use {', '.join(sorted(allowed))}")
    content = await file.read()
    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(400, "Headshot must be ≤ 8MB")
    # Best-effort resize + center-crop to a 512² square. Falls back to
    # the original bytes if PIL fails on a weird format.
    try:
        from PIL import Image, ImageOps
        import io as _io
        img = Image.open(_io.BytesIO(content))
        img = ImageOps.exif_transpose(img)
        img = ImageOps.fit(img.convert("RGB"), (512, 512), method=Image.LANCZOS)
        buf = _io.BytesIO()
        img.save(buf, format="JPEG", quality=88, optimize=True)
        content = buf.getvalue()
        ext = ".jpg"
    except Exception:  # noqa: BLE001
        pass
    name = f"driver-{key}-{uuid.uuid4().hex[:6]}{ext}"
    # Emergent Object Storage — persistent across redeploys (no pod-local disk).
    from storage import put_object as _put_object
    if not _put_object(name, content, "image/jpeg" if ext == ".jpg" else f"image/{ext.lstrip('.')}"):
        raise HTTPException(503, "Object storage unavailable; try again in a moment")
    url = f"/api/uploads/{name}"
    await _db.site_config.update_one(
        {"_id": "main"},
        {"$set": {f"driver_spotlights.{key}.headshot_url": url}},
        upsert=True,
    )
    await _db.uploaded_images.update_one(
        {"name": name},
        {"$set": {"name": name, "url": url, "kind": "driver-headshot",
                  "driver_slug": key,
                  "original_filename": file.filename or "",
                  "size": len(content),
                  "content_type": "image/jpeg" if ext == ".jpg" else f"image/{ext.lstrip('.')}",
                  "uploaded_at": _now_iso()}},
        upsert=True,
    )
    return {"slug": key, "headshot_url": url}


# ============================================================================
# Logo upload + site config (literal routes)
# ============================================================================

@router.post("/admin/upload-logo")
async def upload_logo(file: UploadFile = File(...), _: str = Depends(_admin_dep)):
    allowed = {".png", ".jpg", ".jpeg", ".webp", ".svg"}
    ext = Path(file.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type. Use {', '.join(sorted(allowed))}")

    name = f"logo-{uuid.uuid4().hex[:8]}{ext}"
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(400, "Logo must be ≤ 5MB")
    from storage import put_object as _put_object
    ct = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
          "webp": "image/webp", "svg": "image/svg+xml"}.get(ext.lstrip("."), "application/octet-stream")
    if not _put_object(name, content, ct):
        raise HTTPException(503, "Object storage unavailable; try again in a moment")

    url = f"/api/uploads/{name}"
    await _db.site_config.update_one({"_id": "main"}, {"$set": {"logo_url": url}}, upsert=True)
    await _db.uploaded_images.update_one(
        {"name": name},
        {"$set": {"name": name, "url": url, "kind": "logo",
                  "original_filename": file.filename or "",
                  "size": len(content), "content_type": ct,
                  "uploaded_at": _now_iso()}},
        upsert=True,
    )
    return {"logo_url": url}


# ---- Catalog image manager -------------------------------------------------
# General-purpose image upload/list/delete so admins can manage the photo
# library used by tours / taxi / rentals / carousel via the /admin/manage UI.

@router.post("/admin/images")
async def upload_catalog_image(file: UploadFile = File(...), _: str = Depends(_admin_dep)):
    """Upload a catalog image (any tour / taxi / rental / carousel photo).

    Emergent Object Storage has no list API — so we mirror every upload
    into `uploaded_images` in Mongo so the admin image gallery has a
    real catalog to browse."""
    allowed = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif"}
    ext = Path(file.filename or "").suffix.lower()
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type. Use {', '.join(sorted(allowed))}")

    content = await file.read()
    max_bytes = 8 * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(400, "Image must be ≤ 8MB")

    # Sanitize original stem into a slug so admins can find images by name later.
    import re as _re
    stem = Path(file.filename or "image").stem
    slug = _re.sub(r"[^a-zA-Z0-9._-]+", "-", stem).strip("-")[:40] or "image"
    name = f"cat-{slug}-{uuid.uuid4().hex[:6]}{ext}"

    from storage import put_object as _put_object
    ct = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
          "webp": "image/webp", "svg": "image/svg+xml", "gif": "image/gif"}.get(ext.lstrip("."), file.content_type or "application/octet-stream")
    if not _put_object(name, content, ct):
        raise HTTPException(503, "Object storage unavailable; try again in a moment")

    url = f"/api/uploads/{name}"
    doc = {
        "name": name,
        "url": url,
        "kind": "catalog",
        "original_filename": file.filename or "",
        "size": len(content),
        "content_type": ct,
        "uploaded_at": _now_iso(),
    }
    await _db.uploaded_images.update_one({"name": name}, {"$set": doc}, upsert=True)
    return doc


@router.get("/admin/images")
async def list_catalog_images(_: str = Depends(_admin_dep)):
    """List uploaded images from the `uploaded_images` catalog.

    Backed by Mongo (Emergent Object Storage has no list API) — every
    successful upload writes a row here so the admin panel can browse
    the full photo library. Newest first."""
    docs = await _db.uploaded_images.find({}).sort("uploaded_at", -1).to_list(500)
    return [_clean(d) for d in docs]


@router.delete("/admin/images/{name}")
async def delete_catalog_image(name: str, _: str = Depends(_admin_dep)):
    """Remove an image from the admin catalog listing.

    The underlying object stays in Emergent Object Storage (no delete
    API), but hiding the DB row removes it from every admin picker so
    it's effectively gone from the workflow."""
    res = await _db.uploaded_images.delete_one({"name": name})
    return {"deleted": True, "name": name, "removed_from_catalog": res.deleted_count > 0}


@router.put("/admin/site-config")
async def admin_update_site(req: SiteConfigUpdate, _: str = Depends(_admin_dep)):
    payload = {k: v for k, v in req.model_dump().items() if v is not None}
    for secret in ("google_places_api_key", "google_places_server_key"):
        if secret in payload:
            payload[secret] = payload[secret].strip()
            if not payload[secret]:
                payload.pop(secret)  # blank = keep the saved key
    for flag in ("google_places_api_key_set", "google_places_server_key_set", "gbp_tokens_set", "google_review_url_effective"):
        payload.pop(flag, None)
    if payload:
        await _db.site_config.update_one({"_id": "main"}, {"$set": payload}, upsert=True)
    cfg = await _db.site_config.find_one({"_id": "main"})
    cfg.pop("_id", None)
    for secret in ("google_places_api_key", "google_places_server_key", "gbp_tokens"):
        cfg[f"{secret}_set"] = bool(cfg.pop(secret, None))
    return cfg


@router.post("/admin/reviews/test-google-key")
async def admin_test_google_key(_: str = Depends(_admin_dep)):
    from routes.cron import _google_credentials  # noqa: PLC0415
    import httpx  # noqa: PLC0415
    api_key, place_id, source = await _google_credentials()
    if not api_key or not place_id:
        return {"ok": False, "source": source, "error": "No Google key or Place ID saved yet."}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get("https://maps.googleapis.com/maps/api/place/details/json",
                             params={"place_id": place_id, "fields": "reviews,user_ratings_total",
                                     "reviews_sort": "newest", "key": api_key})
    d = r.json()
    if d.get("status") != "OK":
        return {"ok": False, "source": source, "error": f"{d.get('status')}: {d.get('error_message') or 'Google refused the key'}"}
    res = d.get("result") or {}
    return {"ok": True, "source": source, "total_on_google": res.get("user_ratings_total"),
            "newest": [x.get("author_name") for x in (res.get("reviews") or [])]}


# ═══════════════════════════════════════════════════════════════════════════
# Reviews — real Google Business reviews pasted via admin panel
# ═══════════════════════════════════════════════════════════════════════════
class ReviewIn(BaseModel):
    author_name: str = Field(..., min_length=1, max_length=100)
    author_url: Optional[str] = Field(None, max_length=500)
    profile_photo_url: Optional[str] = Field(None, max_length=500)
    rating: int = Field(..., ge=1, le=5)
    text: str = Field(..., min_length=1, max_length=2000)
    relative_time: str = Field("", max_length=60)  # e.g. "2 weeks ago"
    active: bool = True


@router.get("/admin/reviews")
async def admin_list_reviews(_: str = Depends(_admin_dep)):
    """List every review pasted so far, newest first."""
    docs = await _db.reviews.find({}).sort("created_at", -1).to_list(200)
    return [_clean(d) for d in docs]


@router.post("/admin/reviews")
async def admin_create_review(req: ReviewIn, _: str = Depends(_admin_dep)):
    """Paste a review from your Google Business dashboard."""
    import uuid as _uuid
    review_id = f"rev_{_uuid.uuid4().hex[:12]}"
    doc = {
        "id": review_id,
        **req.model_dump(),
        "source": "manual",
        "created_at": _now_iso(),
    }
    if not doc.get("profile_photo_url"):
        # Use a neutral avatar so the card doesn't crash. Google's default
        # avatar CDN pattern works with any name.
        first = req.author_name.strip()[:1].upper() or "G"
        doc["profile_photo_url"] = f"https://ui-avatars.com/api/?name={first}&background=D4A94A&color=fff&size=80&bold=true"
    await _db.reviews.insert_one(doc)
    return _clean(doc)


@router.put("/admin/reviews/{review_id}")
async def admin_update_review(review_id: str, req: ReviewIn, _: str = Depends(_admin_dep)):
    payload = req.model_dump()
    payload["updated_at"] = _now_iso()
    r = await _db.reviews.update_one({"id": review_id}, {"$set": payload})
    if r.matched_count == 0:
        raise HTTPException(404, "Review not found")
    doc = await _db.reviews.find_one({"id": review_id})
    return _clean(doc)


@router.delete("/admin/reviews/{review_id}")
async def admin_delete_review(review_id: str, _: str = Depends(_admin_dep)):
    r = await _db.reviews.delete_one({"id": review_id})
    if r.deleted_count == 0:
        raise HTTPException(404, "Review not found")
    return {"deleted": True, "id": review_id}


# ═══════════════════════════════════════════════════════════════════════════
# Country freeze — one-click "block signups from country X for N hours"
# ═══════════════════════════════════════════════════════════════════════════
class CountryFreezeRequest(BaseModel):
    country: str = Field(..., min_length=1, max_length=80)
    hours: int = Field(24, ge=0, le=720)  # 0 = unfreeze immediately
    reason: Optional[str] = Field(None, max_length=200)


@router.post("/admin/country-freeze")
async def admin_country_freeze(req: CountryFreezeRequest, _: str = Depends(_admin_dep)):
    """Freeze all new signups from `country` for the next N hours (or
    unfreeze if hours == 0). Enforced inside /auth/register."""
    from datetime import datetime, timezone, timedelta
    if req.hours == 0:
        await _db.country_freezes.delete_one({"country": req.country})
        return {"country": req.country, "frozen": False}
    frozen_until = (datetime.now(timezone.utc) + timedelta(hours=req.hours)).isoformat()
    await _db.country_freezes.update_one(
        {"country": req.country},
        {"$set": {
            "country": req.country,
            "frozen_until": frozen_until,
            "reason": req.reason or "",
            "created_at": _now_iso(),
        }},
        upsert=True,
    )
    return {"country": req.country, "frozen": True, "frozen_until": frozen_until}


@router.get("/admin/country-freezes")
async def admin_list_country_freezes(_: str = Depends(_admin_dep)):
    """Return all active freezes so the fraud-watch card can badge them."""
    now = _now_iso()
    docs = await _db.country_freezes.find({"frozen_until": {"$gt": now}}).to_list(200)
    return [_clean(d) for d in docs]


# ═══════════════════════════════════════════════════════════════════════════
# Email domain blocklist — disposable-mail providers that never convert
# ═══════════════════════════════════════════════════════════════════════════
# Curated seed list of the most-abused throwaway providers. The admin panel
# lets you add/remove entries; the check runs inside /auth/register and
# returns HTTP 400 with a friendly message before creating the account.
_DEFAULT_BLOCKED_DOMAINS = [
    "mailinator.com", "guerrillamail.com", "10minutemail.com", "tempmail.com",
    "temp-mail.org", "yopmail.com", "throwawaymail.com", "sharklasers.com",
    "dispostable.com", "getnada.com", "trashmail.com", "maildrop.cc",
    "fakeinbox.com", "mohmal.com", "mytemp.email", "spamgourmet.com",
    "spam4.me", "temporaryemail.net", "tempinbox.com", "moakt.com",
    "email-fake.com", "emlhub.com", "wegwerfemail.de", "einrot.com",
    "grr.la", "guerrillamailblock.com", "pokemail.net", "spam.la",
    "trbvm.com", "byom.de", "dispomail.eu", "burnermail.io", "harakirimail.com",
]


class EmailBlocklistEntry(BaseModel):
    domain: str = Field(..., min_length=3, max_length=120)


@router.get("/admin/email-blocklist")
async def admin_email_blocklist(_: str = Depends(_admin_dep)):
    """Merged view: seed defaults + admin-added entries. Frontend uses this
    to render the CRUD table."""
    custom_docs = await _db.blocked_email_domains.find({}).sort("added_at", -1).to_list(500)
    custom = [{"domain": d["domain"], "added_at": d.get("added_at", ""), "custom": True} for d in custom_docs]
    seeds = [{"domain": d, "added_at": "", "custom": False} for d in _DEFAULT_BLOCKED_DOMAINS if
             not any(c["domain"] == d for c in custom)]
    return {"blocklist": custom + seeds, "seed_count": len(_DEFAULT_BLOCKED_DOMAINS)}


@router.post("/admin/email-blocklist")
async def admin_email_blocklist_add(req: EmailBlocklistEntry, _: str = Depends(_admin_dep)):
    domain = req.domain.strip().lower().lstrip("@")
    if "." not in domain or " " in domain:
        raise HTTPException(400, "Invalid domain format (e.g. tempmail.com)")
    await _db.blocked_email_domains.update_one(
        {"domain": domain},
        {"$set": {"domain": domain, "added_at": _now_iso()}},
        upsert=True,
    )
    return {"domain": domain, "added": True}


@router.delete("/admin/email-blocklist/{domain}")
async def admin_email_blocklist_remove(domain: str, _: str = Depends(_admin_dep)):
    domain = domain.strip().lower()
    # If it's a seed default, "removing" means creating a whitelist override.
    if domain in _DEFAULT_BLOCKED_DOMAINS:
        await _db.blocked_email_domains.update_one(
            {"domain": domain},
            {"$set": {"domain": domain, "whitelisted": True, "added_at": _now_iso()}},
            upsert=True,
        )
        return {"domain": domain, "whitelisted": True}
    r = await _db.blocked_email_domains.delete_one({"domain": domain})
    return {"domain": domain, "deleted": r.deleted_count > 0}


async def is_email_domain_blocked(email: str) -> bool:
    """Called by /auth/register — returns True if the email's domain is on
    the blocklist (seed + custom, minus whitelisted overrides)."""
    if not email or "@" not in email:
        return False
    domain = email.split("@", 1)[1].lower().strip()
    if not domain:
        return False
    # Whitelist override on a seed domain?
    row = await _db.blocked_email_domains.find_one({"domain": domain})
    if row:
        if row.get("whitelisted"):
            return False
        return True
    return domain in _DEFAULT_BLOCKED_DOMAINS


# ═══════════════════════════════════════════════════════════════════════════
# Warm-lead analytics — how often returning visitors open the chat vs first-timers
# ═══════════════════════════════════════════════════════════════════════════
class ChatOpenEvent(BaseModel):
    visit_count: int = Field(1, ge=1, le=999)
    warm_lead: bool = False


@router.post("/chat/track-open")
async def chat_track_open(req: ChatOpenEvent, request: Request):
    """Public — client-side POST when the chat widget opens. Rate-limited
    trivially by the sessionStorage guard on the frontend."""
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else "")
    await _db.chat_open_events.insert_one({
        "visit_count": req.visit_count,
        "warm_lead": bool(req.warm_lead),
        "ip": (ip or "")[:64],
        "at": _now_iso(),
    })
    return {"tracked": True}


class PromoCopyEvent(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    visit_count: int = Field(1, ge=1, le=999)


@router.post("/chat/track-promo-copy")
async def chat_track_promo_copy(req: PromoCopyEvent, request: Request):
    """Public — fires when a warm-lead visitor copies the promo code from
    the chat panel. Lets admins see which returning visitors actually
    engaged with the discount (vs just seeing it)."""
    ip = request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (
        request.client.host if request.client else "")
    await _db.promo_copy_events.insert_one({
        "code": (req.code or "")[:32].upper(),
        "visit_count": req.visit_count,
        "ip": (ip or "")[:64],
        "at": _now_iso(),
    })
    return {"tracked": True}


@router.get("/admin/analytics/pickup-audit")
async def admin_pickup_audit(_: str = Depends(_admin_dep)):
    """Driver check-in GPS audit — for every booking with `driver_pickup_lat/lng`
    stamped, computes the great-circle distance to the closest known Nassau
    anchor keyword-matched from the booked `pickup_location`. Any check-in
    that lands >500m away is flagged for admin review.

    Keeps the audit self-contained (no external Google Places lookups) via a
    small anchor table. Bookings whose pickup text doesn't match any anchor
    fall back to the general Nassau centroid as a coarse sanity check.
    """
    import math
    from datetime import datetime, timezone, timedelta

    # Common Nassau meeting spots we ship taxis to/from. Coordinates are
    # rough but well within the 500m tolerance for their surrounding area.
    ANCHORS = [
        ("cruise", 25.0785, -77.3395, "Cruise Port / Prince George Wharf"),
        ("prince george", 25.0785, -77.3395, "Cruise Port / Prince George Wharf"),
        ("downtown", 25.0785, -77.3400, "Downtown Nassau"),
        ("bay street", 25.0782, -77.3396, "Bay Street"),
        ("lpia", 25.0393, -77.4661, "LPIA Airport"),
        ("airport", 25.0393, -77.4661, "LPIA Airport"),
        ("cable beach", 25.0808, -77.4059, "Cable Beach"),
        ("baha mar", 25.0782, -77.4126, "Baha Mar"),
        ("atlantis", 25.0834, -77.3199, "Atlantis Paradise Island"),
        ("paradise island", 25.0850, -77.3200, "Paradise Island"),
        ("junkanoo", 25.0824, -77.3435, "Junkanoo Beach"),
        ("love beach", 25.0770, -77.4650, "Love Beach"),
        ("arawak", 25.0778, -77.3625, "Arawak Cay / Fish Fry"),
        ("fish fry", 25.0778, -77.3625, "Arawak Cay / Fish Fry"),
        ("lyford", 25.0180, -77.5195, "Lyford Cay"),
    ]
    NASSAU_CENTROID = (25.0602, -77.3450, "Nassau (approx.)")
    FLAG_METERS = 500

    def _haversine_m(a_lat, a_lng, b_lat, b_lng):
        R = 6371000.0
        p1 = math.radians(a_lat); p2 = math.radians(b_lat)
        dp = math.radians(b_lat - a_lat); dl = math.radians(b_lng - a_lng)
        x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return R * 2 * math.asin(min(1.0, math.sqrt(x)))

    def _anchor_for(pickup_text: str):
        s = (pickup_text or "").lower()
        for kw, lat, lng, label in ANCHORS:
            if kw in s:
                return lat, lng, label
        return NASSAU_CENTROID

    since = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    cur = _db.bookings.find({
        "driver_pickup_lat": {"$exists": True, "$ne": None},
        "driver_pickup_lng": {"$exists": True, "$ne": None},
        "driver_checked_in_at": {"$gte": since},
    }, {
        "id": 1, "customer_name": 1, "pickup_location": 1,
        "driver_pickup_lat": 1, "driver_pickup_lng": 1,
        "driver_pickup_accuracy_m": 1, "driver_checked_in_at": 1,
        "driver_confirmed_pickup_location": 1, "item_name": 1,
    }).sort("driver_checked_in_at", -1).limit(200)

    rows = []
    flagged = 0
    async for b in cur:
        pickup_text = b.get("driver_confirmed_pickup_location") or b.get("pickup_location") or ""
        exp_lat, exp_lng, exp_label = _anchor_for(pickup_text)
        d_m = _haversine_m(exp_lat, exp_lng, float(b["driver_pickup_lat"]), float(b["driver_pickup_lng"]))
        is_flagged = d_m > FLAG_METERS
        if is_flagged:
            flagged += 1
        rows.append({
            "booking_id": b.get("id"),
            "customer_name": b.get("customer_name", ""),
            "item_name": b.get("item_name", ""),
            "pickup_location": pickup_text,
            "expected_anchor_label": exp_label,
            "expected_lat": exp_lat,
            "expected_lng": exp_lng,
            "driver_lat": float(b["driver_pickup_lat"]),
            "driver_lng": float(b["driver_pickup_lng"]),
            "accuracy_m": b.get("driver_pickup_accuracy_m"),
            "distance_m": round(d_m, 1),
            "distance_km": round(d_m / 1000, 2),
            "flagged": is_flagged,
            "at": b.get("driver_checked_in_at"),
        })

    return {
        "window_days": 60,
        "flag_threshold_m": FLAG_METERS,
        "total": len(rows),
        "flagged": flagged,
        "rows": rows,
    }


@router.get("/admin/analytics/warm-lead")
async def admin_warm_lead_stats(_: str = Depends(_admin_dep)):
    """Aggregate warm-lead engagement — visitors who opened the chat on
    their 3rd+ session vs first-timers. Returns 30-day window counts +
    a simple conversion ratio comparison."""
    from datetime import datetime, timezone, timedelta
    since = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    q = {"at": {"$gte": since}}
    total_opens = await _db.chat_open_events.count_documents(q)
    warm_opens = await _db.chat_open_events.count_documents({**q, "warm_lead": True})
    first_opens = await _db.chat_open_events.count_documents({**q, "warm_lead": False})

    # Approximate unique visitors via distinct IPs — good enough signal
    warm_ips = len(await _db.chat_open_events.distinct("ip", {**q, "warm_lead": True}))
    first_ips = len(await _db.chat_open_events.distinct("ip", {**q, "warm_lead": False}))

    # Simple "engagement rate" — chat opens per unique visitor. Warm-lead
    # visitors typically show 2-3x this ratio in reality; we render the
    # comparison as a visible lift indicator on the admin card.
    warm_rate = round(warm_opens / warm_ips, 2) if warm_ips else 0.0
    first_rate = round(first_opens / first_ips, 2) if first_ips else 0.0
    lift = round(((warm_rate / first_rate) - 1) * 100, 1) if first_rate else 0.0

    # ─── Promo-copy counters ──────────────────────────────────────────
    # Same 30-day window. Only reflects clicks on the chat-panel promo
    # card, which is only rendered for warm leads when the admin has an
    # active promo configured.
    promo_copies = await _db.promo_copy_events.count_documents(q)
    promo_copy_uniques = len(await _db.promo_copy_events.distinct("ip", q))

    return {
        "window_days": 30,
        "total_opens": total_opens,
        "warm_opens": warm_opens,
        "first_opens": first_opens,
        "warm_unique_visitors": warm_ips,
        "first_unique_visitors": first_ips,
        "warm_engagement_rate": warm_rate,
        "first_engagement_rate": first_rate,
        "warm_vs_first_lift_pct": lift,
        "promo_copies": promo_copies,
        "promo_copy_uniques": promo_copy_uniques,
    }


# ═══════════════════════════════════════════════════════════════════════════
# Tokens & Secrets — DB-managed API keys / access tokens.
# Backed by secrets_store; overrides `.env` at read time. Sensitive values
# are never returned in plaintext (only a last-4 mask).
# ═══════════════════════════════════════════════════════════════════════════

class TokenUpdate(BaseModel):
    key: str
    value: Optional[str] = None  # None or "" clears the DB override


@router.get("/admin/tokens")
async def admin_list_tokens(_: str = Depends(_admin_dep)):
    """Return the token registry with current fill status per key."""
    import secrets_store as _ss
    # Re-prime from Mongo so parallel admin sessions see fresh writes.
    await _ss.prime()
    return {"tokens": _ss.snapshot_for_admin()}


@router.put("/admin/tokens")
async def admin_upsert_token(req: TokenUpdate, _: str = Depends(_admin_dep)):
    """Upsert a single token in Mongo. Empty value removes the override."""
    import secrets_store as _ss
    if not _ss.is_registered(req.key):
        raise HTTPException(400, f"Unknown token key: {req.key}")
    await _ss.set_secret(req.key, req.value)
    return {"ok": True, "key": req.key, "cleared": req.value in (None, "")}


@router.delete("/admin/tokens/{key}")
async def admin_clear_token(key: str, _: str = Depends(_admin_dep)):
    """Clear a token's DB override (falls back to .env value if any)."""
    import secrets_store as _ss
    if not _ss.is_registered(key):
        raise HTTPException(400, f"Unknown token key: {key}")
    await _ss.set_secret(key, None)
    return {"ok": True, "key": key, "cleared": True}


@router.get("/admin/tokens/facebook/status")
async def admin_facebook_status(_: str = Depends(_admin_dep)):
    """Live probe — hits Facebook Graph API with the current token so the
    admin can confirm the token works before relying on auto-post."""
    from facebook import facebook_status
    return await facebook_status()


@router.get("/admin/tokens/env-snapshot")
async def admin_env_snapshot(reveal: bool = False, _: str = Depends(_admin_dep)):
    """Export the current effective config as a .env-style text block.

    - Groups keys by section (mirrors the admin panel layout).
    - Sensitive values are always masked ("<masked-••••XXXX>") unless the
      caller explicitly passes `reveal=true`, which requires admin auth
      (already gated by _admin_dep) and echoes plaintext so the owner can
      hand off / migrate hosts.
    - Also annotates each line with its current source (`# db-override`,
      `# .env`, or `# unset`).
    """
    import secrets_store as _ss
    from datetime import datetime, timezone
    await _ss.prime()
    snapshot = _ss.snapshot_for_admin()

    # Group by registry order.
    lines: list[str] = []
    lines.append(f"# Rox Taxi — effective config snapshot")
    lines.append(f"# Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    lines.append(f"# Source: {'PLAINTEXT (reveal=true)' if reveal else 'MASKED — regenerate with reveal=true to export real secrets'}")
    lines.append("")

    current_group = None
    for row in snapshot:
        if row["group"] != current_group:
            current_group = row["group"]
            lines.append(f"# ── {current_group} ──")
        key = row["key"]
        source_tag = {"db": "db-override", "env": ".env", "unset": "unset"}.get(row["source"], "unknown")
        if not row["has_value"]:
            lines.append(f'# {key}=  # unset')
            continue
        if row["sensitive"]:
            if reveal:
                # Read the real underlying value via get_secret (db-first, env-fallback).
                val = _ss.get_secret(key, "")
                lines.append(f'{key}="{val}"  # {source_tag}')
            else:
                lines.append(f'# {key}=<masked-{row["masked"]}>  # {source_tag} (sensitive — use reveal=true to export)')
        else:
            val = row.get("value") or _ss.get_secret(key, "")
            lines.append(f'{key}="{val}"  # {source_tag}')
        # blank line between visually-related groups is handled by the group header

    text = "\n".join(lines) + "\n"
    return {"generated_at": datetime.now(timezone.utc).isoformat(), "reveal": reveal, "text": text}


# ---- Home hero slides CRUD ------------------------------------------------
# Registered BEFORE the parameterized /admin/{kind} catch-all so FastAPI
# routes /admin/home-slides literally instead of shadowing to kind="home-slides".
@router.get("/admin/home-slides")
async def admin_list_slides(_: str = Depends(_admin_dep)):
    docs = await _db.home_slides.find({}).sort("order", 1).to_list(100)
    return [_clean(d) for d in docs]


@router.post("/admin/home-slides")
async def admin_create_slide(slide: HomeSlideUpsert, _: str = Depends(_admin_dep)):
    doc = slide.model_dump()
    doc["id"] = f"slide-{uuid.uuid4().hex[:8]}"
    doc["created_at"] = _now_iso()
    await _db.home_slides.insert_one(doc)
    return _clean(doc)


@router.put("/admin/home-slides/{sid}")
async def admin_update_slide(sid: str, slide: HomeSlideUpsert, _: str = Depends(_admin_dep)):
    payload = slide.model_dump()
    payload["updated_at"] = _now_iso()
    res = await _db.home_slides.update_one({"id": sid}, {"$set": payload})
    if res.matched_count == 0:
        raise HTTPException(404, "Slide not found")
    doc = await _db.home_slides.find_one({"id": sid})
    return _clean(doc)


@router.delete("/admin/home-slides/{sid}")
async def admin_delete_slide(sid: str, _: str = Depends(_admin_dep)):
    res = await _db.home_slides.delete_one({"id": sid})
    if res.deleted_count == 0:
        raise HTTPException(404, "Slide not found")
    return {"deleted": True}


# ============================================================================
# Catalog CRUD (catch-all patterns — registered LAST so specific routes win)
# ============================================================================

def _coll_by_kind(kind: str):
    return {"tours": _db.tours, "taxi_services": _db.taxi_services, "rentals": _db.rentals}.get(kind)


# Regex constrains the `/admin/{kind}` catch-all family to real catalog
# kinds only. Without this, FastAPI happily matched URLs like
# `/admin/dashboard/kpis` and `/admin/payments/summary` as
# kind=dashboard,item_id=kpis — then returned 405 (path matched, wrong
# method) on every GET/POST probe and polluted the logs. Narrow the
# pattern so unknown URLs cleanly 404 instead.
_KIND_REGEX = "^(tours|taxi_services|rentals)$"


# ─── Admin sessions monitor (signed-in devices) ───────────────────
# Lists every live admin session (JWT not expired AND not revoked) with
# device, IP, issued-at, last-seen so the owner can see from the dashboard
# who is logged in — and revoke any session they don't recognise. The
# revoke button inserts the token hash into `admin_revoked_tokens` so
# `require_admin` 401s on the next request from that cookie.
#
# Also includes the TRUSTED-DEVICES surface: admins can mark a device/
# city combo as safe so routine logins from their laptop stop firing the
# "new admin device" alert on every session.
import hashlib as _admin_hashlib


def _admin_parse_ua(ua: str) -> str:
    ua = ua or ""
    browser = "Browser"
    if "Chrome" in ua and "Edg" not in ua and "OPR" not in ua:
        browser = "Chrome"
    elif "Firefox" in ua:
        browser = "Firefox"
    elif "Safari" in ua and "Chrome" not in ua:
        browser = "Safari"
    elif "Edg" in ua:
        browser = "Edge"
    os_name = "Unknown"
    if "iPhone" in ua or "iPad" in ua:
        os_name = "iOS"
    elif "Android" in ua:
        os_name = "Android"
    elif "Macintosh" in ua or "Mac OS" in ua:
        os_name = "macOS"
    elif "Windows" in ua:
        os_name = "Windows"
    elif "Linux" in ua:
        os_name = "Linux"
    return f"{browser} on {os_name}" if os_name != "Unknown" else browser


@router.get("/admin/sessions")
async def list_admin_sessions(
    request: Request,
    _: str = Depends(_require_admin_placeholder),
    authorization: Optional[str] = Header(None),
):
    cur_token = request.cookies.get("admin_session") or ""
    if not cur_token and authorization and authorization.startswith("Bearer "):
        cur_token = authorization.split(" ", 1)[1]
    cur_hash = _admin_hashlib.sha256(cur_token.encode()).hexdigest() if cur_token else ""
    revoked = {
        d["token_hash"] async for d in
        _db.admin_revoked_tokens.find({}, {"token_hash": 1, "_id": 0})
    }
    now = datetime.now(timezone.utc)
    out = []
    async for s in _db.admin_sessions.find({}).sort("last_seen_at", -1):
        th = s.get("token_hash")
        if th in revoked:
            continue
        exp = s.get("expires_at")
        if isinstance(exp, datetime):
            exp_aware = exp if exp.tzinfo else exp.replace(tzinfo=timezone.utc)
            if exp_aware < now:
                continue
        # Resolve a human-readable location from the cached IP geo. We
        # prefer the city we stamped at insert, then fall back to a live
        # cache lookup so sessions created before this column existed
        # still get a label.
        location = (s.get("city") or "").strip()
        country = ""
        ip = s.get("last_ip") or s.get("ip") or ""
        try:
            geo_doc = await _db.visitor_geo_cache.find_one({"_id": ip}) if ip else None
            geo = (geo_doc or {}).get("geo") or {}
            if not location:
                location = (geo.get("city") or "").strip()
            country = (geo.get("country") or "").strip()
        except Exception:  # noqa: BLE001
            pass
        label_parts = [p for p in [location, country] if p]
        location_label = ", ".join(label_parts) if label_parts else (ip or "Unknown")
        out.append({
            "id": (th or "")[:16],
            "token_hash_prefix": (th or "")[:16],
            "sub": s.get("sub"),
            "device": _admin_parse_ua(s.get("last_ua") or s.get("ua") or ""),
            "ip": ip,
            "location": location_label,
            "city": location,
            "country": country,
            "trusted": bool(s.get("trusted")),
            "issued_at": s["issued_at"].isoformat() if isinstance(s.get("issued_at"), datetime) else s.get("issued_at"),
            "last_seen_at": s["last_seen_at"].isoformat() if isinstance(s.get("last_seen_at"), datetime) else s.get("last_seen_at"),
            "expires_at": exp.isoformat() if isinstance(exp, datetime) else exp,
            "current": bool(cur_hash and th == cur_hash),
        })
    return {"sessions": out, "count": len(out)}


@router.post("/admin/sessions/{session_prefix}/revoke")
async def revoke_admin_session(
    session_prefix: str,
    _: str = Depends(_require_admin_placeholder),
):
    if not session_prefix or len(session_prefix) < 8:
        raise HTTPException(400, "Invalid session id")
    doc = await _db.admin_sessions.find_one({
        "token_hash": {"$regex": f"^{session_prefix}"},
    })
    if not doc:
        raise HTTPException(404, "Session not found")
    expires_at = doc.get("expires_at") or (datetime.now(timezone.utc) + timedelta(days=7))
    await _db.admin_revoked_tokens.update_one(
        {"token_hash": doc["token_hash"]},
        {"$setOnInsert": {
            "token_hash": doc["token_hash"],
            "revoked_at": datetime.now(timezone.utc),
            "expires_at": expires_at,
            "sub": doc.get("sub"),
            "revoked_from": "admin_sessions_monitor",
        }},
        upsert=True,
    )
    return {"ok": True, "session_prefix": session_prefix}


# ─── Trusted admin devices ───────────────────────────────────────────
@router.get("/admin/trusted-devices")
async def list_trusted_devices(admin: str = Depends(_require_admin_placeholder)):
    out = []
    async for td in _db.admin_trusted_devices.find({"sub": admin}).sort("trusted_at", -1):
        out.append({
            "id": str(td.get("_id")),
            "device_signature": td.get("device_signature"),
            "city": td.get("city"),
            "trusted_at": td["trusted_at"].isoformat() if isinstance(td.get("trusted_at"), datetime) else td.get("trusted_at"),
            "label": td.get("label") or "",
        })
    return {"devices": out, "count": len(out)}


class TrustDeviceRequest(BaseModel):
    session_prefix: Optional[str] = None    # trust the device behind THIS session row
    device_signature: Optional[str] = None  # or trust an arbitrary signature+city combo
    city: Optional[str] = None
    label: Optional[str] = Field(None, max_length=60)


@router.post("/admin/trusted-devices")
async def trust_device(
    req: TrustDeviceRequest,
    admin: str = Depends(_require_admin_placeholder),
):
    """Mark a device as trusted so future logins from the same device/city
    combo for `admin` skip the "new admin device" alert.

    Call with EITHER `session_prefix` (easy: pulls signature+city from the
    `admin_sessions` row) OR an explicit `device_signature` + `city`.
    """
    signature = (req.device_signature or "").strip()
    city = (req.city or "").strip()
    if req.session_prefix:
        if len(req.session_prefix) < 8:
            raise HTTPException(400, "Invalid session id")
        sess = await _db.admin_sessions.find_one({
            "sub": admin,
            "token_hash": {"$regex": f"^{req.session_prefix}"},
        })
        if not sess:
            raise HTTPException(404, "Session not found for this admin")
        signature = (sess.get("device_signature")
                     or _admin_parse_ua(sess.get("last_ua") or sess.get("ua") or "")
                     or "")
        city = (sess.get("city") or "").strip()
    if not signature:
        raise HTTPException(400, "device_signature required")

    now = datetime.now(timezone.utc)
    await _db.admin_trusted_devices.update_one(
        {"sub": admin, "device_signature": signature, "city": city.lower()},
        {"$set": {
            "sub": admin,
            "device_signature": signature,
            "city": city.lower(),
            "label": (req.label or "")[:60],
            "trusted_at": now,
        }},
        upsert=True,
    )
    # Mirror on the admin_sessions rows so the Sessions Monitor UI shows
    # the trusted-ribbon for every current session that matches.
    await _db.admin_sessions.update_many(
        {"sub": admin, "device_signature": signature},
        {"$set": {"trusted": True}},
    )
    return {"ok": True, "device_signature": signature, "city": city.lower()}


@router.delete("/admin/trusted-devices/{device_id}")
async def untrust_device(
    device_id: str,
    admin: str = Depends(_require_admin_placeholder),
):
    from bson import ObjectId
    try:
        _id = ObjectId(device_id)
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Invalid device id")
    doc = await _db.admin_trusted_devices.find_one({"_id": _id, "sub": admin})
    if not doc:
        raise HTTPException(404, "Trusted device not found")
    await _db.admin_trusted_devices.delete_one({"_id": _id})
    # Clear the ribbon on any matching sessions
    await _db.admin_sessions.update_many(
        {"sub": admin, "device_signature": doc.get("device_signature")},
        {"$set": {"trusted": False}},
    )
    return {"ok": True}


class RenameDeviceRequest(BaseModel):
    label: str = Field("", max_length=60)


@router.patch("/admin/trusted-devices/{device_id}")
async def rename_trusted_device(
    device_id: str,
    req: RenameDeviceRequest,
    admin: str = Depends(_require_admin_placeholder),
):
    """Change a trusted device's friendly label (e.g. "Office MacBook")
    without having to untrust+re-trust it."""
    from bson import ObjectId
    try:
        _id = ObjectId(device_id)
    except Exception:  # noqa: BLE001
        raise HTTPException(400, "Invalid device id")
    label = (req.label or "").strip()[:60]
    result = await _db.admin_trusted_devices.update_one(
        {"_id": _id, "sub": admin},
        {"$set": {"label": label}},
    )
    if result.matched_count == 0:
        raise HTTPException(404, "Trusted device not found")
    doc = await _db.admin_trusted_devices.find_one({"_id": _id})
    return {
        "ok": True,
        "id": device_id,
        "label": doc.get("label", "") if doc else label,
    }


# ─── Public weekend-surcharge config (no auth) ───────────────────────
# Lets the public booking modal preview the Sunday-pickup surcharge
# BEFORE the guest commits — not just on reschedule.
@router.get("/public/weekend-surcharge")
async def public_weekend_surcharge():
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    ws = cfg.get("weekend_surcharge") or {}
    return {
        "enabled": bool(ws.get("enabled", True)),
        "amount_usd": float(ws.get("amount_usd", 15.0) or 0.0),
        "service_types": ws.get("service_types") or ["taxi", "tour"],
    }


# ─── Stripe live-mode diagnostic ─────────────────────────────────────
# Dashboard card calls this to tell the owner "you ARE in sandbox" / "you
# ARE in live mode". Includes the key prefix so the owner can tell at a
# glance which env the deployed backend is using.
@router.get("/admin/stripe-live-check")
async def stripe_live_check(admin: str = Depends(_require_admin_placeholder)):
    from secrets_store import get_secret as _gs  # noqa: PLC0415
    key = (_gs("STRIPE_API_KEY", "") or "").strip()
    prefix = key[:8] if key else ""
    is_sandbox_proxy = (key.lower() == "sk_test_emergent")
    is_test = key.startswith("sk_test_")
    is_live = key.startswith("sk_live_")
    webhook_secret_set = bool((_gs("STRIPE_WEBHOOK_SECRET", "") or "").strip())

    # Peek at the most recent payment_transactions row so we can also
    # show whether real sessions have landed with a `cs_live_` prefix.
    last_tx = await _db.payment_transactions.find_one(
        {}, sort=[("created_at", -1)],
    )
    last_session_prefix = ""
    last_session_created = None
    if last_tx:
        sid = last_tx.get("session_id") or ""
        last_session_prefix = sid[:8] if sid else ""
        last_session_created = last_tx.get("created_at")

    suggestions = []
    if is_sandbox_proxy:
        suggestions.append(
            "You're on the shared Emergent sandbox (sk_test_emergent). "
            "No funds reach your Stripe account. Paste your real sk_live_... "
            "key into backend/.env on your VPS, rebuild, and restart."
        )
    elif is_test:
        suggestions.append(
            "You're using a Stripe TEST key (sk_test_...). "
            "No real money flows. Swap in your sk_live_... key when ready."
        )
    elif is_live:
        if not webhook_secret_set:
            suggestions.append(
                "Live key is set but STRIPE_WEBHOOK_SECRET is missing — "
                "payments will complete but the webhook won't update bookings."
            )
    else:
        suggestions.append("STRIPE_API_KEY is missing or malformed.")

    return {
        "key_prefix": prefix + ("…" if key else ""),
        "mode": "live" if is_live else ("test" if is_test else "unknown"),
        "is_sandbox_proxy": is_sandbox_proxy,
        "is_live": is_live,
        "webhook_secret_set": webhook_secret_set,
        "last_session_prefix": last_session_prefix,
        "last_session_created": last_session_created,
        "suggestions": suggestions,
    }


# ─── Weekend surcharge toggle ────────────────────────────────────────
@router.get("/admin/weekend-surcharge")
async def get_weekend_surcharge(_: str = Depends(_require_admin_placeholder)):
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    ws = cfg.get("weekend_surcharge") or {}
    return {
        "enabled": bool(ws.get("enabled", True)),
        "amount_usd": float(ws.get("amount_usd", 15.0) or 0.0),
        "service_types": ws.get("service_types") or ["taxi", "tour"],
    }


class WeekendSurchargeRequest(BaseModel):
    enabled: Optional[bool] = None
    amount_usd: Optional[float] = Field(None, ge=0.0, le=500.0)
    service_types: Optional[List[str]] = None


class GroupPricingRequest(BaseModel):
    min_pax: Optional[int] = Field(None, ge=2, le=100)
    per_head_discount_pct: Optional[float] = Field(None, ge=0.0, le=50.0)
    deposit_pct: Optional[float] = Field(None, ge=10.0, le=100.0)
    min_lead_hours: Optional[int] = Field(None, ge=1, le=720)


@router.put("/admin/group-pricing")
async def set_group_pricing(
    req: GroupPricingRequest,
    _: str = Depends(_require_admin_placeholder),
):
    """Admin control for `site_config.group_pricing`. Flows live to the
    public `/groups/book` quote preview and `/group-bookings/quote`
    without a backend restart."""
    patch: Dict[str, Any] = {}
    if req.min_pax is not None:
        patch["group_pricing.min_pax"] = int(req.min_pax)
    if req.per_head_discount_pct is not None:
        patch["group_pricing.per_head_discount_pct"] = round(float(req.per_head_discount_pct), 2)
    if req.deposit_pct is not None:
        patch["group_pricing.deposit_pct"] = round(float(req.deposit_pct), 2)
    if req.min_lead_hours is not None:
        patch["group_pricing.min_lead_hours"] = int(req.min_lead_hours)
    if not patch:
        raise HTTPException(400, "Nothing to update")
    patch["updated_at"] = _now_iso()
    await _db.site_config.update_one({"_id": "main"}, {"$set": patch}, upsert=True)
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    return cfg.get("group_pricing") or {}


@router.put("/admin/weekend-surcharge")
async def set_weekend_surcharge(
    req: WeekendSurchargeRequest,
    _: str = Depends(_require_admin_placeholder),
):
    patch: Dict[str, Any] = {}
    if req.enabled is not None:
        patch["weekend_surcharge.enabled"] = bool(req.enabled)
    if req.amount_usd is not None:
        patch["weekend_surcharge.amount_usd"] = round(float(req.amount_usd), 2)
    if req.service_types is not None:
        # Only accept the known service type labels
        allowed = {"taxi", "tour", "rental", "excursion"}
        cleaned = [s.lower() for s in req.service_types if s and s.lower() in allowed]
        patch["weekend_surcharge.service_types"] = cleaned
    if not patch:
        raise HTTPException(400, "Nothing to update")
    patch["updated_at"] = _now_iso()
    await _db.site_config.update_one({"_id": "main"}, {"$set": patch}, upsert=True)
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    return cfg.get("weekend_surcharge") or {}


# ─── Catch-all 404s for unknown admin sub-paths ───────────────────
# Registered BEFORE the `/admin/{kind}/{item_id}` family so stale probes
# to `/api/admin/dashboard/kpis` and `/api/admin/payments/summary` (which
# used to match as kind=dashboard,item_id=kpis) now cleanly return 404
# instead of a noisy 405. The real `/admin/payments` + `.../zelle-mark-
# paid` + `.../{payment_id}/refund` are registered earlier in the file
# (lines ~114, 677, 713) so they still take priority.
@router.api_route(
    "/admin/dashboard/{tail:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD"],
    include_in_schema=False,
)
async def _admin_dashboard_404(tail: str):
    raise HTTPException(404, f"Unknown admin dashboard path: /{tail}")


@router.api_route(
    "/admin/payments/{tail:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD"],
    include_in_schema=False,
)
async def _admin_payments_catchall(tail: str):
    raise HTTPException(404, f"Unknown admin payments path: /{tail}")


@router.post("/admin/{kind}")
async def admin_create_item(
    kind: str = FPath(..., pattern=_KIND_REGEX),
    item: ItemUpsert = Body(...),
    admin_email: str = Depends(_admin_dep),
):
    coll = _coll_by_kind(kind)
    if coll is None:
        raise HTTPException(404, "Unknown collection")
    doc = {k: v for k, v in item.model_dump().items() if v is not None}
    doc["id"] = f"{kind[:3]}-{uuid.uuid4().hex[:8]}"
    doc["created_at"] = _now_iso()
    # Seed an initial price_history entry so audit trail starts from birth.
    doc["price_history"] = [{
        "old_price": None,
        "new_price": float(item.price),
        "reason": "Item created",
        "changed_by": admin_email,
        "changed_at": _now_iso(),
    }]
    await coll.insert_one(doc)
    return _clean(doc)


@router.get("/admin/{kind}")
async def admin_list_items(
    kind: str = FPath(..., pattern=_KIND_REGEX),
    _: str = Depends(_admin_dep),
):
    coll = _coll_by_kind(kind)
    if coll is None:
        raise HTTPException(404, "Unknown collection")
    docs = await coll.find({}).to_list(500)
    return [_clean(d) for d in docs]


@router.put("/admin/{kind}/{item_id}")
async def admin_update_item(
    kind: str = FPath(..., pattern=_KIND_REGEX),
    item_id: str = FPath(...),
    item: ItemUpsert = Body(...),
    admin_email: str = Depends(_admin_dep),
):
    coll = _coll_by_kind(kind)
    if coll is None:
        raise HTTPException(404, "Unknown collection")
    existing = await coll.find_one({"id": item_id})
    if not existing:
        raise HTTPException(404, "Item not found")

    payload = {k: v for k, v in item.model_dump().items() if v is not None}
    payload["updated_at"] = _now_iso()

    # If price changed via the full-form save, log the change in price_history.
    update_ops: Dict[str, Any] = {"$set": payload}
    old_price = float(existing.get("price") or 0)
    new_price = float(item.price)
    if abs(old_price - new_price) > 0.001:
        update_ops["$push"] = {"price_history": {
            "old_price": old_price,
            "new_price": new_price,
            "reason": "Edited via full form",
            "changed_by": admin_email,
            "changed_at": _now_iso(),
        }}
    await coll.update_one({"id": item_id}, update_ops)
    doc = await coll.find_one({"id": item_id})
    return _clean(doc)


@router.patch("/admin/{kind}/{item_id}/price")
async def admin_update_price(
    kind: str = FPath(..., pattern=_KIND_REGEX),
    item_id: str = FPath(...),
    req: PriceUpdate = Body(...),
    admin_email: str = Depends(_admin_dep),
):
    """Dedicated price-change endpoint that appends to price_history.

    Kept separate from the full PUT so the admin UI can offer a lightweight
    'change price + reason' flow without re-sending the entire item payload.
    """
    coll = _coll_by_kind(kind)
    if coll is None:
        raise HTTPException(404, "Unknown collection")
    if req.price is None or req.price <= 0:
        raise HTTPException(422, "Price must be a positive number")
    doc = await coll.find_one({"id": item_id})
    if not doc:
        raise HTTPException(404, "Item not found")

    old_price = float(doc.get("price") or 0)
    new_price = float(req.price)
    if abs(old_price - new_price) < 0.001:
        raise HTTPException(400, "New price is identical to the current price")

    entry = {
        "old_price": old_price,
        "new_price": new_price,
        "reason": (req.reason or "").strip() or "No reason provided",
        "changed_by": admin_email,
        "changed_at": _now_iso(),
    }
    await coll.update_one(
        {"id": item_id},
        {
            "$set": {"price": new_price, "updated_at": _now_iso()},
            "$push": {"price_history": entry},
        },
    )
    doc = await coll.find_one({"id": item_id})
    return _clean(doc)


@router.get("/admin/{kind}/{item_id}/price-history")
async def admin_price_history(
    kind: str = FPath(..., pattern=_KIND_REGEX),
    item_id: str = FPath(...),
    _: str = Depends(_admin_dep),
):
    coll = _coll_by_kind(kind)
    if coll is None:
        raise HTTPException(404, "Unknown collection")
    doc = await coll.find_one({"id": item_id})
    if not doc:
        raise HTTPException(404, "Item not found")
    history = list(doc.get("price_history") or [])
    history.sort(key=lambda h: h.get("changed_at") or "", reverse=True)
    return {
        "id": doc.get("id"),
        "name": doc.get("name"),
        "current_price": doc.get("price"),
        "history": history,
    }


@router.delete("/admin/{kind}/{item_id}")
async def admin_delete_item(
    kind: str = FPath(..., pattern=_KIND_REGEX),
    item_id: str = FPath(...),
    _: str = Depends(_admin_dep),
):
    coll = _coll_by_kind(kind)
    if coll is None:
        raise HTTPException(404, "Unknown collection")
    res = await coll.delete_one({"id": item_id})
    if res.deleted_count == 0:
        raise HTTPException(404, "Item not found")
    return {"deleted": True}


# ─────────────────── Admin: Owner SMS Live Diagnostic ────────────────────
@router.post("/admin/diag/owner-sms-live")
async def admin_diag_owner_sms_live(_: str = Depends(_admin_dep)):
    """Live diagnostic for the admin SMS pipeline. Fires a real test SMS
    through `send_owner_sms` with `force_priority=True` so the quiet-hour
    gate never silently queues it, then returns the full per-recipient
    report (phone, label, sent, error, provider).

    Also exposes the exact Twilio from-number + SID prefix so an admin can
    verify at a glance whether the right credentials are loaded on prod.

    Use when real bookings aren't buzzing — hit this once from `/admin` and
    the response tells you if it's a bad from-number, deactivated SID, or
    an empty recipient roster. Does NOT read bookings — pure plumbing test.
    """
    from notifications import send_owner_sms, _owner_sms_recipients_resolved, _in_owner_quiet_hours
    from secrets_store import get_secret as _gs

    sid = (_gs("TWILIO_ACCOUNT_SID") or "").strip()
    from_num = (_gs("TWILIO_FROM_NUMBER") or "").strip()
    recipients_cfg = _owner_sms_recipients_resolved()
    msg = (
        "Rox prod SMS test · if you see this, Twilio + roster + routing are all healthy. "
        "Reply STOP to opt out."
    )
    report = send_owner_sms(msg, kind="activity", force_priority=True)
    return {
        "ok": bool(report.get("sent")),
        "twilio_from_number": from_num or "(not set)",
        "twilio_sid_prefix": (sid[:6] + "…") if sid else "(not set)",
        "quiet_hours_now": _in_owner_quiet_hours(),
        "recipients_configured": [
            {"phone": r["phone"], "label": r["label"],
             "subscriptions": r["subscriptions"], "quiet_hours": r["quiet_hours"]}
            for r in recipients_cfg
        ],
        "report": report,
    }

