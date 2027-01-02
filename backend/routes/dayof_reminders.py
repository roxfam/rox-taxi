"""Day-of reminders: at 12:00 AM Nassau, guests get email + SMS for today's
booking and owners get one SMS + email listing every booking for the day."""
from typing import List, Optional
import asyncio
import html as _html
import logging
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from phone_utils import Phone

import secrets_store

from routes.payment_digest import NASSAU, _admin_emails, _site_url

INACTIVE = ["cancelled", "completed", "no_show"]

_db = None
_require_admin = None
_now_iso = None

router = APIRouter()
log = logging.getLogger("rox.dayof")


def configure(*, db, require_admin, now_iso):
    global _db, _require_admin, _now_iso  # noqa: PLW0603
    _db = db
    _require_admin = require_admin
    _now_iso = now_iso


async def _admin_dep(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_csrf_token: Optional[str] = Header(None, alias="X-CSRF-Token"),
):
    return await _require_admin(request, authorization, x_csrf_token)


def _local_dt(raw) -> Optional[datetime]:
    """Naive booking dates are entered as Nassau local time."""
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    return dt.replace(tzinfo=NASSAU) if dt.tzinfo is None else dt.astimezone(NASSAU)


async def todays_bookings() -> list:
    today = datetime.now(NASSAU).date()
    out = []
    async for b in _db.bookings.find({"status": {"$nin": INACTIVE}}, {"_id": 0}):
        dt = _local_dt(b.get("booking_date"))
        if dt and dt.date() == today:
            b["_local"] = dt
            out.append(b)
    out.sort(key=lambda x: x["_local"])
    return out


def _time(b) -> str:
    return b["_local"].strftime("%-I:%M %p")


def _guest_reminder(b: dict) -> dict:
    from notifications import send_email, send_sms  # noqa: PLC0415
    first = (b.get("customer_name") or "there").split(" ")[0] or "there"
    item = b.get("item_name") or "your Rox booking"
    pickup = b.get("pickup_location") or ""
    track = f"{_site_url()}/track?id={b['id']}"
    unpaid = (b.get("payment_status") or "") not in ("paid", "refunded")
    pay_line = f"Balance due — pay here: {_site_url()}/pay/{b['id']}\n" if unpaid else ""
    report = {"email": {"sent": False}, "sms": {"sent": False}}
    if b.get("customer_email"):
        from server import late_links  # noqa: PLC0415
        late = {f"o{k}": v for k, v in late_links(b["id"], "o").items()}
        e = _html.escape
        pay_html = (f'<a href="{_site_url()}/pay/{b["id"]}" style="display:block;margin-top:10px;background:#E86A3C;color:#fff;'
                    f'text-decoration:none;text-align:center;font-weight:700;padding:12px;border-radius:999px;">Pay balance →</a>'
                    if unpaid else "")
        html = f"""<!DOCTYPE html><html><body style="margin:0;background:#F3F4F6;">
<div style="font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;background:#FAF9F6;">
<div style="background:linear-gradient(135deg,#0B3B5C,#132a4a);padding:30px;color:#fff;">
<div style="font-size:10px;letter-spacing:.3em;text-transform:uppercase;color:#D4A94A;font-weight:800;">Today's the day</div>
<h1 style="font-family:Georgia,serif;margin:10px 0 0;font-size:26px;">{e(first)}, see you today at {_time(b)}!</h1></div>
<div style="padding:22px 30px;"><div style="background:#fff;border:1px solid #E2E8F0;border-radius:16px;padding:20px;">
<div style="font-size:10px;letter-spacing:.22em;text-transform:uppercase;color:#64748B;font-weight:700;">Booking {b['id']}</div>
<div style="color:#0B3B5C;font-size:17px;font-weight:700;margin-top:4px;">{e(item)}</div>
<div style="color:#64748B;font-size:13px;margin-top:6px;">{_time(b)}{' · ' + e(pickup) if pickup else ''}</div></div>
<a href="{track}" style="display:block;margin-top:16px;background:#0B3B5C;color:#fff;text-decoration:none;text-align:center;font-weight:700;padding:12px;border-radius:999px;">Track your driver →</a>
{pay_html}
<p style="color:#64748B;font-size:12px;text-align:center;margin-top:14px;">Running late? <a href="{late['o15']}" style="color:#E86A3C;font-weight:700;">Move pickup +15 min</a> · <a href="{late['o30']}" style="color:#E86A3C;font-weight:700;">+30 min</a></p>
<p style="color:#64748B;font-size:11px;text-align:center;margin-top:12px;">Need a change? WhatsApp +1 (242) 432-2587.</p></div></div></body></html>"""
        text = (f"Hi {first}, reminder: {item} is TODAY at {_time(b)}"
                f"{' from ' + pickup if pickup else ''}. Booking {b['id']}.\n{pay_line}Track: {track}")
        report["email"] = send_email(b["customer_email"], f"Today at {_time(b)}: {item} · {b['id']}",
                                     html, text, category="confirmation")
    if b.get("customer_phone"):
        from server import late_links  # noqa: PLC0415
        ll = late_links(b["id"], "o")
        sms = (f"Rox: Hi {first}! Reminder — {item} is today at {_time(b)}"
               f"{' from ' + pickup if pickup else ''}. Ref {b['id']}. {pay_line}Reply YES to confirm. Track: {track}"
               f"\nRunning late? Tap +15 min: {ll[15]} · +30 min: {ll[30]} · or reply LATE 15 / LATE 30")
        report["sms"] = send_sms(b["customer_phone"], sms[:800])
    return report


async def send_guest_reminders(bookings: list) -> int:
    sent = 0
    for b in bookings:
        claimed = await _db.bookings.update_one(
            {"id": b["id"], "dayof_reminder_sent_at": {"$exists": False}},
            {"$set": {"dayof_reminder_sent_at": _now_iso()}},
        )
        if not claimed.modified_count:
            continue
        try:
            report = await asyncio.to_thread(_guest_reminder, b)
            await _db.bookings.update_one({"id": b["id"]}, {"$set": {"dayof_reminder_result": report}})
            sent += 1
        except Exception as e:  # noqa: BLE001
            log.warning("dayof guest reminder %s err: %s", b.get("id"), e)
    return sent


def _owner_lines(bookings: list) -> list:
    return [f"{_time(b)} · {b.get('item_name', '')} · {(b.get('customer_name') or 'guest')} "
            f"({b.get('passengers', 1)} pax) · {b['id']}"
            f"{'' if (b.get('payment_status') in ('paid', 'refunded')) else ' · UNPAID'}"
            for b in bookings]


async def send_owner_list(bookings: list) -> dict:
    from notifications import send_email, send_owner_sms  # noqa: PLC0415
    day = datetime.now(NASSAU).strftime("%a %b %-d")
    lines = _owner_lines(bookings)
    sms = f"Rox today {day}: {len(bookings)} booking(s)\n" + ("\n".join(lines) if lines else "No bookings today.")
    rows = "".join(f'<li style="padding:6px 0;border-bottom:1px solid #E2E8F0;">{_html.escape(x)}</li>' for x in lines)
    html = (f'<div style="font-family:-apple-system,sans-serif;max-width:600px;margin:0 auto;">'
            f'<div style="background:#0B3B5C;color:#fff;padding:22px;"><div style="font-size:10px;letter-spacing:.3em;'
            f'color:#D4A94A;font-weight:800;text-transform:uppercase;">Today\'s bookings</div>'
            f'<h1 style="font-family:Georgia,serif;margin:6px 0 0;font-size:22px;">{day} · {len(bookings)} booking(s)</h1></div>'
            f'<ul style="list-style:none;padding:16px 22px;margin:0;font-size:14px;color:#0B3B5C;">'
            f'{rows or "<li>No bookings today.</li>"}</ul>'
            f'<p style="padding:0 22px;font-size:12px;color:#64748B;">Dashboard: {_site_url()}/admin</p></div>')
    emails = []
    for e in _admin_emails():
        r = await asyncio.to_thread(send_email, e, f"Rox today {day} · {len(bookings)} booking(s)", html, sms, category="admin")
        emails.append({"to": e, "sent": bool(r.get("sent")), "error": r.get("error")})
    sms_r = await asyncio.to_thread(send_owner_sms, sms[:1500], "booking", True)
    return {"count": len(bookings), "emails": emails, "sms_sent": bool(sms_r.get("sent")), "sms_error": sms_r.get("error")}


async def run_dayof(force_owner: bool = False) -> Optional[dict]:
    today = datetime.now(NASSAU).date().isoformat()
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    if not force_owner and cfg.get("dayof_last_date") == today:
        return None
    await _db.site_config.update_one({"_id": "main"}, {"$set": {"dayof_last_date": today}}, upsert=True)
    bookings = await todays_bookings()
    guests = await send_guest_reminders(bookings)
    if not bookings:
        owner = {"count": 0, "emails": [], "sms_sent": False, "sms_error": None, "skipped": "no bookings today"}
    else:
        owner = await send_owner_list(bookings)
    result = {"date": today, "guest_reminders_sent": guests, **owner}
    await _db.cron_runs.update_one({"kind": "dayof_reminders"},
                                   {"$set": {"last_run_at": _now_iso(), "last_result": result}}, upsert=True)
    return result


async def dayof_loop() -> None:
    while True:
        try:
            await run_dayof()
        except Exception as e:  # noqa: BLE001
            log.warning("dayof tick err: %s", e)
        try:
            await run_unconfirmed_alert()
        except Exception as e:  # noqa: BLE001
            log.warning("unconfirmed alert tick err: %s", e)
        try:
            from routes.trip_plans import run_plan_eve_reminders  # noqa: PLC0415
            await run_plan_eve_reminders()
        except Exception as e:  # noqa: BLE001
            log.warning("trip-plan eve reminder tick err: %s", e)
        try:
            await run_unpaid_link_followup()
        except Exception as e:  # noqa: BLE001
            log.warning("unpaid link follow-up tick err: %s", e)
        try:
            await run_hour_before_texts()
        except Exception as e:  # noqa: BLE001
            log.warning("1-hour reminder tick err: %s", e)
        try:
            await run_sameday_catchup()
        except Exception as e:  # noqa: BLE001
            log.warning("same-day reminder tick err: %s", e)
        await asyncio.sleep(120)


async def run_sameday_catchup() -> int:
    """Bookings made for today after the morning reminder went out get their 'see you today' text + email now."""
    from notifications import send_owner_sms  # noqa: PLC0415
    today = datetime.now(NASSAU).date().isoformat()
    cfg = await _db.site_config.find_one({"_id": "main"}, {"dayof_last_date": 1}) or {}
    if cfg.get("dayof_last_date") != today:
        return 0
    soon = datetime.now(NASSAU) + timedelta(minutes=40)
    late = [b for b in await todays_bookings() if not b.get("dayof_reminder_sent_at") and b["_local"] > soon
            and b.get("source") != "payment_request"]
    if not late:
        return 0
    n = await send_guest_reminders(late)
    for b in late:
        await asyncio.to_thread(send_owner_sms, f"Rox: same-day booking {b['id']} — {b.get('customer_name') or 'guest'} "
                                f"{b.get('customer_phone') or ''} · {b.get('item_name') or ''} today at {_time(b)}"
                                f"{' from ' + b['pickup_location'] if b.get('pickup_location') else ''}. Guest reminder sent.", "booking")
    return n


HOUR_REMINDER_WINDOW = (40, 80)  # minutes ahead of pickup; loop ticks every 2 min
# stage: (label, window minutes, outbound field, return field)
PICKUP_TEXT_STAGES = [
    ("about 1 hour", (40, 80), "hour_reminder_sent_at", "hour_reminder_return_sent_at"),
    ("about 30 minutes", (20, 38), "half_reminder_sent_at", "half_reminder_return_sent_at"),
]


def _hour_text(b: dict, leg: str, when: datetime, label: str = "about 1 hour") -> str:
    from server import late_links  # noqa: PLC0415
    first = (b.get("customer_name") or "there").split(" ")[0] or "there"
    frm = (b.get("return_pickup_location") or b.get("dropoff_location")) if leg == "return" else b.get("pickup_location")
    driver = f" Your driver: {b['driver_name']}" + (f" ({b['driver_phone']})" if b.get("driver_phone") else "") + "." if b.get("driver_name") else ""
    unpaid = (b.get("payment_status") or "") not in ("paid", "refunded")
    ll = late_links(b["id"], "" if leg == "return" else "o")
    return (f"Rox: Hi {first}! Your {'return ' if leg == 'return' else ''}pickup is in {label} — "
            f"{when.strftime('%-I:%M %p')}{' at ' + frm if frm else ''}. Ref {b['id']}.{driver}\n"
            f"{'Balance due: ' + _site_url() + '/pay/' + b['id'] + chr(10) if unpaid else ''}"
            f"Track: {_site_url()}/track?id={b['id']}\nRunning late? +15 min: {ll[15]} · +30 min: {ll[30]}")


