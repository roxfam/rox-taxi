"""Guest blasts: email + text a message (optionally with a flyer) once to every guest who has booked."""
import asyncio
import html as html_lib
import logging
import re
import secrets
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter()
_db = _now_iso = _require_admin = None
TEST_NAME = re.compile(r"^\s*test[_\s]", re.I)
FLYERS = {
    "jetski": ("Jet ski holiday", "/flyers/rox-holiday-jetski-square.jpg"),
    "elegant": ("Elegant Christmas", "/flyers/rox-christmas-elegant-square.jpg"),
    "junkanoo": ("Junkanoo", "/flyers/rox-christmas-junkanoo-square.jpg"),
    "modern": ("Modern Christmas", "/flyers/rox-christmas-modern-square.jpg"),
    "holiday": ("Classic Christmas", "/flyers/rox-holiday-flyer-square.jpg"),
}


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


def _render(c: dict, first: str):
    from pdf_docs import holiday_email_banner  # noqa: PLC0415
    from routes.payment_digest import _site_url  # noqa: PLC0415
    site = _site_url()
    msg = c["message"].replace("{first}", first)
    img = f"{site}{FLYERS[c['flyer']][1]}" if c.get("flyer") in FLYERS else ""
    paras = "".join(f"<p>{html_lib.escape(p).replace(chr(10), '<br/>')}</p>" for p in msg.split("\n\n") if p.strip())
    banner = holiday_email_banner() if c.get("flyer") else ""
    body = (f"<div style='font-family:Arial,sans-serif;max-width:600px;margin:auto;color:#0F172A'>{banner}"
            f"<h2 style='color:#0B3B5C;font-family:Georgia,serif'>{html_lib.escape(c['subject'])}</h2>{paras}"
            + (f"<p style='text-align:center;margin:24px 0'><img src='{img}' alt='Rox Taxi Service flyer' "
               f"style='width:100%;max-width:560px;border-radius:12px'/></p>" if img else "")
            + f"<p style='text-align:center;margin:28px 0'><a href='{site}' style='background:#E86A3C;color:#fff;"
            f"text-decoration:none;padding:14px 28px;border-radius:999px;font-weight:bold'>Book your next ride</a></p>"
            f"<p style='color:#64748B;font-size:12px'>You're receiving this because you booked with Rox Taxi Service &amp; Tours.</p></div>")
    sms = f"Rox Taxi: {' '.join(msg.split())}"
    if len(sms) > 300:
        sms = sms[:297].rstrip() + "…"
    if img:
        sms += f" {img}"
    return body, sms


async def _send_one(c: dict, g: dict) -> dict:
    from notifications import send_email, send_sms  # noqa: PLC0415
    first = (g.get("customer_name") or "").split(" ")[0] or "there"
    html, sms = _render(c, first)
    rep = {"email": None, "text": None}
    try:
        if c.get("email") and g.get("customer_email"):
            r = await asyncio.to_thread(send_email, g["customer_email"], c["subject"], html, None, "info")
            rep["email"] = bool(r.get("sent")) if isinstance(r, dict) else bool(r)
        if c.get("text") and g.get("customer_phone"):
            r = await asyncio.to_thread(send_sms, g["customer_phone"], sms)
            rep["text"] = bool(r.get("sent")) if isinstance(r, dict) else bool(r)
    except Exception as e:  # noqa: BLE001
        logging.warning("blast send err: %s", e)
    return rep


async def send_pending(cid: str) -> int:
    c = await _db.campaigns.find_one({"id": cid}, {"_id": 0})
    if not c:
        return 0
    sent_keys = set(await _db.flyer_sends.distinct("key", {"campaign": cid}))
    n = 0
    for g in await _guests():
        if g["key"] in sent_keys:
            continue
        await _db.flyer_sends.insert_one({"campaign": cid, "key": g["key"], "name": g.get("customer_name"),
                                          "email": g.get("customer_email"), "phone": g.get("customer_phone"),
                                          "sent_at": _now_iso()})
        rep = await _send_one(c, g)
        await _db.flyer_sends.update_one({"campaign": cid, "key": g["key"]}, {"$set": {"report": rep}})
        n += 1
    return n


class BlastBody(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    subject: str = Field(min_length=1, max_length=150)
    message: str = Field(min_length=1, max_length=2000)
    flyer: Optional[str] = None
    email: bool = True
    text: bool = True
    auto: bool = False


class AutoBody(BaseModel):
    auto: bool


@router.get("/admin/blasts")
async def list_blasts(admin=Depends(_admin_dep)):
    total = len(await _guests())
    rows = []
    async for c in _db.campaigns.find({}, {"_id": 0}).sort("created_at", -1).limit(50):
        sent = await _db.flyer_sends.count_documents({"campaign": c["id"]})
        rows.append({**c, "sent": sent, "pending": max(0, total - sent)})
    flyers = [{"id": k, "label": v[0], "path": v[1]} for k, v in FLYERS.items()]
    return {"guests": total, "blasts": rows, "flyers": flyers}


@router.post("/admin/blasts")
async def create_blast(body: BlastBody, background: BackgroundTasks, admin=Depends(_admin_dep)):
    if body.flyer and body.flyer not in FLYERS:
        raise HTTPException(422, "Unknown flyer")
    if not (body.email or body.text):
        raise HTTPException(422, "Pick email, text or both")
    c = {**body.model_dump(), "id": f"BL-{secrets.token_hex(4).upper()}", "created_at": _now_iso()}
    await _db.campaigns.insert_one(dict(c))
    background.add_task(send_pending, c["id"])
    return {"ok": True, "id": c["id"]}


@router.post("/admin/blasts/{cid}/send")
async def resend_pending(cid: str, background: BackgroundTasks, admin=Depends(_admin_dep)):
    if not await _db.campaigns.find_one({"id": cid}, {"_id": 1}):
        raise HTTPException(404, "Blast not found")
    background.add_task(send_pending, cid)
    return {"ok": True}


@router.post("/admin/blasts/{cid}/auto")
async def blast_auto(cid: str, body: AutoBody, admin=Depends(_admin_dep)):
    r = await _db.campaigns.update_one({"id": cid}, {"$set": {"auto": body.auto}})
    if not r.matched_count:
        raise HTTPException(404, "Blast not found")
    return {"ok": True, "auto": body.auto}


async def _run_auto() -> None:
    async for c in _db.campaigns.find({"auto": True}, {"_id": 0, "id": 1}):
        await send_pending(c["id"])


@router.post("/cron/send-holiday-flyer")
async def cron_send_blasts(background: BackgroundTasks, authorization: Optional[str] = Header(None)):
    from routes.cron import _check_cron_auth  # noqa: PLC0415
    _check_cron_auth(authorization)
    background.add_task(_run_auto)
    return {"ok": True, "queued": True}
