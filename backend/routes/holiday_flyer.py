"""Guest blasts: email + text a message (optionally with a flyer) once to every guest who has booked."""
import asyncio
import csv
import html as html_lib
import io
import logging
import re
import secrets
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

router = APIRouter()
_db = _now_iso = _require_admin = None
TEST_NAME = re.compile(r"^\s*test[_\s]", re.I)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
FLYERS = {
    "elegant": ("Champagne toast", "/flyers/rox-newyear-elegant-square.jpg"),
    "junkanoo": ("Junkanoo New Year", "/flyers/rox-newyear-junkanoo-square.jpg"),
    "modern": ("Golden sparkler", "/flyers/rox-newyear-modern-square.jpg"),
    "holiday": ("Harbour fireworks", "/flyers/rox-newyear-classic-square.jpg"),
    "jetski": ("Jet ski New Year", "/flyers/rox-newyear-jetski-square.jpg"),
    "luxury": ("Luxury ride 2027", "/flyers/rox-newyear-luxury-square.jpg"),
    "paradise": ("Paradise Island", "/flyers/rox-newyear-paradise-square.jpg"),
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
    """One entry per unique person (email, else phone): booked guests first, then saved extra contacts."""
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
    async for c in _db.blast_contacts.find({}, {"_id": 0}):
        if c["key"] not in seen and not TEST_NAME.match(c.get("name") or ""):
            seen.add(c["key"])
            out.append({"customer_name": c.get("name"), "customer_email": c.get("email"),
                        "customer_phone": c.get("phone"), "key": c["key"]})
    return out


async def _flyer_path(fid: Optional[str]) -> str:
    if not fid:
        return ""
    if fid in FLYERS:
        return FLYERS[fid][1]
    f = await _db.blast_flyers.find_one({"id": fid}, {"_id": 0, "path": 1})
    return (f or {}).get("path", "")


async def _all_flyers() -> list:
    out = [{"id": k, "label": v[0], "path": v[1], "custom": False} for k, v in FLYERS.items()]
    async for f in _db.blast_flyers.find({}, {"_id": 0}).sort("created_at", -1):
        out.insert(0, {"id": f["id"], "label": f["label"], "path": f["path"], "custom": True})
    return out


def _render(c: dict, first: str, flyer_path: str = ""):
    from pdf_docs import holiday_email_banner  # noqa: PLC0415
    from routes.payment_digest import _site_url  # noqa: PLC0415
    site = _site_url()
    msg = c["message"].replace("{first}", first)
    img = f"{site}{flyer_path}" if flyer_path else ""
    paras = "".join(f"<p>{html_lib.escape(p).replace(chr(10), '<br/>')}</p>" for p in msg.split("\n\n") if p.strip())
    banner = holiday_email_banner() if c.get("flyer") else ""
    body = (f"<div style='font-family:Arial,sans-serif;max-width:600px;margin:auto;color:#0F172A'>{banner}"
            f"<h2 style='color:#0B3B5C;font-family:Georgia,serif'>{html_lib.escape(c['subject'])}</h2>{paras}"
            + (f"<p style='text-align:center;margin:24px 0'><img src='{img}' alt='Rox Taxi Service flyer' "
               f"style='width:100%;max-width:560px;border-radius:12px'/></p>" if img else "")
            + f"<p style='text-align:center;margin:28px 0'><a href='{site}' style='background:#E86A3C;color:#fff;"
            f"text-decoration:none;padding:14px 28px;border-radius:999px;font-weight:bold'>Book your next ride</a></p>"
            f"<p style='color:#64748B;font-size:12px'>You're receiving this because you've travelled or booked with Rox Taxi Service &amp; Tours.</p></div>")
    sms = f"Rox Taxi: {' '.join(msg.split())}"
    if len(sms) > 300:
        sms = sms[:297].rstrip() + "…"
    if img:
        sms += f" {img}"
    return body, sms


async def _send_one(c: dict, g: dict, flyer_path: str = "") -> dict:
    from notifications import send_email, send_sms  # noqa: PLC0415
    first = (g.get("customer_name") or "").split(" ")[0] or "there"
    html, sms = _render(c, first, flyer_path)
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
    flyer_path = await _flyer_path(c.get("flyer"))
    n = 0
    for g in await _guests():
        if g["key"] in sent_keys:
            continue
        await _db.flyer_sends.insert_one({"campaign": cid, "key": g["key"], "name": g.get("customer_name"),
                                          "email": g.get("customer_email"), "phone": g.get("customer_phone"),
                                          "sent_at": _now_iso()})
        rep = await _send_one(c, g, flyer_path)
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


class ContactIn(BaseModel):
    name: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=40)


class ContactsBody(BaseModel):
    contacts: List[ContactIn] = Field(min_length=1, max_length=5000)


def _clean_contact(c: ContactIn):
    email = c.email.strip().lower()
    phone = re.sub(r"[^\d+]", "", c.phone.strip())
    if email and not EMAIL_RE.match(email):
        email = ""
    if len(re.sub(r"\D", "", phone)) < 7:
        phone = ""
    if not (email or phone):
        return None
    return {"name": " ".join(c.name.split())[:120], "email": email, "phone": phone, "key": _key(email, phone)}