async def run_hour_before_texts() -> int:
    """Text every guest ~1 hour and ~30 min before each pickup (first pickup and round-trip return), once per stage."""
    from notifications import send_sms, texts_enabled  # noqa: PLC0415
    from server import _is_airport_departure, _return_pickup_dt  # noqa: PLC0415
    if not texts_enabled():
        return 0
    now = datetime.now(NASSAU)
    sent = 0
    pending = [{f: {"$exists": False}} for _, _, f, _ in PICKUP_TEXT_STAGES]
    pending += [{"round_trip": True, rf: {"$exists": False}} for _, _, _, rf in PICKUP_TEXT_STAGES]
    q = {"status": {"$nin": INACTIVE}, "customer_phone": {"$nin": [None, ""]}, "source": {"$ne": "payment_request"}, "$or": pending}
    async for b in _db.bookings.find(q, {"_id": 0}):
        raw = b.get("booking_date")
        out = _local_dt(f"{raw}T{b['booking_time']}" if len(str(raw or "")) == 10 and b.get("booking_time") else raw)
        ret = _return_pickup_dt(b) if b.get("round_trip") else None
        ret = ret.astimezone(NASSAU) if ret else None
        legs = []
        for label, (a, z), f_out, f_ret in PICKUP_TEXT_STAGES:
            lo, hi = now + timedelta(minutes=a), now + timedelta(minutes=z)
            # Airport departures already get the passport/check-in reminder at T-60.
            skip_airport = f_out == "hour_reminder_sent_at" and _is_airport_departure(b)
            if out and lo <= out <= hi and not b.get(f_out) and not skip_airport:
                legs.append(("outbound", out, f_out, label))
            if ret and lo <= ret <= hi and not b.get(f_ret):
                legs.append(("return", ret, f_ret, label))
        for leg, when, field, label in legs:
            claim = await _db.bookings.update_one({"id": b["id"], field: {"$exists": False}}, {"$set": {field: _now_iso()}})
            if not claim.modified_count:
                continue
            r = await asyncio.to_thread(send_sms, b["customer_phone"], _hour_text(b, leg, when, label)[:900])
            if b.get("round_trip") and label == "about 1 hour":
                from notifications import send_owner_sms  # noqa: PLC0415
                await asyncio.to_thread(send_owner_sms, f"Rox copy · round trip {b['id']} ({'return' if leg == 'return' else 'first'} pickup) "
                                        f"in 1 hr: {b.get('customer_name') or 'guest'} {b.get('customer_phone') or ''} · "
                                        f"{when.strftime('%-I:%M %p')}"
                                        f"{' from ' + str((b.get('return_pickup_location') or b.get('dropoff_location')) if leg == 'return' else b.get('pickup_location')) if b.get('pickup_location') else ''}"
                                        f" · driver {b.get('driver_name') or 'NOT ASSIGNED'}", "booking")
            await _db.bookings.update_one({"id": b["id"]}, {"$set": {f"{field[:-8]}_result": {"sent": bool(r.get("sent")), "error": r.get("error")}}})
            sent += 1
    return sent


UNCONFIRMED_ALERT_HOUR = 9


async def run_unconfirmed_alert(force: bool = False) -> Optional[dict]:
    """9 AM Nassau: SMS owners today's reminded guests who haven't replied YES. Skips if none."""
    now_local = datetime.now(NASSAU)
    today = now_local.date().isoformat()
    if not force:
        if now_local.hour < UNCONFIRMED_ALERT_HOUR:
            return None
        cfg = await _db.site_config.find_one({"_id": "main"}) or {}
        if cfg.get("unconfirmed_alert_last_date") == today:
            return None
        await _db.site_config.update_one({"_id": "main"}, {"$set": {"unconfirmed_alert_last_date": today}}, upsert=True)
    pending = [b for b in await todays_bookings()
               if b.get("customer_phone") and not b.get("guest_confirmed_at")]
    result = {"date": today, "count": len(pending), "sms_sent": False}
    if pending:
        from notifications import send_owner_sms  # noqa: PLC0415
        lines = [f"{_time(b)} · {b.get('customer_name') or 'guest'} · {b.get('customer_phone')} · {b['id']}"
                 for b in pending]
        body = f"Rox: {len(pending)} guest(s) today haven't replied YES:\n" + "\n".join(lines)
        r = await asyncio.to_thread(send_owner_sms, body[:1500], "booking", True)
        result["sms_sent"] = bool(r.get("sent"))
    await _db.cron_runs.update_one({"kind": "unconfirmed_alert"},
                                   {"$set": {"last_run_at": _now_iso(), "last_result": result}}, upsert=True)
    return result


@router.get("/admin/dayof-reminders/preview")
async def admin_dayof_preview(_: str = Depends(_admin_dep)):
    bookings = await todays_bookings()
    run = await _db.cron_runs.find_one({"kind": "dayof_reminders"}, {"_id": 0}) or {}
    return {
        "schedule": "Daily at 12:00 AM Nassau time",
        "today": [{"id": b["id"], "time": _time(b), "item_name": b.get("item_name"),
                   "customer_name": b.get("customer_name"),
                   "confirmed": bool(b.get("guest_confirmed_at")),
                   "reminded": bool(b.get("dayof_reminder_sent_at"))} for b in bookings],
        "last_run": run,
    }


@router.post("/admin/dayof-reminders/send-now")
async def admin_dayof_send_now(_: str = Depends(_admin_dep)):
    """Re-sends the owner list; guests already reminded today are skipped."""
    return await run_dayof(force_owner=True)


def _wa_reminder_text(b: dict, leg: str, when: datetime, day_word: str) -> str:
    first = (b.get("customer_name") or "there").split(" ")[0] or "there"
    if leg == "return":
        frm = b.get("return_pickup_location") or b.get("dropoff_location") or ""
        to = b.get("return_dropoff_location") or b.get("pickup_location") or ""
        stops = b.get("return_stops") or []
    else:
        frm, to, stops = b.get("pickup_location") or "", b.get("dropoff_location") or "", b.get("stops") or []
    route = " → ".join([x for x in [frm, *stops, to] if x])
    unpaid = (b.get("payment_status") or "") not in ("paid", "refunded")
    return (f"Hi {first}, it's Rox Taxi! Friendly reminder of your {'return ' if leg == 'return' else ''}pickup {day_word} "
            f"at {when.strftime('%-I:%M %p')}{' — ' + route if route else ''}. Ref {b['id']}.\n"
            f"{'Balance due — pay here: ' + _site_url() + '/pay/' + b['id'] + chr(10) if unpaid else ''}"
            f"Track your driver: {_site_url()}/track?id={b['id']}\nPlease reply YES to confirm, or let us know if anything changes.")


@router.get("/admin/whatsapp-reminders")
async def admin_whatsapp_reminders(day: str = "tomorrow", _: str = Depends(_admin_dep)):
    """Guests with a pickup today/tomorrow (incl. round-trip returns), each with a ready-to-send WhatsApp link."""
    from notifications import wa_link  # noqa: PLC0415
    from server import _return_pickup_dt  # noqa: PLC0415
    target = (datetime.now(NASSAU) + timedelta(days=0 if day == "today" else 1)).date()
    word = "today" if day == "today" else "tomorrow"
    rows = []
    async for b in _db.bookings.find({"status": {"$nin": INACTIVE}, "source": {"$ne": "payment_request"}}, {"_id": 0}):
        legs = []
        out = _local_dt(f"{b['booking_date']}T{b['booking_time']}" if len(str(b.get("booking_date") or "")) == 10 and b.get("booking_time")
                        else b.get("booking_date"))
        if out and out.date() == target:
            legs.append(("outbound", out))
        if b.get("round_trip"):
            ret = _return_pickup_dt(b)
            if ret and ret.astimezone(NASSAU).date() == target:
                legs.append(("return", ret.astimezone(NASSAU)))
        for leg, when in legs:
            sent = (b.get("wa_reminders") or {}).get(f"{target.isoformat()}:{leg}")
            phone = b.get("customer_phone") or ""
            rows.append({"id": b["id"], "leg": leg, "time": when.strftime("%-I:%M %p"), "sort": when.isoformat(),
                         "customer_name": b.get("customer_name"), "phone": phone, "item_name": b.get("item_name"),
                         "pickup": (b.get("return_pickup_location") or b.get("dropoff_location")) if leg == "return" else b.get("pickup_location"),
                         "sent_at": sent, "wa_url": wa_link(phone, _wa_reminder_text(b, leg, when, word)) if phone else None})
    rows.sort(key=lambda r: r["sort"])
    return {"day": target.isoformat(), "label": word, "reminders": rows}


class WaSentIn(BaseModel):
    leg: str = Field("outbound", pattern="^(outbound|return)$")
    day: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.post("/admin/whatsapp-reminders/{booking_id}/sent")
async def admin_whatsapp_reminder_sent(booking_id: str, body: WaSentIn, admin: str = Depends(_admin_dep)):
    now = _now_iso()
    res = await _db.bookings.update_one({"id": booking_id.strip().upper()}, {
        "$set": {f"wa_reminders.{body.day}:{body.leg}": now, f"wa_reminders_by.{body.day}:{body.leg}": admin}})
    if not res.matched_count:
        raise HTTPException(404, "Booking not found")
    return {"ok": True, "sent_at": now}



# ─── Inbound guest SMS (Twilio Messaging webhook) ──────────────────────────
YES_WORDS = {"yes", "y", "yes!", "yep", "yeah", "confirm", "confirmed", "ok", "okay"}


def _digits(p) -> str:
    return "".join(c for c in str(p or "") if c.isdigit())[-10:]


def _twiml(msg: str = "") -> Response:
    body = f"<Message>{_html.escape(msg)}</Message>" if msg else ""
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>',
                    media_type="application/xml")


def _valid_twilio(request: Request, params: dict) -> bool:
    from twilio.request_validator import RequestValidator  # noqa: PLC0415
    token = (secrets_store.get_secret("TWILIO_AUTH_TOKEN", "") or "").strip()
    sig = request.headers.get("X-Twilio-Signature", "")
    if not token or not sig:
        return False
    v = RequestValidator(token)
    urls = {f"{_site_url()}{request.url.path}", str(request.url),
            str(request.url).replace("http://", "https://", 1)}
    return any(v.validate(u, params, sig) for u in urls)


async def _match_booking(phone: str) -> Optional[dict]:
    key = _digits(phone)
    if len(key) < 7:
        return None
    today = datetime.now(NASSAU).date()
    best = None
    async for b in _db.bookings.find({"status": {"$nin": INACTIVE}, "customer_phone": {"$exists": True}}, {"_id": 0}):
        if _digits(b.get("customer_phone")) != key:
            continue
        dt = _local_dt(b.get("booking_date"))
        if not dt or dt.date() < today:
            continue
        if best is None or dt < best[0]:
            best = (dt, b)
    return best[1] if best else None


async def _match_return_trip(phone: str) -> Optional[dict]:
    """Round trip for this phone whose return pickup is coming up soon."""
    from server import _return_pickup_dt  # noqa: PLC0415
    key = _digits(phone)
    now = datetime.now(timezone.utc)
    best = None
    async for b in _db.bookings.find({"status": {"$nin": INACTIVE}, "round_trip": True,
                                      "return_time": {"$nin": ["", None]}}, {"_id": 0}):
        if len(key) < 7 or _digits(b.get("customer_phone")) != key:
            continue
        dt = _return_pickup_dt(b)
        if dt and now - timedelta(minutes=45) <= dt <= now + timedelta(hours=6) and (best is None or dt < best[0]):
            best = (dt, b)
    return best[1] if best else None


@router.post("/webhooks/twilio/sms")
async def twilio_inbound_sms(request: Request):
    form = await request.form()
    params = {k: v for k, v in form.items()}
    if not _valid_twilio(request, params):
        log.warning("twilio inbound: bad signature")
        return Response(status_code=403)
    from_num = params.get("From", "")
    text = (params.get("Body") or "").strip()
    b = await _match_booking(from_num)
    from notifications import send_owner_sms  # noqa: PLC0415
    await _db.inbound_sms.insert_one({"from": from_num, "body": text[:1000], "direction": "in",
                                      "phone_key": _digits(from_num), "read": False,
                                      "booking_id": (b or {}).get("id"),
                                      "customer_name": (b or {}).get("customer_name"),
                                      "received_at": _now_iso()})
    late = re.fullmatch(r"late\s*(15|30)\s*(min|mins|minutes)?", text.lower().strip(" .!"))
    rt = await _match_return_trip(from_num) if late else None
    from server import _parse_booking_date  # noqa: PLC0415
    out = None
    if late and rt:
        try:
            od = _parse_booking_date(rt.get("booking_date", ""))
            out_done = rt.get("picked_up_at") or (od if od.tzinfo else od.replace(tzinfo=NASSAU)) < datetime.now(timezone.utc)
        except Exception:  # noqa: BLE001
            out_done = True
        out = None if out_done else rt
    elif late:
        out = b
    if late and out:
        from server import apply_running_late_outbound  # noqa: PLC0415
        _ok, msg = await apply_running_late_outbound(out, int(late.group(1)))
        return _twiml(f"Rox Taxi: {msg}")
    if rt:
        from server import apply_running_late  # noqa: PLC0415
        _ok, msg = await apply_running_late(rt, int(late.group(1)))
        return _twiml(f"Rox Taxi: {msg}")
    if b and text.lower().strip(" .!") in YES_WORDS | {w.strip("!") for w in YES_WORDS}:
        await _db.bookings.update_one(
            {"id": b["id"]},
            {"$set": {"guest_confirmed_at": _now_iso(), "guest_confirmed_via": "sms"}},
        )
        await asyncio.to_thread(
            send_owner_sms,
            f"Rox: {b.get('customer_name', 'Guest')} CONFIRMED {b['id']} ({b.get('item_name', '')}) by text.",
            "booking",
        )
        return _twiml(f"Thanks! Your Rox booking {b['id']} is confirmed. See you soon!")
    who = f"{b.get('customer_name', 'Guest')} ({b['id']})" if b else from_num
    await asyncio.to_thread(send_owner_sms, f"Rox: text from {who}: {text[:300]}", "booking")
    return _twiml()


