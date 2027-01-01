"""Send trip sheets (no prices) to drivers, plus pickup reminder nudges (night before, 1 h, 15 min)."""
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from phone_utils import Phone

NASSAU = ZoneInfo("America/Nassau")
ACTIVE = ["confirmed", "driver_assigned", "en_route"]
_MONEY = [re.compile(r"(?:US\$|BS\$|B\$|\$)\s?\d[\d,]*(?:\.\d{1,2})?(?:\s?(?:/\s?\w+|per\s\w+))?", re.I),
          re.compile(r"\b\d[\d,]*(?:\.\d{1,2})?\s?(?:USD|BSD|dollars?)\b", re.I)]


def no_money(text) -> str:
    """Strip any dollar amounts from text a driver will see."""
    s = str(text or "")
    for rx in _MONEY:
        s = rx.sub("", s)
    s = re.sub(r"\(\s*\)|\[\s*\]", "", s)
    return re.sub(r"[ \t]{2,}", " ", s).replace(" ,", ",").strip()
_db = None
_require_admin = None
_now_iso = None
router = APIRouter()
log = logging.getLogger("rox.driver")


def configure(*, db, require_admin, now_iso):
    global _db, _require_admin, _now_iso  # noqa: PLW0603
    _db, _require_admin, _now_iso = db, require_admin, now_iso


async def _admin_dep(request: Request, authorization: Optional[str] = Header(None),
                     x_csrf_token: Optional[str] = Header(None, alias="X-CSRF-Token")):
    return await _require_admin(request, authorization, x_csrf_token)