async def _save_contacts(rows: list, source: str) -> dict:
    added = skipped = 0
    for r in rows:
        c = _clean_contact(r)
        if not c:
            skipped += 1
            continue
        res = await _db.blast_contacts.update_one(
            {"key": c["key"]},
            {"$setOnInsert": {**c, "id": f"CT-{secrets.token_hex(4).upper()}", "source": source, "created_at": _now_iso()}},
            upsert=True)
        if res.upserted_id:
            added += 1
        else:
            skipped += 1
    return {"added": added, "skipped": skipped}


def _parse_csv(text: str) -> list:
    rows = [r for r in csv.reader(io.StringIO(text)) if any(x.strip() for x in r)]
    if not rows:
        return []
    head = [h.strip().lower() for h in rows[0]]

    def col(*words):
        return next((i for i, h in enumerate(head) if any(w in h for w in words)), None)
    ni, ei, pi = col("name"), col("email", "e-mail"), col("phone", "mobile", "cell", "whatsapp", "tel")
    has_head = ei is not None or pi is not None
    out = []
    for r in (rows[1:] if has_head else rows):
        if has_head:
            def get(i):
                return r[i].strip() if i is not None and i < len(r) else ""
            name, email, phone = get(ni), get(ei), get(pi)
        else:
            cells = [x.strip() for x in r if x.strip()]
            email = next((x for x in cells if "@" in x), "")
            phone = next((x for x in cells if "@" not in x and len(re.sub(r"\D", "", x)) >= 7), "")
            name = next((x for x in cells if x not in (email, phone)), "")
        out.append(ContactIn(name=name[:120], email=email[:200], phone=phone[:40]))
    return out


@router.get("/admin/blasts/contacts")
async def list_contacts(admin=Depends(_admin_dep)):
    rows = [c async for c in _db.blast_contacts.find({}, {"_id": 0, "key": 0}).sort("created_at", -1).limit(5000)]
    return {"contacts": rows}


@router.post("/admin/blasts/contacts")
async def add_contacts(body: ContactsBody, admin=Depends(_admin_dep)):
    return await _save_contacts(body.contacts, "manual")


@router.post("/admin/blasts/contacts/upload")
async def upload_contacts(file: UploadFile = File(...), admin=Depends(_admin_dep)):
    if Path(file.filename or "").suffix.lower() not in (".csv", ".txt"):
        raise HTTPException(400, "Upload a .csv file (in Excel or Google Sheets: File → Save as / Download → CSV)")
    raw = await file.read()
    if len(raw) > 2 * 1024 * 1024:
        raise HTTPException(400, "File must be under 2 MB")
    rows = _parse_csv(raw.decode("utf-8-sig", errors="replace"))[:5000]
    if not rows:
        raise HTTPException(422, "No contacts found in that file")
    return await _save_contacts(rows, "file")


@router.delete("/admin/blasts/contacts/{cid}")
async def delete_contact(cid: str, admin=Depends(_admin_dep)):
    r = await _db.blast_contacts.delete_one({"id": cid})
    if not r.deleted_count:
        raise HTTPException(404, "Contact not found")
    return {"ok": True}


@router.post("/admin/blasts/flyers")
async def upload_flyer(file: UploadFile = File(...), label: str = Form(""), admin=Depends(_admin_dep)):
    if Path(file.filename or "").suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(400, "Use a JPG, PNG or WEBP image")
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(400, "Image must be under 10 MB")
    try:
        from PIL import Image  # noqa: PLC0415
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((1600, 1600))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85, optimize=True)
        data = buf.getvalue()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "That file isn't a readable image") from e
    fid = f"up-{secrets.token_hex(4)}"
    name = f"flyer-{fid}.jpg"
    from storage import put_object  # noqa: PLC0415
    if not put_object(name, data, "image/jpeg"):
        UPLOAD_DIR.mkdir(exist_ok=True)
        (UPLOAD_DIR / name).write_bytes(data)
    doc = {"id": fid, "label": (label.strip() or Path(file.filename or "My flyer").stem)[:40],
           "path": f"/api/uploads/{name}", "created_at": _now_iso()}
    await _db.blast_flyers.insert_one(dict(doc))
    return {**doc, "custom": True}


@router.delete("/admin/blasts/flyers/{fid}")
async def delete_flyer(fid: str, admin=Depends(_admin_dep)):
    r = await _db.blast_flyers.delete_one({"id": fid})
    if not r.deleted_count:
        raise HTTPException(404, "Flyer not found")
    return {"ok": True}


@router.get("/admin/blasts")
async def list_blasts(admin=Depends(_admin_dep)):
    total = len(await _guests())
    extra = await _db.blast_contacts.count_documents({})
    rows = []
    async for c in _db.campaigns.find({}, {"_id": 0}).sort("created_at", -1).limit(50):
        sent = await _db.flyer_sends.count_documents({"campaign": c["id"]})
        rows.append({**c, "sent": sent, "pending": max(0, total - sent)})
    return {"guests": total, "contacts": extra, "blasts": rows, "flyers": await _all_flyers()}


@router.post("/admin/blasts")
async def create_blast(body: BlastBody, background: BackgroundTasks, admin=Depends(_admin_dep)):
    if body.flyer and not await _flyer_path(body.flyer):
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