# ─── Admin guest-text inbox ─────────────────────────────────────────────────────────────
@router.get("/admin/guest-sms/inbox")
async def admin_sms_inbox(_: str = Depends(_admin_dep)):
    threads: dict = {}
    async for m in _db.inbound_sms.find({}, {"_id": 0}).sort("received_at", -1).limit(2000):
        key = m.get("phone_key") or _digits(m.get("from"))
        t = threads.setdefault(key, {"phone_key": key, "phone": m.get("from") if m.get("direction", "in") == "in" else m.get("to"),
                                     "last_body": m.get("body"), "last_at": m.get("received_at"),
                                     "last_direction": m.get("direction", "in"), "unread": 0,
                                     "booking_id": None, "customer_name": None})
        if m.get("direction", "in") == "in":
            t["phone"] = t["phone"] or m.get("from")
            if not m.get("read"):
                t["unread"] += 1
        t["booking_id"] = t["booking_id"] or m.get("booking_id")
        t["customer_name"] = t["customer_name"] or m.get("customer_name")
    return {"threads": list(threads.values()),
            "unread_total": sum(t["unread"] for t in threads.values())}


@router.get("/admin/guest-sms/thread/{phone_key}")
async def admin_sms_thread(phone_key: str, _: str = Depends(_admin_dep)):
    msgs = await _db.inbound_sms.find({"$or": [{"phone_key": phone_key}, {"from": {"$regex": f"{phone_key}$"}}]},
                                      {"_id": 0}).sort("received_at", 1).to_list(500)
    await _db.inbound_sms.update_many({"phone_key": phone_key, "read": False}, {"$set": {"read": True}})
    return {"phone_key": phone_key, "messages": msgs}


class SmsReply(BaseModel):
    to: str
    body: str


# ─── Admin booking edit + manual guest confirm ───────────────────────────────────────────────────────────
class BookingEdit(BaseModel):
    customer_name: Optional[str] = Field(None, max_length=120)
    customer_email: Optional[str] = Field(None, max_length=200)
    customer_phone: Optional[Phone] = Field(None, max_length=40)
    booking_date: Optional[str] = Field(None, max_length=40)
    pickup_location: Optional[str] = Field(None, max_length=300)
    dropoff_location: Optional[str] = Field(None, max_length=300)
    passengers: Optional[int] = Field(None, ge=1, le=60)
    notes: Optional[str] = Field(None, max_length=2000)
    total: Optional[float] = Field(None, ge=0, le=100000)
    item_name: Optional[str] = Field(None, max_length=200)
    dropoff_time: Optional[str] = Field(None, max_length=10)
    round_trip: Optional[bool] = None
    return_date: Optional[str] = Field(None, max_length=16)
    return_time: Optional[str] = Field(None, max_length=10)
    return_pickup_location: Optional[str] = Field(None, max_length=300)
    return_dropoff_location: Optional[str] = Field(None, max_length=300)
    return_fare: Optional[float] = Field(None, ge=0, le=100000)
    stops: Optional[List[str]] = Field(None, max_length=25)
    stop_fare: Optional[float] = Field(None, ge=-100000, le=100000)
    post_trip_wait_minutes: Optional[int] = Field(None, ge=0, le=600)
    notify_guest: bool = True


NOTIFY_FIELDS = {"booking_date": "Date & time", "pickup_location": "Pickup", "dropoff_location": "Drop-off", "round_trip": "Return trip",
                 "return_date": "Return trip", "return_time": "Return trip", "stops": "Stops"}
RT_KEYS = ("return_date", "return_time", "return_pickup_location", "return_dropoff_location")
PAID_STATES = ("paid", "refunded", "partially_refunded", "authorized")


def _reprice(b: dict, changes: dict, fare: float) -> None:
    """Add (or remove, if negative) a fare on an unpaid booking; fee/VAT scale with the fare. Stacks with earlier changes."""
    g = lambda k: float(changes.get(k, b.get(k)) or 0)  # noqa: E731
    sub = g("subtotal_before_tax") or max(0.0, g("total") - g("processing_fee") - g("vat_amount") - g("tip_amount"))
    fee_r, vat_r = (g("processing_fee") / sub, g("vat_amount") / sub) if sub else (0.0, 0.0)
    changes["subtotal_before_tax"] = round(sub + fare, 2)
    changes["processing_fee"] = round(g("processing_fee") + fare * fee_r, 2)
    changes["vat_amount"] = round(g("vat_amount") + fare * vat_r, 2)
    changes["total"] = round(max(0.0, g("total") + fare * (1 + fee_r + vat_r)), 2)


WAIT_RATE_USD = 1.0


def _wait_changes(b: dict, req: "BookingEdit", changes: dict) -> float:
    """Waiting time at $1/min. Unpaid: added to the total (+fee/VAT). Paid: added as a balance the guest pays by link. Returns new balance owed."""
    changes.pop("post_trip_wait_minutes", None)
    old = int(b.get("post_trip_wait_minutes") or 0)
    if req.post_trip_wait_minutes is None or req.post_trip_wait_minutes == old:
        return 0.0
    fare = (req.post_trip_wait_minutes - old) * WAIT_RATE_USD
    changes["post_trip_wait_minutes"] = req.post_trip_wait_minutes
    changes["post_trip_wait_charge"] = round(req.post_trip_wait_minutes * WAIT_RATE_USD, 2)
    if b.get("payment_status") not in PAID_STATES:
        _reprice(b, changes, fare)
        return 0.0
    before = dict(changes)
    _reprice(b, changes, fare)
    extra = round(changes["total"] - float(before.get("total", b.get("total")) or 0), 2)
    changes["balance_due"] = round(max(0.0, float(b.get("balance_due") or 0) + extra), 2)
    changes["balance_status"] = "due" if changes["balance_due"] > 0 else "paid"
    return changes["balance_due"] if extra > 0 else 0.0


def _wait_pay_notice(b: dict) -> dict:
    """Email + text the guest a one-tap link to pay the waiting-time balance."""
    from notifications import send_email, send_sms  # noqa: PLC0415
    from routes.payment_digest import _site_url  # noqa: PLC0415
    from server import _make_balance_token  # noqa: PLC0415
    link = f"{_site_url()}/api/bookings/{b['id']}/pay-balance?t={_make_balance_token(b['id'])}"
    first = (b.get("customer_name") or "there").split(" ")[0]
    amt, mins = float(b.get("balance_due") or 0), int(b.get("post_trip_wait_minutes") or 0)
    out = {"email": {"sent": False}, "sms": {"sent": False}}
    if b.get("customer_phone"):
        out["sms"] = send_sms(b["customer_phone"], f"Hi {first}, it's Rox Taxi. Your trip {b['id']} had {mins} min of waiting time ($1/min). "
                                                  f"Amount due: ${amt:.2f}. Pay securely: {link}")
    if b.get("customer_email"):
        out["email"] = send_email(b["customer_email"], f"Rox Taxi · waiting time for trip {b['id']} (${amt:.2f})",
                                  f"<p>Hi {first},</p><p>Thanks for riding with Rox. Your trip <b>{b['id']}</b> included <b>{mins} minutes</b> of waiting time, "
                                  f"billed at $1 per minute.</p><p>Amount due: <b>${amt:.2f}</b></p>"
                                  f"<p><a href='{link}' style='background:#0B3B5C;color:#fff;padding:12px 22px;border-radius:999px;text-decoration:none;font-weight:bold'>Pay ${amt:.2f} securely</a></p>")
    return out


def _stop_changes(b: dict, req: "BookingEdit", changes: dict) -> None:
    changes.pop("stops", None)
    changes.pop("stop_fare", None)
    if req.stops is None or b.get("service_type") != "taxi":
        return
    new = [s.strip()[:120] for s in req.stops if s and s.strip()]
    if new == list(b.get("stops") or []):
        return
    changes["stops"] = new
    changes["trip_legs"] = []
    if req.stop_fare and b.get("payment_status") not in PAID_STATES:
        _reprice(b, changes, req.stop_fare)
        changes["stops_fare_added"] = round(float(b.get("stops_fare_added") or 0) + req.stop_fare, 2)


def _round_trip_changes(b: dict, req: "BookingEdit", changes: dict) -> None:
    """Add/remove a return leg on an existing taxi booking; re-prices unpaid bookings (fee/VAT scaled to the fare)."""
    for k in ("round_trip", "return_fare", *RT_KEYS):
        changes.pop(k, None)
    if req.round_trip is None or b.get("service_type") != "taxi":
        return
    paid = b.get("payment_status") in PAID_STATES
    f = lambda k: float(b.get(k) or 0)  # noqa: E731

    def reprice(fare: float) -> None:
        _reprice(b, changes, fare)

    if req.round_trip:
        changes["round_trip"] = True
        for k in RT_KEYS:
            v = getattr(req, k)
            changes[k] = (v or "").strip() or (b.get("dropoff_location") if k == "return_pickup_location" else b.get("pickup_location") if k == "return_dropoff_location" else "")
        if not b.get("round_trip") and not paid and req.return_fare:
            changes["return_fare_added"] = round(req.return_fare, 2)
            reprice(req.return_fare)
    elif b.get("round_trip"):
        changes["round_trip"] = False
        if not paid and f("return_fare_added"):
            reprice(-f("return_fare_added"))
            changes["return_fare_added"] = 0.0


def _change_notice(b: dict, changed: list) -> dict:
    """Email + SMS the guest that their date/time/pickup changed."""
    from notifications import return_leg_line, send_email, send_sms  # noqa: PLC0415
    ret = return_leg_line(b).replace("Return trip: ", "")
    first = (b.get("customer_name") or "there").split(" ")[0] or "there"
    item = b.get("item_name") or "your Rox booking"
    dt = _local_dt(b.get("booking_date"))
    when = dt.strftime("%a %b %-d at %-I:%M %p") if dt else ""
    pickup = b.get("pickup_location") or ""
    dropoff = b.get("dropoff_location") or ""
    what = ", ".join(dict.fromkeys(NOTIFY_FIELDS[c].lower() for c in changed))
    track = f"{_site_url()}/track?id={b['id']}"
    report = {"email": {"sent": False}, "sms": {"sent": False}, "changed": changed}
    if b.get("customer_email"):
        e = _html.escape
        rows = "".join(
            f'<tr><td style="padding:6px 0;color:#64748B;font-size:12px;">{lbl}</td>'
            f'<td style="padding:6px 0;color:#0B3B5C;font-weight:700;text-align:right;">{e(val)}</td></tr>'
            for lbl, val in (("Date & time", when), ("Pickup", pickup), ("Stops", ", ".join(b.get("stops") or [])), ("Drop-off", dropoff), ("Return trip", ret)) if val)
        html = f"""<!DOCTYPE html><html><body style="margin:0;background:#F3F4F6;">
<div style="font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;background:#FAF9F6;">
<div style="background:linear-gradient(135deg,#0B3B5C,#132a4a);padding:30px;color:#fff;">
<div style="font-size:10px;letter-spacing:.3em;text-transform:uppercase;color:#D4A94A;font-weight:800;">Booking updated</div>
<h1 style="font-family:Georgia,serif;margin:10px 0 0;font-size:24px;">{e(first)}, we've updated your {e(what)}.</h1></div>
<div style="padding:22px 30px;"><div style="background:#fff;border:1px solid #E2E8F0;border-radius:16px;padding:20px;">
<div style="font-size:10px;letter-spacing:.22em;text-transform:uppercase;color:#64748B;font-weight:700;">Booking {b['id']}</div>
<div style="color:#0B3B5C;font-size:17px;font-weight:700;margin:4px 0 10px;">{e(item)}</div>
<table style="width:100%;border-collapse:collapse;">{rows}</table></div>
<a href="{track}" style="display:block;margin-top:16px;background:#0B3B5C;color:#fff;text-decoration:none;text-align:center;font-weight:700;padding:12px;border-radius:999px;">View your booking →</a>
<p style="color:#64748B;font-size:11px;text-align:center;margin-top:12px;">Something not right? WhatsApp +1 (242) 432-2587.</p></div></div></body></html>"""
        text = (f"Hi {first}, we've updated your {what} for {item} (booking {b['id']}).\n"
                f"{'When: ' + when + chr(10) if when else ''}{'Pickup: ' + pickup + chr(10) if pickup else ''}"
                f"View: {track}")
        report["email"] = send_email(b["customer_email"], f"Updated: your Rox booking {b['id']}", html, text,
                                     category="confirmation")
    if b.get("customer_phone"):
        sms = (f"Rox: Hi {first}, your booking {b['id']} was updated — "
               f"{when}{' from ' + pickup if pickup else ''}{'. Return: ' + ret if ret else ''}. Reply YES to confirm. {track}")
        report["sms"] = send_sms(b["customer_phone"], sms[:600])
    return report


