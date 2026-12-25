"""Holiday flyer blast: email + text the Christmas flyer once to every guest who has booked."""
import asyncio
import logging
import re
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from pydantic import BaseModel

router = APIRouter()
_db = _now_iso = _require_admin = None
CAMPAIGN = "holiday-2026"
FLYER_PATH = "/flyers/rox-holiday-jetski-square.jpg"
TEST_NAME = re.compile(r"^\s*test[_\s]", re.I)


def configure(*, db, now_iso, require_admin):
    global _db, _now_iso, _require_admin
    _db, _now_iso, _require_admin = db, now_iso, require_admin


async def _admin_dep(request: Request, authorization: Optional[str] = Header(None),
                     x_csrf_token: Optional[str] = Header(None, alias="X-CSRF-Token")):
    return await _require_admin(request, authorization, x_csrf_token)


def _key(email: str, phone: str) -> str:
    return (email or "").strip().lower() or re.sub(r"\D", "", phone or "")


async def _guests() -> list:
    """One entry per unique guest (email, else phone) from non-cancelled bookings."""
    seen, out = set(), []
    cur = _db.bookings.find({"status": {"$nin": ["cancelled", "canceled"]},
                             "$or": [{"customer_email": {"$nin": [None, ""]}}, {"customer_phone": {"$nin": [None, ""]}}]},
                            {"_id": 0, "customer_name": 1, "customer_email": 1, "customer_phone": 1}).sort("created_at", -1)
    async for b in cur:
        if TEST_NAME.match(b.get("customer_name") or ""):
            continue
        k = _key(b.get("customer_email"), b.get("customer_phone"))
        if k and k not in seen:
            seen.add(k)
            out.append({**b, "key": k})
    return out


async def _settings() -> dict:
    return await _db.settings.find_one({"id": "holiday_flyer"}, {"_id": 0}) or {"id": "holiday_flyer", "auto": False}


def _message(first: str):
    from pdf_docs import holiday_email_banner  # noqa: PLC0415
    from routes.payment_digest import _site_url  # noqa: PLC0415
    site = _site_url()
    img = f"{site}{FLYER_PATH}"
    html = (f"<div style='font-family:Arial,sans-serif;max-width:600px;margin:auto;color:#0F172A'>{holiday_email_banner()}"
            f"<h2 style='color:#0B3B5C;font-family:Georgia,serif'>Happy Holidays from Rox Taxi Service &amp; Tours</h2>"
            f"<p>Hi {first},</p><p>Thank you for visiting the Bahamas and for choosing Rox. It was a pleasure having you with us. "
            f"From our whole team, we wish you a joyful holiday season and a bright New Year.</p>"
            f"<p style='text-align:center;margin:24px 0'><img src='{img}' alt='Happy Holidays from Rox Taxi Service' "
            f"style='width:100%;max-width:560px;border-radius:12px'/></p>"
            f"<p style='text-align:center;margin:28px 0'><a href='{site}' style='background:#E86A3C;color:#fff;"
            f"text-decoration:none;padding:14px 28px;border-radius:999px;font-weight:bold'>Plan your next island ride</a></p>"
            f"<p style='color:#64748B;font-size:12px'>You're receiving this because you booked with Rox Taxi Service &amp; Tours.</p></div>")
    sms = (f"Rox Taxi: Happy Holidays, {first}! Thank you for visiting the Bahamas and riding with us. "
           f"Here's our holiday card for you: {img}")
    return html, sms, img


async def _send_one(g: dict) -> dict:
    from notifications import send_email, send_sms  # noqa: PLC0415
    first = (g.get("customer_name") or "there").split(" ")[0] or "there"
    html, sms, _ = _message(first)
    rep = {"email": None, "text": None}
    try:
        if g.get("customer_email"):
            r = await asyncio.to_thread(send_email, g["customer_email"], "Happy Holidays from Rox Taxi Service 🎄", html, None, "info")
            rep["email"] = bool(r.get("sent")) if isinstance(r, dict) else bool(r)
        if g.get("customer_phone"):
            r = await asyncio.to_thread(send_sms, g["customer_phone"], sms)
            rep["text"] = bool(r.get("sent")) if isinstance(r, dict) else bool(r)
    except Exception as e:  # noqa: BLE001
        logging.warning("holiday flyer send err: %s", e)
    return rep


async def send_pending() -> int:
    sent_keys = set(await _db.flyer_sends.distinct("key", {"campaign": CAMPAIGN}))
    n = 0
    for g in await _guests():
        if g["key"] in sent_keys:
            continue
        await _db.flyer_sends.insert_one({"campaign": CAMPAIGN, "key": g["key"], "name": g.get("customer_name"),
                                          "email": g.get("customer_email"), "phone": g.get("customer_phone"),
                                          "sent_at": _now_iso()})
        rep = await _send_one(g)
        await _db.flyer_sends.update_one({"campaign": CAMPAIGN, "key": g["key"]}, {"$set": {"report": rep}})
        n += 1
    return n


@router.get("/admin/holiday-flyer")
async def flyer_status(admin=Depends(_admin_dep)):
    guests = await _guests()
    sent = await _db.flyer_sends.count_documents({"campaign": CAMPAIGN})
    s = await _settings()
    from routes.payment_digest import _site_url  # noqa: PLC0415
    return {"guests": len(guests), "sent": sent, "pending": max(0, len(guests) - sent),
            "auto": bool(s.get("auto")), "flyer_url": f"{_site_url()}{FLYER_PATH}", "flyer_path": FLYER_PATH}


class AutoBody(BaseModel):
    auto: bool


@router.post("/admin/holiday-flyer/send")
async def flyer_send(background: BackgroundTasks, body: Optional[AutoBody] = None, admin=Depends(_admin_dep)):
    auto = True if body is None else body.auto
    await _db.settings.update_one({"id": "holiday_flyer"}, {"$set": {"id": "holiday_flyer", "auto": auto, "updated_at": _now_iso()}}, upsert=True)
    background.add_task(send_pending)
    return {"ok": True, "queued": True, "auto": auto}


@router.post("/admin/holiday-flyer/auto")
async def flyer_auto(body: AutoBody, admin=Depends(_admin_dep)):
    await _db.settings.update_one({"id": "holiday_flyer"}, {"$set": {"id": "holiday_flyer", "auto": body.auto, "updated_at": _now_iso()}}, upsert=True)
    return {"ok": True, "auto": body.auto}


@router.post("/cron/send-holiday-flyer")
async def cron_send_flyer(background: BackgroundTasks, authorization: Optional[str] = Header(None)):
    from routes.cron import _check_cron_auth  # noqa: PLC0415
    _check_cron_auth(authorization)
    if (await _settings()).get("auto"):
        background.add_task(send_pending)
        return {"ok": True, "queued": True}
    return {"ok": True, "queued": False, "reason": "auto-send is off"}