def _when(b: dict) -> Optional[datetime]:
    try:
        t = datetime.fromisoformat(str(b.get("booking_date") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return t.replace(tzinfo=NASSAU) if t.tzinfo is None else t


def maps_link(place: Optional[str]) -> str:
    from urllib.parse import quote_plus  # noqa: PLC0415
    return f"https://maps.google.com/?q={quote_plus(str(place))}" if place else ""


def _fmt_hm(v) -> str:
    try:
        return datetime.strptime(str(v)[:5], "%H:%M").strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return str(v or "")


def driver_details(b: dict) -> list:
    """Everything a driver needs for the job, as [label, value] rows. Never includes prices or payment info."""
    t = _when(b)
    rows = [
        ("Booking", f"#{b['id']}"),
        ("Trip", b.get("item_name")),
        ("Pickup time", t.astimezone(NASSAU).strftime("%a %b %d, %I:%M %p") if t else b.get("booking_date")),
        ("Pickup", b.get("pickup_location")),
        ("Stops", " → ".join(b.get("stops") or [])),
        ("Drop-off", b.get("dropoff_location")),
        ("Drop-off time", _fmt_hm(b["dropoff_time"]) if b.get("dropoff_time") else ""),
        ("Guest", b.get("customer_name")),
        ("Guest phone", b.get("customer_phone")),
        ("Passengers", b.get("passengers") or b.get("pax")),
        ("Adults / kids / toddlers", " / ".join(str(b.get(k) or 0) for k in ("adults", "kids", "toddlers"))
         if any(b.get(k) for k in ("kids", "toddlers")) else ""),
        ("Extra bags", b.get("extra_luggage")),
        ("Baby / car seats", b.get("car_seats") or b.get("baby_seats")),
        ("Flight", b.get("flight_number")),
        ("Add-on", b.get("taxi_addon_label") if b.get("taxi_addon_selected") else ""),
        ("Snacks & water", "Give guest complimentary snacks + water" if b.get("airport_perks") else ""),
        ("Drinks stop", "15 min free stop at a liquor/grocery store (extra time is handled by the office)" if b.get("drinks_stop") else ""),
        ("Allergies", b.get("allergies")),
        ("Special requests", b.get("special_requests")),
        ("Notes", b.get("notes")),
    ]
    if b.get("round_trip"):
        rd = str(b.get("return_date") or "").split("T")[0]
        rows += [
            ("Return pickup time", " ".join(x for x in (rd, _fmt_hm(b.get("return_time")) if b.get("return_time") else "") if x) or "time TBC"),
            ("Return pickup", b.get("return_pickup_location") or b.get("dropoff_location")),
            ("Return drop-off", b.get("return_dropoff_location") or b.get("pickup_location")),
        ]
    return [[k, no_money(v)] for k, v in rows if v not in (None, "", 0, "0") and no_money(v)]


def trip_sheet(b: dict, header: str) -> str:
    t = _when(b)
    when = t.astimezone(NASSAU).strftime("%a %b %d, %I:%M %p") if t else str(b.get("booking_date") or "")
    route = " -> ".join(p for p in [b.get("pickup_location"), *(b.get("stops") or []), b.get("dropoff_location")] if p)
    extras = [f"{b.get('passengers') or 1} pax"]
    if b.get("extra_luggage"):
        extras.append(f"{b['extra_luggage']} extra bags")
    if b.get("car_seats") or b.get("baby_seats"):
        extras.append(f"{b.get('car_seats') or b.get('baby_seats')} baby seat(s)")
    lines = [header, f"#{b['id']} {b.get('item_name') or ''}", f"Pickup: {when}"]
    if b.get("admin_saturday"):
        lines.insert(1, "** SATURDAY - ADMIN BOOKED (special trip) **")
    if b.get("admin_blackout"):
        lines.insert(1, "** HOLIDAY/BLACKOUT DAY - ADMIN APPROVED **")
    if b.get("dropoff_time"):
        try:
            drop = datetime.strptime(b["dropoff_time"], "%H:%M").strftime("%I:%M %p").lstrip("0")
        except ValueError:
            drop = b["dropoff_time"]
        lines.append(f"Drop-off time: {drop}")
    if route:
        lines.append(f"Route: {route}")
    if b.get("pickup_location"):
        lines.append(f"Pickup map: {maps_link(b['pickup_location'])}")
    lines.append(f"Guest: {b.get('customer_name') or ''} {b.get('customer_phone') or ''}".strip())
    lines.append(" · ".join(extras))
    if b.get("flight_number"):
        lines.append(f"Flight: {b['flight_number']}")
    if b.get("taxi_addon_selected") and b.get("taxi_addon_label"):
        lines.append(f"Add-on: {b['taxi_addon_label']}")
    if b.get("airport_perks"):
        lines.append("Give guest complimentary snacks + water")
    if b.get("round_trip"):
        from notifications import return_leg_line  # noqa: PLC0415
        lines.append(f"** {return_leg_line(b).upper()} **")
        rp = b.get("return_pickup_location") or b.get("dropoff_location")
        if rp:
            lines.append(f"Return pickup map: {maps_link(rp)}")
    if b.get("drinks_stop"):
        lines.append("** DRINKS STOP: 15 min free at a liquor/grocery store (extra time handled by the office) **")
    if b.get("allergies"):
        lines.append(f"Allergies: {str(b['allergies'])[:120]}")
    if b.get("special_requests"):
        lines.append(f"Requests: {str(b['special_requests'])[:160]}")
    if b.get("notes"):
        lines.append(f"Notes: {str(b['notes'])[:160]}")
    from driver_link import driver_link_url, jobs_link_url  # noqa: PLC0415
    lines.append(f"Trip page (status, arrival, chat): {driver_link_url(b['id'])}")
    if b.get("driver_phone"):
        lines.append(f"All your trips today & tomorrow: {jobs_link_url(b['driver_phone'])}")
    return "\n".join(lines)


async def _deliver(b: dict, body: str) -> dict:
    from notifications import send_driver_message, notify_owner_activity  # noqa: PLC0415
    if b.get("driver_phone"):
        r = await asyncio.to_thread(send_driver_message, b["driver_phone"], no_money(body)[:900])
        return {"to": "driver", "sent": bool(r.get("sent")), "error": r.get("error"),
                "whatsapp": bool((r.get("whatsapp") or {}).get("sent"))}
    r = await asyncio.to_thread(notify_owner_activity, "driver_dispatch", no_money(body)[:900])
    return {"to": "admin", "sent": True, "detail": r}


class SendToDriver(BaseModel):
    driver_name: Optional[str] = Field(None, max_length=64)
    driver_phone: Optional[Phone] = Field(None, max_length=32)


@router.get("/admin/drivers")
async def admin_drivers(_admin=Depends(_admin_dep)):
    from driver_link import jobs_link_url  # noqa: PLC0415
    cfg = await _db.site_config.find_one({"_id": "main"}, {"backup_drivers": 1}) or {}
    return [{"name": d.get("name"), "phone": d.get("phone"), "jobs_link": jobs_link_url(d["phone"])}
            for d in (cfg.get("backup_drivers") or []) if d.get("phone")]


@router.get("/admin/whatsapp-driver-jobs")
async def admin_whatsapp_driver_jobs(day: str = "today", _admin=Depends(_admin_dep)):
    """Assigned trips for today/tomorrow grouped by driver, each with a ready WhatsApp trip sheet (no prices)."""
    from driver_link import jobs_link_url, phone_digits  # noqa: PLC0415
    from notifications import wa_link  # noqa: PLC0415
    from server import _return_pickup_dt  # noqa: PLC0415
    target = datetime.now(timezone.utc).astimezone(NASSAU).date() + timedelta(days=1 if day == "tomorrow" else 0)
    drivers: dict = {}
    q = {"status": {"$in": ACTIVE + ["arrived"]}, "driver_phone": {"$nin": [None, ""]}}
    async for b in _db.bookings.find(q, {"_id": 0}):
        legs = []
        t = _when(b)
        if t and t.astimezone(NASSAU).date() == target:
            legs.append(("outbound", t, b.get("pickup_location"), b.get("dropoff_location")))
        rt = _return_pickup_dt(b) if b.get("round_trip") else None
        if rt and rt.astimezone(NASSAU).date() == target:
            legs.append(("return", rt, b.get("return_pickup_location") or b.get("dropoff_location"),
                         b.get("return_dropoff_location") or b.get("pickup_location")))
        key = phone_digits(b["driver_phone"])[-10:]
        for leg, at, frm, to in legs:
            d = drivers.setdefault(key, {"driver_name": b.get("driver_name") or "Driver", "phone": b["driver_phone"], "trips": []})
            head = "ROX TRIP · RETURN PICKUP" if leg == "return" else "ROX TRIP"
            d["trips"].append({"id": b["id"], "leg": leg, "at": at.isoformat(), "time": at.astimezone(NASSAU).strftime("%-I:%M %p"),
                              "from": frm, "to": to, "customer_name": b.get("customer_name"),
                              "accepted": bool(b.get("driver_accepted_at")),
                              "sent_at": (b.get("driver_wa_sent") or {}).get(f"{target.isoformat()}:{leg}"),
                              "wa_url": wa_link(b["driver_phone"], no_money(trip_sheet(b, head))[:1500])})
    out = []
    for d in drivers.values():
        d["trips"].sort(key=lambda x: x["at"])
        lines = [f"ROX · Your trips {('tomorrow' if day == 'tomorrow' else 'today')} ({target.strftime('%a %b %-d')}):"]
        lines += [f"• {x['time']} #{x['id']}{' RETURN' if x['leg'] == 'return' else ''}: {x['from'] or ''} -> {x['to'] or ''} ({x['customer_name'] or 'guest'})" for x in d["trips"]]
        lines.append(f"Full details & accept each trip: {jobs_link_url(d['phone'])}")
        d["all_wa_url"] = wa_link(d["phone"], no_money("\n".join(lines))[:1500])
        out.append(d)
    out.sort(key=lambda d: d["trips"][0]["at"])
    return {"day": target.isoformat(), "label": "tomorrow" if day == "tomorrow" else "today", "drivers": out}


class DriverWaSent(BaseModel):
    leg: str = Field("outbound", pattern="^(outbound|return)$")
    day: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.post("/admin/whatsapp-driver-jobs/{booking_id}/sent")
async def admin_whatsapp_driver_sent(booking_id: str, body: DriverWaSent, _admin=Depends(_admin_dep)):
    at = _now_iso()
    res = await _db.bookings.update_one({"id": booking_id.strip().upper()},
                                        {"$set": {f"driver_wa_sent.{body.day}:{body.leg}": at, "driver_sent_at": at}})
    if not res.matched_count:
        raise HTTPException(404, "Booking not found")
    return {"ok": True, "sent_at": at}


@router.get("/admin/driver-jobs-link")
async def admin_driver_jobs_link(phone: str, _admin=Depends(_admin_dep)):
    from driver_link import jobs_link_url, phone_digits  # noqa: PLC0415
    if len(phone_digits(phone)) < 7:
        raise HTTPException(422, "Enter the driver's phone number first")
    return {"link": jobs_link_url(phone)}


@router.get("/driver-jobs")
async def driver_jobs(p: str = "", k: str = ""):
    """Signed per-driver list of assigned trips for today and tomorrow (Nassau time). No prices."""
    from driver_link import driver_link_url, jobs_key_ok, phone_digits  # noqa: PLC0415
    from server import _return_pickup_dt  # noqa: PLC0415
    if not jobs_key_ok(p, k):
        raise HTTPException(401, "Invalid or expired driver link")
    me = phone_digits(p)
    today = datetime.now(timezone.utc).astimezone(NASSAU).date()
    days = {today, today + timedelta(days=1)}
    day_re = "|".join(d.isoformat() for d in days)
    trips, name = [], ""
    q = {"status": {"$in": ACTIVE + ["arrived"]}, "driver_phone": {"$nin": [None, ""]},
         "$or": [{"booking_date": {"$regex": f"^({day_re})"}}, {"round_trip": True, "return_date": {"$regex": f"^({day_re})"}}]}
    async for b in _db.bookings.find(q, {"_id": 0}):
        if phone_digits(b.get("driver_phone"))[-10:] != me[-10:]:
            continue
        name = name or b.get("driver_name") or ""
        base = {"id": b["id"], "item_name": no_money(b.get("item_name")), "status": b.get("status"),
                "customer_name": b.get("customer_name"), "customer_phone": b.get("customer_phone"),
                "passengers": b.get("passengers") or 1, "flight_number": b.get("flight_number"),
                "trip_link": driver_link_url(b["id"]), "details": driver_details(b),
                "accepted_at": b.get("driver_accepted_at")}
        t = _when(b)
        if t and t.astimezone(NASSAU).date() in days:
            trips.append({**base, "leg": "outbound", "at": t.isoformat(),
                          "from": b.get("pickup_location"), "to": b.get("dropoff_location"),
                          "map": maps_link(b.get("pickup_location"))})
        rt = _return_pickup_dt(b) if b.get("round_trip") else None
        if rt and rt.astimezone(NASSAU).date() in days:
            rp = b.get("return_pickup_location") or b.get("dropoff_location")
            trips.append({**base, "leg": "return", "at": rt.isoformat(), "from": rp,
                          "to": b.get("return_dropoff_location") or b.get("pickup_location"), "map": maps_link(rp)})
    trips.sort(key=lambda x: x["at"])
    return {"driver_name": name, "today": today.isoformat(), "trips": trips}


class AcceptBody(BaseModel):
    p: str = Field(max_length=32)
    k: str = Field(max_length=64)
    booking_id: str = Field(max_length=32)


@router.post("/driver-jobs/accept")
async def driver_accept_trip(body: AcceptBody):
    from driver_link import jobs_key_ok, phone_digits  # noqa: PLC0415
    from notifications import notify_owner_activity  # noqa: PLC0415
    if not jobs_key_ok(body.p, body.k):
        raise HTTPException(401, "Invalid or expired driver link")
    b = await _db.bookings.find_one({"id": body.booking_id.upper()}, {"_id": 0})
    if not b or phone_digits(b.get("driver_phone"))[-10:] != phone_digits(body.p)[-10:]:
        raise HTTPException(404, "This trip isn't assigned to you")
    if b.get("status") not in ACTIVE + ["arrived"]:
        raise HTTPException(409, "This trip is no longer active")
    if b.get("driver_accepted_at"):
        return {"accepted_at": b["driver_accepted_at"]}
    at = _now_iso()
    await _db.bookings.update_one({"id": b["id"]}, {"$set": {"driver_accepted_at": at, "updated_at": at}})
    t = _when(b)
    when = t.astimezone(NASSAU).strftime("%a %b %d, %I:%M %p") if t else ""
    await asyncio.to_thread(notify_owner_activity, "driver_accepted",
                            f"✅ {b.get('driver_name') or 'Driver'} accepted #{b['id']} · {when} · {b.get('pickup_location') or ''}")
    return {"accepted_at": at}


@router.post("/admin/bookings/{booking_id}/send-to-driver")
async def send_to_driver(booking_id: str, req: SendToDriver, admin=Depends(_admin_dep)):
    b = await _db.bookings.find_one({"id": booking_id.upper()}, {"_id": 0})
    if not b:
        raise HTTPException(404, "Booking not found")
    upd = {"driver_sent_at": _now_iso(), "updated_at": _now_iso()}
    if req.driver_phone and req.driver_phone.strip():
        upd.update({"driver_phone": req.driver_phone.strip(), "driver_name": (req.driver_name or "").strip() or "Driver",
                    "assigned_driver": (req.driver_name or "").strip() or "Driver", "driver_nudges": []})
        from driver_link import phone_digits  # noqa: PLC0415
        if phone_digits(b.get("driver_phone"))[-10:] != phone_digits(req.driver_phone)[-10:]:
            upd["driver_accepted_at"] = None
        if b.get("status") == "confirmed":
            upd["status"] = "driver_assigned"
    b.update(upd)
    sheet = trip_sheet(b, "ROX TRIP" if b.get("driver_phone") else "ROX TRIP (no driver picked)")
    from notifications import texts_enabled, wa_link  # noqa: PLC0415
    if b.get("driver_phone") and not texts_enabled():
        res = {"to": "driver", "sent": False, "mode": "whatsapp", "wa_url": wa_link(b["driver_phone"], no_money(sheet)[:1500])}
        await _db.bookings.update_one({"id": b["id"]}, {"$set": upd, "$push": {"driver_dispatch_log": {"at": _now_iso(), "by": admin, "to": "driver", "via": "whatsapp_phone"}}})
        return res
    res = await _deliver(b, sheet)
    await _db.bookings.update_one({"id": b["id"]}, {"$set": upd, "$push": {"driver_dispatch_log": {"at": _now_iso(), "by": admin, **res}}})
    return res


async def run_driver_nudges() -> int:
    now = datetime.now(timezone.utc)
    today = now.astimezone(NASSAU).date()
    days = "|".join(d.isoformat() for d in (today, today + timedelta(days=1)))
    sent = 0
    async for b in _db.bookings.find({"status": {"$in": ACTIVE + ["pending"]}, "service_type": {"$ne": "rental"},
                                      "source": {"$ne": "payment_request"},
                                      "booking_date": {"$regex": f"^({days})"}}, {"_id": 0}):
        t = _when(b)
        if not t or now >= t:
            continue
        done = set(b.get("driver_nudges") or [])
        night = datetime.combine(t.astimezone(NASSAU).date() - timedelta(days=1), datetime.min.time(), NASSAU).replace(hour=20)
        plan = [("night", night, "TOMORROW'S PICKUP"), ("1h", t - timedelta(hours=1), "PICKUP IN 1 HOUR"),
                ("15m", t - timedelta(minutes=15), "PICKUP IN 15 MIN")]
        for key, due, head in plan:
            if key in done or now < due or (key == "night" and now >= t - timedelta(hours=1)) or (key == "1h" and now >= t - timedelta(minutes=15)):
                continue
            await _deliver(b, trip_sheet(b, f"REMINDER: {head}" if b.get("driver_phone") else f"NO DRIVER ASSIGNED — {head}"))
            await _db.bookings.update_one({"id": b["id"]}, {"$addToSet": {"driver_nudges": key}})
            sent += 1
            break
    sent += await _run_return_nudges(now)
    return sent


def return_sheet(b: dict, head: str, when: datetime) -> str:
    rp = b.get("return_pickup_location") or b.get("dropoff_location") or "—"
    rd = b.get("return_dropoff_location") or b.get("pickup_location") or "—"
    lines = [f"REMINDER: {head}", f"#{b['id']} {b.get('item_name') or ''}",
             f"Return pickup: {when.astimezone(NASSAU).strftime('%a %b %d, %I:%M %p')}",
             f"Pick up at: {rp}", f"Map: {maps_link(rp)}", f"Take to: {rd}",
             f"Guest: {b.get('customer_name') or ''} {b.get('customer_phone') or ''}".strip(),
             f"{b.get('return_passengers') or b.get('passengers') or 1} pax"
             + (f" · {b.get('return_luggage') if b.get('return_luggage') is not None else b.get('extra_luggage')} extra bags"
                if (b.get('return_luggage') if b.get('return_luggage') is not None else b.get('extra_luggage')) else "")]
    if b.get("return_stops"):
        lines.insert(5, f"Stops: {' -> '.join(b['return_stops'])}")
    for label, key in (("Baby seats", "car_seats"), ("Allergies", "allergies"), ("Requests", "special_requests"), ("Notes", "notes")):
        if b.get(key):
            lines.append(f"{label}: {str(b[key])[:160]}")
    from driver_link import driver_link_url  # noqa: PLC0415
    lines.append(f"Trip page: {driver_link_url(b['id'])}")
    return "\n".join(lines)


async def _run_return_nudges(now: datetime) -> int:
    """Round trips: remind the assigned driver of the return pickup (with map link) the night before and 1 h before.
    The 30-min return text is sent by the main reminder loop."""
    from server import _return_pickup_dt  # noqa: PLC0415
    sent = 0
    async for b in _db.bookings.find({"round_trip": True, "return_time": {"$nin": [None, ""]},
                                      "status": {"$in": ACTIVE + ["arrived", "pending", "picked_up"]}}, {"_id": 0}):
        t = _return_pickup_dt(b)
        if not t or now >= t or t - now > timedelta(hours=30):
            continue
        done = set(b.get("driver_nudges") or [])
        night = datetime.combine(t.astimezone(NASSAU).date() - timedelta(days=1), datetime.min.time(), NASSAU).replace(hour=20)
        plan = [("ret_night", night, t - timedelta(hours=1), "TOMORROW'S RETURN PICKUP"),
                ("ret_1h", t - timedelta(hours=1), t - timedelta(minutes=30), "RETURN PICKUP IN 1 HOUR")]
        for key, due, until, head in plan:
            if key in done or now < due or now >= until:
                continue
            await _deliver(b, return_sheet(b, head if b.get("driver_phone") else f"NO DRIVER ASSIGNED — {head}", t))
            await _db.bookings.update_one({"id": b["id"]}, {"$addToSet": {"driver_nudges": key}})
            sent += 1
            break
    return sent


async def driver_nudge_loop() -> None:
    await asyncio.sleep(30)
    while True:
        try:
            await run_driver_nudges()
        except Exception as e:  # noqa: BLE001
            log.warning("driver nudge tick err: %s", e)
        await asyncio.sleep(60)