@router.patch("/admin/bookings/{booking_id}/details")
async def admin_edit_booking(booking_id: str, req: BookingEdit, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    changes = {k: v for k, v in req.model_dump(exclude_none=True).items() if k != "notify_guest" and not (v == "" and not b.get(k))}
    if "booking_date" in changes and not _local_dt(changes["booking_date"]):
        raise HTTPException(400, "Invalid date/time")
    if "total" in changes:
        amount = round(changes.pop("total"), 2)
        tkey = "total_price" if ("total_price" in b and "total" not in b) else "total"
        changes[tkey] = amount
        if b.get("payment_status") in PAID_STATES:
            delta = round(amount - float(b.get(tkey) or 0), 2)
            if delta:
                changes["balance_due"] = round(max(0.0, float(b.get("balance_due") or 0) + delta), 2)
                changes["balance_status"] = "due" if changes["balance_due"] > 0 else "paid"
    _round_trip_changes(b, req, changes)
    _stop_changes(b, req, changes)
    wait_due = _wait_changes(b, req, changes)
    diff = {k: {"from": b.get(k), "to": v} for k, v in changes.items() if b.get(k) != v}
    if not diff:
        return {"updated": False, "booking": b}
    update = {"$set": changes, "$push": {"edit_history": {"at": _now_iso(), "by": admin, "changes": diff}}}
    if "booking_date" in diff:
        update["$unset"] = {"dayof_reminder_sent_at": ""}
    if any(k in diff for k in ("round_trip", "return_date", "return_time")):
        update.setdefault("$unset", {})["return_leg_nudge_sent_at"] = ""
    await _db.bookings.update_one({"id": booking_id}, update)
    fresh = await _db.bookings.find_one({"id": booking_id}, {"_id": 0})
    notice = None
    notify_changed = [k for k in NOTIFY_FIELDS if k in diff]
    if req.notify_guest and notify_changed and fresh.get("status") not in INACTIVE:
        notice = await asyncio.to_thread(_change_notice, fresh, notify_changed)
        await _db.bookings.update_one({"id": booking_id}, {"$set": {"change_notice_last": {"at": _now_iso(), **notice}}})
    wait_notice = None
    if wait_due > 0 and req.notify_guest:
        wait_notice = await asyncio.to_thread(_wait_pay_notice, fresh)
        await _db.bookings.update_one({"id": booking_id}, {"$set": {"wait_notice_last": {"at": _now_iso(), **wait_notice}}})
    return {"updated": True, "changed": list(diff), "booking": fresh, "wait_pay_link_sent": bool(wait_notice and (wait_notice["email"].get("sent") or wait_notice["sms"].get("sent"))),
            "guest_notified": bool(notice and (notice["email"].get("sent") or notice["sms"].get("sent")))}


class GuestConfirm(BaseModel):
    confirmed: bool = True


@router.post("/admin/bookings/{booking_id}/send-invoice")
async def admin_send_invoice(booking_id: str, admin: str = Depends(_admin_dep)):
    """Email + text the guest their (updated) invoice PDF link, plus a pay link if unpaid."""
    b = await _db.bookings.find_one({"id": booking_id.strip().upper()}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    if not (b.get("customer_email") or b.get("customer_phone")):
        raise HTTPException(400, "This booking has no email or phone")
    out = await _send_invoice_notice(b)
    await _db.bookings.update_one({"id": b["id"]}, {"$set": {"invoice_sent_at": _now_iso()},
                                                     "$push": {"invoice_sends": {"at": _now_iso(), "by": admin}}})
    return out


UNPAID_STATES = ("paid", "refunded", "partially_refunded", "authorized")


@router.post("/cron/send-unpaid-invoice-reminders")
async def cron_unpaid_invoice_reminders(background: BackgroundTasks, authorization: Optional[str] = Header(None)):
    """Hourly: trips 23-25h out whose invoice is still unpaid get one email + text reminder."""
    from routes.cron import _check_cron_auth  # noqa: PLC0415
    _check_cron_auth(authorization)
    background.add_task(run_unpaid_invoice_reminders)
    return {"ok": True, "queued": True}


async def run_unpaid_invoice_reminders() -> dict:
    from datetime import timedelta  # noqa: PLC0415
    now = datetime.now(timezone.utc)
    lo, hi = now + timedelta(hours=23), now + timedelta(hours=25)
    sent, skipped = [], 0
    async for b in _db.bookings.find({"payment_status": {"$nin": list(UNPAID_STATES)},
                                      "status": {"$nin": list(INACTIVE)},
                                      "unpaid_reminded_at": {"$exists": False}, "card_auth": {"$exists": False}},
                                     {"_id": 0}):
        d = _local_dt(b.get("booking_date"))
        if not d or not (lo <= d.astimezone(timezone.utc) <= hi):
            continue
        if not (b.get("customer_email") or b.get("customer_phone")) or float(b.get("total") or b.get("total_price") or 0) <= 0:
            skipped += 1
            continue
        await _db.bookings.update_one({"id": b["id"]}, {"$set": {"unpaid_reminded_at": _now_iso()}})
        try:
            rep = await _send_invoice_notice(b, reminder=True)
            await _db.bookings.update_one({"id": b["id"]}, {"$set": {"unpaid_reminder_report": rep}})
            sent.append(b["id"])
        except Exception as e:  # noqa: BLE001
            log.warning("unpaid reminder err %s: %s", b["id"], e)
            skipped += 1
    return {"ok": True, "sent": sent, "skipped": skipped}


async def _send_invoice_notice(b: dict, reminder: bool = False) -> dict:
    from notifications import send_email, send_sms  # noqa: PLC0415
    e = _html.escape
    first = (b.get("customer_name") or "there").split(" ")[0] or "there"
    inv = b.get("invoice_number") or b["id"]
    total = float(b.get("total") or b.get("total_price") or 0)
    pdf = f"{_site_url()}/api/bookings/{b['id']}/receipt.pdf"
    unpaid = b.get("payment_status") not in ("paid", "refunded", "partially_refunded")
    pay = f"{_site_url()}/pay/{b['id']}"
    out = {"email": None, "text": None}
    head = (f"Hi {e(first)}, your trip is tomorrow — your invoice is still unpaid" if reminder
            else f"Hi {e(first)}, here is your Rox invoice")
    if b.get("customer_email"):
        pay_html = (f'<a href="{pay}" style="display:block;margin-top:10px;background:#E86A3C;color:#fff;text-decoration:none;'
                    f'text-align:center;font-weight:700;padding:12px;border-radius:999px;">Pay ${total:,.2f} online</a>') if unpaid else ""
        html = (f'<div style="font-family:-apple-system,sans-serif;max-width:560px;margin:0 auto;background:#FAF9F6;padding:28px;">'
                f'<div style="font-size:10px;letter-spacing:.3em;text-transform:uppercase;color:#D4A94A;font-weight:800;">Invoice {e(inv)}</div>'
                f'<h1 style="font-family:Georgia,serif;color:#0B3B5C;font-size:22px;margin:8px 0 14px;">{head}</h1>'
                f'<p style="color:#334155;font-size:14px;">{e(b.get("item_name") or "Your booking")} &middot; total <b>${total:,.2f}</b>'
                f'{" &middot; paid" if not unpaid else ""}</p>'
                f'<a href="{pdf}" style="display:block;background:#0B3B5C;color:#fff;text-decoration:none;text-align:center;font-weight:700;'
                f'padding:12px;border-radius:999px;">Download invoice PDF</a>{pay_html}'
                f'<p style="color:#64748B;font-size:11px;text-align:center;margin-top:14px;">Questions? WhatsApp +1 (242) 432-2587.</p></div>')
        text = f"Hi {first}, your Rox invoice {inv} (${total:,.2f}): {pdf}" + (f"\nPay online: {pay}" if unpaid else "")
        out["email"] = await asyncio.to_thread(send_email, b["customer_email"],
                                               f"Reminder: invoice {inv} unpaid — trip tomorrow" if reminder else f"Your Rox invoice {inv}",
                                               html, text, category="confirmation")
    if b.get("customer_phone"):
        sms = (f"Rox: Hi {first}, reminder - your trip is tomorrow and invoice {inv} (${total:,.2f}) is unpaid. Pay: {pay}" if reminder
               else f"Rox: Hi {first}, your invoice {inv} for ${total:,.2f} is ready: {pdf}" + (f" Pay: {pay}" if unpaid else ""))
        out["text"] = await asyncio.to_thread(send_sms, b["customer_phone"], sms[:600])
    return out


class PaymentRequestIn(BaseModel):
    amount: float = Field(..., gt=0, le=100000)
    reason: str = Field(..., min_length=3, max_length=300)
    booking_id: Optional[str] = Field(None, max_length=20)
    customer_name: Optional[str] = Field(None, max_length=120)
    customer_email: Optional[str] = Field(None, max_length=200)
    customer_phone: Optional[Phone] = Field(None, max_length=40)
    extra_emails: List[str] = Field(default_factory=list, max_length=5)
    extra_phones: List[str] = Field(default_factory=list, max_length=5)
    send_email: bool = True
    send_text: bool = True


@router.post("/admin/payment-requests")
async def admin_payment_request(req: PaymentRequestIn, admin: str = Depends(_admin_dep)):
    """Custom payment request (balance owed, phone-in guest, extras). Guest pays by card or Zelle on /pay/{id}."""
    import uuid  # noqa: PLC0415
    parent = None
    if (req.booking_id or "").strip():
        parent = await _db.bookings.find_one({"id": req.booking_id.strip().upper()}, {"_id": 0})
        if not parent:
            raise HTTPException(404, f"Booking {req.booking_id.strip().upper()} not found")
    pick = lambda k: (getattr(req, k) or "").strip() or (parent or {}).get(k) or ""  # noqa: E731
    name, email, phone = pick("customer_name"), pick("customer_email"), pick("customer_phone")
    from routes.admin import clean_extra_emails  # noqa: PLC0415
    extras = clean_extra_emails(req.extra_emails)
    xphones = clean_extra_phones(req.extra_phones)
    if not name:
        raise HTTPException(400, "Guest name is required")
    if not ((req.send_email and (email or extras)) or (req.send_text and (phone or xphones))):
        raise HTTPException(400, "Add an email or phone to send the request to")
    amt, reason, now = round(req.amount, 2), req.reason.strip(), _now_iso()
    rid = "PR" + str(uuid.uuid4())[:6].upper()
    doc = {
        "id": rid, "service_type": "other", "item_id": "",
        "item_name": f"{reason} — booking {parent['id']}" if parent else reason,
        "customer_name": name, "customer_email": email, "customer_phone": phone, "payment_extra_emails": extras, "payment_extra_phones": xphones,
        "booking_date": (parent or {}).get("booking_date") or datetime.now(NASSAU).strftime("%Y-%m-%dT%H:%M"),
        "passengers": 1, "price": amt, "subtotal_before_tax": amt, "total": amt, "notes": reason,
        "parent_booking_id": (parent or {}).get("id"), "invoice_number": f"INV-{rid}", "invoiced_at": now,
        "status": "confirmed", "payment_method": "stripe", "payment_status": "pending", "tip_enabled": False,
        "source": "payment_request", "created_by": admin, "created_at": now, "updated_at": now,
        "status_history": [{"status": "confirmed", "at": now, "by": admin, "note": f"Payment request ${amt:.2f}: {reason}"}],
    }
    await _db.bookings.insert_one(dict(doc))
    if parent:
        await _db.bookings.update_one({"id": parent["id"]}, {"$push": {
            "payment_requests": {"id": rid, "amount": amt, "reason": reason, "at": now, "by": admin},
            "status_history": {"status": parent.get("status"), "at": now, "by": admin,
                               "note": f"Payment request {rid} sent: ${amt:.2f} ({reason})"}}})
    out = {"id": rid, "amount": amt, "pay_url": f"{_site_url()}/pay/{rid}", "email": None, "text": None}
    if req.send_email and (email or extras):
        from routes.admin import admin_send_payment_email, SendPaymentEmailRequest  # noqa: PLC0415
        try:
            out["email"] = await admin_send_payment_email(rid, SendPaymentEmailRequest(extra_emails=extras), admin)
        except HTTPException as he:
            out["email"] = {"sent": False, "error": he.detail}
    if req.send_text and (phone or xphones):
        try:
            out["text"] = await admin_text_pay_link(rid, TextPayIn(extra_phones=xphones), admin=admin)
        except HTTPException as he:
            out["text"] = {"sent": False, "error": he.detail}
    return out


async def credit_parent_for_request(request_id: str) -> None:
    """A paid payment request lowers its booking's balance owed (once) and is logged on the booking."""
    r = await _db.bookings.find_one_and_update(
        {"id": request_id.upper(), "source": "payment_request", "parent_booking_id": {"$nin": [None, ""]}, "parent_credited_at": {"$exists": False}},
        {"$set": {"parent_credited_at": _now_iso()}})
    if not r:
        return
    p = await _db.bookings.find_one({"id": r["parent_booking_id"]}, {"_id": 0, "balance_due": 1, "status": 1})
    if not p:
        return
    amt = float(r.get("total") or 0)
    bal = round(max(0.0, float(p.get("balance_due") or 0) - amt), 2)
    await _db.bookings.update_one({"id": r["parent_booking_id"]}, {
        "$set": {"balance_due": bal, "balance_status": "due" if bal > 0 else "paid", "updated_at": _now_iso()},
        "$push": {"status_history": {"status": p.get("status"), "at": _now_iso(), "by": "guest",
                                     "note": f"Payment request {r['id']} paid: ${amt:.2f}"}}})


async def thank_pay_link_recipients(booking_id: str) -> Optional[dict]:
    """Once paid, email + text a thank-you to everyone the pay link went to (once per booking)."""
    b = await _db.bookings.find_one_and_update(
        {"id": booking_id.upper(), "payment_status": "paid", "pay_link_thanks_sent_at": {"$exists": False},
         "$or": [{"pay_text_last_sent_at": {"$nin": [None, ""]}}, {"payment_email_last_sent_at": {"$nin": [None, ""]}}]},
        {"$set": {"pay_link_thanks_sent_at": _now_iso()}}, projection={"_id": 0})
    if not b:
        return None
    from notifications import send_email, send_sms  # noqa: PLC0415
    from pdf_docs import email_letterhead  # noqa: PLC0415
    from phone_utils import normalize_phone  # noqa: PLC0415
    emails = list(dict.fromkeys(e.strip().lower() for e in [b.get("customer_email") or "", *(b.get("payment_extra_emails") or [])] if e and e.strip()))
    phones = list(dict.fromkeys(normalize_phone(p) for p in [b.get("customer_phone") or "", *(b.get("payment_extra_phones") or [])] if p and p.strip()))
    first = (b.get("customer_name") or "").split(" ")[0] or "the guest"
    total = float(b.get("total") or b.get("price") or 0)
    item = b.get("item_name") or "booking"
    receipt = f"{_site_url()}/api/bookings/{b['id']}/receipt.pdf"
    from routes.arrival_welcome import _review_url  # noqa: PLC0415
    review = await _review_url()
    html = (f"<div style='font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#0F172A;padding:24px;background:#FAF9F6'>{email_letterhead()}"
            f"<div style='font-size:11px;letter-spacing:.28em;text-transform:uppercase;color:#D4A94A;font-weight:800'>Payment received</div>"
            f"<h1 style='font-family:Georgia,serif;color:#0B3B5C;font-size:24px;margin:8px 0'>Thank you, payment received</h1>"
            f"<p>We've received <b>${total:,.2f}</b> for {first}'s <b>{item}</b> (Booking <b>{b['id']}</b>). Nothing more is owed on this link.</p>"
            f"<p><a href='{receipt}' style='display:inline-block;background:#0B3B5C;color:#fff;text-decoration:none;font-weight:bold;"
            f"padding:12px 22px;border-radius:999px'>Download receipt</a></p>"
            f"<p>Thank you for choosing Rox Taxi Service &amp; Tours.</p>"
            f"<div style='background:#fff;border:1px solid #E2E8F0;border-radius:14px;padding:18px;text-align:center;margin:18px 0'>"
            f"<div style='color:#D4A94A;font-size:20px;letter-spacing:4px'>&#9733;&#9733;&#9733;&#9733;&#9733;</div>"
            f"<p style='margin:6px 0 14px;color:#0B3B5C'>Enjoyed your ride? A quick Google review helps other visitors find us.</p>"
            f"<a href='{review}' style='display:inline-block;background:#E86A3C;color:#fff;text-decoration:none;font-weight:bold;"
            f"padding:12px 24px;border-radius:999px'>Leave us a Google review</a></div>"
            f"<p style='color:#64748B;font-size:12px'>Questions? WhatsApp +1 (242) 432-2587 or reply to this email.</p></div>")
    text = f"Thank you, payment received: ${total:,.2f} for {first}'s {item} (Booking {b['id']}). Receipt: {receipt}\nLeave us a Google review: {review}"
    sms = (f"Rox Taxi: Payment received, thank you! ${total:,.2f} for {first}'s {item} (Booking {b['id']}) is paid. Receipt: {receipt} "
           f"Enjoyed it? Leave us a Google review: {review}")
    report = {"email": {e: await asyncio.to_thread(send_email, e, f"Payment received, thank you · Rox booking {b['id']}", html, text, "payment") for e in emails},
              "sms": {p: await asyncio.to_thread(send_sms, p, sms) for p in phones}}
    ok = sum(1 for v in [*report["email"].values(), *report["sms"].values()] if v.get("sent"))
    await _db.bookings.update_one({"id": b["id"]}, {"$set": {"pay_link_thanks_report": report}, "$push": {"status_history": {
        "status": b.get("status"), "at": _now_iso(), "by": "system", "note": f"Payment thank-you sent to {ok} recipient(s)"}}})
    return report


@router.post("/bookings/{booking_id}/pay-opened")
async def pay_link_opened(booking_id: str):
    """Pay page beacon — stamps the first time a guest opens their pay link."""
    now = _now_iso()
    await _db.bookings.update_one({"id": booking_id.strip().upper()[:24], "pay_link_opened_at": {"$exists": False}},
                                  {"$set": {"pay_link_opened_at": now}})
    await _db.bookings.update_one({"id": booking_id.strip().upper()[:24]}, {"$inc": {"pay_link_open_count": 1}, "$set": {"pay_link_last_opened_at": now}})
    return {"ok": True}


PAY_FOLLOWUP_HOURS = 24


def _pay_sent_at(b: dict) -> str:
    return max(x for x in [b.get("pay_text_last_sent_at"), b.get("payment_email_last_sent_at"),
                           b.get("created_at") if b.get("source") == "payment_request" else None, ""] if x is not None)


async def run_unpaid_link_followup(force: bool = False) -> Optional[dict]:
    """Owner digest: pay links sent 24h+ ago that are still unpaid, flagged opened / never opened."""
    from notifications import send_email, send_owner_sms  # noqa: PLC0415
    if not force and not (8 <= datetime.now(NASSAU).hour < 21):
        return None
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=PAY_FOLLOWUP_HOURS)).isoformat()
    oldest = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    q = {"payment_status": {"$nin": ["paid", "refunded"]}, "status": {"$nin": INACTIVE},
         "pay_followup_sent_at": {"$exists": False},
         "$or": [{"source": "payment_request"}, {"pay_text_last_sent_at": {"$nin": [None, ""]}},
                 {"payment_email_last_sent_at": {"$nin": [None, ""]}}]}
    due = [b async for b in _db.bookings.find(q, {"_id": 0}) if oldest < _pay_sent_at(b) <= cutoff]
    if not due:
        return None
    res = await _db.bookings.update_many({"id": {"$in": [b["id"] for b in due]}, "pay_followup_sent_at": {"$exists": False}},
                                         {"$set": {"pay_followup_sent_at": _now_iso()}})
    if not res.modified_count and not force:
        return None
    due.sort(key=lambda b: (bool(b.get("pay_link_opened_at")), _pay_sent_at(b)))
    lines = []
    for b in due:
        amt = float(b.get("balance_due") or b.get("total") or 0)
        seen = f"opened {b.get('pay_link_open_count') or 1}x" if b.get("pay_link_opened_at") else "NEVER OPENED"
        lines.append(f"{b.get('customer_name') or 'Guest'} · {b.get('customer_phone') or 'no phone'} · ${amt:,.2f} · {b['id']} · {seen}")
    sms = f"Rox: {len(due)} pay link(s) still unpaid after {PAY_FOLLOWUP_HOURS}h — call these guests:\n" + "\n".join(lines)
    e = _html.escape
    rows = "".join(
        f"<tr><td style='padding:8px;border-bottom:1px solid #E2E8F0'><b>{e(b.get('customer_name') or 'Guest')}</b><br>"
        f"<a href='tel:{e(b.get('customer_phone') or '')}' style='color:#E86A3C'>{e(b.get('customer_phone') or 'no phone')}</a></td>"
        f"<td style='padding:8px;border-bottom:1px solid #E2E8F0'>{e(b['id'])}<br><span style='color:#64748B;font-size:12px'>{e(b.get('item_name') or '')}</span></td>"
        f"<td style='padding:8px;border-bottom:1px solid #E2E8F0;text-align:right'>${float(b.get('balance_due') or b.get('total') or 0):,.2f}</td>"
        f"<td style='padding:8px;border-bottom:1px solid #E2E8F0;font-weight:bold;color:{'#059669' if b.get('pay_link_opened_at') else '#DC2626'}'>"
        f"{'Opened' if b.get('pay_link_opened_at') else 'Never opened'}</td></tr>" for b in due)
    html = (f"<div style='font-family:Arial,sans-serif;max-width:640px;margin:auto;color:#0F172A'>"
            f"<div style='background:#0B3B5C;color:#fff;padding:20px'><div style='font-size:10px;letter-spacing:.3em;color:#D4A94A;"
            f"font-weight:800;text-transform:uppercase'>Unpaid pay links</div><h1 style='font-family:Georgia,serif;margin:6px 0 0;font-size:22px'>"
            f"{len(due)} guest(s) haven't paid after {PAY_FOLLOWUP_HOURS} hours</h1></div>"
            f"<p style='padding:0 8px'>\"Never opened\" usually means the email or text didn't reach them — give them a call.</p>"
            f"<table style='width:100%;border-collapse:collapse;font-size:14px'>{rows}</table>"
            f"<p style='padding:8px;font-size:12px;color:#64748B'>Resend from {_site_url()}/admin (Payment requests).</p></div>")
    emails = [{"to": a, **(await asyncio.to_thread(send_email, a, f"Rox: {len(due)} unpaid pay link(s) — call these guests", html, sms, "admin"))}
              for a in _admin_emails()]
    sms_r = await asyncio.to_thread(send_owner_sms, sms[:1500], "payment", True)
    result = {"count": len(due), "emails": [{"to": x["to"], "sent": bool(x.get("sent"))} for x in emails], "sms_sent": bool(sms_r.get("sent"))}
    await _db.cron_runs.update_one({"kind": "unpaid_link_followup"}, {"$set": {"last_run_at": _now_iso(), "last_result": result}}, upsert=True)
    return result



@router.get("/admin/payment-requests/lookup/{booking_id}")
async def admin_payment_request_lookup(booking_id: str, _: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id.strip().upper()}, {"_id": 0, "id": 1, "customer_name": 1, "customer_email": 1,
                                                                         "customer_phone": 1, "balance_due": 1, "item_name": 1})
    if not b:
        raise HTTPException(404, "Booking not found")
    return b


@router.get("/admin/payment-requests")
async def admin_list_payment_requests(booking_id: Optional[str] = None, _: str = Depends(_admin_dep)):
    q = {"source": "payment_request"}
    if booking_id:
        q["parent_booking_id"] = booking_id.strip().upper()
    rows = await _db.bookings.find(q, {"_id": 0, "id": 1, "item_name": 1, "customer_name": 1, "total": 1, "payment_status": 1,
                                         "parent_booking_id": 1, "created_at": 1, "paid_at": 1, "notes": 1, "customer_email": 1,
                                         "customer_phone": 1, "request_resent_at": 1, "request_resend_count": 1, "payment_method": 1,
                                         "payment_extra_emails": 1, "payment_extra_phones": 1, "pay_link_opened_at": 1, "pay_link_open_count": 1,
                                         "pay_followup_sent_at": 1}).sort("created_at", -1).to_list(500)
    return {"requests": rows}


class ResendIn(BaseModel):
    extra_emails: Optional[List[str]] = Field(None, max_length=5)
    extra_phones: Optional[List[str]] = Field(None, max_length=5)


@router.post("/admin/payment-requests/{rid}/resend")
async def admin_resend_payment_request(rid: str, body: Optional[ResendIn] = None, admin: str = Depends(_admin_dep)):
    r = await _db.bookings.find_one({"id": rid.strip().upper(), "source": "payment_request"}, {"_id": 0})
    if not r:
        raise HTTPException(404, "Payment request not found")
    if r.get("payment_status") == "paid":
        raise HTTPException(400, "This request is already paid")
    out = {"id": r["id"], "email": None, "text": None}
    extras = body.extra_emails if body else None
    if r.get("customer_email") or extras or r.get("payment_extra_emails"):
        from routes.admin import admin_send_payment_email, SendPaymentEmailRequest  # noqa: PLC0415
        try:
            out["email"] = await admin_send_payment_email(r["id"], SendPaymentEmailRequest(extra_emails=extras), admin)
        except HTTPException as he:
            out["email"] = {"sent": False, "error": he.detail}
    if r.get("customer_phone") or (body and body.extra_phones) or r.get("payment_extra_phones"):
        try:
            out["text"] = await admin_text_pay_link(r["id"], TextPayIn(extra_phones=body.extra_phones if body else None), admin=admin)
        except HTTPException as he:
            out["text"] = {"sent": False, "error": he.detail}
    await _db.bookings.update_one({"id": r["id"]}, {"$set": {"request_resent_at": _now_iso()}, "$inc": {"request_resend_count": 1}})
    return out


class ManualBooking(BaseModel):
    service_type: str = Field(..., pattern="^(taxi|tour|rental|cable_beach|other)$")
    item_id: Optional[str] = Field(None, max_length=80)
    item_name: str = Field(..., min_length=1, max_length=200)
    customer_name: str = Field(..., min_length=1, max_length=120)
    customer_email: Optional[str] = Field(None, max_length=200)
    customer_phone: Optional[Phone] = Field(None, max_length=40)
    booking_date: str = Field(..., max_length=40)
    pickup_location: Optional[str] = Field(None, max_length=300)
    dropoff_location: Optional[str] = Field(None, max_length=300)
    passengers: int = Field(1, ge=1, le=60)
    flight_number: Optional[str] = Field(None, max_length=12)
    extra_luggage: int = Field(0, ge=0, le=30)
    luggage_price: float = Field(0, ge=0, le=500)
    car_seats: int = Field(0, ge=0, le=4)
    bridge_toll: bool = False
    stops: List[str] = Field(default_factory=list, max_length=25)
    trip_legs: List[dict] = Field(default_factory=list, max_length=26)
    notes: Optional[str] = Field(None, max_length=2000)
    total: float = Field(..., ge=0, le=100000)
    trip_cost: Optional[float] = Field(None, ge=0, le=100000)
    per_person: bool = False
    no_vat: bool = False
    processing_fee_on: Optional[bool] = None
    tip_amount: float = Field(0, ge=0, le=10000)
    allow_blackout: bool = False
    dropoff_time: Optional[str] = Field(None, max_length=10)
    round_trip: bool = False
    return_date: Optional[str] = Field(None, max_length=16)
    return_time: Optional[str] = Field(None, max_length=10)
    return_pickup_location: Optional[str] = Field(None, max_length=300)
    return_dropoff_location: Optional[str] = Field(None, max_length=300)
    return_fare: float = Field(0, ge=0, le=100000)
    payment: str = Field("unpaid", pattern="^(unpaid|cash|zelle|card_offline)$")
    send_confirmation: bool = True
    send_pay_link: bool = False
    text_pay_link: bool = False


@router.get("/admin/bookings/{booking_id}/guest-history")
async def admin_guest_history(booking_id: str, _: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0, "customer_email": 1, "customer_phone": 1})
    if not b:
        raise HTTPException(404, "Booking not found")
    email = (b.get("customer_email") or "").strip().lower()
    phone = _digits(b.get("customer_phone"))
    ors = []
    if email:
        ors.append({"customer_email": {"$regex": f"^{re.escape(email)}$", "$options": "i"}})
    if len(phone) >= 7:
        ors.append({"customer_phone": {"$regex": f"{phone[-7:]}$"}})
    if not ors:
        return {"trips": [], "count": 0, "total_spent": 0.0}
    rows = await _db.bookings.find({"$or": ors, "id": {"$ne": booking_id}}, {"_id": 0}).sort("booking_date", -1).to_list(100)
    rows = [r for r in rows if (email and (r.get("customer_email") or "").lower() == email)
            or (len(phone) >= 7 and _digits(r.get("customer_phone")) == phone)]
    spent = sum(float(r.get("total") or r.get("total_price") or 0) - float(r.get("refunded_amount") or 0)
                for r in rows if r.get("payment_status") in ("paid", "partially_refunded"))
    trips = [{k: r.get(k) for k in ("id", "item_name", "booking_date", "status", "payment_status")}
             | {"total": r.get("total") or r.get("total_price") or 0} for r in rows]
    return {"trips": trips, "count": len(trips), "total_spent": round(spent, 2)}


@router.post("/admin/bookings/{booking_id}/send-confirmation")
async def admin_send_confirmation(booking_id: str, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    if not (b.get("customer_email") or b.get("customer_phone")):
        raise HTTPException(400, "No guest email or phone on this booking")
    from notifications import notify_booking_confirmed  # noqa: PLC0415
    r = await asyncio.to_thread(notify_booking_confirmed, dict(b), {})
    email_sent = bool((r.get("email") or {}).get("sent"))
    sms_sent = bool((r.get("sms") or {}).get("sent"))
    await _db.bookings.update_one({"id": booking_id}, {
        "$set": {"confirmation_last_sent_at": _now_iso()},
        "$push": {"status_history": {"status": b.get("status"), "at": _now_iso(), "by": admin,
                                     "note": f"Confirmation resent ({'email' if email_sent else ''}{' + ' if email_sent and sms_sent else ''}{'text' if sms_sent else ''})"}},
    })
    err = (r.get("email") or {}).get("error") or (r.get("sms") or {}).get("error")
    return {"email_sent": email_sent, "sms_sent": sms_sent, "error": None if (email_sent or sms_sent) else err}


@router.post("/admin/bookings/manual")
async def admin_create_booking(req: ManualBooking, admin: str = Depends(_admin_dep)):
    import uuid  # noqa: PLC0415
    if not _local_dt(req.booking_date):
        raise HTTPException(400, "Invalid date/time")
    if (req.send_confirmation or req.send_pay_link) and not (req.customer_email or "").strip():
        raise HTTPException(400, "Guest email is required to send a confirmation or pay link")
    paid = req.payment != "unpaid"
    if req.text_pay_link and req.payment == "unpaid" and not (req.customer_phone or "").strip():
        raise HTTPException(400, "Guest phone is required to text a pay link")
    doc = {k: v for k, v in req.model_dump().items() if k not in ("payment", "send_confirmation", "send_pay_link", "text_pay_link")}
    if not (req.round_trip and req.service_type == "taxi"):
        for k in ("round_trip", "return_date", "return_time", "return_pickup_location", "return_dropoff_location", "return_fare"):
            doc.pop(k, None)
    import fees as fees_module  # noqa: PLC0415
    fz = fees_module.compute_fees(round(req.total, 2),
                                  await fees_module.is_processing(_db, req.service_type, req.item_id or "", req.item_name or ""),
                                  await fees_module.fee_rates(_db), no_vat=req.no_vat, fee_on=req.processing_fee_on)
    tip = round(req.tip_amount or 0, 2)
    doc.update(await fees_module.special_day_flags(_db, req.booking_date, req.allow_blackout))
    doc.update({**fz, "subtotal_before_tax": round(req.total, 2), "tip_amount": tip,
                "total": round(req.total + fz["vat_amount"] + fz["processing_fee"] + tip, 2)})
    doc.update({
        "id": str(uuid.uuid4())[:8].upper(),
        "item_id": req.item_id or "",
        "price": req.total,
        "luggage_fee": round(req.extra_luggage * req.luggage_price, 2),
        "car_seat_fee": round(req.car_seats * 2.0, 2),
        "trip_cost": req.trip_cost,
        "per_person": req.per_person,
        "bridge_toll_fee": 2.0 if req.bridge_toll and req.service_type == "taxi" else 0.0,
        "stops": [s.strip()[:120] for s in req.stops if s and s.strip()],
        "trip_legs": [{"from": str(lg.get("from", ""))[:120], "to": str(lg.get("to", ""))[:120],
                       "route": str(lg.get("route", ""))[:120], "fare": round(float(lg.get("fare") or 0), 2)} for lg in req.trip_legs],
        "tip_enabled": True,
        "status": "confirmed",
        "payment_method": "stripe" if req.payment == "unpaid" else req.payment,
        "payment_status": "paid" if paid else "pending",
        "paid_at": _now_iso() if paid else None,
        "source": "admin_manual",
        "created_by": admin,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "status_history": [{"status": "confirmed", "at": _now_iso(), "by": admin, "note": "Created by admin"}],
    })
    await _db.bookings.insert_one(dict(doc))
    doc.pop("_id", None)
    report = {}
    from notifications import notify_booking_confirmed  # noqa: PLC0415
    if req.send_confirmation:
        report["confirmation"] = await asyncio.to_thread(notify_booking_confirmed, dict(doc), {})
    if req.send_pay_link and not paid:
        from routes.admin import admin_send_payment_email, SendPaymentEmailRequest  # noqa: PLC0415
        try:
            report["pay_link"] = await admin_send_payment_email(doc["id"], SendPaymentEmailRequest(), admin)
        except HTTPException as he:
            report["pay_link"] = {"sent": False, "error": he.detail}
    if req.text_pay_link and not paid:
        try:
            report["pay_text"] = await admin_text_pay_link(doc["id"], admin=admin)
        except HTTPException as he:
            report["pay_text"] = {"sent": False, "error": he.detail}
    return {"created": True, "booking": doc, "report": report}


class TextPayIn(BaseModel):
    extra_phones: Optional[List[str]] = Field(None, max_length=5)
    include_guest: bool = True


def clean_extra_phones(items) -> list:
    from phone_utils import normalize_phone  # noqa: PLC0415
    out = []
    for raw in items or []:
        s = str(raw or "").strip()
        if not s:
            continue
        if len(re.sub(r"\D", "", s)) < 7 or len(s) > 40:
            raise HTTPException(422, f"'{s}' isn't a valid phone number")
        p = normalize_phone(s)
        if p not in out:
            out.append(p)
    return out[:5]


@router.post("/admin/bookings/{booking_id}/text-pay-link")
async def admin_text_pay_link(booking_id: str, body: Optional[TextPayIn] = None, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id.upper()}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    phone = (b.get("customer_phone") or "").strip()
    extras = clean_extra_phones(b.get("payment_extra_phones") if body is None or body.extra_phones is None else body.extra_phones)
    from phone_utils import normalize_phone  # noqa: PLC0415
    recipients = list(dict.fromkeys([p for p in [normalize_phone(phone) if phone and (body is None or body.include_guest) else ""] + extras if p]))
    if not recipients:
        raise HTTPException(400, "No number to text — add another number")
    if (b.get("payment_status") or "").lower() == "paid":
        raise HTTPException(400, "This booking is already paid")
    last = b.get("pay_text_last_sent_at")
    if last:
        delta = (datetime.now(timezone.utc) - datetime.fromisoformat(last.replace("Z", "+00:00"))).total_seconds()
        if delta < 60:
            raise HTTPException(429, f"Pay link texted {int(delta)}s ago, try again in {60 - int(delta)}s")
    local = _local_dt(b.get("booking_date") or "")
    when = f" on {local.strftime('%a %b %d, %I:%M %p').replace(' 0', ' ')}" if local else ""
    first = (b.get("customer_name") or "there").split(" ")[0]
    total = float(b.get("total") or b.get("price") or 0)
    url = f"{_site_url()}/pay?id={b['id']}"
    body = (f"Hi {first}, it's Rox Taxi. Your {b.get('item_name') or 'booking'}{when} is ready: ${total:,.2f}. "
            f"Tap to pay securely (add a driver tip if you like): {url}")
    from notifications import send_sms, texts_enabled, wa_link  # noqa: PLC0415
    links = [{"to": p, "url": wa_link(p, body)} for p in recipients]
    if not texts_enabled():
        await _db.bookings.update_one({"id": b["id"]}, {
            "$set": {"pay_text_last_sent_at": _now_iso(), "payment_extra_phones": extras},
            "$push": {"status_history": {"status": b.get("status"), "at": _now_iso(), "by": admin,
                                          "note": f"Pay link WhatsApp prepared for {', '.join(recipients)}"}}})
        return {"sent": False, "mode": "whatsapp", "whatsapp": links, "to": ", ".join(recipients), "url": url,
                "error": None, "failed": []}
    results = {p: await asyncio.to_thread(send_sms, p, body) for p in recipients}
    r = next((v for v in results.values() if v.get("sent")), next(iter(results.values())))
    await _db.bookings.update_one({"id": b["id"]}, {
        "$set": {"pay_text_last_sent_at": _now_iso(), "payment_extra_phones": extras},
        "$push": {"pay_text_log": {"$each": [{"at": _now_iso(), "to": p, "sms_sid": v.get("sid"), "sms_error": v.get("error"),
                                               "wa_sid": (v.get("whatsapp") or {}).get("sid"), "wa_error": (v.get("whatsapp") or {}).get("error")}
                                              for p, v in results.items()], "$slice": -30},
                  "status_history": {"status": b.get("status"), "at": _now_iso(), "by": admin,
                                     "note": f"Pay link texted to {len([v for v in results.values() if v.get('sent')])} number(s)" if r.get("sent") else f"Pay link text failed: {r.get('error')}"}},
    })
    return {"sent": bool(r.get("sent")), "to": ", ".join(recipients), "url": url, "error": r.get("error"),
            "failed": [p for p, v in results.items() if not v.get("sent")], "whatsapp": links}


TWILIO_ERRORS = {30034: "carrier blocked (US number not registered)", 30003: "phone off or unreachable", 30005: "unknown or inactive number",
                 30006: "landline or can't receive texts", 30007: "blocked as spam by carrier", 30008: "unknown carrier error",
                 63016: "outside WhatsApp 24h window", 63003: "not on WhatsApp", 21211: "invalid number", 21610: "guest replied STOP"}


def _twilio_status(msid: Optional[str], err: Optional[str]) -> Optional[dict]:
    if not msid:
        return {"state": "failed", "detail": err} if err else None
    from secrets_store import get_secret  # noqa: PLC0415
    try:
        from twilio.rest import Client  # noqa: PLC0415
        m = Client(get_secret("TWILIO_ACCOUNT_SID", ""), get_secret("TWILIO_AUTH_TOKEN", "")).messages(msid).fetch()
    except Exception as e:  # noqa: BLE001
        return {"state": "unknown", "detail": str(e)[:120]}
    st = m.status
    state = "delivered" if st in ("delivered", "read") else "failed" if st in ("failed", "undelivered") else "pending"
    detail = "read" if st == "read" else (TWILIO_ERRORS.get(m.error_code) or (f"error {m.error_code}" if m.error_code else None))
    return {"state": state, "detail": detail}


@router.get("/admin/bookings/{booking_id}/pay-link-delivery")
async def admin_pay_link_delivery(booking_id: str, _: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id.upper()}, {"_id": 0, "pay_text_log": 1, "payment_email_log": 1})
    if not b:
        raise HTTPException(404, "Booking not found")
    texts = []
    log = b.get("pay_text_log") or []
    last_at = log[-1]["at"][:16] if log else None
    for t in [x for x in log if x["at"][:16] == last_at]:
        sms, wa = await asyncio.gather(asyncio.to_thread(_twilio_status, t.get("sms_sid"), t.get("sms_error")),
                                       asyncio.to_thread(_twilio_status, t.get("wa_sid"), t.get("wa_error")))
        texts.append({"to": t["to"], "at": t["at"], "sms": sms, "whatsapp": wa})
    emails = []
    elog = (b.get("payment_email_log") or [])[-1:]
    for e in elog:
        res = e.get("results") or {x.strip(): e.get("result") or {} for x in (e.get("to") or "").split(",") if x.strip()}
        for to, v in res.items():
            emails.append({"to": to, "at": e.get("sent_at"), "state": "sent" if v.get("sent") else "failed", "detail": v.get("error")})
    return {"texts": texts, "emails": emails}


class BookingCancel(BaseModel):
    reason: Optional[str] = Field(None, max_length=500)
    notify_guest: bool = True
    refund: bool = False
    refund_amount: Optional[float] = Field(None, gt=0, le=100000)
    cancellation_fee: Optional[float] = Field(None, ge=0, le=100000)
    send_fee_invoice: bool = False
    credit_amount: Optional[float] = Field(None, gt=0, le=100000)


async def issue_credit(b: dict, amount: float, admin: str) -> dict:
    """Rox credit instead of cash: a 12-month code (used online like a gift card, also listed in the guest's account)."""
    from datetime import timedelta  # noqa: PLC0415
    from server import _new_gift_code, _send_gift_voucher_email  # noqa: PLC0415
    from notifications import send_sms  # noqa: PLC0415
    now = datetime.now(timezone.utc)
    amount = round(amount, 2)
    gc = {"code": _new_gift_code(), "amount": amount, "balance": amount, "status": "active",
          "source": "cancellation_credit", "booking_id": b["id"], "theme": "thank_you",
          "buyer_name": "Rox Taxi & Tours", "buyer_email": "",
          "recipient_name": b.get("customer_name") or "", "recipient_email": (b.get("customer_email") or "").lower(),
          "message": f"Credit for cancelled booking {b['id']}. Use it on any Rox taxi, tour or rental.",
          "created_at": now.isoformat(), "expires_at": (now + timedelta(days=365)).isoformat(),
          "non_refundable": True, "redemptions": [], "issued_by": admin}
    await _db.gift_cards.insert_one(dict(gc))
    out = {"code": gc["code"], "amount": amount, "email": None, "sms": None}
    if gc["recipient_email"]:
        try:
            out["email"] = await _send_gift_voucher_email(gc)
        except Exception as e:  # noqa: BLE001
            out["email"] = {"sent": False, "error": str(e)}
    if b.get("customer_phone"):
        first = (b.get("customer_name") or "there").split(" ")[0]
        out["sms"] = await asyncio.to_thread(send_sms, b["customer_phone"],
            f"Rox: Hi {first}, booking {b['id']} is cancelled and you have ${amount:.2f} Rox credit. Code {gc['code']}, "
            f"valid 12 months. Use it at checkout on roxtaxi.com or in your account.")
    await _db.bookings.update_one({"id": b["id"]}, {"$set": {"credit_issued": {"code": gc["code"], "amount": amount, "at": _now_iso()}}})
    return out


async def _fee_invoice(b: dict, fee: float, reason: str, admin: str) -> dict:
    """Unpaid booking cancelled with a fee: create a payable fee invoice and send the Stripe pay link."""
    import uuid  # noqa: PLC0415
    doc = {
        "id": str(uuid.uuid4())[:8].upper(), "service_type": "other",
        "item_id": "", "item_name": f"Cancellation fee — booking {b['id']}",
        "customer_name": b.get("customer_name"), "customer_email": b.get("customer_email"),
        "customer_phone": b.get("customer_phone"), "booking_date": b.get("booking_date"),
        "passengers": 1, "price": fee, "total": fee, "notes": reason or "Cancellation fee",
        "parent_booking_id": b["id"], "invoice_number": f"INV-CF{b['id']}", "invoiced_at": _now_iso(),
        "status": "confirmed", "payment_method": "stripe", "payment_status": "pending", "tip_enabled": False,
        "source": "cancellation_fee", "created_by": admin, "created_at": _now_iso(), "updated_at": _now_iso(),
        "status_history": [{"status": "confirmed", "at": _now_iso(), "by": admin, "note": f"Cancellation fee for {b['id']}"}],
    }
    await _db.bookings.insert_one(dict(doc))
    out = {"booking_id": doc["id"], "amount": fee, "email": None, "text": None}
    if doc.get("customer_email"):
        from routes.admin import admin_send_payment_email, SendPaymentEmailRequest  # noqa: PLC0415
        try:
            out["email"] = await admin_send_payment_email(doc["id"], SendPaymentEmailRequest(), admin)
        except HTTPException as he:
            out["email"] = {"sent": False, "error": he.detail}
    if doc.get("customer_phone"):
        try:
            out["text"] = await admin_text_pay_link(doc["id"], admin=admin)
        except HTTPException as he:
            out["text"] = {"sent": False, "error": he.detail}
    return out


async def _paid_card_tx(booking_id: str) -> Optional[dict]:
    return await _db.payment_transactions.find_one(
        {"booking_id": booking_id, "payment_status": {"$in": ["paid", "partially_refunded"]}, "session_id": {"$nin": [None, ""]},
         "provider": {"$nin": ["zelle", "cash"]}},
        sort=[("updated_at", -1)],
    )


@router.get("/admin/bookings/{booking_id}/refundable")
async def admin_booking_refundable(booking_id: str, _: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id.strip().upper()}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    tx = await _paid_card_tx(b["id"]) if b.get("payment_status") in ("paid", "partially_refunded") else None
    total = float(b.get("total") or b.get("total_price") or (tx or {}).get("amount") or 0)
    kept = round(float(b.get("processing_fee") or 0) + float(b.get("tip_amount") or 0), 2)
    remaining = round(max(0.0, total - kept - float(b.get("refunded_amount") or 0)), 2)
    return {"refundable": bool(tx) and remaining >= 0.01, "amount": remaining, "fee_kept": kept,
            "provider": (tx or {}).get("provider") or ("stripe" if tx else None),
            "booking_id": b["id"], "customer_name": b.get("customer_name"), "item_name": b.get("item_name"),
            "total": total, "payment_status": b.get("payment_status"),
            "manual_max": remaining if b.get("payment_status") in ("paid", "partially_refunded") else 0.0}


class ManualRefundIn(BaseModel):
    amount: float = Field(..., gt=0, le=100000)
    method: str = Field("cash", pattern="^(cash|zelle|bank_transfer|other)$")
    reason: Optional[str] = Field(None, max_length=500)


@router.post("/admin/bookings/{booking_id}/refund-manual")
async def admin_manual_refund(booking_id: str, req: ManualRefundIn, admin: str = Depends(_admin_dep)):
    """Record a refund paid outside Stripe/PayPal (cash, Zelle, bank transfer)."""
    info = await admin_booking_refundable(booking_id, admin)
    amt = round(req.amount, 2)
    if amt > info["manual_max"] + 0.001:
        raise HTTPException(400, f"Refund can't be more than ${info['manual_max']:.2f}")
    b = await _db.bookings.find_one({"id": info["booking_id"]}, {"_id": 0, "refunded_amount": 1})
    new_total = round(float(b.get("refunded_amount") or 0) + amt, 2)
    full = amt >= info["manual_max"] - 0.001
    now = _now_iso()
    await _db.bookings.update_one({"id": info["booking_id"]}, {
        "$set": {"refunded_amount": new_total, "refunded_at": now, "updated_at": now,
                 "payment_status": "refunded" if full else "partially_refunded"},
        "$push": {"refund_history": {"at": now, "amount": amt, "actor": admin, "provider": req.method,
                                     "manual": True, "ok": True, "status": "recorded", "reason": req.reason}}})
    return {"ok": True, "amount": amt, "refunded_total": new_total}


def _cancel_notice(b: dict, reason: str) -> dict:
    from notifications import send_email, send_sms  # noqa: PLC0415
    first = (b.get("customer_name") or "there").split(" ")[0] or "there"
    item = b.get("item_name") or "your Rox booking"
    why = f" Reason: {reason}." if reason else ""
    refund_note = (" Any refund due is sent to your original payment method; refunds can take up to 10-14 business days after processing."
                   if b.get("payment_status") in ("paid", "partially_refunded", "authorized") else "")
    report = {"email": {"sent": False}, "sms": {"sent": False}}
    if b.get("customer_email"):
        e = _html.escape
        html = (f'<div style="font-family:-apple-system,sans-serif;max-width:560px;margin:0 auto;background:#FAF9F6;">'
                f'<div style="background:#0B3B5C;color:#fff;padding:28px;"><div style="font-size:10px;letter-spacing:.3em;'
                f'text-transform:uppercase;color:#D4A94A;font-weight:800;">Booking cancelled</div>'
                f'<h1 style="font-family:Georgia,serif;margin:10px 0 0;font-size:24px;">{e(first)}, your booking {b["id"]} was cancelled.</h1></div>'
                f'<div style="padding:22px 28px;color:#0B3B5C;font-size:14px;"><p><strong>{e(item)}</strong></p>'
                f'{"<p>" + e(reason) + "</p>" if reason else ""}'
                f'{"<p>" + e(refund_note.strip()) + "</p>" if refund_note else ""}'
                f'<p style="color:#64748B;font-size:12px;">Questions or want to rebook? WhatsApp +1 (242) 432-2587 or reply to this email.</p></div></div>')
        text = f"Hi {first}, your Rox booking {b['id']} ({item}) was cancelled.{why}{refund_note} Questions? WhatsApp +1 (242) 432-2587."
        report["email"] = send_email(b["customer_email"], f"Cancelled: Rox booking {b['id']}", html, text, category="confirmation")
    if b.get("customer_phone"):
        report["sms"] = send_sms(b["customer_phone"],
                                 f"Rox: Hi {first}, booking {b['id']} ({item}) was cancelled.{why}{refund_note} Questions? WhatsApp +1 (242) 432-2587"[:600])
    return report


class PresetIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    service_type: str = Field("tour", pattern="^(taxi|tour|rental|other)$")
    cost: float = Field(gt=0, le=100000)
    per_person: bool = False


@router.get("/admin/trip-presets")
async def list_presets(_admin: str = Depends(_admin_dep)):
    cfg = await _db.site_config.find_one({"_id": "main"}, {"trip_presets": 1}) or {}
    return cfg.get("trip_presets") or []


@router.post("/admin/trip-presets")
async def add_preset(req: PresetIn, _admin: str = Depends(_admin_dep)):
    import uuid  # noqa: PLC0415
    doc = {"id": uuid.uuid4().hex[:8], **req.model_dump(), "name": req.name.strip()}
    await _db.site_config.update_one({"_id": "main"}, {"$push": {"trip_presets": doc}}, upsert=True)
    return doc


@router.delete("/admin/trip-presets/{pid}")
async def delete_preset(pid: str, _admin: str = Depends(_admin_dep)):
    await _db.site_config.update_one({"_id": "main"}, {"$pull": {"trip_presets": {"id": pid}}})
    return {"ok": True}


class PolicyIn(BaseModel):
    cancel_credit_pct: float = Field(ge=0, le=100)


@router.get("/admin/cancellation-policy")
async def get_policy(_admin: str = Depends(_admin_dep)):
    cfg = await _db.site_config.find_one({"_id": "main"}, {"cancel_credit_pct": 1}) or {}
    return {"cancel_credit_pct": cfg.get("cancel_credit_pct") if cfg.get("cancel_credit_pct") is not None else 100, "notice_hours": 24}


@router.put("/admin/cancellation-policy")
async def set_policy(req: PolicyIn, _admin: str = Depends(_admin_dep)):
    await _db.site_config.update_one({"_id": "main"}, {"$set": {"cancel_credit_pct": round(req.cancel_credit_pct, 1)}}, upsert=True)
    return await get_policy(_admin)


@router.post("/admin/bookings/{booking_id}/no-show")
async def admin_no_show(booking_id: str, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    hold = None
    if (b.get("card_auth") or {}).get("status") == "held":
        from routes.payments import capture_card_auth  # noqa: PLC0415
        try:
            hold = await capture_card_auth(b, None, admin)
        except HTTPException as he:
            hold = {"ok": False, "error": he.detail}
    await _db.bookings.update_one({"id": booking_id}, {
        "$set": {"status": "cancelled", "no_show": True, "cancelled_at": _now_iso(), "cancelled_by": admin,
                 "cancel_reason": "No-show", "updated_at": _now_iso()},
        "$push": {"status_history": {"status": "cancelled", "at": _now_iso(), "by": admin, "note": "No-show"}},
    })
    from notifications import notify_guest_update  # noqa: PLC0415
    first = (b.get("customer_name") or "there").split(" ")[0]
    await asyncio.to_thread(lambda: notify_guest_update(
        b, subject=f"Missed pickup — Rox booking {b['id']}", kicker="No-show",
        headline=f"{first}, we missed you for booking {b['id']}",
        lines=[f"Your driver waited but we couldn't find you for {b.get('item_name', 'your trip')}.",
               "Under our cancellation policy, no-shows are non-refundable. Contact us if something went wrong."],
        sms=f"Rox: Hi {first}, we missed you for booking {b['id']}. No-shows are non-refundable under our policy. WhatsApp +1 (242) 432-2587 if something went wrong."))
    return {"no_show": True, "card_hold": hold}


@router.post("/admin/bookings/{booking_id}/cancel-request/decline")
async def admin_decline_cancel_request(booking_id: str, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0})
    if not b or (b.get("cancel_request") or {}).get("status") != "pending":
        raise HTTPException(404, "No pending cancellation request")
    await _db.bookings.update_one({"id": booking_id}, {"$set": {
        "cancel_request.status": "declined", "cancel_request.decided_at": _now_iso(), "cancel_request.decided_by": admin}})
    from notifications import notify_guest_update  # noqa: PLC0415
    first = (b.get("customer_name") or "there").split(" ")[0]
    await asyncio.to_thread(lambda: notify_guest_update(
        b, subject=f"Your Rox booking {b['id']} is still on", kicker="Cancellation request",
        headline=f"{first}, your booking {b['id']} is still active",
        lines=[f"We couldn't approve the cancellation of {b.get('item_name', 'your booking')} under our cancellation policy.",
               "Please contact us if you'd like to talk about changing the date instead."],
        sms=f"Rox: Hi {first}, your cancellation request for booking {b['id']} wasn't approved under our policy, so the booking is still on. WhatsApp +1 (242) 432-2587 to change the date."))
    return {"declined": True}


@router.post("/admin/bookings/{booking_id}/cancel")
async def admin_cancel_booking(booking_id: str, req: BookingCancel, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.get("status") == "cancelled":
        return {"cancelled": True, "already": True, "guest_notified": False}
    reason = (req.reason or "").strip()
    await _db.bookings.update_one({"id": booking_id}, {
        "$set": {"status": "cancelled", "cancelled_at": _now_iso(), "cancelled_by": admin,
                 "cancel_reason": reason, "updated_at": _now_iso(),
                 **({"cancel_request.status": "approved", "cancel_request.decided_at": _now_iso()} if b.get("cancel_request") else {})},
        "$push": {"status_history": {"status": "cancelled", "at": _now_iso(), "by": admin, "note": reason}},
    })
    notice = None
    if req.notify_guest:
        notice = await asyncio.to_thread(_cancel_notice, b, reason)
        await _db.bookings.update_one({"id": booking_id}, {"$set": {"cancel_notice": notice}})
    refund = None
    if req.refund:
        tx = await _paid_card_tx(booking_id) if b.get("payment_status") == "paid" else None
        if not tx:
            refund = {"ok": False, "error": "No card payment found to refund"}
        else:
            from routes.admin import refund_payment  # noqa: PLC0415
            try:
                body = {"reason": reason or "Booking cancelled"}
                if req.refund_amount:
                    body["amount"] = round(req.refund_amount, 2)
                refund = await refund_payment(tx["session_id"], body, admin=admin)
            except HTTPException as he:
                refund = {"ok": False, "error": he.detail}
    from routes.gift_redeem import restore_for_booking  # noqa: PLC0415
    gift_back = await restore_for_booking(b)
    fee = round(float(req.cancellation_fee or 0), 2)
    fee_invoice = None
    hold = None
    if (b.get("card_auth") or {}).get("status") == "held":
        from routes.payments import capture_card_auth, release_card_auth  # noqa: PLC0415
        try:
            hold = await (capture_card_auth(b, fee, admin) if fee > 0 else release_card_auth(b, admin))
        except HTTPException as he:
            hold = {"ok": False, "error": he.detail}
        if fee > 0:
            await _db.bookings.update_one({"id": booking_id}, {"$set": {"cancellation_fee": fee}})
        fee = 0.0 if hold.get("ok") else fee
    if fee > 0:
        await _db.bookings.update_one({"id": booking_id}, {"$set": {"cancellation_fee": fee}})
        if req.send_fee_invoice and b.get("payment_status") not in ("paid", "partially_refunded"):
            fee_invoice = await _fee_invoice(b, fee, reason, admin)
            await _db.bookings.update_one({"id": booking_id}, {"$set": {"cancellation_fee_booking_id": fee_invoice["booking_id"]}})
    return {"cancelled": True, "gift_restored": gift_back, "cancellation_fee": round(float(req.cancellation_fee or 0), 2),
            "credit": (await issue_credit(b, req.credit_amount, admin)) if req.credit_amount else None,
            "fee_invoice": fee_invoice, "card_hold": hold,
            "guest_notified": bool(notice and (notice["email"].get("sent") or notice["sms"].get("sent"))),
            "refund": refund}


class BookingRefund(BaseModel):
    amount: Optional[float] = Field(None, gt=0)
    reason: Optional[str] = Field(None, max_length=500)
    notify_guest: bool = True


def _refund_notice(b: dict, amount: float, reason: str) -> dict:
    from notifications import send_sms  # noqa: PLC0415
    first = (b.get("customer_name") or "there").split(" ")[0] or "there"
    item = b.get("item_name") or "your Rox booking"
    why = f" ({reason})" if reason else ""
    msg = (f"Hi {first}, Rox Taxi has refunded ${amount:,.2f} for booking {b['id']} ({item}){why}. "
           "It goes back to the card you paid with. Refunds can take up to 10-14 business days after processing to show. Questions? WhatsApp +1 (242) 432-2587.")
    report = {"sms": {"sent": False}}  # refund email is already sent by refund_payment()
    if b.get("customer_phone"):
        report["sms"] = send_sms(b["customer_phone"], f"Rox: {msg}"[:600])
    return report


@router.post("/admin/bookings/{booking_id}/refund")
async def admin_refund_booking(booking_id: str, req: BookingRefund, admin: str = Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    tx = await _paid_card_tx(booking_id) if b.get("payment_status") in ("paid", "partially_refunded") else None
    if not tx:
        raise HTTPException(400, "No card payment found to refund on this booking")
    from routes.admin import refund_payment  # noqa: PLC0415
    reason = (req.reason or "").strip()
    body = {"reason": reason or "Refund issued by Rox"}
    if req.amount:
        body["amount"] = round(req.amount, 2)
    res = await refund_payment(tx["session_id"], body, admin=admin)
    ok = bool((res.get("refund") or {}).get("refunded"))
    notice = None
    if ok and req.notify_guest:
        notice = await asyncio.to_thread(_refund_notice, b, float(res.get("amount") or 0), reason)
    return {**res, "ok": ok, "guest_notified": ok and (bool(b.get("customer_email")) or bool(notice and notice["sms"].get("sent")))}


@router.delete("/admin/bookings/{booking_id}")
async def admin_delete_booking(booking_id: str, admin: str = Depends(_admin_dep)):
    """Removes the booking from the list; a copy is archived in `bookings_deleted`."""
    b = await _db.bookings.find_one({"id": booking_id})
    if not b:
        raise HTTPException(404, "Booking not found")
    b.pop("_id", None)
    await _db.bookings_deleted.insert_one({**b, "deleted_at": _now_iso(), "deleted_by": admin})
    await _db.bookings.delete_one({"id": booking_id})
    return {"deleted": True, "id": booking_id}


@router.get("/admin/bookings-deleted")
async def admin_deleted_bookings(_: str = Depends(_admin_dep)):
    docs = await _db.bookings_deleted.find({}, {"_id": 0}).sort("deleted_at", -1).to_list(200)
    return [{k: d.get(k) for k in ("id", "customer_name", "item_name", "booking_date", "total", "total_price",
                                  "status", "payment_status", "deleted_at", "deleted_by")} for d in docs]


@router.post("/admin/bookings-deleted/{booking_id}/restore")
async def admin_restore_booking(booking_id: str, admin: str = Depends(_admin_dep)):
    d = await _db.bookings_deleted.find_one({"id": booking_id}, sort=[("deleted_at", -1)])
    if not d:
        raise HTTPException(404, "Not in recently deleted")
    if await _db.bookings.find_one({"id": booking_id}, {"_id": 1}):
        raise HTTPException(409, "A booking with this ID already exists")
    archive_id = d.pop("_id")
    d.pop("deleted_at", None)
    d.pop("deleted_by", None)
    d["restored_at"] = _now_iso()
    d["restored_by"] = admin
    await _db.bookings.insert_one(d)
    await _db.bookings_deleted.delete_one({"_id": archive_id})
    return {"restored": True, "id": booking_id}


@router.post("/admin/bookings/{booking_id}/guest-confirm")
async def admin_guest_confirm(booking_id: str, req: GuestConfirm, admin: str = Depends(_admin_dep)):
    upd = ({"$set": {"guest_confirmed_at": _now_iso(), "guest_confirmed_via": f"admin:{admin}"}}
           if req.confirmed else {"$unset": {"guest_confirmed_at": "", "guest_confirmed_via": ""}})
    r = await _db.bookings.update_one({"id": booking_id}, upd)
    if not r.matched_count:
        raise HTTPException(404, "Booking not found")
    return {"confirmed": req.confirmed}


DEFAULT_QUICK_REPLIES = [
    "Hi {first}, your driver is on the way!",
    "See you at the lobby, {first}.",
    "Your driver has arrived and is waiting outside.",
    "Running about 10 minutes late — thanks for your patience!",
    "Thanks {first}! You're all confirmed.",
]


class QuickReplies(BaseModel):
    templates: list[str]


@router.get("/admin/guest-sms/templates")
async def admin_sms_templates(_: str = Depends(_admin_dep)):
    cfg = await _db.site_config.find_one({"_id": "main"}) or {}
    return {"templates": cfg.get("sms_quick_replies") or DEFAULT_QUICK_REPLIES}


@router.put("/admin/guest-sms/templates")
async def admin_sms_templates_save(req: QuickReplies, _: str = Depends(_admin_dep)):
    cleaned = [t.strip()[:300] for t in req.templates if t and t.strip()][:20]
    await _db.site_config.update_one({"_id": "main"}, {"$set": {"sms_quick_replies": cleaned}}, upsert=True)
    return {"templates": cleaned or DEFAULT_QUICK_REPLIES}


@router.post("/admin/guest-sms/reply")
async def admin_sms_reply(req: SmsReply, admin: str = Depends(_admin_dep)):
    text = req.body.strip()
    if not text:
        raise HTTPException(400, "Message is empty")
    from notifications import send_sms  # noqa: PLC0415
    r = await asyncio.to_thread(send_sms, req.to.strip(), text[:1000])
    if not r.get("sent"):
        raise HTTPException(502, f"SMS failed: {r.get('error') or 'unknown'}")
    key = _digits(req.to)
    last = await _db.inbound_sms.find_one({"phone_key": key, "booking_id": {"$ne": None}}, sort=[("received_at", -1)]) or {}
    doc = {"to": req.to.strip(), "body": text[:1000], "direction": "out", "phone_key": key, "read": True,
           "booking_id": last.get("booking_id"), "customer_name": last.get("customer_name"),
           "sent_by": admin, "received_at": _now_iso()}
    await _db.inbound_sms.insert_one(dict(doc))
    return {"sent": True, "message": doc}
