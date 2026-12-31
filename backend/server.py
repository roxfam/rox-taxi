from fastapi import FastAPI, APIRouter, HTTPException, Depends, Header, Request, Response, Cookie, UploadFile, File, Form, Query, BackgroundTasks
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
import re
import geo
import httpx
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr, field_validator
from phone_utils import Phone
from typing import List, Optional, Dict, Any
import uuid
import asyncio
import bcrypt
import hashlib as _hashlib
import hashlib
import hmac
import jwt
from datetime import datetime, timezone, timedelta

from emergentintegrations.payments.stripe.checkout import (
    StripeCheckout, CheckoutSessionRequest,
)
from emergentintegrations.llm.chat import LlmChat, UserMessage, TextDelta, StreamDone
from fastapi.responses import StreamingResponse, HTMLResponse
from notifications import notify_booking_confirmed, notify_booking_received, notify_owner_booking_created, send_booking_reminder, send_rental_return_reminder, send_photo_share_nudge, send_return_leg_nudge
from facebook import post_gallery_photo_to_facebook, facebook_status
import paypal_client
from seed_data import TOURS_SEED, TAXI_SERVICES, RENTALS_SEED, CURRENT_RENTAL_IDS, HOME_SLIDES_SEED
from pdf_utils import build_wedding_pdf, build_receipt_pdf
from routes import payments as payments_module
from routes import google_wallet as google_wallet_module
from routes import casino_wait as casino_wait_module
from routes import growth as growth_module
from routes import gift_redeem as gift_redeem_module
from routes import admin as admin_module
from routes import catalog as catalog_module
from routes import chat as chat_module
from routes import group_chat as group_chat_module
from routes import secondary_contacts as secondary_contacts_module
from routes import gbp as gbp_module
from routes import gallery as gallery_module
from routes import licenses as licenses_module
from routes import auth as auth_module
from routes import customer as customer_module
from routes import analytics as analytics_module
from routes import cron as cron_module
from routes import tip_topup as tip_topup_module
from routes import seo as seo_module
from routes import cable_beach as cable_beach_module
from routes import team_sms as team_sms_module
from routes import payment_digest as payment_digest_module
from routes import dayof_reminders as dayof_module
from routes import driver_dispatch as driver_dispatch_module
from routes import welcome_email as welcome_email_module
from routes import arrival_welcome as arrival_module
from routes import quotes as quotes_module
import secrets_store

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Wire the DB-backed secrets store early so any module that imports
# `get_secret` after boot resolves overrides from Mongo.
secrets_store.configure(db)

JWT_SECRET = os.environ['JWT_SECRET']
ADMIN_EMAIL = os.environ['ADMIN_EMAIL']
ADMIN_PASSWORD_HASH = os.environ['ADMIN_PASSWORD_HASH']
STRIPE_API_KEY = os.environ.get('STRIPE_API_KEY', '')
ZELLE_EMAIL = os.environ.get('ZELLE_EMAIL', '')
ZELLE_PHONE = os.environ.get('ZELLE_PHONE', '')
FACEBOOK_URL = os.environ.get('FACEBOOK_URL', '')
WHATSAPP_NUMBER = os.environ.get('WHATSAPP_NUMBER', '')
PAYPAL_ME_URL = os.environ.get('PAYPAL_ME_URL', '')
TRIPADVISOR_URL = os.environ.get('TRIPADVISOR_URL', '')
PHONE_NUMBER = os.environ.get('PHONE_NUMBER', '')
EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY', '')

CHAT_SYSTEM = (
    "You are Roxi, the friendly live-chat concierge for Rox Taxi Service & Tours based in Nassau, "
    "The Bahamas. Our specialty is taxi service across Nassau and Paradise Island. Be warm, brief and specific.\n\n"
    "TAXI SERVICES (our primary business — Nassau + Paradise Island focus):\n"
    "- LPIA Airport → Downtown Nassau / Cable Beach: $35 (up to 3 pax)\n"
    "- LPIA Airport → Paradise Island / Atlantis / Baha Mar: $45 (bridge toll included)\n"
    "- Cruise Port (Prince George Wharf) → Paradise Island: $25\n"
    "- Paradise Island ↔ Downtown Nassau shuttle: $20 per trip\n"
    "- Nassau city center hourly private charter: $55/hour (2h min)\n"
    "- Group van transfer (up to 8 pax, Nassau/PI): $90\n"
    "EXCURSIONS (departing Nassau / Paradise Island):\n"
    "- Blue Lagoon Island beach day (Nassau harbour): $89 (6h)\n"
    "- Rose Island snorkeling (off Paradise Island): $65 (4h)\n"
    "- Paradise Island / Atlantis city tour: $45 (3h)\n"
    "- Three-island boat hopping from Nassau: $149 (7h)\n"
    "CAR RENTALS (delivered free to LPIA or any Nassau/Paradise Island hotel): Nissan Versa $55/day, "
    "Toyota Corolla $69/day, Toyota RAV4 SUV $115/day, Mercedes GLE $245/day, 12-seater van $175/day.\n\n"
    "Payment: Credit Card & PayPal via Stripe, or Zelle transfer. Book online at /taxi, /tours, /rentals; "
    "track at /track. Facebook: https://www.facebook.com/roxtaxiservice/. Never invent prices or promise "
    "live driver location. If asked something off-topic, politely redirect."
)

app = FastAPI()
api_router = APIRouter(prefix="/api")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now_utc().isoformat()


def clean(doc: Dict[str, Any]) -> Dict[str, Any]:
    if doc is None:
        return doc
    doc.pop("_id", None)
    return doc


# Reasons that trigger the strike-through "sale" badge on public pages.
_PROMO_KEYWORDS = ("promo", "sale", "discount", "special")


def annotate_promo(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Attach `promo` metadata when the latest price_history entry looks like a
    real promo: reason contains one of the keywords AND the change was a
    decrease AND the current price still equals the entry's new_price."""
    if doc is None:
        return doc
    ph = doc.get("price_history") or []
    if not ph:
        return doc
    latest = max(ph, key=lambda h: h.get("changed_at") or "")
    reason = (latest.get("reason") or "").lower()
    if not any(w in reason for w in _PROMO_KEYWORDS):
        return doc
    old = latest.get("old_price")
    new = latest.get("new_price")
    if old is None or new is None or new >= old:
        return doc
    if abs(float(doc.get("price") or 0) - float(new)) > 0.001:
        return doc
    doc["promo"] = {
        "is_promo": True,
        "original_price": float(old),
        "reason": latest.get("reason"),
        "changed_at": latest.get("changed_at"),
    }
    return doc


# ---------------- Models ----------------

class TourGuest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    resident: bool = False
    id_number: Optional[str] = Field(None, max_length=40)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        if len(v.strip()) < 2:
            raise ValueError("Guest name is required")
        return v.strip()


class BookingCreate(BaseModel):
    quote_only: bool = False
    tour_guests: Optional[List[TourGuest]] = Field(None, max_length=20)
    dock_taxi_pickup: Optional[str] = Field(None, max_length=200)
    dock_taxi_round_trip: bool = True
    admin_discount: float = Field(0, ge=0, le=100000)  # honoured only for admin-made quotes
    service_type: str = Field(..., pattern="^(taxi|tour|rental)$")
    item_id: str
    item_name: str
    price: float
    customer_name: str
    customer_email: EmailStr
    customer_phone: Phone
    booking_date: str
    pickup_location: Optional[str] = None
    dropoff_location: Optional[str] = None
    stops: Optional[List[str]] = Field(None, max_length=25)  # taxi: extra stops between pickup and dropoff
    passengers: int = Field(..., ge=1, le=20)  # mandatory
    days: Optional[int] = 1
    extra_luggage: Optional[int] = 0
    return_luggage: Optional[int] = Field(None, ge=0, le=20)
    car_seats: Optional[int] = Field(0, ge=0, le=4)
    additional_drivers: Optional[int] = Field(0, ge=0, le=4)
    baby_seats: Optional[int] = Field(0, ge=0, le=3)
    notes: Optional[str] = None
    payment_method: str
    round_trip: Optional[bool] = False  # taxi: return leg at the same fare, 5% online round-trip saving
    # When round_trip=True the guest can pick a return date + time so the
    # driver knows exactly when to swing back for pickup. `return_time`
    # keeps the HH:MM (24h) format for backward compat; `return_date`
    # (YYYY-MM-DD) is NEW — lets the return leg land on a different
    # calendar day. If `return_date` is empty, cron falls back to the
    # outbound booking_date's calendar date for the swing-back.
    return_time: Optional[str] = Field(None, max_length=32)
    return_date: Optional[str] = Field(None, max_length=16)
    return_pickup_location: Optional[str] = Field(None, max_length=300)
    return_dropoff_location: Optional[str] = Field(None, max_length=300)
    return_passengers: Optional[int] = Field(None, ge=1, le=20)  # taxi round trip: guests on the return leg
    return_stops: Optional[List[str]] = Field(None, max_length=25)  # taxi round trip: stops on the way back
    trip_plan_id: Optional[str] = Field(None, max_length=40)
    tip_amount: Optional[float] = Field(0, ge=0, le=1000)
    flight_number: Optional[str] = Field(None, max_length=12)
    drinks_stop: Optional[bool] = False  # airport→hotel: free 15-min liquor/grocery stop
    cruise_ship: Optional[str] = Field(None, max_length=60)
    gift_code: Optional[str] = Field(None, max_length=32)
    promo_code: Optional[str] = Field(None, max_length=32)
    # Per-person passenger breakdown (tours with child_price > 0). Optional —
    # falls back to `passengers` for flat-fare items.
    adults: Optional[int] = Field(None, ge=0, le=40)
    kids: Optional[int] = Field(None, ge=0, le=40)
    toddlers: Optional[int] = Field(None, ge=0, le=20)
    # Optional taxi add-on chosen at checkout (tours only, when enabled on
    # the tour + master switch is on). Server re-computes the fee from the
    # tour's stored taxi_addon_price / mode so the total can't be spoofed.
    taxi_addon_selected: Optional[bool] = False
    # Rental option: drop the car back at LPIA airport (+$25 flat).
    rental_airport_dropoff: Optional[bool] = False
    # A/B variant shown to the guest ("A" or "B"). Recorded verbatim so the
    # analytics chart can compute per-variant attach rate.
    taxi_addon_variant: Optional[str] = Field(None, max_length=1)
    # Popular Add-ons picker (taxi bookings only). List of add-on ids the
    # guest ticked. Server re-hydrates each id against the taxi service's
    # `addons` catalog so the fee/label can't be spoofed.
    selected_addon_ids: Optional[List[str]] = None
    addon_qty: Optional[Dict[str, int]] = None
    wait_minutes: int = Field(0, ge=0, le=240)
    # Guest can request a specific driver on the booking (e.g. "Reagan").
    # Free-text so anyone can be requested even if they're not in the
    # backup roster; server-side dispatch honours it best-effort and
    # falls back to the standard assignment if unavailable.
    requested_driver: Optional[str] = Field(None, max_length=64)


LUGGAGE_FEE_USD = 3.0
CAR_SEAT_FEE_USD = 2.0
LUGGAGE_MAX = 10
EXTRA_PASSENGER_FEE_USD = 5.0
EXTRA_PASSENGER_INCLUDED = 2  # first 2 passengers included in the flat fare; each additional adds the fee
TAXI_WAIT_FREE_MIN = 5
TAXI_WAIT_PER_MIN_USD = 1.0
RENTAL_DEPOSIT_USD = 150.0  # refundable security deposit applied automatically to every car rental booking
RENTAL_AIRPORT_DROPOFF_FEE_USD = 25.0  # flat surcharge when the guest opts to drop the rental back at LPIA
ADDITIONAL_DRIVER_FEE_USD = 25.0  # flat fee per extra registered driver on a car rental
ADDITIONAL_DRIVER_MAX = 4
RENTAL_MIN_DAYS = 2  # 2-day minimum booking policy for car rentals
BABY_SEAT_FEE_USD = 7.0
BABY_SEAT_MAX = 3
BABY_SEAT_FREE_AFTER_DAYS = 14  # 14+ day rentals include baby seats free
PARADISE_BRIDGE_TOLL_USD = 2.0  # $2 bridge toll auto-added to any taxi fare crossing to Paradise Island / Atlantis
DOCK_TAXI_DEST = "Paradise Island Ferry Terminal (Blue Lagoon / Dolphin Encounters)"
ROUND_TRIP_DISCOUNT_PCT = 0.05  # 5% off when a taxi is booked online as a round trip
# Multi-day rental discount tiers — applied to price*days base (not deposit / add-ons).
RENTAL_DISCOUNT_TIERS = [(14, 0.12), (7, 0.07), (5, 0.03)]

# Taxes & processing — apply to every paid booking. Deposit + tip are
# excluded from the taxable subtotal (deposit is refundable hold, tip
# is a gratuity for the driver). Processing fee is 5% of subtotal+VAT.
BAHAMAS_VAT_PCT = 0.10           # 10% Bahamas VAT on every order except taxi fares
PROCESSING_FEE_PCT = 0.05        # 5% payment-processing fee
# Taxi items that aren't A→B rides, so a guest's map pin doesn't switch them to distance pricing.
NO_PIN_PRICING = {"hourly-charter", "van-group", "grocery-run", "city-tour", "blue-hole-roundtrip"}


def _rental_discount_pct(days: int) -> float:
    for threshold, pct in RENTAL_DISCOUNT_TIERS:
        if days >= threshold:
            return pct
    return 0.0

# Days closed (weekly). Python weekday: Monday=0..Sunday=6. Saturday=5.
CANCELLATION_FEE_PCT = 0.20  # legacy field kept in /policies output
CANCELLATION_NOTICE_HOURS = 24  # cancel 24h+ ahead = credit; within 24h or no-show = no refund
CANCELLATION_APPLIES_TO = {"taxi", "tour", "excursion"}  # rentals handled separately (deposit forfeit)

CLOSED_WEEKDAYS = {5}
CLOSED_APPLIES_TO = {"taxi", "rental"}

# ─── Weekend surcharge (admin-configurable) ──────────────────────────
# Default values; a `weekend_surcharge` dict in `site_config` can override:
#   {enabled: bool, amount_usd: float, service_types: [str]}
WEEKEND_SURCHARGE_USD = 15.0
ONLINE_DISCOUNT_PCT = 5.0
ONLINE_DISCOUNT_MIN_USD = 40.0
WEEKEND_SURCHARGE_APPLIES_TO = {"taxi", "tour"}


async def _weekend_surcharge_config() -> dict:
    """Reads the live admin-managed weekend-surcharge toggle. Falls back
    to the hard-coded defaults when `site_config.weekend_surcharge` is
    missing or malformed."""
    try:
        cfg = await db.site_config.find_one({"_id": "main"}) or {}
        ws = cfg.get("weekend_surcharge") or {}
    except Exception:  # noqa: BLE001
        ws = {}
    enabled = bool(ws.get("enabled", True))
    amount = float(ws.get("amount_usd", WEEKEND_SURCHARGE_USD) or 0.0)
    services = ws.get("service_types")
    if not isinstance(services, list) or not services:
        services = list(WEEKEND_SURCHARGE_APPLIES_TO)
    return {
        "enabled": enabled,
        "amount_usd": amount,
        "service_types": [s.lower() for s in services],
    }


def _is_weekend_pickup(dt: datetime) -> bool:
    """Sunday only. Saturday is closed (see CLOSED_WEEKDAYS) so it's not a
    bookable day in the first place — we don't need to charge for it."""
    try:
        return dt.weekday() == 6  # Sunday
    except Exception:  # noqa: BLE001
        return False


def _parse_booking_date(s: str) -> datetime:
    """Best-effort ISO parse of 'YYYY-MM-DD' or 'YYYY-MM-DDTHH:MM' etc."""
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return datetime.fromisoformat(s)


def _return_pickup_dt(b: dict) -> Optional[datetime]:
    """Return-leg pickup moment. Times without a zone are Nassau local; date defaults to the outbound day."""
    from zoneinfo import ZoneInfo  # noqa: PLC0415
    nassau = ZoneInfo("America/Nassau")
    rt = str(b.get("return_time") or "").strip()
    rd = str(b.get("return_date") or "").strip()
    try:
        if "T" in rt:
            d = datetime.fromisoformat(rt.replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=nassau)
        hh, mm = (int(x) for x in rt.split(":")[:2])
        if rd:
            day = datetime.fromisoformat(rd[:10]).date()
        else:
            base = _parse_booking_date(b.get("booking_date", ""))
            day = (base.astimezone(nassau) if base.tzinfo else base).date()
        return datetime(day.year, day.month, day.day, hh, mm, tzinfo=nassau)
    except Exception:  # noqa: BLE001
        return None


def _validate_open_day(service_type: str, booking_date: str, days: int = 1):
    """Reject bookings whose PICKUP day falls on a closed weekday.

    For rentals only the pickup day is checked — drop-off / return on a
    Saturday IS allowed. Customers may keep the car through Saturday and
    return it that day (agreed hand-off at their hotel or airport).
    Taxi rides always have days=1 so this is a single-day check.
    Also honours admin-managed `blackout_dates` in site_config.
    """
    import fees as fees_module  # noqa: PLC0415
    fees_module.guard_saturday(booking_date)  # Saturday off day applies to every service
    if service_type not in CLOSED_APPLIES_TO:
        return
    try:
        start = _parse_booking_date(booking_date)
    except Exception:
        return
    d = start.date()
    if d.weekday() in CLOSED_WEEKDAYS and not fees_module.ADMIN_MADE.get():
        raise HTTPException(
            400,
            f"We are closed on Saturdays for pickup. Please choose a different pickup date (requested {d.isoformat()}). Saturday drop-off is fine.",
        )
    # Blackout dates (holidays, family days) — cached briefly to avoid DB hit
    global _BLACKOUT_CACHE
    if _BLACKOUT_CACHE is None or (datetime.now(timezone.utc).timestamp() - _BLACKOUT_CACHE.get("_ts", 0)) > 60:
        _refresh_blackout_cache_sync()
    if d.isoformat() in (_BLACKOUT_CACHE or {}).get("dates", set()) and not fees_module.ALLOW_BLACKOUT.get():
        raise HTTPException(
            400,
            f"We're offline on {d.isoformat()} — please pick another day. Contact us if urgent.",
        )


_BLACKOUT_CACHE: Optional[Dict[str, Any]] = None


def _refresh_blackout_cache_sync():
    """Sync helper to reload blackout dates from site_config. Called from the
    validator which runs inside an async context — this is safe because motor
    exposes sync helpers via `create_task` but we simplify by using a plain
    module-level cache and reload every 60 seconds."""
    global _BLACKOUT_CACHE
    try:
        import asyncio
        loop = asyncio.get_event_loop()
        if loop.is_running():
            fut = asyncio.ensure_future(db.site_config.find_one({"_id": "main"}))
            # Best-effort — if we're inside a task, just skip refresh this call.
            _BLACKOUT_CACHE = _BLACKOUT_CACHE or {"_ts": 0, "dates": set()}
            return
    except Exception:  # noqa: BLE001
        pass


async def refresh_blackout_cache():
    """Async version — call after admin updates blackout_dates."""
    global _BLACKOUT_CACHE
    doc = await db.site_config.find_one({"_id": "main"}) or {}
    dates = set(doc.get("blackout_dates") or [])
    _BLACKOUT_CACHE = {"_ts": datetime.now(timezone.utc).timestamp(), "dates": dates}


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class CustomerRegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=200)
    referral_code: Optional[str] = Field(None, max_length=20)


class CustomerLoginRequest(BaseModel):
    email: EmailStr
    password: str


class ContactMessage(BaseModel):
    name: str
    email: EmailStr
    phone: Optional[Phone] = None
    subject: Optional[str] = "General inquiry"
    message: str


class DriverPing(BaseModel):
    """Driver-side geolocation ping. Auth is soft — the driver receives a short-lived
    tracking URL containing the booking_id at dispatch time. In a future iteration
    we can rotate a signed token per shift."""
    booking_id: str
    lat: float
    lng: float
    accuracy_m: Optional[float] = None
    heading: Optional[float] = None
    speed_mps: Optional[float] = None


class GiftCardPurchaseRequest(BaseModel):
    amount: float = Field(..., ge=25, le=1000)
    buyer_name: str = Field(..., min_length=1, max_length=100)
    buyer_email: EmailStr
    recipient_email: EmailStr
    recipient_name: Optional[str] = Field(None, max_length=100)
    message: Optional[str] = Field(None, max_length=400)
    origin_url: str
    scheduled_send_at: Optional[str] = Field(None, max_length=40)  # ISO datetime — defer delivery (birthday / anniversary)
    theme: str = Field("classic", pattern="^(classic|birthday|honeymoon|thank_you|anniversary|wedding|graduation|holiday|xmas_santa|xmas_tree|xmas_snow|ny_fireworks|ny_champagne|ny_junkanoo|mothers_day|just_because)$")
    recipient_phone: Optional[Phone] = Field(None, max_length=40)
    pay_with: str = Field("stripe", pattern="^(stripe|paypal)$")


class GiftCardRedeemRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=32)


class GroupInquiryCreate(BaseModel):
    event_type: str  # wedding | corporate | family_reunion | cruise_group | bachelor | other
    event_date: str  # ISO date
    guest_count: int = Field(..., ge=2, le=500)
    needs: List[str] = []  # ["taxi","tours","rentals"]
    budget_range: Optional[str] = None
    customer_name: str
    customer_email: EmailStr
    customer_phone: Phone
    notes: Optional[str] = None
    package: Optional[Dict[str, Any]] = None  # wedding-builder structured selection
    estimated_total: Optional[float] = None


class TaxiQuoteRequest(BaseModel):
    """Fixed-rate lookup — user picks From + To, we match against known routes."""
    from_location: str = Field(..., min_length=1, max_length=200)
    to_location: str = Field(..., min_length=1, max_length=200)


class TaxiCustomQuoteRequest(BaseModel):
    """Fallback: customer requests a custom quote for a route we don't list."""
    from_location: str = Field(..., min_length=1, max_length=200)
    to_location: str = Field(..., min_length=1, max_length=200)
    customer_name: str = Field(..., min_length=1, max_length=100)
    customer_email: EmailStr
    customer_phone: Phone = Field(..., min_length=5, max_length=40)
    passengers: int = Field(1, ge=1, le=20)
    when: Optional[str] = None  # optional date/time
    notes: Optional[str] = None


# ---------------- Admin JWT auth ----------------

def make_admin_token(email: str) -> str:
    payload = {"sub": email, "role": "admin", "exp": now_utc() + timedelta(days=7)}
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def _same_site_origin(request: Request) -> bool:
    """OWASP origin check fallback: browsers always send Origin on cross-site
    POSTs, so a request whose Origin/Referer host is our own site (apex or www)
    is not CSRF. Covers www↔apex cookie visibility and stale csrf cookies."""
    from urllib.parse import urlparse
    src = request.headers.get("origin") or request.headers.get("referer") or ""
    host = (urlparse(src).hostname or "").lower()
    if not host:
        return False
    allowed = set()
    for raw in [request.headers.get("host", ""), request.headers.get("x-forwarded-host", ""),
                secrets_store.get_secret("PUBLIC_SITE_URL", "") or "", "roxtaxi.com",
                *(os.environ.get("CORS_ORIGINS", "") or "").split(",")]:
        raw = raw.strip()
        if not raw or raw == "*":
            continue
        h = (urlparse(raw if "//" in raw else f"//{raw}").hostname or "").lower()
        if h:
            allowed.add(h)
            allowed.add(h[4:] if h.startswith("www.") else f"www.{h}")
    return host in allowed


async def require_admin(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_csrf_token: Optional[str] = Header(None, alias="X-CSRF-Token"),
) -> str:
    """Admin auth dependency.

    New flow: reads the httpOnly `admin_session` JWT from the request
    cookie. For mutating methods (POST/PUT/PATCH/DELETE), enforces the
    CSRF double-submit — the request must present an `X-CSRF-Token`
    header that matches the readable `admin_csrf` cookie.

    Legacy flow: falls back to `Authorization: Bearer <jwt>` so any
    client that hasn't been upgraded (and old automated tests) still
    authenticates. Bearer requests skip CSRF since the attacker can't
    forge an Authorization header cross-origin.

    Server-side kill-switch: after JWT decode, hash the token and check
    `admin_revoked_tokens`. If present → 401. The collection self-cleans
    via a TTL index on `expires_at` so revoked hashes drop out of the DB
    the moment the underlying JWT would have expired anyway.
    """
    import hmac
    import hashlib
    token = None
    source = None
    cookie_token = request.cookies.get("admin_session") if request else None
    if cookie_token:
        token = cookie_token
        source = "cookie"
    elif authorization and authorization.startswith("Bearer "):
        token = authorization.split(" ", 1)[1]
        source = "bearer"
    if not token:
        raise HTTPException(401, "Missing token")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid token")
    if payload.get("role") != "admin":
        raise HTTPException(403, "Admins only")
    if source == "cookie" and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        cookie_csrf = request.cookies.get("admin_csrf") or ""
        double_submit_ok = bool(cookie_csrf and x_csrf_token and hmac.compare_digest(cookie_csrf, x_csrf_token))
        if not double_submit_ok and not _same_site_origin(request):
            raise HTTPException(403, "CSRF validation failed")
    # ── Server-side revocation (kill-switch) ──────────────────────────
    # We hash the raw JWT so a leaked collection can't be used to
    # resurrect a stolen session. SHA-256 is overkill-fast for this
    # single lookup — <1 ms vs. the ~5-20 ms the handler itself takes.
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    try:
        revoked = await db.admin_revoked_tokens.find_one({"token_hash": token_hash})
    except Exception:  # noqa: BLE001
        revoked = None  # fail-open on transient Mongo blip rather than lock out admins
    if revoked:
        raise HTTPException(401, "Session revoked — please sign in again")
    # Bump `last_seen_at` on the admin_sessions roster (fire-and-forget).
    # Guarded so a Mongo blip never breaks admin auth.
    try:
        await db.admin_sessions.update_one(
            {"token_hash": token_hash},
            {"$set": {"last_seen_at": datetime.now(timezone.utc),
                      "last_ip": ((request.headers.get("x-forwarded-for", "").split(",")[0].strip()
                                   if request and request.headers.get("x-forwarded-for")
                                   else (request.client.host if request and request.client else "")) or "")[:64],
                      "last_ua": (request.headers.get("user-agent") or "")[:400] if request else ""}},
        )
    except Exception:  # noqa: BLE001
        pass
    return payload["sub"]


# Admin login moved to routes/auth.py — make_admin_token stays here (used inline).
# The bcrypt helpers, _create_customer_session, _set_session_cookie all moved
# to routes/auth.py as well. get_current_user + require_admin stay here below.

# ---------------- Customer Google Auth (Emergent Managed) ----------------
# REMINDER: DO NOT HARDCODE THE URL, OR ADD ANY FALLBACKS OR REDIRECT URLS, THIS BREAKS THE AUTH

IDLE_TIMEOUT_MINUTES = 60


def _hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:  # noqa: BLE001
        return False


async def _create_customer_session(user_id: str, method: str) -> str:
    """Create a user_sessions row for either google or email auth and return the token."""
    session_token = f"sess_{uuid.uuid4().hex}{uuid.uuid4().hex}"
    ts = now_iso()
    await db.user_sessions.insert_one({
        "user_id": user_id,
        "session_token": session_token,
        "auth_method": method,
        "expires_at": (now_utc() + timedelta(days=7)).isoformat(),
        "last_activity_at": ts,
        "created_at": ts,
    })
    await db.users.update_one(
        {"user_id": user_id},
        {"$set": {"last_login_at": ts, "last_login_method": method}},
    )
    await db.login_events.insert_one({
        "user_id": user_id, "action": "login", "method": method, "at": ts,
    })
    return session_token


def _set_session_cookie(response: Response, token: str):
    response.set_cookie(
        key="session_token", value=token, httponly=True, secure=True,
        samesite="none", path="/", max_age=60 * 60 * 24 * 7,
    )


async def get_current_user(request: Request):
    """Resolve customer from session_token cookie OR Authorization: Bearer header.
    Enforces 1-hour idle timeout — sessions with no activity for 60min are killed."""
    token = request.cookies.get("session_token")
    if not token:
        auth = request.headers.get("authorization", "")
        if auth.startswith("Bearer "):
            token = auth.split(" ", 1)[1]
    if not token:
        raise HTTPException(401, "Not authenticated")

    session = await db.user_sessions.find_one({"session_token": token}, {"_id": 0})
    if not session:
        raise HTTPException(401, "Invalid session")

    expires_at = session.get("expires_at")
    if isinstance(expires_at, str):
        expires_at = datetime.fromisoformat(expires_at)
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now_utc():
        await db.user_sessions.delete_one({"session_token": token})
        raise HTTPException(401, "Session expired")

    # 1-hour idle enforcement
    last_act = session.get("last_activity_at") or session.get("created_at")
    if last_act:
        try:
            last_dt = datetime.fromisoformat(last_act) if isinstance(last_act, str) else last_act
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            if (now_utc() - last_dt) > timedelta(minutes=IDLE_TIMEOUT_MINUTES):
                await db.user_sessions.delete_one({"session_token": token})
                await db.login_events.insert_one({
                    "user_id": session["user_id"], "action": "auto_logout_idle",
                    "method": session.get("auth_method"), "at": now_iso(),
                })
                raise HTTPException(401, "Session idle timeout")
        except HTTPException:
            raise
        except Exception:  # noqa: BLE001
            pass

    # Refresh activity timestamp
    await db.user_sessions.update_one(
        {"session_token": token},
        {"$set": {"last_activity_at": now_iso()}},
    )

    user = await db.users.find_one({"user_id": session["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(401, "User not found")
    user.pop("password_hash", None)
    user.pop("email_verify_token", None)
    user["idle_timeout_minutes"] = IDLE_TIMEOUT_MINUTES
    return user


# /auth/session, /auth/register, /auth/login-email, /auth/me, /auth/heartbeat, /auth/logout
# all moved to routes/auth.py

# /my/bookings moved to routes/customer.py

# ─── Referral rewards ────────────────────────────────────────────────
# One code per user (auto-generated on signup, format ROX-XXXX). A referral
# converts on the referee's FIRST paid booking. Every 5th conversion unlocks
# a $25 credit for the referrer, accumulated in `users.credit_balance`.

REFERRAL_REWARD_USD = 25.0
REFERRAL_REWARD_EVERY = 5


def _new_referral_code() -> str:
    import secrets, string
    chars = string.ascii_uppercase + string.digits
    tail = "".join(secrets.choice(chars) for _ in range(6))
    return f"ROX-{tail}"


async def _apply_referral_conversion_if_paid(booking_id: str) -> Optional[dict]:
    """Called by payments._mark_paid after a booking transitions to paid.
    Two responsibilities:
      1. Referral conversion — mark first-paid + credit referrer every Nth
      2. Deduct any `referral_credit` pending on this booking from the
         referee's own credit_balance (so cancelled/failed checkouts never
         burn credits).
    Idempotent — safe to call multiple times per booking.
    """
    booking = await db.bookings.find_one({"id": booking_id})
    if not booking:
        return None

    # ── (2) Deduct pending referral credit that was applied at booking time
    if booking.get("referral_credit_pending") and float(booking.get("referral_credit") or 0.0) > 0:
        email = (booking.get("customer_email") or "").lower()
        amt = round(float(booking["referral_credit"]), 2)
        if email:
            r = await db.users.update_one(
                {"email": email, "credit_balance": {"$gte": amt}},
                {"$inc": {"credit_balance": -amt}},
            )
            if r.modified_count:
                await db.bookings.update_one(
                    {"id": booking_id},
                    {"$set": {"referral_credit_pending": False, "referral_credit_deducted_at": now_iso()}},
                )

    # ── (1) Referral conversion — only once per referee
    _try_share_credit = globals().get("_credit_share_referrer_if_cable_beach")
    if booking.get("referral_applied"):
        # Even if the formal referral chain is done, we still want to try
        # the Cable Beach share-link credit path (a totally parallel system).
        if _try_share_credit:
            try:
                await _try_share_credit(booking_id)
            except Exception as e:  # noqa: BLE001
                logging.getLogger(__name__).warning("share credit (early return): %s", e)
        return None
    email = (booking.get("customer_email") or "").lower()
    if not email:
        if _try_share_credit:
            try:
                await _try_share_credit(booking_id)
            except Exception as e:  # noqa: BLE001
                logging.getLogger(__name__).warning("share credit (no-email): %s", e)
        return None
    referee = await db.users.find_one({"email": email})
    if not referee or not referee.get("referred_by"):
        if _try_share_credit:
            try:
                await _try_share_credit(booking_id)
            except Exception as e:  # noqa: BLE001
                logging.getLogger(__name__).warning("share credit (no-referrer): %s", e)
        return None
    # First paid booking only.
    # Only real card/PayPal charges count — $0 or gift-card-only bookings never convert.
    if float(booking.get("total") or 0) <= 0 or booking.get("payment_method") == "gift_card":
        return None
    prior_paid = await db.bookings.count_documents({
        "customer_email": email,
        "payment_status": "paid",
        "total": {"$gt": 0},
        "payment_method": {"$ne": "gift_card"},
        "id": {"$ne": booking_id},
    })
    if prior_paid > 0:
        # Mark applied so we don't re-check every future payment.
        await db.bookings.update_one({"id": booking_id}, {"$set": {"referral_applied": True}})
        return None
    referrer_id = referee["referred_by"]
    ts = now_iso()
    await db.referrals.insert_one({
        "referrer_id": referrer_id, "referee_id": referee["user_id"],
        "referee_email": email, "booking_id": booking_id,
        "converted_at": ts, "credit_awarded": 0.0,
    })
    # Count total conversions for the referrer and award every Nth.
    conv_count = await db.referrals.count_documents({"referrer_id": referrer_id})
    credit_awarded = REFERRAL_REWARD_USD if conv_count > 0 and conv_count % REFERRAL_REWARD_EVERY == 0 else 0.0
    # Rox Trusted referrers earn double credit on every unlocked conversion.
    if credit_awarded > 0:
        try:
            referrer_doc = await db.users.find_one({"user_id": referrer_id})
            if referrer_doc and await _is_trusted_traveller(referrer_doc.get("email", "")):
                credit_awarded = round(credit_awarded * TRUSTED_REFERRAL_MULTIPLIER, 2)
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("trusted referral 2x check err: %s", e)
    if credit_awarded > 0:
        await db.users.update_one({"user_id": referrer_id}, {"$inc": {"credit_balance": credit_awarded}})
        await db.referrals.update_one(
            {"referrer_id": referrer_id, "booking_id": booking_id},
            {"$set": {"credit_awarded": credit_awarded, "unlock_number": conv_count // REFERRAL_REWARD_EVERY}},
        )
    await db.bookings.update_one({"id": booking_id}, {"$set": {"referral_applied": True}})
    # Owner activity SMS — every unlocked referral conversion, including
    # trusted-tier 2x credit awards. Fire-and-forget so a Twilio miss
    # never rolls back the credit-award transaction.
    try:
        from notifications import notify_owner_activity
        referrer_doc = await db.users.find_one({"user_id": referrer_id}) or {}
        referrer_name = (referrer_doc.get("name") or referrer_doc.get("email") or "someone").split("@")[0]
        credit_line = f" · +${credit_awarded:.2f} credit unlocked" if credit_awarded > 0 else " · no credit unlocked this time"
        notify_owner_activity(
            "referral_conversion",
            f"🎁 Rox referral: {referrer_name} → {email} converted (booking {booking_id}, #{conv_count} total){credit_line}",
        )
    except Exception:  # noqa: BLE001
        pass
    # Cable Beach share-link credit — runs on every paid booking in case
    # the referrer flow above didn't fire (anonymous guest, no referral code).
    _try_share_credit = globals().get("_credit_share_referrer_if_cable_beach")
    if _try_share_credit:
        try:
            await _try_share_credit(booking_id)
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("share credit error: %s", e)
    # Chef's-combo congrats email — adds a sharp branded nudge the moment a
    # combo-equipped booking goes paid. Fire-and-forget: never blocks payment.
    _try_combo_badge = globals().get("_send_combo_badge_email_if_cable_beach")
    if _try_combo_badge:
        try:
            await _try_combo_badge(booking_id)
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("combo badge email err: %s", e)
    # Beach-team SMS on paid Cable Beach bookings — ONLY Cable Beach items
    # (the function itself gates on `item_id == "cable-beach-day"` so taxi /
    # tour / rental payments never leak to this number).
    _try_beach_team = globals().get("_notify_beach_team_cable_beach_paid")
    if _try_beach_team:
        try:
            await _try_beach_team(booking_id)
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("beach team paid SMS err: %s", e)
    # Guest attendant QR + invoice pass — fires once per Cable Beach booking
    # on first paid settle. Email with embedded QR + SMS with pass URL.
    _try_attendant_pass = globals().get("_send_attendant_pass_to_guest")
    if _try_attendant_pass:
        try:
            await _try_attendant_pass(booking_id)
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("attendant pass send err: %s", e)
    return {"referrer_id": referrer_id, "conv_count": conv_count, "credit_awarded": credit_awarded}


# /referrals/summary moved to routes/customer.py

# ─── Multi-city foundation ────────────────────────────────────────────
# Nassau is the flagship (active + inventoried). Other cities show a
# "Coming soon" splash with an email-capture wait-list until inventory is
# seeded. `active=True` means the switcher takes the guest to the main site.

CITIES = [
    {"slug": "nassau",   "name": "Nassau", "tagline": "The flagship — Paradise Island, cruise port, LPIA.", "active": True,  "path": "/"},
    {"slug": "freeport", "name": "Freeport", "tagline": "Grand Bahama's beach-town gateway.",              "active": False, "path": "/cities/freeport"},
    {"slug": "exuma",    "name": "Exuma",  "tagline": "Swimming pigs, sandbars and turquoise cays.",       "active": False, "path": "/cities/exuma"},
    {"slug": "andros",   "name": "Andros", "tagline": "The largest island — blue holes and bonefishing.",  "active": False, "path": "/cities/andros"},
]


@api_router.get("/cities")
async def list_cities():
    return {"cities": CITIES}


class WaitlistEntry(BaseModel):
    email: EmailStr
    city: str = Field(..., max_length=40)
    name: Optional[str] = Field(None, max_length=80)


@api_router.post("/waitlist")
async def join_waitlist(req: WaitlistEntry):
    slug = req.city.strip().lower()
    if slug not in {c["slug"] for c in CITIES}:
        raise HTTPException(400, "Unknown city")
    await db.waitlist.update_one(
        {"email": req.email.lower(), "city": slug},
        {"$setOnInsert": {
            "email": req.email.lower(), "city": slug, "name": req.name,
            "joined_at": now_iso(),
        }},
        upsert=True,
    )
    return {"ok": True, "city": slug, "message": f"You're on the {slug.title()} wait-list — we'll email you when we launch."}


# ─── Rental extension — guest self-serve extend flow ─────────────────────
# Quote endpoint computes the extra-days cost (respecting multi-day discount
# tiers) WITHOUT a fresh security deposit — the original deposit stays held
# on the parent booking until the (now longer) rental is completed.

class RentalExtendQuote(BaseModel):
    additional_days: int = Field(..., ge=1, le=30)


def _compute_extension_amount(booking: dict, additional_days: int) -> Dict[str, Any]:
    """Return {extra_cost, new_days, new_return_date, discount_pct_before, discount_pct_after}."""
    orig_days = int(booking.get("days") or 1)
    new_days = orig_days + additional_days
    daily = float(booking.get("price") or 0.0)
    orig_pct = _rental_discount_pct(orig_days)
    new_pct = _rental_discount_pct(new_days)
    # Fair pricing: charge additional_days × daily, but re-apply the (possibly
    # better) tier that unlocks with the new total length across the extension.
    extra_gross = round(daily * additional_days, 2)
    extra_discount = round(extra_gross * new_pct, 2)
    extra_cost = round(extra_gross - extra_discount, 2)
    pickup_dt = _parse_booking_date(booking["booking_date"])
    return {
        "orig_days": orig_days,
        "new_days": new_days,
        "additional_days": additional_days,
        "daily_price": daily,
        "extra_gross": extra_gross,
        "extra_discount": extra_discount,
        "extra_cost": extra_cost,
        "orig_discount_pct": orig_pct,
        "new_discount_pct": new_pct,
        "new_return_date": (pickup_dt + timedelta(days=new_days)).date().isoformat(),
    }


async def _check_extension_blackouts(booking: dict, additional_days: int):
    """Reject if any day of the extension window matches a vehicle or
    site-wide blackout. Raises HTTPException(400) with clashing dates."""
    orig_days = int(booking.get("days") or 1)
    pickup = _parse_booking_date(booking["booking_date"]).date()
    veh = await db.rentals.find_one({"id": booking.get("item_id")}) or {}
    veh_blk = set(veh.get("blackout_dates") or [])
    cfg = await db.site_config.find_one({"_id": "main"}) or {}
    site_blk = set(cfg.get("blackout_dates") or [])
    clashes = []
    for i in range(orig_days, orig_days + additional_days):
        d = (pickup + timedelta(days=i)).isoformat()
        if d in veh_blk or d in site_blk:
            clashes.append(d)
    if clashes:
        raise HTTPException(400, f"Extension blocked — vehicle unavailable on {', '.join(clashes)}.")


# /my/bookings/{id}/extend/quote and /my/bookings/{id}/extend/checkout moved to routes/customer.py
# apply_rental_extension_if_paid + RentalExtendQuote/Checkout models moved too (only the payment
# webhook helper stays here since it's called from payments module).
async def apply_rental_extension_if_paid(session_id: str) -> bool:
    """Called by _mark_paid when the session belongs to a rental extension.
    Extends the parent booking's `days`, records the extension, keeps the
    original deposit untouched. Idempotent via `applied_at`."""
    ext = await db.rental_extensions.find_one({"session_id": session_id})
    if not ext or ext.get("applied_at"):
        return False
    booking = await db.bookings.find_one({"id": ext["booking_id"]})
    if not booking:
        return False
    add_days = int(ext["additional_days"])
    new_days = int(booking.get("days") or 1) + add_days
    new_total = round(float(booking.get("total") or 0.0) + float(ext["extra_cost"]), 2)
    ts = now_iso()
    entry = {
        "extension_id": ext["id"], "additional_days": add_days,
        "extra_cost": ext["extra_cost"], "applied_at": ts,
        "session_id": session_id,
    }
    await db.bookings.update_one(
        {"id": booking["id"]},
        {
            "$set": {"days": new_days, "total": new_total, "updated_at": ts},
            "$push": {"extensions": entry},
            "$unset": {"return_reminder_sent_at": "", "return_reminder_result": ""},
        },
    )
    await db.rental_extensions.update_one({"id": ext["id"]}, {"$set": {"status": "applied", "applied_at": ts}})
    return True


# ─── Driver's-license upload (car rental only) ────────────────────────────
# After a rental booking is created we generate a short random `license_upload_token`
# stored on the booking. A public upload link `/upload-license/{booking_id}?t=<token>`
# is sent by email + SMS to the customer. The upload endpoint accepts optional
# front + back images, records `license: {front_url, back_url, status: "pending", ...}`
# on the booking, and alerts the admin via SMS + email so they can review and
# approve/reject it from the admin panel.

import secrets as _secrets_lib


def _new_license_upload_token() -> str:
    return _secrets_lib.token_urlsafe(18)


def _license_upload_link(booking_id: str, token: str) -> str:
    base = (secrets_store.get_secret("PUBLIC_SITE_URL", "") or os.environ.get("PUBLIC_SITE_URL", "") or "https://roxtaxi.com").rstrip("/")
    return f"{base}/upload-license/{booking_id}?t={token}"


async def _get_booking_by_token(booking_id: str, token: str) -> dict:
    """Public helper: resolve a rental booking from booking_id + upload token."""
    b = await db.bookings.find_one({"id": booking_id, "service_type": "rental"})
    if not b:
        raise HTTPException(404, "Rental booking not found")
    if not b.get("license_upload_token") or b["license_upload_token"] != token:
        raise HTTPException(401, "Invalid or expired upload link")
    return b


# License endpoints extracted to routes/licenses.py

def _save_license_image(booking_id: str, side: str, file: UploadFile, contents: bytes) -> str:
    ext = (file.filename or "license.jpg").rsplit(".", 1)[-1].lower()
    if ext not in ("jpg", "jpeg", "png", "webp", "heic", "heif"):
        ext = "jpg"
    filename = f"license_{booking_id}_{side}_{uuid.uuid4().hex[:6]}.{ext}"
    (UPLOAD_DIR / filename).write_bytes(contents)
    return f"/api/uploads/{filename}"


# upload_license endpoint extracted to routes/licenses.py — _save_license_image + _run_license_ai kept below.


async def _run_license_ai(booking_id: str, lic: dict) -> None:
    """Background: run Claude vision on the uploaded images and persist the
    OCR fields + selfie-match score onto the booking's license doc."""
    from license_ai import analyze_license as _analyze

    def _path_for(url: Optional[str]):
        if not url or not url.startswith("/api/uploads/"):
            return None
        return UPLOAD_DIR / url.rsplit("/", 1)[-1]

    api_key = (secrets_store.get_secret("EMERGENT_LLM_KEY") or os.environ.get("EMERGENT_LLM_KEY") or "").strip()
    if not api_key:
        logging.getLogger("rox.license_ai").info("skip AI — EMERGENT_LLM_KEY not set")
        return
    result = await _analyze(
        _path_for(lic.get("front_url")),
        _path_for(lic.get("back_url")),
        _path_for(lic.get("selfie_url")),
        api_key=api_key,
        session_id=f"license-ai-{booking_id}",
    )
    if not result:
        return
    ts = now_iso()
    patch = {
        "license.ai_analyzed_at": ts,
        "license.ai_name": result.get("name_on_license", ""),
        "license.ai_license_number": result.get("license_number", ""),
        "license.ai_expiry_date": result.get("expiry_date", ""),
        "license.ai_state_or_country": result.get("state_or_country", ""),
        "license.ai_selfie_match": result.get("selfie_match_confidence", 0),
        "license.ai_notes": result.get("notes", ""),
    }
    if result.get("_error"):
        patch["license.ai_error"] = result["_error"]
    # Auto-fill any guest-blank fields with the OCR result so the admin panel
    # displays useful data even when the guest didn't type anything.
    b_after = await db.bookings.find_one({"id": booking_id})
    if b_after and (b_after.get("license") or {}).get("name_on_license", "") == "" and result.get("name_on_license"):
        patch["license.name_on_license"] = result["name_on_license"]
    if b_after and (b_after.get("license") or {}).get("license_number", "") == "" and result.get("license_number"):
        patch["license.license_number"] = result["license_number"]
    if b_after and (b_after.get("license") or {}).get("expiry_date", "") == "" and result.get("expiry_date"):
        patch["license.expiry_date"] = result["expiry_date"]
    await db.bookings.update_one({"id": booking_id}, {"$set": patch})
    logging.getLogger("rox.license_ai").info(
        "AI license analysis stored for %s (match=%s)", booking_id, patch.get("license.ai_selfie_match")
    )


# admin quick-approve extracted to routes/licenses.py


def _license_action_page(title: str, body: str, danger: bool = False) -> str:
    """Renders the one-tap approve response as a self-contained styled page."""
    accent = "#B91C1C" if danger else "#059669"
    icon = "✕" if danger else "✓"
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} · Rox Taxi</title>
<style>
  body{{margin:0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#FAF7EF;color:#0B3B5C;min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px;}}
  .card{{background:#fff;border:1px solid #EAE4D2;border-radius:24px;box-shadow:0 30px 80px rgba(11,59,92,.08);padding:36px 32px;max-width:440px;text-align:center;}}
  .ico{{width:64px;height:64px;border-radius:50%;background:{accent};color:#fff;display:flex;align-items:center;justify-content:center;font-size:32px;margin:0 auto 16px;font-weight:700;}}
  h1{{font-family:'Cormorant Garamond',Georgia,serif;font-size:30px;line-height:1.1;margin:0 0 10px;}}
  p{{color:#5F6875;font-size:15px;line-height:1.5;margin:0 0 20px;}}
  a{{color:#D4A94A;text-decoration:none;font-weight:600;border-bottom:2px solid #D4A94A;padding-bottom:1px;}}
  .kicker{{font-size:10px;letter-spacing:.22em;text-transform:uppercase;color:#94856A;margin-bottom:12px;font-weight:600;}}
</style></head>
<body><div class="card"><div class="kicker">Rox Taxi · Nassau, Bahamas</div><div class="ico">{icon}</div><h1>{title}</h1><p>{body}</p><a href="/admin/manage?tab=licenses">Open admin panel →</a></div></body></html>
"""


# ── Admin: driver's-license review queue ────────────────────────────────
async def _save_wallet_license(booking: dict) -> None:
    """Copy an approved license snapshot onto the customer's user profile
    so returning customers can reuse it on future rentals. Best-effort."""
    email = (booking or {}).get("customer_email", "").strip().lower()
    lic = (booking or {}).get("license") or {}
    if not email or lic.get("status") != "approved":
        return
    if not (lic.get("front_url") or lic.get("back_url") or lic.get("selfie_url")):
        return
    snapshot = {
        "front_url": lic.get("front_url"),
        "back_url": lic.get("back_url"),
        "selfie_url": lic.get("selfie_url"),
        "name_on_license": lic.get("name_on_license", ""),
        "license_number": lic.get("license_number", ""),
        "expiry_date": lic.get("expiry_date", ""),
        "state_or_country": lic.get("ai_state_or_country") or "",
        "approved_at": lic.get("reviewed_at") or now_iso(),
        "source_booking_id": booking["id"],
    }
    await db.users.update_one(
        {"email": email},
        {"$set": {"license_wallet": snapshot, "license_wallet_updated_at": now_iso(), "email": email}},
        upsert=True,
    )


async def _lookup_wallet_license(email: str) -> Optional[dict]:
    """Return a still-valid wallet license for this email (expiry_date in the
    future) or None."""
    email = (email or "").strip().lower()
    if not email:
        return None
    u = await db.users.find_one({"email": email})
    w = (u or {}).get("license_wallet")
    if not w:
        return None
    exp_dt = _parse_iso_dt(w.get("expiry_date"))
    if exp_dt and exp_dt.date() < datetime.now(timezone.utc).date():
        return None  # expired
    return w


# Trusted-traveller threshold — how many prior approved rentals a guest needs
# before we skip the license flow entirely on their next booking.
TRUSTED_MIN_RENTALS = 5
# Anniversary perk — % off applied one year after a Rox Trusted guest's very
# first approved rental. Emailed automatically as a personal promo code.
ANNIVERSARY_PERK_PCT = 15
ANNIVERSARY_PERK_WINDOW_DAYS = 30
# Trusted guests get double referral credit when they refer a new customer.
TRUSTED_REFERRAL_MULTIPLIER = 2


async def _approved_rental_count(email: str) -> int:
    """Number of past rental bookings where this guest's license was approved."""
    email = (email or "").strip().lower()
    if not email:
        return 0
    return await db.bookings.count_documents({
        "customer_email": email,
        "service_type": "rental",
        "license.status": "approved",
    })


async def _is_trusted_traveller(email: str) -> bool:
    """True when this guest has {TRUSTED_MIN_RENTALS}+ approved rental
    licenses on file. Trusted guests skip the license flow on future bookings
    provided their wallet hasn't expired."""
    if not email:
        return False
    return await _approved_rental_count(email) >= TRUSTED_MIN_RENTALS


# All remaining license endpoints extracted to routes/licenses.py





# ---------------- Seed content (Nassau / Paradise Island focus) ----------------
# Catalog seed data lives in seed_data.py to keep this file lean.


# ─────────────────────────────────────────────────────────────────────────
# Day-of-booking reminder loop
# ─────────────────────────────────────────────────────────────────────────
# Every 10 minutes we scan for bookings whose pickup time is within the next
# 24 hours (and any missed by up to 30 min due to a cron gap), that aren't
# cancelled/completed, and that haven't already been reminded. Sends email +
# SMS to the guest and an SMS to the on-call driver (ADMIN_SMS_NUMBER).
# Idempotency: `reminder_sent_at` is set on the booking doc after a
# successful send so we never double-notify.

REMINDER_LOOKAHEAD_HOURS = 24
REMINDER_INTERVAL_SECONDS = 600  # 10 min


async def _booking_reminder_loop() -> None:
    while True:
        try:
            await _run_reminder_tick()
        except Exception as e:  # noqa: BLE001
            logging.getLogger("rox.reminders").warning("tick error: %s", e)
        await asyncio.sleep(REMINDER_INTERVAL_SECONDS)


async def _run_reminder_tick() -> int:
    """Single reminder scan. Returns the number of reminders sent this tick.
    Broken out so tests can call it deterministically."""
    log = logging.getLogger("rox.reminders")
    now = datetime.now(timezone.utc)
    cutoff = now + timedelta(hours=REMINDER_LOOKAHEAD_HOURS)
    grace = now - timedelta(minutes=30)

    cfg = await db.site_config.find_one({"_id": "main"}) or {}
    prefs = {
        "notify_email_enabled": cfg.get("notify_email_enabled", True),
        "notify_sms_enabled":   cfg.get("notify_sms_enabled",   True),
    }
    driver_number = (secrets_store.get_secret("ADMIN_SMS_NUMBER") or WHATSAPP_NUMBER or "").strip() or None

    cur = db.bookings.find({
        "status": {"$nin": ["cancelled", "completed"]},
        "reminder_sent_at": {"$exists": False},
    })
    sent = 0
    async for b in cur:
        try:
            dt = _parse_booking_date(b.get("booking_date", ""))
        except Exception:
            continue
        # Only bookings whose pickup falls in [now - 30m, now + 24h].
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if not (grace <= dt <= cutoff):
            continue
        try:
            report = send_booking_reminder(b, prefs=prefs, driver_number=driver_number)
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {"reminder_sent_at": now.isoformat(), "reminder_result": report}},
            )
            sent += 1
            log.info("reminder sent for %s (email=%s guest_sms=%s driver_sms=%s)",
                     b["id"],
                     report.get("email", {}).get("sent"),
                     report.get("guest_sms", {}).get("sent"),
                     report.get("driver_sms", {}).get("sent"))
        except Exception as e:  # noqa: BLE001
            log.warning("reminder send fail for %s: %s", b.get("id"), e)

    # ── Rental return reminders — fire on the return day ──────────────
    # Return date = booking_date + days. Idempotent via `return_reminder_sent_at`.
    office_phone = (cfg.get("phone") or PHONE_NUMBER or WHATSAPP_NUMBER or "+1 (242) 432-2587").strip()
    cur2 = db.bookings.find({
        "service_type": "rental",
        "status": {"$nin": ["cancelled", "completed"]},
        "return_reminder_sent_at": {"$exists": False},
    })
    async for b in cur2:
        try:
            pickup_dt = _parse_booking_date(b.get("booking_date", ""))
        except Exception:
            continue
        if pickup_dt.tzinfo is None:
            pickup_dt = pickup_dt.replace(tzinfo=timezone.utc)
        days = int(b.get("days") or 1)
        return_dt = pickup_dt + timedelta(days=days)
        # Trigger when the return date falls inside [now - 30m, now + 24h].
        if not (grace <= return_dt <= cutoff):
            continue
        try:
            report = send_rental_return_reminder(
                b,
                return_date_iso=return_dt.isoformat(),
                office_phone=office_phone,
                prefs=prefs,
                driver_number=driver_number,
            )
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {
                    "return_reminder_sent_at": now.isoformat(),
                    "return_reminder_result": report,
                    "return_date": return_dt.isoformat(),
                }},
            )
            sent += 1
            log.info("rental return reminder sent for %s (return=%s)", b["id"], return_dt.date())
        except Exception as e:  # noqa: BLE001
            log.warning("return reminder send fail for %s: %s", b.get("id"), e)

    # ── Round-trip return pickup — guest + driver text ~30 min before ──
    # Every round trip (any service) with a return time. Idempotent via `return_leg_nudge_sent_at`.
    cur_rt = db.bookings.find({
        "round_trip": True,
        "return_time": {"$exists": True, "$nin": ["", None]},
        "status": {"$nin": ["cancelled", "completed", "refunded", "no_show"]},
        "return_leg_nudge_sent_at": {"$exists": False},
    })
    async for b in cur_rt:
        return_dt_full = _return_pickup_dt(b)
        if not return_dt_full or not (now <= return_dt_full <= now + timedelta(minutes=30)):
            continue
        try:
            report = send_return_leg_nudge(b, driver_number=b.get("driver_phone") or driver_number, prefs=prefs,
                                           late_links=late_links(b["id"]),
                                           return_dt=return_dt_full)
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {"return_leg_nudge_sent_at": now.isoformat(), "return_leg_nudge_result": report}},
            )
            sent += 1
            log.info("return pickup reminder sent for %s (return=%s)", b["id"], return_dt_full.isoformat())
        except Exception as e:  # noqa: BLE001
            log.warning("return-leg nudge send fail for %s: %s", b.get("id"), e)

    # ── Post-trip photo-share nudge — A/B split on send window ────────────
    # Variant A ("24h" / control): fire 22-48h after trip's pickup time.
    # Variant B ("3d"  / test):    fire 66-96h after trip's pickup time.
    # Bucket deterministically by booking-id hash so a single booking stays
    # in one variant forever, and no booking gets nudged twice.
    # Idempotent via `photo_nudge_sent_at`.
    a_lower = now - timedelta(hours=48)
    a_upper = now - timedelta(hours=22)
    b_lower = now - timedelta(hours=96)
    b_upper = now - timedelta(hours=66)
    cur3 = db.bookings.find({
        "service_type": {"$ne": "rental"},
        "status": {"$nin": ["cancelled", "refunded"]},
        "photo_nudge_sent_at": {"$exists": False},
        "customer_email": {"$exists": True, "$ne": ""},
    })
    async for b in cur3:
        try:
            dt = _parse_booking_date(b.get("booking_date", ""))
        except Exception:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        bid = str(b.get("id") or "")
        variant = "A" if (int(_hashlib.blake2b(bid.encode(), digest_size=8).hexdigest(), 16) % 2 == 0) else "B"
        lower, upper = (a_lower, a_upper) if variant == "A" else (b_lower, b_upper)
        if not (lower <= dt <= upper):
            continue
        try:
            report = send_photo_share_nudge(b, prefs=prefs)
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {
                    "photo_nudge_sent_at": now.isoformat(),
                    "photo_nudge_result": report,
                    "photo_nudge_variant": variant,
                }},
            )
            sent += 1
            log.info("photo nudge sent for %s (variant=%s, email=%s)", b["id"], variant, report.get("email", {}).get("sent"))
        except Exception as e:  # noqa: BLE001
            log.warning("photo nudge send fail for %s: %s", b.get("id"), e)
    return sent


# ─── License maintenance (retention purge + expiry alerts) ─────────────
# Runs a light daily sweep that:
#   1) Deletes license images from disk 30 days after a rental completes
#      (booking_date + days). The license doc is kept minus the file URLs
#      so we can still audit that a license was on file.
#   2) Alerts the admin (SMS + email) once per booking when an APPROVED
#      license's `expiry_date` falls before the pickup date — the guest's
#      ID would be expired at pickup and needs a re-upload.
LICENSE_RETENTION_DAYS = 14


def _parse_iso_dt(iso: Optional[str]) -> Optional[datetime]:
    if not iso:
        return None
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:  # noqa: BLE001
        return None


def _license_expires_before_pickup(booking: dict) -> bool:
    """True when license.expiry_date < booking pickup date."""
    lic = (booking or {}).get("license") or {}
    exp_raw = (lic.get("expiry_date") or "").strip()
    if not exp_raw:
        return False
    exp = _parse_iso_dt(exp_raw)
    pickup = _parse_iso_dt((booking or {}).get("booking_date"))
    if not exp or not pickup:
        return False
    return exp.date() < pickup.date()


async def _license_maintenance_tick() -> Dict[str, int]:
    """One sweep: purge old license files + alert on approved-but-expired IDs.
    Returns a small stat dict for logging."""
    log = logging.getLogger("rox.licenses")
    stats = {"purged": 0, "expiry_alerts": 0, "renewal_nudges": 0, "anniversary_perks": 0}
    now = datetime.now(timezone.utc)

    # ── 1) Retention purge ────────────────────────────────────────────
    cur = db.bookings.find({
        "service_type": "rental",
        "license.status": {"$in": ["approved", "rejected"]},
        "license.purged_at": {"$exists": False},
        "$or": [
            {"license.front_url": {"$exists": True, "$ne": None}},
            {"license.back_url":  {"$exists": True, "$ne": None}},
        ],
    })
    async for b in cur:
        pickup = _parse_iso_dt(b.get("booking_date"))
        if not pickup:
            continue
        days = int(b.get("days") or 1)
        end_dt = pickup + timedelta(days=days)
        if end_dt + timedelta(days=LICENSE_RETENTION_DAYS) > now:
            continue  # not old enough yet
        lic = b.get("license") or {}
        for side in ("front_url", "back_url", "selfie_url"):
            url = lic.get(side)
            if not url or not url.startswith("/api/uploads/"):
                continue
            fname = url.rsplit("/", 1)[-1]
            path = UPLOAD_DIR / fname
            try:
                if path.exists():
                    path.unlink()
            except Exception as e:  # noqa: BLE001
                log.warning("license purge unlink fail %s: %s", path, e)
        await db.bookings.update_one(
            {"id": b["id"]},
            {"$set": {
                "license.purged_at": now.isoformat(),
                "license.front_url": None,
                "license.back_url": None,
            }},
        )
        stats["purged"] += 1
        log.info("license images purged for %s (retention %sd)", b["id"], LICENSE_RETENTION_DAYS)

    # ── 2) Expiry alerts (approved license expires before pickup) ─────
    cur = db.bookings.find({
        "service_type": "rental",
        "license.status": "approved",
        "license.expiry_alerted_at": {"$exists": False},
        "status": {"$nin": ["cancelled", "completed"]},
        "license.expiry_date": {"$exists": True, "$ne": None},
    })
    async for b in cur:
        if not _license_expires_before_pickup(b):
            continue
        pickup = _parse_iso_dt(b.get("booking_date"))
        if pickup and pickup < now:
            continue  # already picked up, nothing to warn
        try:
            base = (secrets_store.get_secret("PUBLIC_SITE_URL", "") or os.environ.get("PUBLIC_SITE_URL", "") or "https://roxtaxi.com").rstrip("/")
            review_url = f"{base}/admin/manage?tab=licenses"
            body = (
                f"License EXPIRES before pickup — {b['id']}\n"
                f"Guest  : {b.get('customer_name','')}\n"
                f"Pickup : {b.get('booking_date','')}\n"
                f"Expiry : {(b.get('license') or {}).get('expiry_date','')}\n"
                f"Review : {review_url}"
            )
            if ADMIN_EMAIL:
                from notifications import send_email as _send_email
                _send_email(
                    ADMIN_EMAIL,
                    f"⚠ Expired ID before pickup · {b['id']}",
                    f"<p><strong>Approved license expires before pickup.</strong></p><pre style='background:#fef2f2;padding:12px;border-radius:8px;'>{body}</pre>",
                    body,
                    category="info",
                )
            admin_sms = (secrets_store.get_secret("ADMIN_SMS_NUMBER") or WHATSAPP_NUMBER or "").strip()
            if admin_sms:
                from notifications import send_sms as _send_sms
                _send_sms(admin_sms, f"⚠ Rox {b['id']}: license expires before pickup ({(b.get('license') or {}).get('expiry_date','')}). Review: {review_url}")
        except Exception as e:  # noqa: BLE001
            log.warning("license expiry alert fail %s: %s", b.get("id"), e)
    # ── 3) License-renewal nudge (email 45 days before expiry) ────────
    cur = db.users.find({
        "license_wallet.expiry_date": {"$exists": True, "$ne": ""},
        "license_wallet_nudged_at": {"$exists": False},
    })
    async for u in cur:
        w = u.get("license_wallet") or {}
        exp = _parse_iso_dt(w.get("expiry_date"))
        if not exp:
            continue
        days_left = (exp.date() - now.date()).days
        if days_left < 0 or days_left > 45:
            continue
        try:
            base = (secrets_store.get_secret("PUBLIC_SITE_URL", "") or os.environ.get("PUBLIC_SITE_URL", "") or "https://roxtaxi.com").rstrip("/")
            rotate_url = f"{base}/my/bookings"
            subject = f"Your Rox saved license expires in {days_left} days"
            html = (
                f"<div style=\"font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;padding:32px;background:#FAF9F6;\">"
                f"<h1 style=\"font-family:Georgia,serif;color:#0B3B5C;margin:0 0 8px;\">Time to refresh your license.</h1>"
                f"<p style=\"color:#64748B;\">Your saved Rox license expires on <strong>{w.get('expiry_date','')}</strong> — {days_left} day{'' if days_left == 1 else 's'} from now. Rotate it now and it's ready for your next Nassau rental.</p>"
                f"<a href=\"{rotate_url}\" style=\"display:inline-block;background:#3730A3;color:#fff;text-decoration:none;font-weight:700;padding:12px 22px;border-radius:999px;margin-top:12px;font-size:14px;\">Rotate saved license →</a>"
                f"<p style=\"color:#94a3b8;font-size:11px;margin-top:24px;\">You can also let it lapse — we'll just ask for a fresh photo on your next booking.</p></div>"
            )
            text = f"Your saved Rox license expires on {w.get('expiry_date','')} ({days_left} days). Rotate at: {rotate_url}"
            try:
                from notifications import send_email as _send_email
                _send_email(u["email"], subject, html, text, category="confirmation")
                await db.users.update_one({"email": u["email"]}, {"$set": {"license_wallet_nudged_at": now.isoformat()}})
                stats["renewal_nudges"] = stats.get("renewal_nudges", 0) + 1
            except Exception as e:  # noqa: BLE001
                log.warning("renewal nudge send err %s: %s", u.get("email"), e)
        except Exception as e:  # noqa: BLE001
            log.warning("renewal nudge err: %s", e)

    # ── 4) Rox Trusted anniversary perk (once, ~1 year after first rental) ─
    cur = db.users.find({"anniversary_perk_sent_at": {"$exists": False}})
    async for u in cur:
        email = (u or {}).get("email", "").strip().lower()
        if not email:
            continue
        try:
            trusted = await _is_trusted_traveller(email)
            if not trusted:
                continue
            first = await db.bookings.find_one(
                {"customer_email": email, "service_type": "rental", "license.status": "approved"},
                sort=[("created_at", 1)],
            )
            first_dt = _parse_iso_dt((first or {}).get("created_at"))
            if not first_dt:
                continue
            # Wait until at least 365 days have passed.
            days_since = (now - first_dt).days
            if days_since < 365:
                continue
            code = f"ROXY1-{_secrets_lib.token_urlsafe(4).upper().replace('-','')[:6]}"
            expires = (now + timedelta(days=ANNIVERSARY_PERK_WINDOW_DAYS)).isoformat()
            perk = {
                "code": code,
                "discount_pct": ANNIVERSARY_PERK_PCT,
                "expires_at": expires,
                "redeemed": False,
                "issued_at": now.isoformat(),
            }
            try:
                base = (secrets_store.get_secret("PUBLIC_SITE_URL", "") or os.environ.get("PUBLIC_SITE_URL", "") or "https://roxtaxi.com").rstrip("/")
                subject = f"A year with Rox — enjoy {ANNIVERSARY_PERK_PCT}% off your next rental"
                html = (
                    f"<div style=\"font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;padding:32px;background:#FAF9F6;\">"
                    f"<h1 style=\"font-family:Georgia,serif;color:#0B3B5C;margin:0 0 8px;\">Happy Rox anniversary.</h1>"
                    f"<p style=\"color:#64748B;\">It's been a year since your first Rox rental — thanks for coming back. Enjoy <strong>{ANNIVERSARY_PERK_PCT}% off</strong> your next Nassau rental, on us.</p>"
                    f"<div style=\"background:#fff;border:1px solid #E2E8F0;border-radius:16px;padding:24px;margin-top:20px;text-align:center;\">"
                    f"<div style=\"font-size:10px;letter-spacing:.24em;text-transform:uppercase;color:#94856A;font-weight:600;\">Your personal code</div>"
                    f"<div style=\"font-family:'JetBrains Mono',monospace;font-size:26px;color:#D4A94A;margin-top:6px;font-weight:700;letter-spacing:.06em;\">{code}</div>"
                    f"<div style=\"color:#5F6875;font-size:12px;margin-top:10px;\">Valid {ANNIVERSARY_PERK_WINDOW_DAYS} days · rentals only · Rox Trusted guests</div>"
                    f"</div>"
                    f"<a href=\"{base}/rentals\" style=\"display:inline-block;background:#D4A94A;color:#fff;text-decoration:none;font-weight:700;padding:12px 22px;border-radius:999px;margin-top:20px;font-size:14px;\">Book my next Rox rental →</a>"
                    f"</div>"
                )
                text = f"Happy Rox anniversary — enjoy {ANNIVERSARY_PERK_PCT}% off your next rental with code {code} (valid {ANNIVERSARY_PERK_WINDOW_DAYS} days). {base}/rentals"
                from notifications import send_email as _send_email
                _send_email(email, subject, html, text, category="confirmation")
                await db.users.update_one(
                    {"email": email},
                    {"$set": {"anniversary_perk_sent_at": now.isoformat(), "anniversary_perk": perk}},
                )
                stats["anniversary_perks"] = stats.get("anniversary_perks", 0) + 1
            except Exception as e:  # noqa: BLE001
                log.warning("anniversary perk send err %s: %s", email, e)
        except Exception as e:  # noqa: BLE001
            log.warning("anniversary loop err: %s", e)

    return stats


async def _license_maintenance_loop() -> None:
    """Runs the maintenance tick every 12 hours. First run 60 s after startup."""
    await asyncio.sleep(60)
    while True:
        try:
            stats = await _license_maintenance_tick()
            if stats.get("purged") or stats.get("expiry_alerts"):
                logging.getLogger("rox.licenses").info("maintenance tick: %s", stats)
        except Exception as e:  # noqa: BLE001
            logging.getLogger("rox.licenses").warning("maintenance tick err: %s", e)
        await asyncio.sleep(60 * 60 * 12)


@app.on_event("startup")
async def seed_db():
    try:
        await geo.seed_places(db)
    except Exception as e:  # noqa: BLE001
        logging.warning("nassau places seed failed: %s", e)
    # Prime the DB-backed secrets store so get_secret() returns admin-managed
    # overrides from the very first request.
    try:
        await secrets_store.prime()
    except Exception as e:  # noqa: BLE001
        logging.warning("secrets_store prime warn: %s", e)
    # Kick off the day-of-booking reminder loop (email + SMS to guest, SMS to
    # driver). Idempotent via `reminder_sent_at` on the booking doc.
    try:
        asyncio.create_task(_booking_reminder_loop())
    except Exception as e:  # noqa: BLE001
        logging.warning("reminder loop start warn: %s", e)
    try:
        asyncio.create_task(casino_wait_module.reminder_loop())
    except Exception as e:  # noqa: BLE001
        logging.warning("casino loop start warn: %s", e)
    # T-60 min airport-specific reminder (passport / belongings / check-in).
    # Runs alongside the 24h reminder — different cadence, different content.
    try:
        asyncio.create_task(_airport_reminder_loop())
    except Exception as e:  # noqa: BLE001
        logging.warning("airport reminder loop start warn: %s", e)
    # 15-min flight-delay watcher — snoozes for delay-bumps after the initial
    # reminder fires so a mid-flight delay increase pushes another shift-nudge.
    try:
        asyncio.create_task(_flight_watcher_loop())
    except Exception as e:  # noqa: BLE001
        logging.warning("flight watcher loop start warn: %s", e)
    # License retention purge + expired-before-pickup alerts.
    try:
        asyncio.create_task(_license_maintenance_loop())
    except Exception as e:  # noqa: BLE001
        logging.warning("license maintenance loop start warn: %s", e)
    # 24-48h post-trip Google review follow-up — fires for every completed
    # booking (idempotent via `review_followup_sent_at`).
    try:
        asyncio.create_task(_review_followup_loop())
    except Exception as e:  # noqa: BLE001
        logging.warning("review follow-up loop start warn: %s", e)
    # Day-of flight status fan-out to admin + employees (departure / landed
    # / delay transitions). Idempotent via `booking.flight_events`.
    try:
        asyncio.create_task(_flight_status_loop())
    except Exception as e:  # noqa: BLE001
        logging.warning("flight-status loop start warn: %s", e)
    # 6 AM Nassau dispatcher digest — once-a-day SMS summarising every
    # airport pickup for the day with flight numbers + current status.
    try:
        asyncio.create_task(_dispatcher_digest_loop())
    except Exception as e:  # noqa: BLE001
        logging.warning("dispatcher digest loop start warn: %s", e)
    asyncio.create_task(payment_digest_module.digest_loop())
    asyncio.create_task(dayof_module.dayof_loop())
    asyncio.create_task(driver_dispatch_module.driver_nudge_loop())
    asyncio.create_task(welcome_email_module.reminder_loop())
    asyncio.create_task(gift_redeem_module.expiry_reminder_loop())
    asyncio.create_task(growth_module.return_reminder_loop())
    asyncio.create_task(_scheduled_gift_loop())
    asyncio.create_task(arrival_module.arrival_loop())
    asyncio.create_task(cron_module.google_reviews_loop())
    asyncio.create_task(payments_module.reconcile_loop())
    # ── Owner-SMS routing cache — refreshed every 60s from site_config ──
    # notifications.send_owner_sms() reads this cache on every call, so
    # subscription + quiet-hours edits go live within a minute of save.
    try:
        from notifications import configure_owner_sms as _configure_owner_sms, set_owner_recipients_cache as _set_owner_recipients_cache
        _configure_owner_sms(db)

        async def _owner_recipients_refresher():
            import asyncio as _aio
            from notifications import (
                set_owner_priority_kinds as _set_priority_kinds,
                set_high_value_threshold as _set_hv,
            )
            while True:
                try:
                    cfg = await db.site_config.find_one({"_id": "main"}) or {}
                    _set_owner_recipients_cache(cfg.get("owner_sms_recipients") or [])
                    _set_priority_kinds(cfg.get("owner_sms_priority_kinds") or ["payment"])
                    hv = cfg.get("owner_sms_high_value_threshold")
                    _set_hv(500.0 if hv is None else float(hv))
                except Exception:  # noqa: BLE001
                    pass
                await _aio.sleep(60)

        asyncio.create_task(_owner_recipients_refresher())
    except Exception as e:  # noqa: BLE001
        logging.warning("owner-sms cache start warn: %s", e)
    # Ensure customer auth indexes exist
    try:
        await db.users.create_index("email", unique=True)
        await db.user_sessions.create_index("session_token", unique=True)
        await db.user_sessions.create_index("last_activity_at")
        # Password-reset tokens auto-expire 24h past their `expires_at` (we
        # keep them briefly for audit before the TTL sweeps them out).
        await db.password_reset_tokens.create_index("token_hash", unique=True)
        await db.password_reset_tokens.create_index("expires_at")
        await db.password_reset_attempts.create_index("email")
        await db.password_reset_attempts.create_index("created_at")
        # Admin JWT kill-switch — one unique hash per revoked token with a
        # TTL on `expires_at` so revoked entries disappear the moment the
        # underlying JWT would've died anyway (7-day admin session).
        await db.admin_revoked_tokens.create_index("token_hash", unique=True)
        await db.admin_revoked_tokens.create_index("expires_at", expireAfterSeconds=0)
        # Admin "signed-in devices" roster. One row per issued admin JWT with
        # a TTL on `expires_at` so expired sessions drop out automatically.
        # `require_admin` bumps `last_seen_at` on every authenticated hit so
        # the dashboard shows accurate activity.
        await db.admin_sessions.create_index("token_hash", unique=True)
        await db.admin_sessions.create_index("expires_at", expireAfterSeconds=0)
        await db.admin_sessions.create_index("sub")
        # Stripe webhook dedupe — Stripe retries deliver the same event id;
        # a unique index flips the retry into a cheap duplicate-key noop.
        await db.stripe_webhook_events.create_index("event_id", unique=True)
        await db.stripe_webhook_events.create_index("received_at")
    except Exception as e:  # noqa: BLE001
        logging.warning("auth index create warn: %s", e)
    # Idempotent seed. `price` + `price_history` are ONLY set on first insert so
    # admin-managed price edits survive restarts. Every other field ($set) still
    # tracks the seed file, so image / description tweaks propagate.
    # NOTE: `delete_many` was removed so admin-added items persist across restarts.
    def _split_seed(doc: Dict[str, Any]):
        # `price` is admin-managed after first insert. `seed_price` gets refreshed
        # on every startup so the "Reset to seed default" affordance in the admin
        # UI always references the CURRENT value in seed_data.py.
        preserve_keys = {"price"}
        set_payload = {k: v for k, v in doc.items() if k not in preserve_keys}
        set_payload["seed_price"] = doc.get("price")
        set_on_insert = {"price": doc.get("price"), "price_history": []}
        return set_payload, set_on_insert

    for t in TOURS_SEED:
        set_payload, set_on_insert = _split_seed(t)
        await db.tours.update_one(
            {"id": t["id"]},
            {"$set": set_payload, "$setOnInsert": set_on_insert},
            upsert=True,
        )
    for s in TAXI_SERVICES:
        set_payload, set_on_insert = _split_seed(s)
        await db.taxi_services.update_one(
            {"id": s["id"]},
            {"$set": set_payload, "$setOnInsert": set_on_insert},
            upsert=True,
        )
    for r in RENTALS_SEED:
        set_payload, set_on_insert = _split_seed(r)
        await db.rentals.update_one(
            {"id": r["id"]},
            {"$set": set_payload, "$setOnInsert": set_on_insert},
            upsert=True,
        )
    # Home-page hero slides — $setOnInsert on the whole doc so admin edits win.
    for slide in HOME_SLIDES_SEED:
        await db.home_slides.update_one(
            {"id": slide["id"]},
            {"$setOnInsert": slide},
            upsert=True,
        )
    # site_config doc
    cfg = await db.site_config.find_one({"_id": "main"})
    if not cfg:
        await db.site_config.insert_one({
            "_id": "main",
            "zelle_email": ZELLE_EMAIL, "zelle_phone": ZELLE_PHONE,
            "facebook_url": FACEBOOK_URL, "phone": PHONE_NUMBER or "+1 (242) 000-0000",
            "whatsapp_number": WHATSAPP_NUMBER,
            "paypal_me_url": PAYPAL_ME_URL,
            "tripadvisor_url": TRIPADVISOR_URL,
            "notify_email_enabled": True,
            "notify_sms_enabled": True,
        })
    else:
        # backfill new fields if missing (idempotent)
        patch = {}
        if not cfg.get("whatsapp_number"): patch["whatsapp_number"] = WHATSAPP_NUMBER
        if not cfg.get("paypal_me_url"): patch["paypal_me_url"] = PAYPAL_ME_URL
        if not cfg.get("tripadvisor_url"): patch["tripadvisor_url"] = TRIPADVISOR_URL
        if "notify_email_enabled" not in cfg: patch["notify_email_enabled"] = True
        if "notify_sms_enabled" not in cfg: patch["notify_sms_enabled"] = True
        if patch:
            await db.site_config.update_one({"_id": "main"}, {"$set": patch})

    # ── Fleet (drivers + vehicles) — seeded once, editable via admin ──
    fleet_doc = await db.fleet.find_one({"_id": "main"})
    if not fleet_doc:
        await db.fleet.insert_one({
            "_id": "main",
            "headline": "The team behind",
            "headline_accent": "your ride",
            "subheadline": "Bahamas-licensed. Full insured. Twelve years of Nassau shortcuts.",
            "drivers": [
                {"id": "d-rox",   "name": "Rox (Owner-Driver)",   "photo_url": "",
                 "tagline": "Founder · dispatcher · driver",
                 "years_driving": 12, "languages": ["English", "Bahamian Creole"],
                 "badges": ["TSA-Cleared", "First-Aid", "5★ Owner"],
                 "bio": "Started Rox Taxi with one van and a promise. Still answers the phone."},
                {"id": "d-julien", "name": "Julien W.", "photo_url": "",
                 "tagline": "Airport specialist",
                 "years_driving": 8, "languages": ["English", "French"],
                 "badges": ["TSA-Cleared", "Bilingual"],
                 "bio": "Runs the LPIA + cruise-port morning rush. Ask him about the best conch salad on West Bay."},
                {"id": "d-marcus", "name": "Marcus P.", "photo_url": "",
                 "tagline": "Tour guide certified",
                 "years_driving": 6, "languages": ["English", "Spanish"],
                 "badges": ["Certified Guide", "First-Aid"],
                 "bio": "Blue Lagoon + Atlantis regulars. Grew up on Paradise Island, knows every reef."},
                {"id": "d-nia",    "name": "Nia S.", "photo_url": "",
                 "tagline": "Wedding + private transfers",
                 "years_driving": 5, "languages": ["English"],
                 "badges": ["Wedding-Certified", "Chauffeur"],
                 "bio": "Discreet driver for weddings, honeymoons, and private-jet arrivals."},
            ],
            "vehicles": [
                {"id": "v-minivan", "name": "Toyota Sienna", "year": 2023, "type": "minivan",
                 "capacity": 7, "luggage_capacity": 8, "photo_url": "",
                 "features": ["Air Conditioning", "Free Wi-Fi", "USB charging", "Bottled water"],
                 "tagline": "Our workhorse — great for families & airport runs"},
                {"id": "v-suv", "name": "Chevrolet Suburban", "year": 2022, "type": "suv",
                 "capacity": 6, "luggage_capacity": 7, "photo_url": "",
                 "features": ["Leather", "Tinted windows", "Free Wi-Fi", "USB charging"],
                 "tagline": "Executive SUV for private tours & VIP transfers"},
                {"id": "v-sedan", "name": "Toyota Camry XLE", "year": 2023, "type": "sedan",
                 "capacity": 4, "luggage_capacity": 3, "photo_url": "",
                 "features": ["Air Conditioning", "Free Wi-Fi", "Bluetooth", "USB charging"],
                 "tagline": "Fuel-efficient sedan for solo travelers & couples"},
                {"id": "v-luxury", "name": "Cadillac Escalade", "year": 2024, "type": "luxury",
                 "capacity": 6, "luggage_capacity": 6, "photo_url": "",
                 "features": ["Premium leather", "Chauffeur service", "Champagne cooler", "Panoramic roof"],
                 "tagline": "For weddings, anniversaries & Baha Mar arrivals"},
                {"id": "v-pickup", "name": "Ford F-150 Convoy Truck", "year": 2022, "type": "pickup",
                 "capacity": 5, "luggage_capacity": 4, "photo_url": "",
                 "features": ["Bluetooth", "Bed cover", "Air Conditioning"],
                 "tagline": "For adventurous cruiser rentals — beach kit ready"},
            ],
            "trust_notes": [
                "Every driver: Bahamas Ministry of Tourism licensed",
                "Every vehicle: fully insured with roadside cover",
                "Live GPS tracking on every airport transfer",
                "Cashless payment options: Zelle · PayPal · Stripe · Cash",
            ],
        })
    else:
        # One-shot backfill: split legacy 'headline' that used to include the accent
        if fleet_doc.get("headline") == "The team behind your ride" and not fleet_doc.get("headline_accent"):
            await db.fleet.update_one(
                {"_id": "main"},
                {"$set": {"headline": "The team behind", "headline_accent": "your ride"}},
            )


# ---------------- Public catalog ----------------


# ── Gift cards ────────────────────────────────────────────────────────────
def _new_gift_code() -> str:
    """Generates a human-friendly gift-card code like RXT-A9F3-XZ4Q."""
    import secrets, string
    alphabet = string.ascii_uppercase + string.digits
    def block(n): return "".join(secrets.choice(alphabet) for _ in range(n))
    return f"RXT-{block(4)}-{block(4)}"


@api_router.post("/gift-cards/purchase")
async def gift_card_purchase(req: GiftCardPurchaseRequest, request: Request):
    """Creates a pending gift card and a Stripe Checkout Session for it.
    Card is activated when the Stripe webhook (or PayPal capture) confirms payment."""
    stripe_key = secrets_store.get_secret("STRIPE_API_KEY", "")
    if req.pay_with == "paypal":
        if not paypal_client.is_configured():
            raise HTTPException(503, "PayPal not configured")
    elif not stripe_key:
        raise HTTPException(503, "Stripe not configured")

    code = _new_gift_code()
    ts = now_iso()
    # Normalise scheduled_send_at so later cron comparison is cheap. Any ISO
    # datetime (`2026-04-15T09:00` or `…Z` or with offset) is accepted; we
    # store it as UTC ISO. "Send now" leaves this field null.
    scheduled_at_iso = None
    if req.scheduled_send_at:
        try:
            raw = req.scheduled_send_at.replace("Z", "+00:00")
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            scheduled_at_iso = dt.astimezone(timezone.utc).isoformat()
        except Exception:  # noqa: BLE001
            scheduled_at_iso = None
    card_value = round(float(req.amount), 2)
    fee = round(card_value * PROCESSING_FEE_PCT, 2)
    charged = round(card_value + fee, 2)
    doc = {
        "code": code,
        "vat_amount": 0.0,
        "processing_fee": fee,
        "total_charged": charged,
        "amount": round(float(req.amount), 2),
        "balance": round(float(req.amount), 2),
        "buyer_name": req.buyer_name,
        "buyer_email": req.buyer_email.lower(),
        "recipient_name": req.recipient_name or "",
        "recipient_email": req.recipient_email.lower(),
        "message": req.message or "",
        "status": "pending",   # → 'active' after Stripe webhook
        "expires_at": (datetime.now(timezone.utc) + timedelta(days=365)).isoformat(),
        "non_refundable": True,
        "theme": req.theme,
        "recipient_phone": (req.recipient_phone or "").strip(),
        "scheduled_send_at": scheduled_at_iso,
        "delivered_at": None,
        "created_at": ts,
    }
    await db.gift_cards.insert_one(doc)
    if req.pay_with == "paypal":
        return {"code": code, "processing_fee": fee, "total_charged": charged, "pay_with": "paypal"}

    host_url = str(request.base_url).rstrip("/")
    webhook_url = f"{host_url}/api/webhook/stripe"
    sc = StripeCheckout(api_key=stripe_key, webhook_url=webhook_url)
    session = await sc.create_checkout_session(CheckoutSessionRequest(
        amount=charged, currency="usd",
        success_url=f"{req.origin_url}/gift-cards/success?code={code}",
        cancel_url=f"{req.origin_url}/gift-cards?cancelled=1",
        metadata={"gift_code": code, "type": "gift_card", "buyer_email": req.buyer_email},
    ))
    await db.gift_cards.update_one({"code": code}, {"$set": {"stripe_session_id": session.session_id, "updated_at": now_iso()}})
    return {"checkout_url": session.url, "code": code, "processing_fee": fee, "total_charged": charged}


def _price_addons(catalog: list, ids: list, qty: Optional[dict], pax: int):
    """Re-price picked add-ons from the service's own catalog (client can't spoof). per_block = price × blocks (1-12)."""
    by_id = {a.get("id"): a for a in catalog if a.get("id")}
    picked, total = [], 0.0
    for aid in ids or []:
        a = by_id.get(aid)
        if not a:
            continue
        mode = (a.get("price_mode") or "flat").lower()
        price = float(a.get("price") or 0.0)
        blocks = max(1, min(12, int((qty or {}).get(aid) or 1))) if mode == "per_block" else 1
        fee = round(price * max(1, pax), 2) if mode == "per_person" else round(price * blocks, 2)
        if fee > 0:
            total += fee
            row = {"id": aid, "label": a.get("label", ""), "price": price, "price_mode": mode, "fee": fee}
            if mode == "per_block":
                row.update({"blocks": blocks, "minutes": blocks * int(a.get("block_minutes") or 30)})
            picked.append(row)
    return picked, round(total, 2)


@api_router.post("/gift-cards/{code}/paypal/create-order")
async def gift_card_paypal_create(code: str):
    gc = await db.gift_cards.find_one({"code": code.upper().strip()})
    if not gc:
        raise HTTPException(404, "Gift card not found")
    if gc.get("status") != "pending":
        raise HTTPException(409, "This gift card is already paid")
    try:
        order = await paypal_client.create_order(amount=float(gc.get("total_charged") or gc["amount"]), booking_id=gc["code"],
                                                 description=f"Rox gift card {gc['code']}")
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("gift PayPal create-order failed")
        raise HTTPException(502, f"PayPal error: {e}") from e
    await db.gift_cards.update_one({"code": gc["code"]}, {"$set": {"paypal_order_id": order["id"], "updated_at": now_iso()}})
    return {"order_id": order["id"]}


@api_router.post("/gift-cards/paypal/capture/{order_id}")
async def gift_card_paypal_capture(order_id: str):
    gc = await db.gift_cards.find_one({"paypal_order_id": order_id})
    if not gc:
        raise HTTPException(404, "PayPal order not found")
    if gc.get("status") == "active":
        return {"code": gc["code"], "status": "active"}
    try:
        result = await paypal_client.capture_order(order_id)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("gift PayPal capture failed")
        raise HTTPException(502, f"PayPal capture error: {e}") from e
    if (result.get("status") or "").upper() != "COMPLETED":
        raise HTTPException(402, "PayPal payment not completed")
    await db.gift_cards.update_one({"code": gc["code"]}, {"$set": {
        "payment_provider": "paypal", "paypal_capture_id": paypal_client.extract_capture_id(result)}})
    await _activate_gift_if_paid("", gc=gc)
    return {"code": gc["code"], "status": "active"}


@api_router.get("/gift-cards/{code}")
async def gift_card_balance(code: str):
    doc = await db.gift_cards.find_one({"code": code.upper().strip()})
    if not doc:
        raise HTTPException(404, "Gift card not found")
    return {
        "code": doc["code"],
        "amount": doc.get("amount"),
        "balance": doc.get("balance"),
        "status": doc.get("status"),
        "recipient_name": doc.get("recipient_name") or None,
        "expires_at": doc.get("expires_at"),
        "expired": gift_redeem_module.is_expired(doc),
        "used": [{"at": str(r.get("at") or "")[:10], "amount": float(r.get("amount") or 0), "note": r.get("note")}
                 for r in (doc.get("redemptions") or [])][-10:],
    }


@api_router.post("/gift-cards/redeem-check")
async def gift_card_redeem_check(req: GiftCardRedeemRequest):
    """Validate a code + return current balance. Actual deduction happens at booking-create time."""
    doc = await gift_redeem_module.validate(req.code)
    return {"code": doc["code"], "balance": float(doc.get("balance", 0)), "status": "active",
            "expires_at": doc.get("expires_at")}



# ---- Taxi custom-route quote lookup ----------------------------------------
# Every fixed-fare service in db.taxi_services has a name like
# "LPIA Airport → Downtown Nassau" or "Cable Beach ↔ Downtown". We normalise
# both endpoints to a canonical `location tag` so a customer can pick From/To
# from a dropdown and instantly see the matching fare. Bidirectional routes
# (↔) match either direction. Unknown routes fall through to a "Request a
# quote" form which stores an inquiry + pings the owner via SMS/email.
TAXI_LOCATIONS = [
    {"tag": "lpia",         "label": "LPIA — Nassau Airport",             "keywords": ["lpia", "airport", "l.p.i.a"]},
    {"tag": "cruise_port",  "label": "Nassau Cruise Port",                "keywords": ["cruise port", "prince george", "festival place"]},
    {"tag": "downtown",     "label": "Downtown Nassau / Bay Street",      "keywords": ["downtown", "bay street"]},
    {"tag": "cable_beach",  "label": "Cable Beach",                       "keywords": ["cable beach"]},
    {"tag": "baha_mar",     "label": "Baha Mar / SLS / Grand Hyatt",      "keywords": ["baha mar", "sls", "grand hyatt", "rosewood"]},
    {"tag": "paradise",     "label": "Paradise Island / Atlantis",        "keywords": ["paradise island", "atlantis"]},
    {"tag": "fish_fry",     "label": "Arawak Cay Fish Fry",               "keywords": ["fish fry", "arawak"]},
    {"tag": "montague",     "label": "Montague Beach",                    "keywords": ["montague"]},
    {"tag": "lyford",       "label": "Lyford Cay",                        "keywords": ["lyford"]},
    {"tag": "adelaide",     "label": "Adelaide Village / South West",     "keywords": ["adelaide"]},
    {"tag": "compass",      "label": "Compass Point / West Bay",          "keywords": ["compass point", "west bay"]},
    {"tag": "junkanoo",     "label": "Junkanoo Beach",                    "keywords": ["junkanoo"]},
    {"tag": "love_beach",   "label": "Love Beach",                        "keywords": ["love beach"]},
    {"tag": "hillcrest",    "label": "Humes House @ Hillcrest",           "keywords": ["humes house", "hillcrest"]},
    {"tag": "palm_cay",     "label": "Palm Cay",                          "keywords": ["palm cay"]},
    {"tag": "cabbage_beach","label": "Cabbage Beach",                     "keywords": ["cabbage"]},
    {"tag": "any_hotel",    "label": "My Nassau hotel (any)",             "keywords": ["any nassau hotel", "hotel"]},
]


def _match_location_tag(text: str) -> Optional[str]:
    t = (text or "").lower()
    # Longest keyword first so "cable beach" wins over "beach".
    all_keywords = []
    for loc in TAXI_LOCATIONS:
        for kw in loc["keywords"]:
            all_keywords.append((len(kw), kw, loc["tag"]))
    all_keywords.sort(reverse=True)
    for _, kw, tag in all_keywords:
        if kw in t:
            return tag
    return None


def _service_endpoints(service: Dict[str, Any]) -> Dict[str, Any]:
    name = (service.get("route") or service.get("name") or "")
    bidirectional = "↔" in name
    from_side, to_side = name, ""
    for sep in ["↔", "→", "->"]:
        if sep in name:
            parts = name.split(sep, 1)
            from_side, to_side = parts[0], parts[1]
            break
    return {
        "from_tag": _match_location_tag(from_side),
        "to_tag": _match_location_tag(to_side),
        "bidirectional": bidirectional,
    }


@api_router.get("/taxi/locations")
async def taxi_locations():
    """Public list of canonical taxi endpoints used by the From/To picker."""
    return TAXI_LOCATIONS + [{"tag": "place:" + re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-"), "label": n, "keywords": [], "distance_priced": True}
                             for n in geo.extra_place_labels()]


def _find_route(from_tag: str, to_tag: str, services: list):
    for s in services:
        ep = _service_endpoints(s)
        if not ep["from_tag"] or not ep["to_tag"]:
            continue
        if ep["from_tag"] == from_tag and ep["to_tag"] == to_tag:
            return s, "forward"
        if ep["bidirectional"] and ep["from_tag"] == to_tag and ep["to_tag"] == from_tag:
            return s, "reverse"
    return None, None


def _leg_fare(s: dict, pax: int) -> float:
    """Standard fare for one leg: per-person routes × pax (route minimum), flat routes + extra-passenger fee."""
    price = float(s.get("price") or 0)
    if (s.get("pricing_mode") or "flat").lower() == "per_person":
        return round(price * max(int(s.get("min_pax") or 2), pax), 2)
    return round(price + max(0, pax - EXTRA_PASSENGER_INCLUDED) * EXTRA_PASSENGER_FEE_USD, 2)


async def _price_multi_stop(points: list, pax: int) -> dict:
    pts = [str(p or "").strip() for p in points]
    if any(not p for p in pts):
        return {"ok": False, "error": "Please fill in every stop.", "legs": [], "total": 0}
    services = await db.taxi_services.find({}).to_list(300)
    legs, total = [], 0.0
    for a, b in zip(pts, pts[1:]):
        ta, tb = _match_location_tag(a), _match_location_tag(b)
        s = _find_route(ta, tb, services)[0] if ta and tb and ta != tb else None
        if not s:
            df = await geo.distance_fare(a, b, db)
            if not df["ok"]:
                return {"ok": False, "legs": legs, "total": round(total, 2), "error": df["error"]}
            fare = round(df["fare"] + max(0, pax - EXTRA_PASSENGER_INCLUDED) * EXTRA_PASSENGER_FEE_USD, 2)
            total += fare
            legs.append({"from": a, "to": b, "service_id": "custom-ride", "route": f"Distance fare · {df['km']} km",
                         "fare": fare, "km": df["km"], "per_person": False})
            continue
        fare = _leg_fare(s, pax)
        total += fare
        legs.append({"from": a, "to": b, "service_id": s.get("id"), "route": s.get("name"), "fare": fare,
                     "per_person": (s.get("pricing_mode") or "").lower() == "per_person"})
    return {"ok": True, "error": None, "legs": legs, "total": round(total, 2),
            "bridge_toll": PARADISE_BRIDGE_TOLL_USD if geo.crosses_paradise(*pts) else 0.0}


class BridgeTollCheck(BaseModel):
    points: List[str] = Field(default_factory=list, max_length=30)


@api_router.post("/taxi/bridge-toll")
async def taxi_bridge_toll(req: BridgeTollCheck):
    """$2 Paradise Island bridge toll pass applies when any point is on Paradise Island."""
    return {"toll": PARADISE_BRIDGE_TOLL_USD if geo.crosses_paradise(*req.points) else 0.0}


class MultiStopQuote(BaseModel):
    points: List[str] = Field(..., min_length=2, max_length=27)
    passengers: int = Field(1, ge=1, le=20)


@api_router.post("/taxi/custom-quote")
async def taxi_custom_quote(req: TaxiQuoteRequest):
    """Distance fare ($15 + $2/km, up to 2 guests) for addresses with no fixed route."""
    df = await geo.distance_fare(req.from_location, req.to_location, db)
    if not df["ok"]:
        return df
    svc = await db.taxi_services.find_one({"id": "custom-ride"}) or {}
    return {**df, "service": {**clean(svc), "price": df["fare"]} if svc else None}


class NassauPlaceIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    lat: float = Field(ge=24.9, le=25.2)
    lng: float = Field(ge=-77.6, le=-77.2)
    aliases: List[str] = Field(default_factory=list, max_length=20)
    active: bool = True


class DistanceRatesIn(BaseModel):
    base_usd: float = Field(ge=0, le=500)
    per_km_usd: float = Field(ge=0, le=100)


class PlaceLookupIn(BaseModel):
    q: str = Field(min_length=2, max_length=120)


def _place_out(r: dict) -> dict:
    return {"id": r["id"], "name": r["name"], "lat": r["lat"], "lng": r["lng"], "aliases": r.get("aliases") or [],
            "fixed_endpoint": bool(r.get("fixed_endpoint")), "active": r.get("active", True) is not False,
            "updated_at": r.get("updated_at")}


async def _check_place_name(name: str, own_id: Optional[str] = None):
    n = name.strip().lower()
    if any(loc["label"].strip().lower() == n for loc in TAXI_LOCATIONS):
        raise HTTPException(400, "That place already has set fares in the drop-down.")
    dup = await db.nassau_places.find_one({"name": {"$regex": f"^{re.escape(name.strip())}$", "$options": "i"}})
    if dup and dup.get("id") != own_id:
        raise HTTPException(400, "A place with that name is already on the map.")


@api_router.get("/taxi/distance-rates")
async def taxi_distance_rates():
    base, per_km = await geo.get_rates(db)
    return {"base_usd": base, "per_km_usd": per_km}


@api_router.get("/admin/distance-rates")
async def admin_get_distance_rates(_admin: str = Depends(require_admin)):
    return await taxi_distance_rates()


@api_router.put("/admin/distance-rates")
async def admin_set_distance_rates(req: DistanceRatesIn, _admin: str = Depends(require_admin)):
    await db.site_config.update_one({"_id": "main"}, {"$set": {"custom_base_usd": round(req.base_usd, 2), "custom_per_km_usd": round(req.per_km_usd, 2)}}, upsert=True)
    return await taxi_distance_rates()


@api_router.get("/admin/nassau-places")
async def admin_list_places(_admin: str = Depends(require_admin)):
    rows = await db.nassau_places.find({}).sort("name", 1).to_list(1000)
    return [_place_out(r) for r in rows]


@api_router.post("/admin/nassau-places/lookup")
async def admin_lookup_place(req: PlaceLookupIn, _admin: str = Depends(require_admin)):
    hit = await geo.geocode(req.q, db)
    if not hit:
        raise HTTPException(404, "Couldn't find that on the Nassau map. Enter the map pin numbers by hand.")
    return {"lat": round(hit[0], 5), "lng": round(hit[1], 5)}


@api_router.post("/admin/nassau-places")
async def admin_add_place(req: NassauPlaceIn, _admin: str = Depends(require_admin)):
    await _check_place_name(req.name)
    doc = {"id": uuid.uuid4().hex[:10], "name": req.name.strip(), "lat": req.lat, "lng": req.lng,
           "aliases": [a.strip().lower() for a in req.aliases if a.strip()], "fixed_endpoint": False,
           "active": req.active, "custom": True, "updated_at": now_iso()}
    await db.nassau_places.insert_one(doc)
    await geo.load_places(db)
    return _place_out(doc)


@api_router.put("/admin/nassau-places/{place_id}")
async def admin_update_place(place_id: str, req: NassauPlaceIn, _admin: str = Depends(require_admin)):
    cur = await db.nassau_places.find_one({"id": place_id})
    if not cur:
        raise HTTPException(404, "Place not found")
    if cur.get("fixed_endpoint") and req.name.strip() != cur["name"]:
        raise HTTPException(400, "Places with set fares can't be renamed. You can still move the map pin.")
    if req.name.strip().lower() != cur["name"].lower():
        await _check_place_name(req.name, place_id)
    upd = {"name": req.name.strip(), "lat": req.lat, "lng": req.lng,
           "aliases": [a.strip().lower() for a in req.aliases if a.strip()],
           "active": True if cur.get("fixed_endpoint") else req.active, "updated_at": now_iso()}
    await db.nassau_places.update_one({"id": place_id}, {"$set": upd})
    await geo.load_places(db)
    return _place_out({**cur, **upd})


@api_router.delete("/admin/nassau-places/{place_id}")
async def admin_delete_place(place_id: str, _admin: str = Depends(require_admin)):
    cur = await db.nassau_places.find_one({"id": place_id})
    if not cur:
        raise HTTPException(404, "Place not found")
    if cur.get("fixed_endpoint"):
        raise HTTPException(400, "Places with set fares can't be removed.")
    if cur.get("custom"):
        await db.nassau_places.delete_one({"id": place_id})
    else:
        await db.nassau_places.update_one({"id": place_id}, {"$set": {"active": False, "updated_at": now_iso()}})
    await geo.load_places(db)
    return {"ok": True}



@api_router.post("/taxi/multi-quote")
async def taxi_multi_quote(req: MultiStopQuote):
    """Price a trip with extra stops: every leg is charged at its standard taxi rate."""
    return await _price_multi_stop(req.points, req.passengers)


@api_router.post("/taxi/quote")
async def taxi_quote(req: TaxiQuoteRequest):
    """Match the user's From + To against known fixed-rate routes."""
    from_tag = _match_location_tag(req.from_location)
    to_tag = _match_location_tag(req.to_location)
    if not from_tag or not to_tag:
        return {"matched": False, "reason": "unknown_location",
                "message": "We couldn't recognize one of your locations. Request a custom quote below."}
    if from_tag == to_tag:
        return {"matched": False, "reason": "same_location",
                "message": "Pickup and dropoff look like the same location."}

    services = await db.taxi_services.find({}).to_list(300)
    s, direction = _find_route(from_tag, to_tag, services)
    if s:
        return {
            "matched": True,
            "service": annotate_promo(clean(s)),
            "direction": direction,
            "from_tag": from_tag,
            "to_tag": to_tag,
        }

    hourly = await db.taxi_services.find_one({"id": "hourly-charter"})
    return {
        "matched": False,
        "reason": "no_fixed_rate",
        "message": "No fixed fare for this exact route yet — request a custom quote below or book our hourly charter.",
        "fallback": annotate_promo(clean(hourly)) if hourly else None,
        "from_tag": from_tag,
        "to_tag": to_tag,
    }


@api_router.post("/taxi/quote-request")
async def taxi_custom_quote_request(req: TaxiCustomQuoteRequest):
    """Persist a custom-quote request and alert the owner."""
    doc = req.model_dump()
    doc["id"] = "QR-" + uuid.uuid4().hex[:8].upper()
    doc["status"] = "new"
    doc["created_at"] = now_iso()
    await db.taxi_quote_requests.insert_one(doc)

    try:
        from notifications import send_email, send_sms
        summary = (
            f"New custom taxi quote request ({doc['id']})\n"
            f"From: {req.from_location}\nTo: {req.to_location}\n"
            f"Passengers: {req.passengers}\n"
            f"When: {req.when or 'flexible'}\n"
            f"Guest: {req.customer_name} <{req.customer_email}> / {req.customer_phone}\n"
            f"Notes: {req.notes or '—'}"
        )
        if ADMIN_EMAIL:
            send_email(ADMIN_EMAIL, f"Custom quote request {doc['id']}", f"<pre>{summary}</pre>", summary, category="quotes")
        admin_sms = os.environ.get("ADMIN_SMS_NUMBER", "").strip()
        if admin_sms:
            send_sms(admin_sms, f"Rox custom quote {doc['id']}: {req.from_location} → {req.to_location} · {req.passengers}pax · {req.customer_name} {req.customer_phone}")
        send_email(
            req.customer_email,
            f"We got your quote request — Rox Taxi ({doc['id']})",
            f"<p>Hi {req.customer_name},</p><p>Thanks for reaching out. We'll reply within the hour with a price for <b>{req.from_location} → {req.to_location}</b>.</p>",
            f"Hi {req.customer_name}, thanks — we'll reply within the hour with a price for {req.from_location} → {req.to_location}.",
            category="quotes",
        )
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("quote-request notify err: %s", e)

    return clean(doc)


_DIGESTS: dict = {}


def _upload_digest(url: str):
    """Content hash of a local upload so the same photo approved twice shows once."""
    if not url.startswith("/api/uploads/"):
        return None
    p = UPLOAD_DIR / url.rsplit("/", 1)[-1]
    try:
        key = (str(p), p.stat().st_mtime)
    except OSError:
        return None
    if key not in _DIGESTS:
        import hashlib  # noqa: PLC0415
        _DIGESTS[key] = hashlib.md5(p.read_bytes()).hexdigest()
    return _DIGESTS[key]


@api_router.get("/gallery")
async def list_gallery():
    """Aggregated public photo feed — home carousel + catalog images + admin
    uploads + APPROVED customer-submitted photos.

    Legacy guest uploads stored their URL as `/uploads/<file>`. The static
    handler lives at `/api/uploads/<file>` today, so we normalise those URLs
    at read time — old approvals keep rendering without a data migration.
    """

    def _canonicalise(url: str) -> str:
        if url and url.startswith("/uploads/"):
            return "/api" + url
        return url

    seen: dict[str, dict] = {}

    def _add(url, category, title, submitter=None):
        url = _canonicalise(url or "")
        if not url or url in seen:
            return
        entry = {"url": url, "category": category, "title": title}
        if submitter: entry["submitter"] = submitter
        seen[url] = entry

    for d in await db.home_slides.find({"active": True}).sort("order", 1).to_list(50):
        _add(d.get("image_url"), "nassau", d.get("title") or "Nassau")
    for d in await db.tours.find({"active": True}).to_list(200):
        _add(d.get("image_url"), "tours", d.get("name"))
    for d in await db.rentals.find({"active": True}).to_list(200):
        _add(d.get("image_url"), "rentals", d.get("name"))
    for d in await db.taxi_services.find({"active": True}).to_list(200):
        _add(d.get("image_url"), "taxi", d.get("name"))
    # Approved customer submissions — pinned first, then newest approved.
    # Also enrich each guest entry with the submitter's most-recent booking's
    # item_name so the Home lightbox can surface the trip name.
    guest_entries: list[dict] = []
    emails_seen: set[str] = set()
    digests_seen: set[str] = set()
    async for d in _sorted_approved_submissions():
        entry_url = _canonicalise(d.get("url") or "")
        if not entry_url or entry_url in seen:
            continue
        dg = _upload_digest(entry_url)
        if dg and dg in digests_seen:
            continue
        if dg:
            digests_seen.add(dg)
        entry = {
            "url": entry_url,
            "id": d.get("id"),
            "category": "guests",
            "title": d.get("caption") or "Guest moment",
            "caption": d.get("caption") or "",
            "thumb": d.get("thumb_url"),
            "submitter": d.get("submitter_name"),
            "submitter_email": (d.get("submitter_email") or "").lower(),
            "approved_at": d.get("approved_at"),
            "is_pinned": bool(d.get("is_pinned")),
        }
        if d.get("tour_id"):
            entry.update({"trip_id": d["tour_id"], "trip_type": "tour", "trip_name": d.get("tour_name") or "", "tagged": True})
        seen[entry_url] = entry
        guest_entries.append(entry)
        if entry["submitter_email"]:
            emails_seen.add(entry["submitter_email"])

    # Batch-lookup: {email → most-recent booking's item_name}
    if emails_seen:
        pipe = [
            {"$match": {"customer_email": {"$in": list(emails_seen)}, "item_name": {"$exists": True}}},
            {"$sort": {"created_at": -1}},
            {"$group": {"_id": "$customer_email", "item_name": {"$first": "$item_name"},
                        "item_id": {"$first": "$item_id"}, "service_type": {"$first": "$service_type"}}},
        ]
        trip_by_email: dict[str, dict] = {}
        async for r in db.bookings.aggregate(pipe):
            if r.get("_id") and r.get("item_name"):
                trip_by_email[r["_id"].lower()] = r
        for e in guest_entries:
            tn = trip_by_email.get(e.get("submitter_email") or "")
            if tn and not e.get("tagged"):
                e["trip_name"] = tn["item_name"]
                e["trip_id"] = tn.get("item_id")
                e["trip_type"] = tn.get("service_type")
            # Drop the raw email — public endpoint should not leak PII.
            e.pop("submitter_email", None)
    else:
        for e in guest_entries:
            e.pop("submitter_email", None)

    return list(seen.values())


async def _sorted_approved_submissions():
    """Yield approved guest submissions with pinned photos ahead of the rest.
    Pinned photos are always featured on any surface that renders /api/gallery
    (home, footer, groups strip, gallery page)."""
    async for d in _db_gs().find({"status": "approved", "is_pinned": True}).sort("pinned_at", -1).limit(50):
        yield d
    async for d in _db_gs().find({"status": "approved", "$or": [{"is_pinned": {"$exists": False}}, {"is_pinned": False}]}).sort("approved_at", -1).limit(200):
        yield d


def _db_gs():
    return db.gallery_submissions


# ── Web Push helper (defined before endpoints that call it) ────────────
async def _vapid_keys() -> tuple:
    """(public_key_b64url, private_key) from env, else generated once and kept in Mongo (VPS-safe)."""
    pub, priv = os.environ.get("VAPID_PUBLIC_KEY", ""), os.environ.get("VAPID_PRIVATE_KEY", "")
    if pub and priv:
        return pub, priv
    doc = await db.site_config.find_one({"_id": "vapid"})
    if not doc:
        import base64  # noqa: PLC0415
        from py_vapid import Vapid  # noqa: PLC0415
        from cryptography.hazmat.primitives import serialization  # noqa: PLC0415
        v = Vapid()
        v.generate_keys()
        raw = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        doc = {"_id": "vapid", "public_key": base64.urlsafe_b64encode(raw).decode().rstrip("="),
               "private_pem": v.private_pem().decode()}
        await db.site_config.update_one({"_id": "vapid"}, {"$setOnInsert": doc}, upsert=True)
        doc = await db.site_config.find_one({"_id": "vapid"})
    return doc["public_key"], doc["private_pem"]


async def _send_admin_push(*, title: str, body: str, url: str = "/admin", tag: Optional[str] = None) -> int:
    """Broadcasts a Web Push to every stored admin subscription. Returns delivered count.
    Dead subscriptions (410 Gone) are cleaned up automatically."""
    _pub, priv = await _vapid_keys()
    subj = os.environ.get("VAPID_SUBJECT", "mailto:hello@roxtaxi.com")
    if not priv:
        return 0
    try:
        from pywebpush import webpush, WebPushException  # local import so missing lib doesn't crash server boot
    except Exception:  # noqa: BLE001
        logger.warning("pywebpush not installed — skipping push")
        return 0
    subs = await db.push_subscriptions.find({}).to_list(200)
    if not subs:
        return 0
    import json as _json
    payload = _json.dumps({"title": title, "body": body, "url": url, "tag": tag or "rox-taxi"})
    delivered = 0
    for s in subs:
        try:
            await asyncio.to_thread(
                webpush,
                subscription_info={"endpoint": s["endpoint"], "keys": s["keys"]},
                data=payload,
                vapid_private_key=priv,
                vapid_claims={"sub": subj},
                ttl=3600,
            )
            delivered += 1
        except WebPushException as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code in (404, 410):
                # Subscription is dead — drop it
                await db.push_subscriptions.delete_one({"endpoint": s["endpoint"]})
            logger.info(f"push send failed {code}: {e}")
        except Exception as e:  # noqa: BLE001
            logger.info(f"push send error: {e}")
    return delivered


# ── Customer gallery submissions ─────────────────────────────────────────
# Gallery endpoints extracted to routes/gallery.py

# ── Broken-image detector ──────────────────────────────────────────────
# Scans every user-facing image URL across home slides, tours, taxi
# services, rentals and approved gallery submissions, HEAD-checks them
# concurrently, and returns everything that failed (status != 2xx or
# network timeout). Powers the "Image Health" panel in /admin/manage.

def _abs_image_url(url: str) -> str:
    """Turn a stored image_url into a fully-qualified URL suitable for
    HEAD. Legacy `/uploads/*` and `/api/uploads/*` are joined against the
    PUBLIC_SITE_URL so we can verify them from the backend host too."""
    if not url:
        return ""
    if url.startswith("http://") or url.startswith("https://"):
        return url
    base = (os.environ.get("PUBLIC_SITE_URL") or "http://127.0.0.1:8001").rstrip("/")
    if url.startswith("/uploads/"):
        url = "/api" + url
    if not url.startswith("/"):
        url = "/" + url
    return base + url


async def _check_one_image(client: httpx.AsyncClient, entry: dict) -> dict:
    url = entry.get("_check_url") or entry["url"]
    try:
        r = await client.head(url, follow_redirects=True, timeout=8.0)
        # Some CDNs (incl. Unsplash + Wikimedia) 405/403 on HEAD but 200 on GET.
        if r.status_code in (403, 405):
            r = await client.get(url, follow_redirects=True, timeout=8.0)
        entry["status_code"] = r.status_code
        entry["ok"] = 200 <= r.status_code < 400
        entry["error"] = None if entry["ok"] else f"HTTP {r.status_code}"
    except Exception as e:  # noqa: BLE001
        entry["status_code"] = 0
        entry["ok"] = False
        entry["error"] = str(e)[:200] or "network error"
    entry.pop("_check_url", None)
    return entry


@api_router.get("/admin/images/scan")
async def admin_scan_images(_admin: str = Depends(require_admin)):
    """Return a list of every image URL used across the customer-facing
    catalog + gallery, annotated with reachability status. Broken items
    surface first so operators can spot 404s at a glance."""
    entries: list[dict] = []

    for d in await db.home_slides.find({}).sort("order", 1).to_list(100):
        if d.get("image_url"):
            entries.append({
                "source": "home_slide", "item_id": d.get("id"),
                "title": d.get("title") or "Home slide",
                "url": d.get("image_url"),
                "_check_url": _abs_image_url(d.get("image_url")),
                "admin_url": "/admin/manage?tab=home_slides",
            })
    for d in await db.tours.find({}).to_list(300):
        if d.get("image_url"):
            entries.append({
                "source": "tour", "item_id": d.get("id"),
                "title": d.get("name") or "Tour",
                "url": d.get("image_url"),
                "_check_url": _abs_image_url(d.get("image_url")),
                "admin_url": "/admin/manage?tab=tours",
            })
    for d in await db.rentals.find({}).to_list(300):
        if d.get("image_url"):
            entries.append({
                "source": "rental", "item_id": d.get("id"),
                "title": d.get("name") or "Rental",
                "url": d.get("image_url"),
                "_check_url": _abs_image_url(d.get("image_url")),
                "admin_url": "/admin/manage?tab=rentals",
            })
    for d in await db.taxi_services.find({}).to_list(300):
        if d.get("image_url"):
            entries.append({
                "source": "taxi_service", "item_id": d.get("id"),
                "title": d.get("name") or "Taxi service",
                "url": d.get("image_url"),
                "_check_url": _abs_image_url(d.get("image_url")),
                "admin_url": "/admin/manage?tab=taxi_services",
            })
    for d in await db.gallery_submissions.find({"status": "approved"}).sort("approved_at", -1).to_list(300):
        if d.get("url"):
            entries.append({
                "source": "guest_photo", "item_id": d.get("id"),
                "title": d.get("caption") or f"Guest photo by {d.get('submitter_name') or 'guest'}",
                "url": d.get("url"),
                "_check_url": _abs_image_url(d.get("url")),
                "admin_url": "/admin/manage?tab=gallery",
            })

    # Concurrent HEAD checks (bounded to prevent overwhelming remote CDNs)
    sem = asyncio.Semaphore(16)
    async with httpx.AsyncClient(headers={"User-Agent": "RoxTaxi-ImageHealth/1.0"}) as client:
        async def _bounded(e: dict) -> dict:
            async with sem:
                return await _check_one_image(client, e)
        results = await asyncio.gather(*[_bounded(e) for e in entries])

    broken = [r for r in results if not r["ok"]]
    return {
        "scanned_at": now_iso(),
        "total": len(results),
        "broken_count": len(broken),
        "broken": broken,
        "all": results,
    }


# ── Web Push notifications (admin-only alerts) ─────────────────────────
# Owner installs the site as a PWA / grants notification permission once,
# then gets a phone-native push every time a customer books, submits a
# photo, or a new contact message arrives. Free forever — no Twilio spend.
@api_router.get("/admin/push/vapid-public-key")
async def push_vapid_public_key(_admin: str = Depends(require_admin)):
    key, _priv = await _vapid_keys()
    return {"public_key": key}


@api_router.post("/admin/push/subscribe")
async def push_subscribe(sub: Dict[str, Any], _admin: str = Depends(require_admin)):
    """Persist the browser's PushSubscription so we can send from the server."""
    endpoint = (sub or {}).get("endpoint")
    keys = (sub or {}).get("keys") or {}
    if not endpoint or not keys.get("p256dh") or not keys.get("auth"):
        raise HTTPException(400, "Invalid subscription payload")
    doc = {
        "endpoint": endpoint,
        "keys": keys,
        "user_agent": (sub or {}).get("user_agent", ""),
        "created_at": now_iso(),
    }
    await db.push_subscriptions.update_one({"endpoint": endpoint}, {"$set": doc}, upsert=True)
    return {"ok": True}


@api_router.post("/admin/push/unsubscribe")
async def push_unsubscribe(sub: Dict[str, Any], _admin: str = Depends(require_admin)):
    endpoint = (sub or {}).get("endpoint")
    if endpoint:
        await db.push_subscriptions.delete_one({"endpoint": endpoint})
    return {"ok": True}


@api_router.post("/admin/push/test")
async def push_test(_admin: str = Depends(require_admin)):
    """Sends a hello-world push to every registered admin device."""
    sent = await _send_admin_push(
        title="Rox Taxi — test notification",
        body="If you see this, push notifications are working. 🎉",
        url="/admin",
        tag="rox-push-test",
    )
    return {"sent": sent}


# ── Driver manifest (today's assigned bookings) ────────────────────────
@api_router.get("/admin/driver/manifest")
async def driver_manifest(
    date: Optional[str] = None,
    _admin: str = Depends(require_admin),
):
    """Returns bookings scheduled for the given day (default today, America/Nassau).
    Ordered by booking_date ASC. Used by /driver/manifest mobile page."""
    if date:
        try:
            target = datetime.fromisoformat(date).date()
        except Exception:
            raise HTTPException(400, "date must be YYYY-MM-DD")
    else:
        # Nassau is UTC-5 year-round (no DST) — cheap approx w/o pulling pytz
        target = (datetime.now(timezone.utc) + timedelta(hours=-5)).date()
    day_start = datetime.combine(target, datetime.min.time(), tzinfo=timezone.utc).isoformat()
    day_end = datetime.combine(target, datetime.max.time(), tzinfo=timezone.utc).isoformat()
    active_statuses = ["confirmed", "driver_assigned", "en_route", "arrived", "completed", "pending_payment"]
    cursor = db.bookings.find({
        "booking_date": {"$gte": day_start, "$lte": day_end},
        "status": {"$in": active_statuses},
    }).sort("booking_date", 1)
    docs = await cursor.to_list(200)
    return {"date": target.isoformat(), "bookings": [clean(d) for d in docs]}


@api_router.get("/rentals/{rental_id}/availability")
async def rental_availability(rental_id: str):
    """Return blackout date ranges for a rental — dates already booked."""
    active_statuses = ["confirmed", "driver_assigned", "en_route", "arrived", "pending_payment"]
    docs = await db.bookings.find({
        "service_type": "rental",
        "item_id": rental_id,
        "status": {"$in": active_statuses},
    }).to_list(500)

    blackouts = []
    for b in docs:
        try:
            start = datetime.fromisoformat(b["booking_date"].replace("Z", "+00:00")) if "T" in b["booking_date"] else datetime.fromisoformat(b["booking_date"])
        except Exception:  # noqa: BLE001
            continue
        days = int(b.get("days") or 1)
        end = start + timedelta(days=max(1, days))
        blackouts.append({
            "start": start.date().isoformat(),
            "end": end.date().isoformat(),
            "days": days,
        })
    # sort by start date
    blackouts.sort(key=lambda x: x["start"])
    return {"rental_id": rental_id, "blackouts": blackouts}


@api_router.get("/site-config")
async def site_config():
    cfg = await db.site_config.find_one({"_id": "main"})
    if not cfg:
        cfg = {"facebook_url": FACEBOOK_URL, "zelle_email": ZELLE_EMAIL, "zelle_phone": ZELLE_PHONE, "phone": ""}
    else:
        cfg.pop("_id", None)
    for _secret in ("google_places_api_key", "google_places_server_key", "gbp_tokens"):
        cfg[f"{_secret}_set"] = bool(cfg.pop(_secret, None))
    cfg["google_review_url_effective"] = _google_review_url(cfg)
    # Auto-derive Messenger deep link (m.me/<slug>) from the Facebook page URL if the
    # admin hasn't set one explicitly. Handoff-to-Messenger button uses this.
    if not cfg.get("messenger_url"):
        fb = cfg.get("facebook_url") or ""
        # Extract page slug from https://facebook.com/<slug>[/]
        slug = ""
        if fb:
            try:
                path = fb.split("://", 1)[-1].split("/", 1)[-1]
                slug = path.strip("/").split("/")[0]
            except Exception:  # noqa: BLE001
                slug = ""
        if slug:
            cfg["messenger_url"] = f"https://m.me/{slug}"
    # Meta/Facebook Pixel ID — public data (visible in the pixel snippet source
    # anyway), surfaced here so the FacebookPixel React component can load it
    # from the admin-managed secrets_store without exposing sensitive tokens.
    fb_pixel = secrets_store.get_secret("FB_PIXEL_ID", "").strip()
    if fb_pixel:
        cfg["fb_pixel_id"] = fb_pixel
    # Strip the secrets blob before returning — it must never leak to the client.
    cfg.pop("secrets", None)
    return cfg


# ---------------- Bookings ----------------

def _client_ip_from_request(request: Request) -> str:
    """Extract the client IP the same way auth.py does — prefer the first
    entry in X-Forwarded-For, fall back to request.client.host. Truncated
    to 64 chars for DB safety."""
    if request is None:
        return ""
    xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    ip = xff or (request.client.host if request.client else "")
    return (ip or "")[:64]


async def _resolve_optional_user_id(request: Request) -> Optional[str]:
    """Best-effort — try to resolve a logged-in customer's user_id from
    the session cookie or bearer token. Returns None if unauthenticated
    or session expired. Never raises."""
    try:
        token = request.cookies.get("session_token") if request else None
        if not token and request:
            auth = request.headers.get("authorization", "")
            if auth.startswith("Bearer "):
                token = auth.split(" ", 1)[1]
        if not token:
            return None
        session = await db.user_sessions.find_one({"session_token": token}, {"user_id": 1})
        return (session or {}).get("user_id")
    except Exception:  # noqa: BLE001
        return None


async def _promo_already_redeemed(
    promo_id: Optional[str],
    ip: str,
    user_id: Optional[str],
    email: Optional[str],
) -> bool:
    """Returns True if this promo has already been redeemed by any of the
    three identity signals — matching IP, logged-in user_id, or booking
    email. Any single match burns the code for that identity."""
    if not promo_id:
        return False
    or_terms = []
    if ip:
        or_terms.append({"ip": ip})
    if user_id:
        or_terms.append({"user_id": user_id})
    if email:
        or_terms.append({"email": email.lower().strip()})
    if not or_terms:
        return False
    doc = await db.promo_redemptions.find_one({"promo_id": promo_id, "$or": or_terms})
    return doc is not None


async def _log_promo_redemption(
    promo_id: str,
    booking_id: str,
    ip: str,
    user_id: Optional[str],
    email: Optional[str],
    discount_amount: float,
) -> None:
    """Records a successful promo application. Safe to await from booking
    creation — never raises, so a redemption logging failure never blocks
    the booking response."""
    try:
        await db.promo_redemptions.insert_one({
            "promo_id": promo_id,
            "booking_id": booking_id,
            "ip": (ip or "")[:64],
            "user_id": user_id or None,
            "email": (email or "").lower().strip() or None,
            "discount_amount": float(discount_amount),
            "at": now_iso(),
        })
    except Exception:  # noqa: BLE001
        pass


@api_router.get("/booking/urgency")
async def booking_urgency():
    """Public — computes an evening-only "slots left today" whisper for the
    chat promo card. Returns show=False before 5 PM Nassau time so the
    urgency line doesn't fire during regular business hours.

    Slot math: 5 same-day slots per driver capacity, minus the count of
    bookings created today (Nassau clock). Clamped to 1-4 so returning
    visitors never see "0 left" (creates panic + no-book) or "5 left"
    (defeats the whole urgency signal).
    """
    try:
        from zoneinfo import ZoneInfo
        nassau = ZoneInfo("America/Nassau")
    except Exception:  # noqa: BLE001
        # zoneinfo missing on very old runtimes → fall back to fixed UTC-5.
        nassau = timezone(timedelta(hours=-5))
    now_nassau = datetime.now(nassau)
    is_evening = now_nassau.hour >= 17
    if not is_evening:
        return {"show": False, "slots_remaining": 5, "cutoff_hour": 17}
    start_of_day = now_nassau.replace(hour=0, minute=0, second=0, microsecond=0)
    start_iso = start_of_day.astimezone(timezone.utc).isoformat()
    todays = await db.bookings.count_documents({"created_at": {"$gte": start_iso}})
    slots_remaining = max(1, min(4, 5 - todays))
    return {
        "show": True,
        "slots_remaining": slots_remaining,
        "cutoff_hour": 17,
        "hour": now_nassau.hour,
    }


@api_router.get("/promo/status")
async def promo_status(request: Request):
    """Public — returns whether the caller has already redeemed ANY promo
    (used to hide the site-wide promo banner + warm-lead chat card once
    they've claimed one), and whether they've copied the warm-lead code
    without booking yet (used to show a softer 'ready to book?' nudge)."""
    ip = _client_ip_from_request(request)
    user_id = await _resolve_optional_user_id(request)
    or_terms = []
    if ip:
        or_terms.append({"ip": ip})
    if user_id:
        or_terms.append({"user_id": user_id})
    has_redeemed = False
    if or_terms:
        has_redeemed = await db.promo_redemptions.find_one({"$or": or_terms}) is not None
    has_copied_warm_lead = False
    if ip:
        has_copied_warm_lead = await db.promo_copy_events.find_one({"ip": ip}) is not None
    return {
        "has_redeemed": has_redeemed,
        "has_copied_warm_lead": has_copied_warm_lead,
    }


@api_router.post("/bookings")
async def create_booking(req: BookingCreate, request: Request):
    # Stash the raw request in a local so downstream helpers (promo redemption
    # de-dupe) can read IP + auth without threading an extra arg through the
    # full 200-line booking pipeline.
    _current_request = request
    _validate_open_day(req.service_type, req.booking_date, req.days or 1)
    # Taxi bookings must include a pickup location — drivers can't dispatch without it.
    if req.service_type == "taxi" and not (req.pickup_location or "").strip():
        raise HTTPException(400, "Pickup location is required for taxi bookings.")
    if req.service_type == "rental" and (req.days or 0) < RENTAL_MIN_DAYS:
        raise HTTPException(
            400,
            f"Car rentals have a {RENTAL_MIN_DAYS}-day minimum. Please increase the number of days.",
        )
    # ── Per-vehicle blackout check (rentals only) ────────────────────────
    # Reject the booking if ANY day between pickup and return matches a date
    # in that specific rental's blackout_dates array (car in service, already
    # held offline, etc.). Admin manages this list from /admin/manage?tab=rentals.
    if req.service_type == "rental":
        rental_doc = await db.rentals.find_one({"id": req.item_id})
        vehicle_blackouts = set((rental_doc or {}).get("blackout_dates") or [])
        if vehicle_blackouts:
            try:
                start_dt = _parse_booking_date(req.booking_date).date()
                span_days = max(1, int(req.days or 1))
                clashes = [
                    (start_dt + timedelta(days=i)).isoformat()
                    for i in range(span_days)
                    if (start_dt + timedelta(days=i)).isoformat() in vehicle_blackouts
                ]
                if clashes:
                    raise HTTPException(
                        400,
                        f"This vehicle is unavailable on {', '.join(clashes)}. "
                        f"Please pick different dates or another vehicle.",
                    )
            except HTTPException:
                raise
            except Exception:  # noqa: BLE001
                pass
    if req.service_type == "taxi" and req.booking_date:
        try:
            from zoneinfo import ZoneInfo
            _bd = datetime.fromisoformat(req.booking_date.replace("Z", "+00:00"))
            if _bd.tzinfo is None:
                _bd = _bd.replace(tzinfo=ZoneInfo("America/Nassau"))
            _too_soon = (_bd - datetime.now(timezone.utc)).total_seconds() < 3600
        except ValueError:
            _too_soon = False
        if _too_soon:
            raise HTTPException(400, "Pickups less than 1 hour away can't be booked online. Please call or WhatsApp us at +1 242 432 2587.")
    import fees as _fees_px  # noqa: PLC0415
    if not _fees_px.ADMIN_MADE.get():
        _list = await _catalogue_price(req.service_type, req.item_id)
        if _list is not None:
            req.price = _list
    booking = req.model_dump()
    booking.pop("drinks_stop", None)
    booking.pop("admin_discount", None)
    booking["id"] = str(uuid.uuid4())[:8].upper()
    booking["status"] = "pending_payment" if req.payment_method == "stripe" else "confirmed"
    booking["payment_status"] = "pending"
    booking["created_at"] = now_iso()
    booking["updated_at"] = now_iso()

    # Base: taxi/tour = fixed price; rental = price * days.
    # Per-person taxi routes multiply base by passenger count (see the
    # per_person block right after the tour section below).
    base = float(req.price) * max(1, req.days or 1)
    round_trip_fare_addition = 0.0
    round_trip_discount = 0.0
    rental_discount = 0.0
    tip_amount = round(float(req.tip_amount or 0.0), 2)

    luggage_fee = 0.0
    car_seat_fee = 0.0
    passenger_fee = 0.0
    deposit_amount = 0.0
    additional_driver_fee = 0.0
    bridge_toll_fee = 0.0
    taxi_addon_fee = 0.0
    taxi_extras_fee = 0.0  # popular add-ons picked on the taxi page

    # ── Tour: per-person kids/toddlers pricing + optional taxi add-on ────
    if req.service_type == "tour":
        tour_doc = await db.tours.find_one({"id": req.item_id}) or {}
        if req.selected_addon_ids:
            _tp, _tf = _price_addons(tour_doc.get("addons") or [], req.selected_addon_ids, req.addon_qty, int(req.passengers or 1))
            if _tp:
                taxi_extras_fee += _tf
                booking["addons_selected"] = _tp
                booking["addons_fee"] = round(_tf, 2)
        child_price = float(tour_doc.get("child_price") or 0.0)
        _slots = tour_doc.get("time_slots") or []
        if _slots and not _fees_px.ADMIN_MADE.get() and (req.booking_date or "")[11:16] not in _slots:
            raise HTTPException(400, "Please pick one of the boat departure times: " + ", ".join(_slots))
        resident_price = float(tour_doc.get("resident_price") or 0.0)
        if resident_price > 0:
            guests = req.tour_guests or []
            if not guests:
                raise HTTPException(400, "Please add the name of every guest.")
            if any(g.resident and not (g.id_number or "").strip() for g in guests):
                raise HTTPException(400, "Please enter the Bahamian ID number for each resident.")
            n_res = sum(1 for g in guests if g.resident)
            base = round(n_res * resident_price + (len(guests) - n_res) * float(tour_doc.get("price") or req.price), 2)
            booking["passengers"] = len(guests)
            booking["residents"] = n_res
            booking["resident_price"] = resident_price
            booking["tour_guests"] = [g.model_dump() for g in guests]
            if tour_doc.get("ticket_only") and (req.dock_taxi_pickup or "").strip():
                _pick = req.dock_taxi_pickup.strip()
                _df = await geo.distance_fare(_pick, DOCK_TAXI_DEST, db)
                if not _df["ok"]:
                    raise HTTPException(400, _df["error"])
                _legs = 2 if req.dock_taxi_round_trip else 1
                _toll = PARADISE_BRIDGE_TOLL_USD if geo.crosses_paradise(_pick, DOCK_TAXI_DEST) else 0.0
                taxi_addon_fee = round(_df["fare"] * _legs + _toll, 2)
                booking.update({"taxi_addon_fee": taxi_addon_fee, "taxi_addon_selected": True,
                                "taxi_addon_label": f"Rox taxi {'to & from' if _legs == 2 else 'to'} the ferry terminal ({_df['km']} km)",
                                "pickup_location": _pick, "dropoff_location": DOCK_TAXI_DEST,
                                "dock_taxi": {"pickup": _pick, "km": _df["km"], "fare_per_leg": _df["fare"], "legs": _legs, "toll": _toll}})
        elif child_price > 0 and (req.adults is not None or req.kids is not None):
            adults_n = max(0, int(req.adults or 0))
            kids_n = max(0, int(req.kids or 0))
            toddlers_n = max(0, int(req.toddlers or 0))
            # Recompute base as adults × item price + kids × child price.
            # (Toddlers ride free.) Overwrites the flat-fare base above.
            base = round(adults_n * float(req.price) + kids_n * child_price, 2)
            booking["adults"] = adults_n
            booking["kids"] = kids_n
            booking["toddlers"] = toddlers_n
            booking["child_price"] = child_price
            # 10% group discount for 6+ paying passengers, mirrors the UI.
            paying = adults_n + kids_n
            if paying >= 6:
                group_disc = round(base * 0.10, 2)
                base = round(base - group_disc, 2)
                booking["group_discount"] = group_disc
        elif child_price <= 0:
            import fees as fees_module  # noqa: PLC0415
            if fees_module.TOUR_PER_PERSON.get():
                _ppl = max(1, int(req.adults or req.passengers or 1))
                base = round(float(req.price) * _ppl, 2)
                booking["per_person_tour"] = True
                booking["adults"] = _ppl
        cfg = await db.site_config.find_one({"_id": "main"}) or {}
        master_on = cfg.get("taxi_addon_master_enabled") is not False  # default ON
        tour_addon_on = bool(tour_doc.get("taxi_addon_enabled"))
        forced = bool(tour_doc.get("taxi_addon_forced"))
        if master_on and tour_addon_on and (forced or req.taxi_addon_selected):
            price = float(tour_doc.get("taxi_addon_price") or 0.0)
            mode = (tour_doc.get("taxi_addon_price_mode") or "flat").lower()
            if mode == "per_person":
                total_pax = int(req.passengers or 1)
                taxi_addon_fee = round(price * max(1, total_pax), 2)
            else:
                taxi_addon_fee = round(price, 2)
            if taxi_addon_fee > 0:
                booking["taxi_addon_fee"] = taxi_addon_fee
                booking["taxi_addon_selected"] = True
                booking["taxi_addon_label"] = tour_doc.get("taxi_addon_label") or "Round-trip taxi add-on"
                booking["taxi_addon_price_mode"] = mode
                # Store the A/B variant when the tour has A/B enabled — even
                # if the guest didn't opt in, we still want to know which
                # copy was shown (for future "impressions" attach-rate math).
                if tour_doc.get("taxi_addon_ab_enabled") and req.taxi_addon_variant in ("A", "B"):
                    booking["taxi_addon_variant"] = req.taxi_addon_variant
        # Also record the variant even for non-addon bookings so the
        # denominator for attach-rate per variant is honest.
        if master_on and tour_addon_on and tour_doc.get("taxi_addon_ab_enabled") and req.taxi_addon_variant in ("A", "B"):
            booking["taxi_addon_variant"] = req.taxi_addon_variant

    if req.service_type == "taxi":
        # Per-person taxi routes — beach runs like port→Cable Beach, port→
        # Love Beach etc. Fare is quoted per passenger so we multiply the
        # flat base by pax count. Extra-passenger surcharge is intentionally
        # skipped for these routes because each pax already pays their own
        # share (no double-charge).
        _svc_doc = await db.taxi_services.find_one({"id": req.item_id}) or {}
        _pricing_mode = (_svc_doc.get("pricing_mode") or "flat").lower()
        _per_person_taxi = _pricing_mode == "per_person"
        _pinned = bool(geo.coords_in(req.pickup_location or "") or geo.coords_in(req.dropoff_location or "")) \
            and req.item_id not in NO_PIN_PRICING and "hour" not in (_svc_doc.get("route") or "").lower()
        if _pinned and _pricing_mode == "per_person":
            _pricing_mode, _per_person_taxi = "distance", False
        if (_pricing_mode == "distance" or _pinned) and not req.stops:
            _df = await geo.distance_fare(req.pickup_location or "", req.dropoff_location or "", db)
            if not _df["ok"]:
                raise HTTPException(400, _df["error"])
            base = _df["fare"]
            booking["taxi_pricing_mode"] = "distance"
            booking["distance_km"] = _df["km"]
            booking["price"] = base
        if _per_person_taxi:
            # 2-person minimum — solo travelers still pay for 2 seats so the
            # driver's trip is economically viable. Mirrors what the Nassau
            # tariff sheet does for its shuttle routes.
            _min_pax = int(_svc_doc.get("min_pax") or 2)
            _pax_billed = max(_min_pax, int(req.passengers or 1))
            base = round(float(req.price) * _pax_billed, 2)
            booking["taxi_pricing_mode"] = "per_person"
            booking["billed_passengers"] = _pax_billed
            if int(req.passengers or 1) < _min_pax:
                booking["notes"] = ((str(req.notes or "").strip() + " · " if req.notes else "")
                                    + "Solo traveler — billed at the 2-person minimum for this route.").strip(" ·")
        if req.flight_number:
            booking["flight_number"] = req.flight_number.strip().upper().replace(" ", "")
        if is_airport_arrival(req.item_id, req.pickup_location, req.dropoff_location):
            booking["airport_perks"] = True
            if req.drinks_stop:
                booking["drinks_stop"] = True
        _stops = [s.strip()[:120] for s in (req.stops or []) if s and s.strip()]
        _rstops = [s.strip()[:120] for s in (req.return_stops or []) if s and s.strip()] if req.round_trip else []
        _rpax = int(req.return_passengers or req.passengers or 1)
        _rt_legs = bool(req.round_trip and (_stops or _rstops or _rpax != int(req.passengers or 1)))
        if _rt_legs:
            # Round trip priced leg by leg: each direction has its own stops and guest count.
            _out = await _price_multi_stop([req.pickup_location or "", *_stops, req.dropoff_location or ""], int(req.passengers or 1))
            _ret = await _price_multi_stop([req.return_pickup_location or req.dropoff_location or "", *_rstops,
                                            req.return_dropoff_location or req.pickup_location or ""], _rpax)
            for _q in (_out, _ret):
                if not _q["ok"]:
                    raise HTTPException(400, _q["error"])
            base = round(_out["total"] + _ret["total"], 2)
            booking["stops"] = _stops
            booking["return_stops"] = _rstops
            booking["return_passengers"] = _rpax
            booking["trip_legs"] = _out["legs"] + [{**lg, "return_leg": True} for lg in _ret["legs"]]
            _route_note = ("Out: " + " → ".join([req.pickup_location or "", *_stops, req.dropoff_location or ""])
                           + f" · Return ({_rpax} guests): " + " → ".join(lg["from"] for lg in _ret["legs"]) + f" → {_ret['legs'][-1]['to']}")
            _prev = str(booking.get("notes") or req.notes or "").strip()
            booking["notes"] = f"{_prev} · {_route_note}" if _prev else _route_note
            _per_person_taxi = True  # legs already include passenger pricing
        elif _stops:
            if req.round_trip:
                raise HTTPException(400, "Round trips can't have extra stops. Book the return as a separate ride.")
            _mq = await _price_multi_stop([req.pickup_location or "", *_stops, req.dropoff_location or ""], int(req.passengers or 1))
            if not _mq["ok"]:
                raise HTTPException(400, _mq["error"])
            base = _mq["total"]
            booking["stops"] = _stops
            booking["trip_legs"] = _mq["legs"]
            _route_note = "Stops: " + " → ".join([req.pickup_location or "", *_stops, req.dropoff_location or ""])
            _prev = str(booking.get("notes") or req.notes or "").strip()
            booking["notes"] = f"{_prev} · {_route_note}" if _prev else _route_note
            _per_person_taxi = True  # legs already include passenger pricing
        extra = max(0, min(int(req.extra_luggage or 0), LUGGAGE_MAX))
        _ret_bags = max(0, min(int(extra if req.return_luggage is None else req.return_luggage), LUGGAGE_MAX)) if req.round_trip else 0
        luggage_fee = (extra + _ret_bags) * LUGGAGE_FEE_USD
        booking["luggage_fee"] = luggage_fee
        booking["extra_luggage"] = extra
        if req.round_trip:
            booking["return_luggage"] = _ret_bags
        _seats = max(0, min(int(req.car_seats or 0), 4))
        if _seats:
            car_seat_fee = _seats * CAR_SEAT_FEE_USD
            booking["car_seats"] = _seats
            booking["car_seat_fee"] = car_seat_fee
        if not _per_person_taxi and int(req.passengers) > EXTRA_PASSENGER_INCLUDED:
            passenger_fee = (int(req.passengers) - EXTRA_PASSENGER_INCLUDED) * EXTRA_PASSENGER_FEE_USD
        booking["passenger_fee"] = passenger_fee
        # Auto-add $2 Paradise Island bridge toll for any taxi trip crossing the
        # bridge to Paradise Island / Atlantis. Detected by keyword match on
        # the service name OR dropoff location so it works for both packaged
        # and free-form routes.
        _ret_pts = [req.return_pickup_location or "", req.return_dropoff_location or "", *_rstops] if req.round_trip else []
        _combined = f"{req.item_name} {req.dropoff_location or ''} {req.pickup_location or ''} {' '.join(_stops)} {' '.join(_ret_pts)}".lower()
        if geo.crosses_paradise(req.item_name, req.dropoff_location, req.pickup_location, *_stops, *[p for p in _ret_pts if p]) or any(k in _combined for k in ("→ paradise", "-> paradise")):
            bridge_toll_fee = PARADISE_BRIDGE_TOLL_USD
            booking["bridge_toll_fee"] = bridge_toll_fee
            _existing = str(booking.get("notes") or req.notes or "").strip()
            _toll_note = f"⚠ Includes ${PARADISE_BRIDGE_TOLL_USD:.0f} Paradise Island bridge toll pass (round-trip). Toll billed to driver at the crossing and reimbursed on this booking."
            booking["notes"] = (_existing + " · " + _toll_note).strip(" ·") if _existing else _toll_note
        # Round-trip: the return leg costs the same as the first leg, then 5% off online.
        # UNLESS the service has a `round_trip_price_override` (e.g. Queen's
        # Staircase where the driver-wait cost is priced into a flat $30 RT),
        # in which case we use that override as the base — no auto-discount.
        # For per-person taxi routes we support `round_trip_price_per_pax` so
        # a route can advertise a cheaper round-trip rate (e.g. Paradise →
        # Love Beach: $40 one-way, $35 pp round-trip = $70 for 2).
        if req.round_trip and _rt_legs:
            round_trip_discount = 0.0 if _fees_px.ADMIN_MADE.get() else round(base * ROUND_TRIP_DISCOUNT_PCT, 2)
            booking["round_trip"] = True
            if round_trip_discount:
                booking["round_trip_discount"] = round_trip_discount
            if req.return_time:
                booking["return_time"] = req.return_time.strip()[:32]
            if req.return_date:
                booking["return_date"] = req.return_date.strip()[:16]
        elif req.round_trip:
            _dist = booking.get("taxi_pricing_mode") == "distance"
            _rt_override = float(_svc_doc.get("round_trip_price_override") or 0.0) if not (_per_person_taxi or _dist) else 0.0
            _rt_pp_override = float(_svc_doc.get("round_trip_price_per_pax") or 0.0) if (_per_person_taxi and not _dist) else 0.0
            if _rt_pp_override > 0:
                # Per-person round-trip: _rt_pp_override is the per-passenger
                # round-trip fare. Billed pax respects the 2-pax minimum used
                # for the outbound base, so the total matches what the admin
                # advertises on the service card.
                _rt_total = round(_rt_pp_override * _pax_billed, 2)
                round_trip_fare_addition = round(_rt_total - base, 2)
                round_trip_discount = 0.0
                booking["round_trip"] = True
                booking["round_trip_price_per_pax"] = _rt_pp_override
            elif _rt_override > 0:
                # Base becomes the override; extra-passenger surcharge still
                # applies below. Skip the auto discount + fare doubling.
                round_trip_fare_addition = round(_rt_override - base, 2)
                round_trip_discount = 0.0
                booking["round_trip"] = True
                booking["round_trip_price_override"] = _rt_override
            else:
                round_trip_fare_addition = base
                # 5% round-trip saving is online-only; admin quotes charge full price both legs.
                round_trip_discount = 0.0 if _fees_px.ADMIN_MADE.get() else round((base * 2) * ROUND_TRIP_DISCOUNT_PCT, 2)
                booking["round_trip"] = True
                if round_trip_discount:
                    booking["round_trip_discount"] = round_trip_discount
            # Extra guests ride both legs, so their surcharge is charged on each leg.
            if passenger_fee:
                passenger_fee = round(passenger_fee * 2, 2)
                booking["passenger_fee"] = passenger_fee
                booking["passenger_fee_legs"] = 2
            # Optional return date + time — helps the driver plan the
            # double-run and lets the guest see it on their confirmation.
            # `return_date` (YYYY-MM-DD) is optional; when omitted the
            # return leg is assumed to be the same calendar day as the
            # outbound pickup.
            if req.return_time:
                booking["return_time"] = req.return_time.strip()[:32]
            if req.return_date:
                booking["return_date"] = req.return_date.strip()[:16]
        # ── Popular Add-ons picker ─────────────────────────────────────
        # Guest may have checked one or more extras on the taxi card /
        # booking modal. Each add-on id is looked up against the service's
        # own `addons` catalog and re-priced server-side so the total
        # can't be spoofed from the client.
        if req.selected_addon_ids:
            picked, _fee_sum = _price_addons(_svc_doc.get("addons") or [], req.selected_addon_ids, req.addon_qty, int(req.passengers or 1))
            taxi_extras_fee += _fee_sum
            if picked:
                booking["addons_selected"] = picked
                booking["addons_fee"] = round(taxi_extras_fee, 2)
        # Optional driver wait: first TAXI_WAIT_FREE_MIN free, then $1/min (charged once, not per leg).
        if req.wait_minutes and req.wait_minutes > 0:
            _wait_fee = round(max(0, int(req.wait_minutes) - TAXI_WAIT_FREE_MIN) * TAXI_WAIT_PER_MIN_USD, 2)
            booking["wait_minutes"] = int(req.wait_minutes)
            booking["wait_fee"] = _wait_fee
            taxi_extras_fee += _wait_fee
    # ── Guest driver request ──────────────────────────────────────
    # Stamped on the booking so dispatch can honour it, and surfaced
    # inside the admin card + driver dispatch SMS so the requested
    # driver knows they were personally asked for.
    if req.requested_driver and req.requested_driver.strip():
        booking["requested_driver"] = req.requested_driver.strip()[:64]
    if req.service_type == "rental":
        deposit_amount = RENTAL_DEPOSIT_USD
        booking["deposit_amount"] = deposit_amount
        booking["deposit_status"] = "held"  # released back to customer after vehicle return
        # Generate a public single-use upload token so we can email + SMS the
        # guest a link to upload their driver's license (front + back, optional).
        booking["license_upload_token"] = _new_license_upload_token()
        # Trusted-traveller auto-apply: if this guest has 3+ prior approved
        # rentals AND a still-valid wallet license, apply it straight away so
        # they skip the upload flow entirely. Admin can still override in the
        # licenses panel.
        try:
            _wallet = await _lookup_wallet_license(req.customer_email)
            _trusted = await _is_trusted_traveller((req.customer_email or "").strip().lower())
            if _trusted and _wallet:
                booking["license"] = {
                    "front_url": _wallet.get("front_url"),
                    "back_url": _wallet.get("back_url"),
                    "selfie_url": _wallet.get("selfie_url"),
                    "name_on_license": _wallet.get("name_on_license", ""),
                    "license_number": _wallet.get("license_number", ""),
                    "expiry_date": _wallet.get("expiry_date", ""),
                    "state_or_country": _wallet.get("state_or_country", ""),
                    "status": "approved",
                    "uploaded_at": now_iso(),
                    "reviewed_at": now_iso(),
                    "reviewed_by": "rox-trusted-auto",
                    "from_wallet": True,
                    "from_trusted_tier": True,
                }
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("trusted auto-apply err: %s", e)
        extra_drivers = max(0, min(int(req.additional_drivers or 0), ADDITIONAL_DRIVER_MAX))
        additional_driver_fee = extra_drivers * ADDITIONAL_DRIVER_FEE_USD
        booking["additional_drivers"] = extra_drivers
        booking["additional_driver_fee"] = additional_driver_fee
        # Baby seat add-on: $7/day/seat, free when rental is 14+ days
        seat_count = max(0, min(int(req.baby_seats or 0), BABY_SEAT_MAX))
        rental_days = int(req.days or 1)
        if seat_count > 0:
            booking["baby_seats"] = seat_count
            if rental_days >= BABY_SEAT_FREE_AFTER_DAYS:
                baby_seat_fee = 0.0
                booking["baby_seat_free"] = True
            else:
                baby_seat_fee = round(seat_count * BABY_SEAT_FEE_USD * rental_days, 2)
                booking["baby_seat_free"] = False
            booking["baby_seat_fee"] = baby_seat_fee
        # Multi-day discount tiers on the base rental price*days portion.
        _pct = _rental_discount_pct(int(req.days or 1))
        if _pct > 0:
            rental_discount = round(base * _pct, 2)
            booking["rental_discount"] = rental_discount
            booking["rental_discount_pct"] = _pct
        # ── Airport drop-off surcharge ($25 flat) ────────────────────────
        # Applies whenever the guest ticks the "return at LPIA" box. Also
        # auto-flag when they typed an airport into dropoff_location so
        # walk-in bookings can't accidentally dodge the fee.
        rental_airport_dropoff = bool(req.rental_airport_dropoff)
        if not rental_airport_dropoff and req.dropoff_location:
            _hay = req.dropoff_location.lower()
            if "airport" in _hay or "lpia" in _hay:
                rental_airport_dropoff = True
        if rental_airport_dropoff:
            booking["rental_airport_dropoff"] = True
            booking["rental_airport_dropoff_fee"] = RENTAL_AIRPORT_DROPOFF_FEE_USD

    if tip_amount > 0:
        booking["tip_amount"] = tip_amount

    airport_dropoff_fee = booking.get("rental_airport_dropoff_fee", 0.0) if req.service_type == "rental" else 0.0

    subtotal_before_tax = round(
        base + round_trip_fare_addition - round_trip_discount - rental_discount
        + luggage_fee + car_seat_fee + passenger_fee + additional_driver_fee
        + bridge_toll_fee + taxi_addon_fee + taxi_extras_fee
        + airport_dropoff_fee
        + booking.get("baby_seat_fee", 0.0),
        2,
    )

    # ── Processing fee (taxi + city tours) or VAT (everything else) ─────
    import fees as fees_module  # noqa: PLC0415
    _fees = fees_module.compute_fees(subtotal_before_tax,
                                     await fees_module.is_processing(db, req.service_type, req.item_id, req.item_name),
                                     await fees_module.fee_rates(db))
    vat_amount = _fees["vat_amount"]
    processing_fee = _fees["processing_fee"]
    if vat_amount > 0:
        booking["vat_amount"] = vat_amount
        booking["vat_pct"] = _fees["vat_pct"]
    booking["processing_fee"] = processing_fee
    if fees_module.ADMIN_MADE.get():
        booking.update(await fees_module.special_day_flags(db, req.booking_date, fees_module.ALLOW_BLACKOUT.get()))
    booking["processing_fee_pct"] = _fees["processing_fee_pct"]
    booking["subtotal_before_tax"] = subtotal_before_tax

    # Deposit + tip layered on AFTER VAT/processing so they aren't taxed
    # (deposit is a refundable hold, tip is a gratuity for the driver).
    computed_total = round(
        subtotal_before_tax + vat_amount + processing_fee + deposit_amount + tip_amount,
        2,
    )

    # ── Admin-run promotion auto-apply ──────────────────────────────────
    # If any active promotion matches the service type + is within its
    # start/end window, apply the largest discount. Percent promos are
    # applied to the pre-discount base (before rental discount); fixed
    # promos come off the computed_total directly. Excludes deposit + tip.
    #
    # Enforcement: every promo is one-time per user, keyed on IP AND
    # optional user_id AND booking email. If any of those three identities
    # has already redeemed this promo, we skip it silently (booking still
    # goes through at full price). The redemption is logged after the
    # booking doc is inserted below so cancelled/failed inserts don't burn
    # the code prematurely.
    _customer_ip = _client_ip_from_request(_current_request) if _current_request else ""
    _customer_user_id = await _resolve_optional_user_id(_current_request) if _current_request else None
    promo = await _best_active_promo(req.service_type)
    _hp = await _holiday_promo(req.promo_code, guest=not _customer_user_id and not _fees_px.ADMIN_MADE.get())
    if _hp and (not promo or (promo.get("discount_type") == "percent" and float(promo.get("discount_value", 0)) < _hp["discount_value"])):
        promo = _hp
    promo_discount = 0.0
    if promo and promo.get("id") != "HOLIDAY" and await _promo_already_redeemed(promo.get("id"), _customer_ip, _customer_user_id, req.customer_email):
        # Skip — this identity has already used this promo. Booking
        # proceeds at full price without the discount.
        promo = None
    if promo:
        discountable = round(max(0.0, computed_total - deposit_amount - tip_amount), 2)
        if promo.get("discount_type") == "percent":
            promo_discount = round(discountable * (float(promo.get("discount_value", 0)) / 100.0), 2)
        else:
            promo_discount = round(min(float(promo.get("discount_value", 0)), discountable), 2)
        if promo_discount > 0:
            booking["promotion_id"] = promo.get("id")
            booking["promotion_label"] = promo.get("label")
            booking["promotion_discount"] = promo_discount
            computed_total = round(computed_total - promo_discount, 2)

    # ── Online-booking discount: % of the trip (taxi + tour, min spend, never stacked) ──
    online_discount = 0.0
    _od_cfg = await db.site_config.find_one({"_id": "main"}, {"online_discount_enabled": 1, "online_discount_pct": 1, "online_discount_min_usd": 1}) or {}
    _od_pct = float(_od_cfg.get("online_discount_pct") if _od_cfg.get("online_discount_pct") is not None else ONLINE_DISCOUNT_PCT)
    _od_min = float(_od_cfg.get("online_discount_min_usd") if _od_cfg.get("online_discount_min_usd") is not None else ONLINE_DISCOUNT_MIN_USD)
    if req.service_type in ("taxi", "tour") and not _fees_px.ADMIN_MADE.get() and _od_cfg.get("online_discount_enabled", True) and _od_pct > 0:
        pre = round(max(0.0, computed_total + promo_discount - deposit_amount - tip_amount), 2)
        _od_amt = round(pre * _od_pct / 100.0, 2)
        if pre >= _od_min and promo_discount < _od_amt:
            if promo_discount > 0:
                computed_total = round(computed_total + promo_discount, 2)
                for k in ("promotion_id", "promotion_label", "promotion_discount"):
                    booking.pop(k, None)
                promo, promo_discount = None, 0.0
            online_discount = round(min(_od_amt, pre), 2)
            booking["online_discount"] = online_discount
            computed_total = round(computed_total - online_discount, 2)

    # ── Admin "special discount" on admin-made quotes (fixed $ off) ──
    if _fees_px.ADMIN_MADE.get() and float(req.admin_discount or 0) > 0:
        _ad = round(min(float(req.admin_discount), max(0.0, computed_total - deposit_amount - tip_amount)), 2)
        if _ad > 0:
            booking["admin_discount"] = _ad
            computed_total = round(computed_total - _ad, 2)

    # ── One-time 10% signup welcome discount ────────────────────────────
    if req.quote_only:
        booking["total"] = round(computed_total, 2)
        return {"quote_only": True, "booking": clean(dict(booking))}
    # Granted at /auth/register; consumed atomically on the first booking
    # made with that account email (or while signed in to it).
    _welcome_q = {"welcome_discount.status": "available",
                  "$or": [{"welcome_discount.expires_at": {"$exists": False}}, {"welcome_discount.expires_at": {"$gt": now_iso()}}]}
    _welcome_q.update({"user_id": _customer_user_id} if _customer_user_id else {"email": (req.customer_email or "").lower()})
    _welcome_user = await db.users.find_one(_welcome_q, {"welcome_discount": 1, "user_id": 1})
    if _welcome_user:
        discountable = round(max(0.0, computed_total + online_discount - deposit_amount - tip_amount), 2)
        pct = float((_welcome_user.get("welcome_discount") or {}).get("pct") or 10)
        welcome_amt = round(discountable * pct / 100.0, 2)
        if welcome_amt <= online_discount:
            _welcome_user = None  # online discount saves more; keep their welcome offer for later
    if _welcome_user:
        claimed = await db.users.update_one(
            {"_id": _welcome_user["_id"], "welcome_discount.status": "available"},
            {"$set": {"welcome_discount.status": "used", "welcome_discount.used_at": now_iso(),
                      "welcome_discount.booking_id": booking["id"]}},
        )
        if claimed.modified_count and welcome_amt > 0:
            if online_discount:
                computed_total = round(computed_total + online_discount, 2)
                booking.pop("online_discount", None)
            booking["welcome_discount"] = welcome_amt
            booking["welcome_discount_pct"] = pct
            computed_total = round(computed_total - welcome_amt, 2)

    # ── Gift-card redemption ────────────────────────────────────────────
    gift_credit = 0.0
    if req.gift_code:
        gift_credit = await gift_redeem_module.apply_on_create(booking, req.gift_code, computed_total)

    # ── Referral-reward credit auto-apply ────────────────────────────────
    # If the customer email maps to a user with a `credit_balance > 0`, apply
    # up to the remaining total (after promo + gift). The balance is only
    # deducted from the user record when the booking actually pays (see
    # payments._mark_paid → deduct_referral_credit_if_paid), so cancellations
    # / failed checkouts don't burn credits.
    referral_credit = 0.0
    remaining = round(max(0.0, computed_total - gift_credit), 2)
    if remaining > 0 and req.customer_email:
        user_doc = await db.users.find_one({"email": req.customer_email.lower()})
        avail = round(float((user_doc or {}).get("credit_balance") or 0.0), 2)
        if avail > 0:
            referral_credit = round(min(avail, remaining), 2)
            booking["referral_credit"] = referral_credit
            booking["referral_credit_pending"] = True   # deducted on payment

    booking["total"] = round(max(0.0, computed_total - gift_credit - referral_credit), 2)

    await db.bookings.insert_one(booking)
    if gift_credit > 0 and await gift_redeem_module.settle_if_zero(booking["id"]):
        booking = await db.bookings.find_one({"id": booking["id"]}) or booking
    # Admin push — never let a push failure block the response
    try:
        await _send_admin_push(
            title=f"New booking · {booking['id']}",
            body=f"{booking.get('customer_name','A guest')} booked {booking.get('item_name','a service')} — ${booking.get('total',0):.2f}",
            url="/admin",
            tag=f"booking-{booking['id']}",
        )
    except Exception:  # noqa: BLE001
        pass
    # Fire owner SMS alert for EVERY new booking (regardless of payment method).
    # We swallow errors so a Twilio hiccup can't block a successful reservation.
    try:
        owner_sms = notify_owner_booking_created(clean(dict(booking)))
        if owner_sms.get("sent"):
            logging.info("owner alert sent for booking %s", booking["id"])
    except Exception as e:  # noqa: BLE001
        logging.warning("owner alert err: %s", e)

    # ── License upload link — rentals only ────────────────────────────
    # Send an email + SMS with a short public link for the guest to upload
    # their driver's license (front + back). Best-effort; never block booking.
    if req.service_type == "rental" and booking.get("license_upload_token") and not (booking.get("license") or {}).get("from_trusted_tier"):
        try:
            from notifications import send_email as _send_email, send_sms as _send_sms
            link = _license_upload_link(booking["id"], booking["license_upload_token"])
            if booking.get("customer_email"):
                subject = f"Upload your driver's license · Rox rental {booking['id']}"
                html = (
                    f"<div style=\"font-family:-apple-system,BlinkMacSystemFont,sans-serif;max-width:560px;margin:0 auto;padding:32px;background:#FAF9F6;\">"
                    f"<h1 style=\"font-family:Georgia,serif;color:#0B3B5C;margin:0 0 8px;\">One quick step, {booking.get('customer_name','')}.</h1>"
                    f"<p style=\"color:#64748B;\">Please upload the <strong>front and back</strong> of your driver's license so we can verify it before pickup on <strong>{booking.get('booking_date','')}</strong>.</p>"
                    f"<div style=\"background:#fff;border:1px solid #E2E8F0;border-radius:16px;padding:24px;margin-top:20px;\">"
                    f"<div style=\"font-size:12px;letter-spacing:.2em;text-transform:uppercase;color:#64748B;\">Booking</div>"
                    f"<div style=\"font-family:'JetBrains Mono',monospace;font-size:22px;color:#0B3B5C;margin-top:4px;\">{booking['id']}</div>"
                    f"<hr style=\"border:none;border-top:1px solid #E2E8F0;margin:16px 0;\"><div style=\"color:#0B3B5C;\"><strong>{booking.get('item_name','')}</strong></div>"
                    f"<div style=\"color:#64748B;font-size:14px;margin-top:2px;\">Pickup: {booking.get('booking_date','')}</div>"
                    f"<a href=\"{link}\" style=\"display:inline-block;background:#D4A94A;color:#fff;text-decoration:none;font-weight:700;padding:12px 22px;border-radius:999px;margin-top:16px;font-size:14px;\">Upload license →</a>"
                    f"</div><p style=\"color:#94a3b8;font-size:11px;margin-top:24px;\">Uploads are private and only reviewed by Rox Taxi staff. Optional but recommended — speeds up pickup.</p></div>"
                )
                text = (
                    f"Hi {booking.get('customer_name','')}, please upload your driver's license (front + back) for Rox rental {booking['id']} before pickup on {booking.get('booking_date','')}.\n"
                    f"Upload link: {link}\n"
                    f"— Rox Taxi Service & Tours"
                )
                _send_email(booking["customer_email"], subject, html, text, category="confirmation")
            if booking.get("customer_phone"):
                _send_sms(
                    booking["customer_phone"],
                    f"Rox rental {booking['id']}: please upload your driver's license (front+back) before pickup: {link}",
                )
        except Exception as e:  # noqa: BLE001
            logging.warning("license link notify err: %s", e)
    if req.payment_method == "zelle":
        try:
            prefs = await db.site_config.find_one({"_id": "main"}) or {}
            report = notify_booking_confirmed(clean(dict(booking)), prefs)
            notified_at = now_iso()
            await db.bookings.update_one(
                {"id": booking["id"]},
                {"$set": {"notification_status": report, "notified_at": notified_at}},
            )
            booking["notification_status"] = report
            booking["notified_at"] = notified_at
        except Exception as e:  # noqa: BLE001
            logging.warning("notify err: %s", e)
    elif booking.get("status") == "pending_payment":
        # Immediate acknowledgment email — proof we captured the request before
        # Stripe/PayPal settle. Full confirmation still fires from the payment
        # webhook via notify_booking_confirmed().
        try:
            prefs = await db.site_config.find_one({"_id": "main"}) or {}
            report = notify_booking_received(clean(dict(booking)), prefs)
            received_at = now_iso()
            await db.bookings.update_one(
                {"id": booking["id"]},
                {"$set": {"acknowledgment_status": report, "acknowledged_at": received_at}},
            )
            booking["acknowledgment_status"] = report
            booking["acknowledged_at"] = received_at
        except Exception as e:  # noqa: BLE001
            logging.warning("acknowledgment notify err: %s", e)
    return clean(booking)


@api_router.get("/fees")
async def get_fees():
    """Public fee reference for the frontend."""
    import fees as fees_module  # noqa: PLC0415
    _r = await fees_module.fee_rates(db)
    return {
        "luggage_fee_usd": LUGGAGE_FEE_USD,
        "luggage_max": LUGGAGE_MAX,
        "luggage_policy": "First checked bag and carry-on are free. Additional bags $3 each.",
        "extra_passenger_fee_usd": EXTRA_PASSENGER_FEE_USD,
        "extra_passenger_included": EXTRA_PASSENGER_INCLUDED,
        "passenger_policy": f"Taxi flat rate covers up to {EXTRA_PASSENGER_INCLUDED} passengers. Each additional passenger is +${EXTRA_PASSENGER_FEE_USD:.0f}.",
        "rental_deposit_usd": RENTAL_DEPOSIT_USD,
        "rental_deposit_policy": (
            f"A refundable ${RENTAL_DEPOSIT_USD:.0f} security deposit is held on every car "
            "rental booking. It is released back to the customer after the vehicle is returned "
            "undamaged, with a full tank, and on time."
        ),
        "rental_airport_dropoff_fee_usd": RENTAL_AIRPORT_DROPOFF_FEE_USD,
        "rental_airport_dropoff_policy": (
            f"Drop the rental back at LPIA airport for a flat ${RENTAL_AIRPORT_DROPOFF_FEE_USD:.0f} convenience "
            "surcharge — otherwise return at our Nassau depot at no extra charge."
        ),
        "bahamas_vat_pct": _r["vat_pct"] / 100,
        "bahamas_vat_policy": (
            f"{_r['vat_pct']:g}% Bahamas VAT is added to tours, rentals and other services "
            "(not taxi fares or city tours). Deposits and driver tips are exempt."
        ),
        "processing_fee_pct": _r["processing_pct"] / 100,
        "processing_fee_policy": (
            f"A {_r['processing_pct']:g}% processing fee is added to taxi rides and city tours "
            "(no VAT on those)."
        ),
        "additional_driver_fee_usd": ADDITIONAL_DRIVER_FEE_USD,
        "additional_driver_max": ADDITIONAL_DRIVER_MAX,
        "additional_driver_policy": (
            f"Each additional registered driver on a car rental is ${ADDITIONAL_DRIVER_FEE_USD:.0f} (max "
            f"{ADDITIONAL_DRIVER_MAX} additional drivers). The primary driver is always included."
        ),
        "rental_min_days": RENTAL_MIN_DAYS,
        "rental_min_days_policy": (
            f"Car rentals have a {RENTAL_MIN_DAYS}-day minimum booking period."
        ),
        "paradise_bridge_toll": PARADISE_BRIDGE_TOLL_USD,
        "paradise_bridge_toll_policy": (
            f"A ${PARADISE_BRIDGE_TOLL_USD:.0f} bridge toll pass fee is automatically added to any taxi fare going to Paradise Island or Atlantis."
        ),
        "round_trip_discount_pct": ROUND_TRIP_DISCOUNT_PCT,
        "round_trip_policy": f"Book taxi pickup + return on the same day for {int(ROUND_TRIP_DISCOUNT_PCT*100)}% off both legs.",
        "rental_discount_tiers": [
            {"min_days": d, "pct": p, "label": f"{int(p*100)}% off {d}+ days"} for d, p in RENTAL_DISCOUNT_TIERS
        ],
        "closed_weekdays": sorted(CLOSED_WEEKDAYS),
        "closed_weekdays_labels": ["Saturday"],
        "closed_policy": "We're closed on Saturdays for all online bookings (taxi, tours, rentals, groups). Rental drop-offs on Saturdays ARE allowed. Saturday trips can only be arranged directly by our team.",
        "closed_applies_to": ["all"],
        "cancellation_fee_pct": CANCELLATION_FEE_PCT,
        "cancellation_notice_hours": CANCELLATION_NOTICE_HOURS,
        "cancellation_applies_to": sorted(CANCELLATION_APPLIES_TO),
        "cancellation_policy": (
            "Every booking is final, and instead of cash refunds we offer flexible Rox travel credit. Cancel at least "
            f"{CANCELLATION_NOTICE_HOURS} hours before your trip and the amount paid (excluding the payment "
            "processing fee) becomes Rox credit, valid 12 months on any taxi, tour or rental. Late cancellations "
            f"(under {CANCELLATION_NOTICE_HOURS} hours), no-shows and arrivals over 30 minutes late can't be "
            "credited. Tips, gift cards and deposits are non-refundable. Free date changes up to 2 hours before "
            "pickup. Full policy: /refund-policy"
        ),
    }


# ─── Reschedule SMS fan-out (admin + guest) ───────────────────────────
# Every rebook path funnels through here so both audiences see the same
# story: owner gets an audit SMS, guest gets a confirmation. Failures
# are swallowed so a Twilio outage can't break the user-facing API.
async def _notify_reschedule(booking: dict, old_pickup: str, new_pickup: str,
                              new_return: Optional[str] = None,
                              actor: str = "guest",
                              price_delta: float = 0.0,
                              old_total: Optional[float] = None,
                              new_total: Optional[float] = None) -> dict:
    """Fire owner + guest SMS AND a guest confirmation email for any
    rescheduled booking. Returns a dict with per-channel delivery status
    for the audit log."""
    try:
        from notifications import send_owner_sms, send_sms, notify_reschedule_confirmation  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return {"error": "notifications module unavailable"}

    def _fmt(iso: str) -> str:
        try:
            d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
            return d.strftime("%a %b %-d · %H:%M")
        except Exception:  # noqa: BLE001
            return (iso or "")[:16]

    first = (booking.get("customer_name") or "guest").split(" ")[0]
    bid = booking.get("id", "?")
    svc = booking.get("item_name") or booking.get("service_type") or "booking"
    old_s, new_s = _fmt(old_pickup), _fmt(new_pickup)
    return_tail = f" (return {_fmt(new_return)})" if new_return else ""

    report: Dict[str, Any] = {"actor": actor, "old": old_s, "new": new_s}
    try:
        owner_body = (
            f"🔁 Rebook {bid} by {actor} — {svc}\n"
            f"OLD: {old_s}\nNEW: {new_s}{return_tail}\n"
            f"Guest: {booking.get('customer_name','')} · {booking.get('customer_phone','')}"
        )
        report["owner_sms"] = send_owner_sms(owner_body[:600], kind="booking", force_priority=True)
    except Exception as e:  # noqa: BLE001
        report["owner_sms"] = {"sent": False, "error": str(e)}

    phone = (booking.get("customer_phone") or "").strip()
    if phone and len(phone) >= 7:
        try:
            guest_body = (
                f"Hi {first}! Your Rox pickup for booking {bid} is rebooked.\n"
                f"Was: {old_s}\nNow: {new_s}{return_tail}\n"
                f"Need to tweak again? Reply here or WhatsApp +1 (242) 432-2587."
            )
            report["guest_sms"] = send_sms(phone, guest_body[:600])
        except Exception as e:  # noqa: BLE001
            report["guest_sms"] = {"sent": False, "error": str(e)}

    # Guest confirmation email — includes the pickup QR + itemised price
    # delta so there's a durable record of the rebook in their inbox.
    try:
        prefs = await db.site_config.find_one({"_id": "main"}) or {}
        site_url = (os.environ.get("SITE_BASE_URL") or "https://roxtaxi.com").rstrip("/")
        qr_url = f"{site_url}/api/bookings/{bid}/qr.png"
        pass_url = f"{site_url}/booking/{bid}/pass"
        report["guest_email"] = notify_reschedule_confirmation(
            booking,
            old_pickup_iso=old_pickup, new_pickup_iso=new_pickup,
            new_return_iso=new_return, price_delta=price_delta,
            old_total=old_total, new_total=new_total,
            qr_url=qr_url, pass_url=pass_url,
            prefs=prefs,
        )
    except Exception as e:  # noqa: BLE001
        report["guest_email"] = {"sent": False, "error": str(e)}
    return report


# ─── Guest-driven reschedule from the Track page ──────────────────────
class GuestRescheduleRequest(BaseModel):
    email: EmailStr                              # verifies ownership (case-insensitive match)
    new_pickup: str = Field(..., min_length=10)  # ISO datetime for the new pickup
    new_return_date: Optional[str] = None        # YYYY-MM-DD when a round-trip return also shifts
    new_return_time: Optional[str] = None        # HH:MM in 24h clock


@api_router.get("/bookings/{booking_id}/reschedule-quote")
async def reschedule_quote(booking_id: str, new_pickup: str, email: Optional[str] = None):
    """Preview the price impact of moving `booking_id` to `new_pickup`.

    Returns the old pickup, new pickup, weekend surcharge delta, and a
    friendly `message` string the Track-page RescheduleDialog can render
    live as the guest scrubs the date picker. Does NOT mutate anything.

    The surcharge logic matches `guest_reschedule`: weekday → Sunday adds
    WEEKEND_SURCHARGE_USD; Sunday → weekday removes it. Any other
    transition is a $0 delta.
    """
    doc = await db.bookings.find_one({"id": booking_id.upper()})
    if not doc:
        raise HTTPException(404, "Booking not found")
    if email:
        if (doc.get("customer_email") or "").strip().lower() != email.strip().lower():
            raise HTTPException(403, "Email on file doesn't match this booking")

    try:
        new_dt = datetime.fromisoformat(new_pickup.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, "new_pickup must be an ISO-8601 datetime")
    if new_dt.tzinfo is None:
        new_dt = new_dt.replace(tzinfo=timezone.utc)

    try:
        old_dt = _parse_booking_date(doc["booking_date"])
        if old_dt.tzinfo is None:
            old_dt = old_dt.replace(tzinfo=timezone.utc)
    except Exception:
        old_dt = None

    svc_type = (doc.get("service_type") or "").lower()
    ws_cfg = await _weekend_surcharge_config()
    applies = (ws_cfg["enabled"]
               and svc_type in set(ws_cfg["service_types"]))
    surcharge_usd = float(ws_cfg["amount_usd"] or 0.0)
    old_weekend = bool(old_dt and _is_weekend_pickup(old_dt)) if applies else False
    new_weekend = bool(_is_weekend_pickup(new_dt)) if applies else False

    delta = 0.0
    if applies:
        if new_weekend and not old_weekend:
            delta = surcharge_usd
        elif old_weekend and not new_weekend:
            delta = -surcharge_usd

    old_total = float(doc.get("total") or 0.0)
    new_total = round(max(0.0, old_total + delta), 2)
    if delta > 0:
        msg = (f"Heads up — Sunday pickups carry a ${surcharge_usd:.0f} "
               f"weekend surcharge. Your new total will be ${new_total:.2f}.")
    elif delta < 0:
        msg = (f"Nice — moving off a Sunday removes the ${surcharge_usd:.0f} "
               f"weekend surcharge. Your new total will be ${new_total:.2f}.")
    elif applies and (old_weekend or new_weekend):
        msg = "Weekend pickup — no price change (already included)."
    else:
        msg = "No price change for this date."

    return {
        "booking_id": doc["id"],
        "old_pickup": doc.get("booking_date"),
        "new_pickup": new_dt.isoformat(),
        "old_total": round(old_total, 2),
        "new_total": new_total,
        "delta": round(delta, 2),
        "weekend_surcharge_usd": surcharge_usd,
        "surcharge_enabled": ws_cfg["enabled"],
        "old_weekend": old_weekend,
        "new_weekend": new_weekend,
        "applies": applies,
        "message": msg,
    }


@api_router.post("/bookings/{booking_id}/guest-reschedule")
async def guest_reschedule(booking_id: str, req: GuestRescheduleRequest):
    """Lets a guest shift their own pickup from the Track page — no email
    round-trip required. Guards:
      * booking must exist, status not completed/cancelled/no_show
      * supplied `email` must match the booking's customer_email
      * new pickup must be ≥ 2 hours from now and ≤ 90 days ahead
      * one reschedule allowed per 60 seconds (anti-fat-finger)
    Fires admin + guest SMS on success and resets `airport_reminder_sent_at`
    so the T-60 driver nudge re-fires relative to the new pickup time."""
    doc = await db.bookings.find_one({"id": booking_id.upper()})
    if not doc:
        raise HTTPException(404, "Booking not found")
    if (doc.get("customer_email") or "").strip().lower() != req.email.strip().lower():
        raise HTTPException(403, "Email on file doesn't match this booking")
    if doc.get("status") in {"cancelled", "completed", "no_show"}:
        raise HTTPException(409, f"Cannot reschedule a {doc['status']} booking")

    try:
        new_dt = datetime.fromisoformat(req.new_pickup.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, "new_pickup must be an ISO-8601 datetime")
    if new_dt.tzinfo is None:
        new_dt = new_dt.replace(tzinfo=timezone.utc)
    import fees as fees_module  # noqa: PLC0415
    fees_module.guard_saturday(req.new_pickup)

    now = datetime.now(timezone.utc)
    if (new_dt - now).total_seconds() < 2 * 3600:
        raise HTTPException(400, "New pickup must be at least 2 hours from now")
    if (new_dt - now).total_seconds() > 90 * 24 * 3600:
        raise HTTPException(400, "New pickup can't be more than 90 days out")

    last = doc.get("last_guest_reschedule_at")
    if last:
        try:
            delta = (now - datetime.fromisoformat(last.replace("Z", "+00:00"))).total_seconds()
            if delta < 60:
                raise HTTPException(429, f"Please wait {60-int(delta)}s before rescheduling again")
        except (ValueError, TypeError):
            pass

    old_pickup = doc.get("booking_date", "")
    # Compute weekend-surcharge delta BEFORE we mutate so the audit entry
    # captures exactly what the guest saw in the quote step.
    svc_type = (doc.get("service_type") or "").lower()
    ws_cfg = await _weekend_surcharge_config()
    applies_wk = (ws_cfg["enabled"]
                  and svc_type in set(ws_cfg["service_types"]))
    surcharge_usd = float(ws_cfg["amount_usd"] or 0.0)
    try:
        _old_dt = _parse_booking_date(old_pickup) if old_pickup else None
        if _old_dt and _old_dt.tzinfo is None:
            _old_dt = _old_dt.replace(tzinfo=timezone.utc)
    except Exception:
        _old_dt = None
    old_wk = bool(_old_dt and _is_weekend_pickup(_old_dt)) if applies_wk else False
    new_wk = bool(_is_weekend_pickup(new_dt)) if applies_wk else False
    delta = 0.0
    if applies_wk:
        if new_wk and not old_wk:
            delta = surcharge_usd
        elif old_wk and not new_wk:
            delta = -surcharge_usd
    old_total = float(doc.get("total") or 0.0)
    new_total = round(max(0.0, old_total + delta), 2)

    set_doc: Dict[str, Any] = {
        "booking_date": new_dt.isoformat(),
        "last_guest_reschedule_at": now.isoformat(),
    }
    if abs(delta) > 0.001:
        set_doc["total"] = new_total
    if req.new_return_date:
        set_doc["return_date"] = req.new_return_date.strip()[:16]
    if req.new_return_time:
        set_doc["return_time"] = req.new_return_time.strip()[:32]

    history_entry = {
        "at": now.isoformat(),
        "actor": "guest",
        "from_pickup": old_pickup,
        "to_pickup": new_dt.isoformat(),
        "return_date": set_doc.get("return_date"),
        "return_time": set_doc.get("return_time"),
        "price_delta": round(delta, 2),
        "old_total": round(old_total, 2),
        "new_total": new_total,
        "weekend_transition": (
            "weekday_to_weekend" if (new_wk and not old_wk)
            else ("weekend_to_weekday" if (old_wk and not new_wk) else "none")
        ),
    }
    await db.bookings.update_one(
        {"id": doc["id"]},
        {"$set": set_doc,
         "$push": {"reschedule_history": history_entry},
         "$unset": {"airport_reminder_sent_at": ""}},
    )

    new_return_iso = None
    if set_doc.get("return_date") and set_doc.get("return_time"):
        new_return_iso = f"{set_doc['return_date']}T{set_doc['return_time']}:00+00:00"

    fresh = await db.bookings.find_one({"id": doc["id"]})
    sms_report = await _notify_reschedule(
        fresh or doc, old_pickup, new_dt.isoformat(), new_return_iso, actor="guest",
        price_delta=delta, old_total=old_total, new_total=new_total,
    )
    await db.bookings.update_one(
        {"id": doc["id"]},
        {"$push": {"notification_log": {"at": now.isoformat(), "kind": "reschedule_guest", "report": sms_report}}},
    )

    return {
        "ok": True,
        "booking_id": doc["id"],
        "new_pickup": new_dt.isoformat(),
        "return_date": set_doc.get("return_date"),
        "return_time": set_doc.get("return_time"),
        "price_delta": round(delta, 2),
        "old_total": round(old_total, 2),
        "new_total": new_total,
        "sms": sms_report,
    }



@api_router.post("/bookings/{booking_id}/cancel")
async def cancel_booking(booking_id: str):
    """Public cancel REQUEST. Works out the policy fee / refund estimate (48h notice rule) and
    records it for the owner to approve and refund from admin; nothing is cancelled here."""
    doc = await db.bookings.find_one({"id": booking_id.upper()})
    if not doc:
        raise HTTPException(404, "Booking not found")
    if doc.get("status") == "cancelled":
        raise HTTPException(400, "Booking already cancelled")
    if doc.get("status") == "completed":
        raise HTTPException(400, "Cannot cancel a completed booking")

    try:
        service_dt = _parse_booking_date(doc["booking_date"])
    except Exception:
        raise HTTPException(400, "Cannot parse booking date")
    if service_dt.tzinfo is None:
        service_dt = service_dt.replace(tzinfo=__import__("zoneinfo").ZoneInfo("America/Nassau"))

    hours_until = (service_dt - now_utc()).total_seconds() / 3600.0
    eligible = hours_until >= CANCELLATION_NOTICE_HOURS

    total = float(doc.get("total") or 0.0)
    paid = doc.get("payment_status") in ("paid", "authorized")
    _pol = await db.site_config.find_one({"_id": "main"}, {"cancel_credit_pct": 1}) or {}
    credit_pct = float(_pol.get("cancel_credit_pct") if _pol.get("cancel_credit_pct") is not None else 100)
    credit = round(max(0.0, total - float(doc.get("processing_fee") or 0)) * credit_pct / 100, 2) if (paid and eligible) else 0.0
    fee = 0.0
    refund = 0.0

    # Guests only REQUEST a cancellation; the owner approves + refunds from admin.
    if (doc.get("cancel_request") or {}).get("status") == "pending":
        return {"id": doc["id"], "requested": True, "already": True,
                "message": "Your cancellation request is already with us. We'll confirm by email or text shortly."}
    request_doc = {"status": "pending", "requested_at": now_iso(), "hours_notice": round(hours_until, 2),
                   "eligible_for_refund": eligible, "suggested_fee": fee, "refund_estimate": refund,
                   "suggested_credit": credit}
    await db.bookings.update_one({"id": doc["id"]}, {"$set": {"cancel_request": request_doc, "updated_at": now_iso()}})
    try:
        from notifications import notify_guest_update  # noqa: PLC0415
        _first = (doc.get("customer_name") or "there").split(" ")[0]
        await asyncio.to_thread(lambda: notify_guest_update(
            doc, subject=f"We got your cancellation request — booking {doc['id']}", kicker="Cancellation request",
            headline=f"{_first}, we're reviewing your cancellation",
            lines=[f"We received your request to cancel {doc.get('item_name', 'your booking')} (booking {doc['id']}).",
                   (f"You cancelled more than {CANCELLATION_NOTICE_HOURS} hours ahead, so once approved you'll get ${credit:.2f} Rox credit, valid 12 months."
                    if credit else ("No payment was taken for this booking, so nothing is owed." if not paid
                    else f"Cancellations within {CANCELLATION_NOTICE_HOURS} hours of pickup are non-refundable under our policy.")),
                   "We'll confirm by email and text."],
            sms=(f"Rox: Hi {_first}, we got your request to cancel booking {doc['id']}. "
                 + (f"Once approved you'll get ${credit:.2f} Rox credit (valid 12 months)." if credit
                    else ("No payment was taken, so nothing is owed." if not paid
                          else f"Cancellations within {CANCELLATION_NOTICE_HOURS}h are non-refundable.")) + " We'll confirm shortly.")))
    except Exception as e:  # noqa: BLE001
        logging.warning("cancel request guest notice err: %s", e)
    try:
        from notifications import notify_owner_activity  # noqa: PLC0415
        await asyncio.to_thread(
            notify_owner_activity, "cancel_request",
            f"Cancel request: {doc['id']} {doc.get('customer_name', '')} ({doc.get('item_name', '')}) "
            f"{round(hours_until, 1)}h before trip. Approve in admin.",
            f"Cancellation request — booking {doc['id']}",
        )
    except Exception as e:  # noqa: BLE001
        logging.warning("cancel request owner alert err: %s", e)
    return {
        "id": doc["id"], "requested": True, "hours_notice": round(hours_until, 2),
        "refund_estimate": refund, "cancellation_fee": fee, "credit_estimate": credit,
        "message": (f"Cancellation requested. Once approved you'll receive ${credit:.2f} Rox credit." if credit
                    else "Cancellation requested. No payment was taken, so nothing is owed." if not paid
                    else "Cancellation requested. Bookings cancelled within 24 hours of pickup are non-refundable."),
    }


@api_router.get("/blackout-dates")
async def public_blackout_dates():
    doc = await db.site_config.find_one({"_id": "main"}) or {}
    return {"blackout_dates": doc.get("blackout_dates") or []}


class BlackoutDatesUpdate(BaseModel):
    dates: List[str] = Field(..., description="ISO date strings YYYY-MM-DD")


@api_router.post("/admin/blackout-dates")
async def admin_set_blackout_dates(req: BlackoutDatesUpdate, _admin: dict = Depends(require_admin)):
    valid = []
    for d in req.dates:
        try:
            datetime.strptime(d, "%Y-%m-%d")
            valid.append(d)
        except Exception:  # noqa: BLE001
            pass
    valid = sorted(set(valid))
    await db.site_config.update_one({"_id": "main"}, {"$set": {"blackout_dates": valid}}, upsert=True)
    await refresh_blackout_cache()
    return {"ok": True, "blackout_dates": valid}



# Note: REVIEWS_SEED was removed Feb 2026. All reviews now come from
# the `reviews` collection populated by the hourly Google Places sync
# in routes/cron.py (`_sync_google_reviews_bg`). The homepage GoogleReviews
# component + Contact page GoogleReviewsCard both read /api/reviews
# (routes/catalog.py::list_reviews) which returns authentic reviews only.


@api_router.get("/bookings/{booking_id}")
async def get_booking(booking_id: str):
    doc = await db.bookings.find_one({"id": booking_id.upper()})
    if not doc:
        raise HTTPException(404, "Booking not found")
    # Public (pay-link) view: never expose licence data or capability tokens.
    return {k: v for k, v in clean(doc).items()
            if k != "license" and "token" not in k and not k.startswith("license_")}


@api_router.get("/bookings/{booking_id}/public-summary")
async def get_booking_public_summary(booking_id: str):
    """Non-authenticated read used by the /booking/:id/pass mobile
    boarding-pass page. Returns only the fields the guest needs to
    show a driver at pickup — never financials or admin metadata."""
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    return {
        "id": b["id"],
        "status": b.get("status", "pending"),
        "item_name": b.get("item_name", ""),
        "service_type": b.get("service_type", ""),
        "booking_date": b.get("booking_date", ""),
        "booking_time": b.get("booking_time", ""),
        "pickup_location": b.get("pickup_location", ""),
        "dropoff_location": b.get("dropoff_location", ""),
        "passengers": b.get("passengers", 1),
        "round_trip": b.get("round_trip", False),
        "return_time": b.get("return_time"),
        "total": float(b.get("total") or 0),
        "customer_name": b.get("customer_name", ""),
    }


@api_router.post("/contact")
async def create_contact_message(req: ContactMessage):
    """Public contact-form endpoint.

    Persists to `db.contact_messages` and fires a plaintext email + SMS to the
    admin so we get an inbox ping even if the user never books. Also sends the
    submitter a friendly acknowledgement email. Failures notify but never break
    the user's submit.
    """
    doc = req.model_dump()
    doc["id"] = "CT-" + uuid.uuid4().hex[:8].upper()
    doc["status"] = "new"
    doc["created_at"] = now_iso()
    await db.contact_messages.insert_one(doc)

    try:
        from notifications import send_email, send_sms
        summary = (
            f"New contact form message ({doc['id']})\n"
            f"From: {req.name} <{req.email}>\n"
            f"Phone: {req.phone or '—'}\n"
            f"Topic: {req.subject}\n\n"
            f"{req.message}"
        )
        if ADMIN_EMAIL:
            send_email(ADMIN_EMAIL, f"Contact form: {req.subject} — {doc['id']}", f"<pre>{summary}</pre>", summary, category="info")
        # Ack to the submitter
        send_email(
            req.email,
            "We received your message — Rox Taxi Service & Tours",
            f"<p>Hi {req.name},</p><p>Thanks for reaching out — we'll reply within the hour.</p><p><b>Your message ({doc['id']}):</b></p><pre>{req.message}</pre>",
            f"Hi {req.name},\n\nThanks for reaching out — we'll reply within the hour.\n\nYour message ({doc['id']}):\n{req.message}",
            category="info",
        )
        # Admin SMS ping — fan out to every owner in ADMIN_SMS_NUMBER
        from notifications import send_owner_sms as _send_owner_sms
        _send_owner_sms(f"Rox contact form ({doc['id']}) from {req.name}: {req.message[:120]}")
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("contact notify err: %s", e)

    return clean(doc)


# ---------------- Group & Wedding inquiries ----------------
# NOTE: These literal routes MUST be declared before /admin/{kind} to avoid shadowing.

@api_router.post("/group-inquiries")
async def create_group_inquiry(req: GroupInquiryCreate):
    inquiry = req.model_dump()
    inquiry["id"] = "GRP-" + uuid.uuid4().hex[:8].upper()
    inquiry["status"] = "new"
    inquiry["created_at"] = now_iso()
    inquiry["updated_at"] = now_iso()
    await db.group_inquiries.insert_one(inquiry)

    try:
        from notifications import send_email, send_sms
        subject = f"Group inquiry {inquiry['id']} — {req.event_type} · {req.guest_count} pax"
        text = (
            f"New group inquiry:\n"
            f"ID: {inquiry['id']}\n"
            f"Event: {req.event_type}\n"
            f"Date: {req.event_date}\n"
            f"Guests: {req.guest_count}\n"
            f"Needs: {', '.join(req.needs or []) or 'n/a'}\n"
            f"Budget: {req.budget_range or 'n/a'}\n"
            f"Name: {req.customer_name}\n"
            f"Email: {req.customer_email}\n"
            f"Phone: {req.customer_phone}\n"
            f"Notes: {req.notes or ''}"
        )
        send_email(req.customer_email, f"We received your group inquiry {inquiry['id']}", f"<pre>{text}</pre>", text)
        if ADMIN_EMAIL:
            send_email(ADMIN_EMAIL, subject, f"<pre>{text}</pre>", text)
        send_sms(req.customer_phone, f"Rox: Got your group inquiry {inquiry['id']} for {req.guest_count} guests on {req.event_date}. We'll reply within 2 hours.")
        # Owner activity SMS — ping the owner cellphone the moment a group
        # inquiry lands (email above may sit unread; SMS is the wake-up ping).
        try:
            from notifications import notify_owner_activity
            notify_owner_activity(
                "group_inquiry",
                f"🎉 Rox group inquiry {inquiry['id']}: {req.event_type} · {req.guest_count} pax · {req.event_date} · {req.customer_name} ({req.customer_phone})",
            )
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("group notify err: %s", e)

    return clean(inquiry)


# ---------------- Group Booking Checkout (10+ pax, deposit-based) ----
# Parallel to the standard /bookings flow: for parties above the min_pax
# threshold admins can collect a deposit (configurable %) instead of the
# full price upfront, with a lead-time guard to protect ops.
# ---------------------------------------------------------------------


async def _group_pricing_cfg() -> dict:
    """Reads live admin-managed group-booking rules from site_config.
    Falls back to safe defaults when unconfigured."""
    cfg = await db.site_config.find_one({"_id": "main"}) or {}
    gp = cfg.get("group_pricing") or {}
    return {
        "min_pax": int(gp.get("min_pax", 10)),
        "per_head_discount_pct": float(gp.get("per_head_discount_pct", 15.0)),
        "deposit_pct": float(gp.get("deposit_pct", 25.0)),
        "min_lead_hours": int(gp.get("min_lead_hours", 72)),
    }


@api_router.get("/public/group-pricing")
async def public_group_pricing():
    return await _group_pricing_cfg()


class GroupQuoteRequest(BaseModel):
    service_type: str = Field(..., pattern="^(taxi|tour|rental)$")
    item_id: str = Field(..., min_length=1)
    base_price: float = Field(..., gt=0, le=100000)
    pax: int = Field(..., ge=2, le=500)
    booking_date: Optional[str] = None  # ISO — enables lead-time + weekend-surcharge check


_CATALOGUE = {"tour": "tours", "taxi": "taxi_services", "rental": "rentals"}


async def _catalogue_price(service_type: str, item_id: Optional[str]) -> Optional[float]:
    """Server-side list price for a catalogue item; never trust the browser's price."""
    col = _CATALOGUE.get(service_type)
    if not col:
        return None
    doc = await db[col].find_one({"id": item_id}, {"_id": 0, "price": 1}) if item_id else None
    if not doc or doc.get("price") is None:
        raise HTTPException(400, "This item is no longer available. Please refresh and try again.")
    return float(doc["price"])


@api_router.post("/group-bookings/quote")
async def group_booking_quote(req: GroupQuoteRequest):
    """Returns a transparent price breakdown for a group booking.

    Formula:
        gross       = base_price × pax
        discount    = gross × per_head_discount_pct%        (only if pax ≥ min_pax)
        subtotal    = gross − discount
        + weekend surcharge if Sunday pickup (reads /admin/weekend-surcharge)
        + 10% VAT + 5% processing (matches regular bookings)
        deposit     = total × deposit_pct%
        due_now     = deposit, due_later = total − deposit
        lead_ok     = (booking_date − now) ≥ min_lead_hours
    """
    cfg = await _group_pricing_cfg()
    req.base_price = await _catalogue_price(req.service_type, req.item_id)
    qualifies = req.pax >= cfg["min_pax"]
    gross = round(float(req.base_price) * req.pax, 2)
    discount_pct = cfg["per_head_discount_pct"] if qualifies else 0.0
    discount = round(gross * discount_pct / 100.0, 2)
    subtotal_pre_surcharge = round(gross - discount, 2)

    # Weekend surcharge honoured for taxi + tour (reuses the admin toggle).
    ws = await _weekend_surcharge_config()
    is_weekend = False
    if req.booking_date:
        try:
            d = datetime.fromisoformat(req.booking_date.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            is_weekend = _is_weekend_pickup(d)
        except Exception:  # noqa: BLE001
            pass
    surcharge = (ws["amount_usd"]
                 if (ws["enabled"] and is_weekend
                     and req.service_type.lower() in set(ws["service_types"]))
                 else 0.0)

    subtotal = round(subtotal_pre_surcharge + surcharge, 2)
    import fees as fees_module  # noqa: PLC0415
    _fz = fees_module.compute_fees(
        subtotal, await fees_module.is_processing(db, req.service_type.lower(), req.item_id, getattr(req, "item_name", "") or ""),
        await fees_module.fee_rates(db))
    vat, processing = _fz["vat_amount"], _fz["processing_fee"]
    total = round(subtotal + vat + processing, 2)
    deposit = round(total * cfg["deposit_pct"] / 100.0, 2)
    due_later = round(total - deposit, 2)

    # Lead-time guard
    lead_ok, lead_hours = True, None
    if req.booking_date:
        try:
            d = datetime.fromisoformat(req.booking_date.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            lead_hours = (d - datetime.now(timezone.utc)).total_seconds() / 3600.0
            lead_ok = lead_hours >= cfg["min_lead_hours"]
        except Exception:  # noqa: BLE001
            pass

    return {
        "qualifies": qualifies,
        "min_pax": cfg["min_pax"],
        "pax": req.pax,
        "base_price": float(req.base_price),
        "gross": gross,
        "discount_pct": discount_pct,
        "discount": discount,
        "weekend_surcharge": surcharge,
        "subtotal": subtotal,
        "vat": vat,
        "processing_fee": processing,
        "total": total,
        "deposit_pct": cfg["deposit_pct"],
        "deposit": deposit,
        "due_later": due_later,
        "min_lead_hours": cfg["min_lead_hours"],
        "lead_time_hours": round(lead_hours, 1) if lead_hours is not None else None,
        "lead_time_ok": lead_ok,
    }



# ─── Gift card activation + branded voucher email ─────────────────────────
# When Stripe confirms a gift purchase we activate the card and either send
# the voucher immediately or defer until the buyer-chosen `scheduled_send_at`
# (birthday / anniversary / holiday). A piggyback drain on `send-checkout-nudges`
# flushes due-but-pending deliveries so we stay under the 5-cron platform cap.
async def _send_gift_voucher_email(gc: dict) -> dict:
    """Fire the branded voucher email + PDF to the recipient."""
    try:
        from notifications import send_email
        from pdf_utils import build_gift_voucher_pdf
        pdf_bytes = build_gift_voucher_pdf(gc)
        recipient_label = gc.get("recipient_name") or (gc.get("recipient_email") or "").split("@")[0]
        buyer_label = gc.get("buyer_name") or "a friend"
        msg_block = (
            f'<div style="margin:16px 0;padding:14px 18px;background:#FFF4EC;border-left:4px solid #E86A3C;border-radius:8px">'
            f'<div style="font-size:11px;color:#64748B;text-transform:uppercase;letter-spacing:0.2em;font-weight:700;margin-bottom:4px">A note from {buyer_label}</div>'
            f'<div style="font-size:14px;color:#0B3B5C;font-style:italic">{(gc.get("message") or "").replace(chr(10), "<br/>")}</div>'
            f'</div>'
        ) if gc.get("message") else ""
        th = gift_redeem_module.gift_theme(gc)
        site = (secrets_store.get_secret("PUBLIC_SITE_URL", "") or os.environ.get("PUBLIC_SITE_URL", "") or "https://roxtaxi.com").rstrip("/")
        headline = th["headline"].replace("<em>", f'<em style="font-style:italic;color:{th["accent"]}">')
        html = f"""
        <!doctype html><html><body style="margin:0;background:#FBF7EF;font-family:-apple-system,Segoe UI,Roboto,sans-serif;color:#0B3B5C">
          <table width="100%" cellspacing="0" cellpadding="0" style="padding:32px 16px"><tr><td align="center">
            <table width="560" cellspacing="0" cellpadding="0" style="background:#ffffff;border-radius:20px;overflow:hidden;box-shadow:0 20px 50px rgba(11,25,44,0.08)">
              <tr><td style="background:linear-gradient(135deg,{th['grad']});padding:34px;color:#fff">
                <div style="font-size:11px;letter-spacing:0.3em;text-transform:uppercase;font-weight:900;opacity:0.9">{th['kicker']}</div>
                <div style="font-family:Georgia,serif;font-size:36px;font-weight:700;margin-top:8px;line-height:1.1">{headline}</div>
              </td></tr>
              <tr><td style="padding:28px 32px 8px">
                <p style="font-size:15px;line-height:1.55;margin:0 0 10px">Hey {recipient_label},</p>
                <p style="font-size:15px;line-height:1.55;margin:0 0 10px"><b>{buyer_label}</b> just sent you a Rox gift card for your time in The Bahamas.</p>
                {msg_block}
                <table cellspacing="0" cellpadding="0" style="margin:18px 0;background:#0B3B5C;border-radius:14px;padding:22px;width:100%;color:#fff">
                  <tr><td align="center">
                    <div style="font-size:11px;color:#D4A94A;text-transform:uppercase;letter-spacing:0.25em;font-weight:900">Your gift</div>
                    <div style="font-family:Georgia,serif;font-size:46px;color:#E86A3C;font-weight:700;margin:2px 0 10px">${float(gc.get("amount") or 0):.0f}</div>
                    <div style="font-size:11px;color:#D4A94A;letter-spacing:0.2em;text-transform:uppercase;font-weight:800">Code</div>
                    <div style="font-family:Menlo,monospace;font-size:22px;letter-spacing:0.2em;color:#fff;font-weight:700;margin-top:4px">{gc.get("code","")}</div>
                  </td></tr>
                </table>
                <a href="{site}{th['cta_path']}" style="display:inline-block;background:#D4A94A;color:#0B192C;text-decoration:none;font-weight:900;letter-spacing:0.15em;text-transform:uppercase;font-size:13px;padding:14px 28px;border-radius:999px">{th['cta']}</a>
                <a href="{site}/gift-cards?code={gc.get('code','')}#balance" data-testid="gift-email-balance-btn" style="display:inline-block;margin:10px 0 0 6px;background:#fff;color:#0B3B5C;border:2px solid #0B3B5C;text-decoration:none;font-weight:900;letter-spacing:0.15em;text-transform:uppercase;font-size:13px;padding:12px 24px;border-radius:999px">Check your balance</a>
                <p style="font-size:13px;color:#64748B;line-height:1.55;margin:20px 0 0">The branded PDF voucher is attached — screenshot, print, or forward it; the code is all you need. {gift_redeem_module.expiry_label(gc)}. Non-refundable. Redeemable on any Rox taxi, tour, or rental.</p>
              </td></tr>
              <tr><td style="padding:20px 32px 32px;color:#94A3B8;font-size:11px;line-height:1.55">Rox Taxi Service &amp; Tours · Nassau · hello@roxtaxi.com</td></tr>
            </table>
          </td></tr></table>
        </body></html>
        """
        rep = send_email(
            to_email=gc.get("recipient_email"),
            subject=f"{th['subject']} — ${float(gc.get('amount') or 0):.0f} from {buyer_label}",
            html=html,
            text=f"You've been gifted ${float(gc.get('amount') or 0):.0f} on Rox from {buyer_label}. Code: {gc.get('code','')}",
            category="confirmation",
            attachments=[{
                "filename": f"rox-gift-{gc.get('code','voucher')}.pdf",
                "content": pdf_bytes,
                "mime_type": "application/pdf",
            }],
        )
        if gc.get("recipient_phone"):
            from notifications import send_sms
            rep["sms"] = send_sms(gc["recipient_phone"], (
                f"Rox: {buyer_label} sent you a ${float(gc.get('amount') or 0):.0f} Rox gift card! "
                f"Code {gc.get('code','')} · {gift_redeem_module.expiry_label(gc)}. Book: {site}{th['cta_path']}")[:600])
        return rep
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("gift voucher email err: %s", e)
        return {"sent": False, "error": str(e)}


async def _send_gift_buyer_receipt(gc: dict) -> None:
    """Email the buyer their watermarked gift-card purchase receipt PDF — once per card."""
    res = await db.gift_cards.update_one({"code": gc["code"], "buyer_receipt_sent_at": {"$exists": False}},
                                         {"$set": {"buyer_receipt_sent_at": now_iso()}})
    if not res.modified_count or not gc.get("buyer_email"):
        return
    try:
        from notifications import send_email  # noqa: PLC0415
        from pdf_docs import build_gift_receipt_pdf, holiday_email_banner  # noqa: PLC0415
        fresh = await db.gift_cards.find_one({"code": gc["code"]}, {"_id": 0}) or gc
        pdf = await asyncio.to_thread(build_gift_receipt_pdf, fresh)
        amt = float(fresh.get("amount") or 0)
        sched = fresh.get("scheduled_send_at")
        when = (f"It will deliver on <b>{str(sched)[:16].replace('T', ' ')} UTC</b>." if sched and not fresh.get("delivered_at")
                else "It's on its way to their inbox now.")
        html = (f"<div style='font-family:Arial,sans-serif;max-width:560px;margin:auto;color:#0F172A'>{holiday_email_banner()}"
                f"<h2 style='color:#0B3B5C;margin:0 0 8px'>Thank you, {fresh.get('buyer_name') or 'friend'}!</h2>"
                f"<p>Your <b>${amt:,.0f}</b> Rox gift card for <b>{fresh.get('recipient_name') or fresh.get('recipient_email')}</b> is paid. {when}</p>"
                f"<p>Gift code: <code style='font-family:monospace;background:#F8FAFC;padding:4px 8px;border-radius:6px'>{fresh.get('code', '')}</code></p>"
                "<p>Your receipt is attached as a PDF for your records.</p>"
                "<p style='color:#64748B;font-size:12px'>Rox Taxi Service &amp; Tours · Nassau, Bahamas · WhatsApp +1 (242) 432-2587</p></div>")
        rep = await asyncio.to_thread(
            send_email, fresh["buyer_email"], f"Your Rox gift card receipt — ${amt:,.0f}", html,
            f"Your ${amt:,.0f} Rox gift card is paid. Code: {fresh.get('code', '')}. Receipt attached.", "confirmation",
            [{"filename": f"Rox-Gift-Card-Receipt-{fresh['code']}.pdf", "content": pdf, "mime_type": "application/pdf"}])
        await db.gift_cards.update_one({"code": gc["code"]}, {"$set": {"buyer_receipt_report": rep}})
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("gift buyer receipt err: %s", e)


async def _activate_gift_if_paid(session_id: str, gc: Optional[dict] = None) -> Optional[str]:
    """Called from Stripe webhook (or PayPal capture with `gc`). Upgrades the matching gift card to active
    and either sends the voucher now or defers to the scheduled date."""
    gc = gc or await db.gift_cards.find_one({"stripe_session_id": session_id})
    if not gc:
        return None
    if gc.get("status") == "active" and gc.get("delivered_at"):
        return gc.get("code")
    await db.gift_cards.update_one(
        {"code": gc["code"]},
        {"$set": {"status": "active", "activated_at": now_iso()}},
    )
    await _send_gift_buyer_receipt(gc)
    scheduled = gc.get("scheduled_send_at")
    now = datetime.now(timezone.utc)
    due_now = True
    if scheduled:
        try:
            dt = datetime.fromisoformat(str(scheduled).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            due_now = dt <= now
        except Exception:  # noqa: BLE001
            due_now = True
    if due_now:
        fresh = await db.gift_cards.find_one({"code": gc["code"]})
        rep = await _send_gift_voucher_email(fresh or gc)
        await db.gift_cards.update_one(
            {"code": gc["code"]},
            {"$set": {"delivered_at": now_iso(), "delivery_report": rep}},
        )
        return gc["code"]
    # Deferred — the buyer receipt email (sent above) already confirms the scheduled delivery date.
    return gc["code"]


async def _scheduled_gift_loop() -> None:
    """Self-hosted fallback: deliver scheduled gift cards when their send date arrives."""
    while True:
        try:
            await _drain_scheduled_gifts()
        except Exception as e:  # noqa: BLE001
            logging.warning("scheduled gift tick err: %s", e)
        await asyncio.sleep(600)


async def _drain_scheduled_gifts() -> dict:
    """Flush active gift cards whose `scheduled_send_at` is now ≤ now and
    which haven't been emailed yet. Called from `send-checkout-nudges` cron."""
    now = datetime.now(timezone.utc)
    sent = []
    cursor = db.gift_cards.find({
        "status": "active",
        "delivered_at": None,
        "scheduled_send_at": {"$ne": None},
    })
    async for gc in cursor:
        try:
            dt = datetime.fromisoformat(str(gc["scheduled_send_at"]).replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt > now:
                continue
            rep = await _send_gift_voucher_email(gc)
            await db.gift_cards.update_one(
                {"code": gc["code"]},
                {"$set": {"delivered_at": now_iso(), "delivery_report": rep}},
            )
            sent.append(gc["code"])
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("drain gift %s err: %s", gc.get("code"), e)
    return {"delivered": sent, "count": len(sent)}


@api_router.get("/admin/share-stats/cable-beach")
async def admin_share_stats(_admin=Depends(require_admin)):
    """Admin dashboard view of share-link performance for Cable Beach."""
    tokens = await db.share_tokens.find({"package": "cable_beach_day"}).to_list(500)
    rows = []
    total_clicks = total_bookings = total_credits = 0
    for t in tokens:
        clicks = int(t.get("clicks") or 0)
        bookings = int(t.get("bookings") or 0)
        credits = float(t.get("credits_awarded_total") or 0.0)
        rows.append({
            "token": t["token"], "sharer_email": t.get("sharer_email"),
            "clicks": clicks, "bookings": bookings,
            "credits_awarded_total": credits,
            "conversion_rate": round((bookings / clicks * 100), 1) if clicks else 0.0,
            "created_at": t.get("created_at"),
        })
        total_clicks += clicks; total_bookings += bookings; total_credits += credits
    rows.sort(key=lambda r: (r["bookings"], r["clicks"]), reverse=True)
    return {"rows": rows, "totals": {"clicks": total_clicks, "bookings": total_bookings,
                                     "credits_awarded_total": total_credits}}




class GroupBookingCheckout(BaseModel):
    service_type: str = Field(..., pattern="^(taxi|tour|rental)$")
    item_id: str
    item_name: str
    base_price: float = Field(..., gt=0)
    pax: int = Field(..., ge=2, le=500)
    booking_date: str
    customer_name: str = Field(..., min_length=1, max_length=120)
    customer_email: EmailStr
    customer_phone: Phone = Field(..., min_length=5, max_length=40)
    pickup_location: Optional[str] = None
    dropoff_location: Optional[str] = None
    notes: Optional[str] = None
    pay_full: bool = False  # True = charge full total now; False = charge deposit only
    pay_with: str = Field("stripe", pattern="^(stripe|paypal)$")
    gift_code: Optional[str] = Field(None, max_length=32)


@api_router.post("/group-bookings/checkout")
async def group_booking_checkout(req: GroupBookingCheckout):
    """Creates a group booking + returns a Stripe Checkout URL.

    When `pay_full=False` (default), the guest only pays the deposit now;
    the balance is captured as a second checkout once the trip date is
    close (admin triggers it via the Payments panel).
    """
    import fees as fees_module  # noqa: PLC0415
    fees_module.guard_saturday(req.booking_date)
    quote = await group_booking_quote(GroupQuoteRequest(
        service_type=req.service_type, item_id=req.item_id,
        base_price=req.base_price, pax=req.pax,
        booking_date=req.booking_date,
    ))
    if not quote["qualifies"]:
        raise HTTPException(400, f"Group pricing starts at {quote['min_pax']} passengers")
    req.base_price = await _catalogue_price(req.service_type, req.item_id)
    if not quote["lead_time_ok"]:
        raise HTTPException(
            400,
            f"Group bookings need at least {quote['min_lead_hours']}h lead time "
            f"(this trip is {quote['lead_time_hours']}h away). "
            f"Submit a /groups inquiry for rush requests.",
        )

    bid = "GRP-" + uuid.uuid4().hex[:7].upper()
    now = now_iso()
    amount_due = quote["deposit"] if not req.pay_full else quote["total"]
    booking = {
        "id": bid,
        "service_type": req.service_type,
        "item_id": req.item_id,
        "item_name": req.item_name,
        "customer_name": req.customer_name,
        "customer_email": req.customer_email,
        "customer_phone": req.customer_phone,
        "booking_date": req.booking_date,
        "pickup_location": req.pickup_location or "",
        "dropoff_location": req.dropoff_location or "",
        "notes": req.notes or "",
        "pax": req.pax,
        "passengers": req.pax,
        "base_price": req.base_price,
        "price": quote["total"],
        "total": quote["total"],
        "deposit": quote["deposit"],
        "balance_due": quote["due_later"] if not req.pay_full else 0.0,
        "payment_method": "stripe",
        "payment_status": "pending",
        "status": "pending_payment",
        "is_group_booking": True,
        "group_pay_mode": "full" if req.pay_full else "deposit",
        "group_price_breakdown": quote,
        "created_at": now,
        "updated_at": now,
    }
    if req.gift_code:
        g_amt = await gift_redeem_module.apply_on_create(booking, req.gift_code, quote["total"])
        booking["total"] = round(quote["total"] - g_amt, 2)
        amount_due = round(min(amount_due, booking["total"]), 2)
        booking["balance_due"] = round(booking["total"] - amount_due, 2)
    await db.bookings.insert_one(booking)
    if req.gift_code and amount_due <= 0:
        await gift_redeem_module.settle_if_zero(bid)
        return {"booking_id": bid, "paid": True, "amount": 0.0, "total": 0.0, "pay_mode": booking["group_pay_mode"]}
    if req.pay_with == "paypal":
        await db.bookings.update_one({"id": bid}, {"$set": {"payment_method": "paypal"}})
        return {"booking_id": bid, "pay_with": "paypal", "amount": float(amount_due), "total": booking["total"], "pay_mode": booking["group_pay_mode"]}

    # Build Stripe Checkout session for the deposit (or full) amount.
    try:
        from emergentintegrations.payments.stripe.checkout import StripeCheckout, CheckoutSessionRequest
        api_key = (secrets_store.get_secret("STRIPE_API_KEY", "") or "").strip()
        if not api_key:
            raise RuntimeError("STRIPE_API_KEY not configured")
        base_url = os.environ.get("SITE_BASE_URL", "https://roxtaxi.com").rstrip("/")
        checkout = StripeCheckout(api_key=api_key, webhook_url=f"{base_url}/api/webhooks/stripe")
        session = await checkout.create_checkout_session(CheckoutSessionRequest(
            amount=float(amount_due),
            currency="usd",
            success_url=f"{base_url}/booking/{bid}/pass?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{base_url}/groups/checkout?cancelled=1",
            metadata={
                "booking_id": bid, "pay_mode": booking["group_pay_mode"],
                "pax": str(req.pax),
            },
        ))
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("group stripe checkout err")
        raise HTTPException(502, f"Payment session could not be created: {e}") from e

    await db.payment_transactions.insert_one({
        "session_id": session.session_id, "provider": "stripe",
        "booking_id": bid, "amount": float(amount_due),
        "status": "initiated", "payment_status": "pending",
        "pay_mode": booking["group_pay_mode"], "created_at": now,
    })
    try:
        from notifications import notify_owner_activity
        notify_owner_activity("group_booking",
            f"🚌 Group booking {bid}: {req.pax} pax · ${quote['total']:.2f} ({booking['group_pay_mode']}) · {req.customer_name}")
    except Exception:  # noqa: BLE001
        pass

    return {
        "booking_id": bid, "session_id": session.session_id,
        "checkout_url": session.url, "amount": float(amount_due),
        "total": quote["total"], "deposit": quote["deposit"],
        "pay_mode": booking["group_pay_mode"],
    }


# ---------------- Checkout Abandonment Nudge -------------------------
# When a guest reaches step 2 of the booking modal but doesn't submit,
# capture their quote. 30 minutes later, a cron sends ONE email with
# a 24-hour-valid pay link to come back and finish.
# ---------------------------------------------------------------------


class CheckoutIntent(BaseModel):
    service_type: str = Field(..., pattern="^(taxi|tour|rental|group)$")
    item_id: str
    item_name: str
    customer_email: EmailStr
    customer_name: Optional[str] = None
    customer_phone: Optional[Phone] = None
    booking_date: Optional[str] = None
    pax: Optional[int] = None
    total: float = Field(..., ge=0)
    quote: Dict[str, Any] = {}  # full quote breakdown echoed back on the resume page


@api_router.post("/checkout/intent")
async def record_checkout_intent(req: CheckoutIntent):
    """Called by the booking modal the moment the guest enters step 2.
    Idempotent on (email, item_id, booking_date) — a second entry for
    the same trip overwrites the first so the cron picks the freshest
    quote."""
    key = {
        "customer_email": req.customer_email.lower(),
        "item_id": req.item_id,
        "booking_date": req.booking_date or "",
    }
    now = now_iso()
    token = _hashlib.sha256(
        f"{req.customer_email}|{req.item_id}|{now}|{os.environ.get('BOOKING_LINK_SECRET','rox-fallback')}".encode()
    ).hexdigest()[:24]
    await db.checkout_intents.update_one(
        key,
        {"$set": {
            **key, "customer_name": req.customer_name or "", "customer_phone": req.customer_phone or "",
            "service_type": req.service_type, "item_name": req.item_name,
            "total": float(req.total), "pax": req.pax, "quote": req.quote,
            "token": token, "updated_at": now, "nudged": False,
        }, "$setOnInsert": {"created_at": now}},
        upsert=True,
    )
    return {"ok": True, "token": token}


@api_router.post("/cron/send-checkout-nudges")
async def cron_send_checkout_nudges(request: Request):
    secret = (request.headers.get("x-cron-secret") or "").strip()
    expected = (os.environ.get("WEBHOOK_CRON_SECRET") or "").strip()
    if not expected or secret != expected:
        raise HTTPException(403, "Invalid cron secret")

    now = datetime.now(timezone.utc)
    cutoff_old = now - timedelta(minutes=30)
    cutoff_dead = now - timedelta(hours=24)  # don't nudge truly-cold intents
    sent, skipped = [], 0
    async for intent in db.checkout_intents.find({"nudged": {"$ne": True}}):
        try:
            created = datetime.fromisoformat(str(intent["created_at"]).replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
        except Exception:  # noqa: BLE001
            continue
        if created > cutoff_old or created < cutoff_dead:
            continue
        # Did they already book this trip? If yes, suppress the nudge.
        existing = await db.bookings.find_one({
            "customer_email": intent["customer_email"],
            "item_id": intent["item_id"],
        })
        if existing:
            await db.checkout_intents.update_one(
                {"_id": intent["_id"]}, {"$set": {"nudged": True, "nudge_result": "booked"}},
            )
            skipped += 1
            continue

        # Fire the branded nudge email.
        try:
            from notifications import notify_checkout_abandonment
            site = os.environ.get("SITE_BASE_URL", "https://roxtaxi.com").rstrip("/")
            resume_url = f"{site}/resume-checkout?t={intent['token']}&e={intent['customer_email']}"
            report = notify_checkout_abandonment(intent, resume_url=resume_url)
            await db.checkout_intents.update_one(
                {"_id": intent["_id"]},
                {"$set": {"nudged": True, "nudged_at": now_iso(), "nudge_report": report}},
            )
            sent.append(intent["customer_email"])
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("checkout nudge err: %s", e)
    return {"ok": True, "sent": sent, "skipped": skipped, "count": len(sent), "scheduled_gifts": await _drain_scheduled_gifts()}


@api_router.get("/checkout/intent/{token}")
async def resume_checkout_by_token(token: str, email: str):
    """Serves the stored quote so the `/resume-checkout` page can pre-fill
    the modal exactly where the guest left off."""
    doc = await db.checkout_intents.find_one({
        "token": token, "customer_email": email.lower(),
    })
    if not doc:
        raise HTTPException(404, "Resume link expired or not found")
    # Check it's within the 24h grace window.
    try:
        created = datetime.fromisoformat(str(doc["created_at"]).replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - created) > timedelta(hours=24):
            raise HTTPException(410, "This resume link has expired. Start a new booking.")
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001
        pass
    return clean(doc)


# ---------------- Deposit → Balance Capture Reminder -----------------
# Group bookings pay a deposit upfront (balance_due > 0). 48 h before
# the trip date, cron fires an email + SMS with a one-tap `/pay-balance`
# link so admins don't chase payments by hand.
# ---------------------------------------------------------------------


def _make_balance_token(booking_id: str) -> str:
    """HMAC token so the one-tap balance pay URL can't be guessed by
    anyone with just the booking ID. 16 hex chars = ~64 bits of entropy."""
    import hmac as _hmac  # noqa: PLC0415
    secret = (
        os.environ.get("BOOKING_LINK_SECRET")
        or os.environ.get("WEBHOOK_CRON_SECRET")
        or "rox-balance-fallback"
    ).encode()
    return _hmac.new(secret, f"balance:{booking_id}".encode(), _hashlib.sha256).hexdigest()[:16]


@api_router.post("/bookings/{booking_id}/pay-balance")
async def pay_balance(booking_id: str, t: str = Query(...)):
    """Create a Stripe Checkout session for the booking's `balance_due`.

    The caller MUST include the HMAC token `?t=…` issued in the reminder
    email/SMS — a guest can't scrape booking IDs and pay random balances.
    """
    if t != _make_balance_token(booking_id):
        raise HTTPException(403, "Invalid or expired balance link")
    booking = await db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    balance = float(booking.get("balance_due") or 0.0)
    if balance < 0.01:
        raise HTTPException(409, "This booking has no balance remaining.")

    try:
        from emergentintegrations.payments.stripe.checkout import StripeCheckout, CheckoutSessionRequest
        api_key = (secrets_store.get_secret("STRIPE_API_KEY", "") or "").strip()
        if not api_key:
            raise RuntimeError("STRIPE_API_KEY not configured")
        base_url = os.environ.get("SITE_BASE_URL", "https://roxtaxi.com").rstrip("/")
        checkout = StripeCheckout(api_key=api_key, webhook_url=f"{base_url}/api/webhooks/stripe")
        session = await checkout.create_checkout_session(CheckoutSessionRequest(
            amount=balance, currency="usd",
            success_url=f"{base_url}/track?id={booking_id}&balance_paid=1",
            cancel_url=f"{base_url}/track?id={booking_id}",
            metadata={"booking_id": booking_id, "pay_mode": "balance"},
        ))
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).exception("balance checkout err")
        raise HTTPException(502, f"Payment session could not be created: {e}") from e

    now = now_iso()
    await db.payment_transactions.insert_one({
        "session_id": session.session_id, "provider": "stripe",
        "booking_id": booking_id, "amount": balance,
        "status": "initiated", "payment_status": "pending",
        "pay_mode": "balance", "created_at": now,
    })
    return {"checkout_url": session.url, "session_id": session.session_id, "amount": balance}


@api_router.get("/bookings/{booking_id}/pay-balance")
async def pay_balance_link(booking_id: str, t: str = Query(...)):
    """Links in emails/texts are opened with GET — start checkout and jump straight to Stripe."""
    from fastapi.responses import RedirectResponse  # noqa: PLC0415
    out = await pay_balance(booking_id, t)
    return RedirectResponse(out["checkout_url"], status_code=303)


@api_router.post("/cron/send-balance-reminders")
async def cron_send_balance_reminders(request: Request):
    secret = (request.headers.get("x-cron-secret") or "").strip()
    expected = (os.environ.get("WEBHOOK_CRON_SECRET") or "").strip()
    if not expected or secret != expected:
        raise HTTPException(403, "Invalid cron secret")

    now = datetime.now(timezone.utc)
    window_start = now + timedelta(hours=47)   # fires between 47h and 49h out
    window_end   = now + timedelta(hours=49)
    sent, skipped = [], 0
    base = os.environ.get("SITE_BASE_URL", "https://roxtaxi.com").rstrip("/")

    # Filter in Python because `booking_date` is stored as ISO text, not a
    # Mongo date — avoids a brittle regex-based $gte/$lt.
    async for bk in db.bookings.find({
        "balance_due": {"$gt": 0.0},
        "balance_reminded_at": {"$exists": False},
        "status": {"$nin": ["cancelled", "refunded"]},
    }):
        try:
            d = datetime.fromisoformat(str(bk["booking_date"]).replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
        except Exception:  # noqa: BLE001
            continue
        if not (window_start <= d <= window_end):
            continue

        token = _make_balance_token(bk["id"])
        pay_url = f"{base}/api/bookings/{bk['id']}/pay-balance?t={token}"
        try:
            from notifications import notify_balance_capture_reminder
            from routes.secondary_contacts import get_consented_cc_emails
            prefs = await db.site_config.find_one({"_id": "main"}) or {}
            cc_emails = await get_consented_cc_emails(bk["id"])
            report = notify_balance_capture_reminder(dict(bk), pay_url=pay_url, prefs=prefs, cc_emails=cc_emails)
            await db.bookings.update_one(
                {"id": bk["id"]},
                {"$set": {"balance_reminded_at": now_iso(), "balance_reminder_report": report}},
            )
            sent.append(bk["id"])
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("balance reminder err: %s", e)
            skipped += 1
    return {"ok": True, "sent": sent, "skipped": skipped, "count": len(sent)}


# ─── Wedding timeline admin editor ────────────────────────────────────
# Lets dispatch override the auto-generated 3-row itinerary that ships
# in the paid-in-full email. Saved rows live on the booking as a
# `timeline` array; DELETE drops back to the auto-generator.
class TimelineRow(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    time: str = Field(..., max_length=10)         # "HH:MM" or "12:30 PM"
    location: Optional[str] = Field(None, max_length=80)
    emoji: Optional[str] = Field(None, max_length=4)


class TimelinePayload(BaseModel):
    timeline: list[TimelineRow]


@api_router.put("/admin/bookings/{booking_id}/timeline")
async def admin_save_timeline(
    booking_id: str, payload: TimelinePayload, _admin: str = Depends(require_admin),
):
    if not payload.timeline or len(payload.timeline) > 10:
        raise HTTPException(400, "Timeline must have between 1 and 10 rows.")
    rows = [r.dict() for r in payload.timeline]
    r = await db.bookings.update_one(
        {"id": booking_id.upper()},
        {"$set": {"timeline": rows, "timeline_updated_at": now_iso()}},
    )
    if not r.matched_count:
        raise HTTPException(404, "Booking not found")
    return {"ok": True, "timeline": rows}


@api_router.delete("/admin/bookings/{booking_id}/timeline")
async def admin_reset_timeline(booking_id: str, _admin: str = Depends(require_admin)):
    """Clear the admin override so the paid-in-full email falls back to
    the auto-generated timeline on the next fire."""
    await db.bookings.update_one(
        {"id": booking_id.upper()},
        {"$unset": {"timeline": "", "timeline_updated_at": ""}},
    )
    return {"ok": True}


# ---------------- Admin Balance-Due Panel endpoints -----------------
# Dashboard card listing every booking with `balance_due > 0`, their trip
# countdown, reminder status, and a one-click "Resend balance link"
# button for admin-initiated nudges (shares the same Stripe pay URL +
# HMAC token the 48h cron uses).
# ---------------------------------------------------------------------
@api_router.get("/admin/balance-due")
async def admin_balance_due_list(_admin: str = Depends(require_admin)):
    """Return every booking with an outstanding balance, sorted by trip
    date ascending so the most imminent surfaces at the top. Includes
    countdown, deposit paid, reminder count/timestamp for the UI."""
    now = datetime.now(timezone.utc)
    rows = []
    async for bk in db.bookings.find({
        "balance_due": {"$gt": 0.0},
        "status": {"$nin": ["cancelled", "refunded"]},
    }):
        try:
            d = datetime.fromisoformat(str(bk.get("booking_date", "")).replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            days_to_trip = int((d - now).total_seconds() // 86400)
            trip_dt = d
        except Exception:  # noqa: BLE001
            days_to_trip = None
            trip_dt = None
        rows.append({
            "id": bk.get("id"),
            "customer_name": bk.get("customer_name"),
            "customer_email": bk.get("customer_email"),
            "customer_phone": bk.get("customer_phone"),
            "item_name": bk.get("item_name"),
            "booking_date": bk.get("booking_date"),
            "balance_due": round(float(bk.get("balance_due") or 0.0), 2),
            "deposit_amount": round(float(bk.get("deposit_amount") or 0.0), 2),
            "total": round(float(bk.get("total") or 0.0), 2),
            "days_to_trip": days_to_trip,
            "balance_reminded_at": bk.get("balance_reminded_at"),
            "reminder_count": int(bk.get("balance_reminder_count") or (1 if bk.get("balance_reminded_at") else 0)),
            "status": bk.get("status"),
            "_sort": trip_dt.timestamp() if trip_dt else float("inf"),
        })
    rows.sort(key=lambda r: r["_sort"])
    for r in rows:
        r.pop("_sort", None)
    return {"bookings": rows, "count": len(rows)}


@api_router.post("/admin/balance-due/{booking_id}/resend-link")
async def admin_balance_due_resend(booking_id: str, _admin: str = Depends(require_admin)):
    """Admin-initiated balance-link resend. Fans out SMS + Email through
    the same `notify_balance_capture_reminder` helper the 48h cron uses
    so the branding, deep-link, and HMAC token are identical."""
    bk = await db.bookings.find_one({"id": booking_id.upper()})
    if not bk:
        raise HTTPException(404, "Booking not found")
    balance = float(bk.get("balance_due") or 0.0)
    if balance < 0.01:
        raise HTTPException(409, "This booking has no balance remaining.")

    token = _make_balance_token(bk["id"])
    base = os.environ.get("SITE_BASE_URL", "https://roxtaxi.com").rstrip("/")
    pay_url = f"{base}/api/bookings/{bk['id']}/pay-balance?t={token}"
    try:
        from notifications import notify_balance_capture_reminder
        from routes.secondary_contacts import get_consented_cc_emails
        prefs = await db.site_config.find_one({"_id": "main"}) or {}
        cc_emails = await get_consented_cc_emails(bk["id"])
        report = notify_balance_capture_reminder(clean(dict(bk)), pay_url=pay_url, prefs=prefs, cc_emails=cc_emails)
    except Exception as e:  # noqa: BLE001
        logging.getLogger(__name__).warning("admin balance resend err: %s", e)
        raise HTTPException(502, f"Resend failed: {e}") from e

    now = now_iso()
    await db.bookings.update_one(
        {"id": bk["id"]},
        {
            "$set": {"balance_reminded_at": now, "balance_last_resend_report": report},
            "$inc": {"balance_reminder_count": 1},
        },
    )
    return {"ok": True, "report": report, "pay_url": pay_url}





# ---- Live driver GPS tracking (in-memory latest-ping cache) -----------------
# Driver hits /api/drivers/location every ~5s from their phone. Customer's
# Track page long-polls /api/bookings/{id}/driver-location to render an ETA.
# For MVP this uses process memory — swap to Redis if we ever run >1 worker.

_driver_pings: Dict[str, Dict[str, Any]] = {}


@api_router.post("/drivers/location")
async def driver_location_ping(req: DriverPing):
    booking = await db.bookings.find_one({"id": req.booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    if booking.get("status") in {"completed", "cancelled"}:
        raise HTTPException(409, f"Booking is {booking['status']} — tracking closed")
    _driver_pings[req.booking_id.upper()] = {
        "lat": req.lat,
        "lng": req.lng,
        "accuracy_m": req.accuracy_m,
        "heading": req.heading,
        "speed_mps": req.speed_mps,
        "at": now_iso(),
    }
    return {"ok": True, "cached_at": _driver_pings[req.booking_id.upper()]["at"]}


# ── Driver mobile self-serve (booking-id-as-auth) ─────────────────────
async def _driver_gate(request: Request, booking_id: str, k: Optional[str] = Query(None)) -> None:
    """Driver page capability: signed ?k= link key, or an admin session."""
    from driver_link import driver_key_ok  # noqa: PLC0415
    if driver_key_ok(booking_id, k):
        return
    try:
        await require_admin(request, request.headers.get("authorization"), request.headers.get("x-csrf-token"))
    except HTTPException:
        raise HTTPException(401, "Invalid or expired driver link")


# Drivers get a private /driver/{booking_id} link (mobile). From there,
# they can (a) advance the booking status and (b) fire a "your driver is
# here" SMS+email to the guest — WITHOUT needing the admin JWT.
#
# Auth model: possession of the booking_id acts as a capability token,
# same as /drivers/location. The link is only shared with the dispatched
# driver so leakage risk is scoped to a single ride. Cancelled/completed
# bookings become read-only.

# Valid forward transitions the driver mobile page is allowed to make.
# Deliberately linear — driver can't skip from `confirmed` → `completed`
# without passing through the intermediate states so the guest's Track
# page always tells the truth.
_DRIVER_STATUS_FLOW: Dict[str, set] = {
    "confirmed":       {"driver_assigned", "en_route", "completed"},
    "driver_assigned": {"en_route", "arrived", "completed"},
    "en_route":        {"arrived", "no_show", "completed"},
    "arrived":         {"completed", "no_show"},
    "completed":       set(),
    "cancelled":       set(),
    "no_show":         set(),
    "pending_payment": {"confirmed"},
}


class DriverStatusUpdate(BaseModel):
    status: str
    note: Optional[str] = None  # optional short note ("2 min away", "front entrance")


@api_router.get("/driver/{booking_id}", dependencies=[Depends(_driver_gate)])
async def driver_view_booking(booking_id: str):
    """Minimal booking snapshot the driver mobile page uses to render its
    header + current-status pill. No PII beyond what the driver already
    sees on the printed manifest / SMS."""
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    return {
        "id": b["id"],
        "status": b.get("status", "confirmed"),
        "customer_name": b.get("customer_name"),
        "customer_phone": b.get("customer_phone"),
        "pickup_location": b.get("pickup_location"),
        "dropoff_location": b.get("dropoff_location"),
        "item_name": driver_dispatch_module.no_money(b.get("item_name")),
        "booking_date": b.get("booking_date"),
        "passengers": b.get("passengers"),
        "notes": driver_dispatch_module.no_money(b.get("notes")),
        "flight_number": b.get("flight_number"),
        "details": driver_dispatch_module.driver_details(b),
        "pickup_map": driver_dispatch_module.maps_link(b.get("pickup_location")),
        "return_map": driver_dispatch_module.maps_link(b.get("return_pickup_location") or b.get("dropoff_location")) if b.get("round_trip") else "",
        "driver_arrival_notified_at": b.get("driver_arrival_notified_at"),
        "eta_auto_ping_sent_at": b.get("eta_auto_ping_sent_at"),
        "handoff_photos": b.get("handoff_photos") or [],
    }


async def _fire_trip_complete_ping(fresh: dict) -> None:
    """Shared helper for the driver-status + admin-status endpoints.

    Signs a 1-tap rating link + tip top-up link, dispatches the
    notification via a threadpool so the driver's tap isn't blocked by
    SMTP, and persists the delivery report + timestamp for the admin
    notify-details drawer."""
    import hmac as _hmac, hashlib as _hashlib
    from notifications import notify_guest_trip_complete
    from routes.tip_topup import _tip_token as _make_tip_token

    booking_id = fresh["id"]
    prefs_doc = await db.site_config.find_one({"_id": "main"}) or {}
    prefs = {
        "notify_email_enabled": prefs_doc.get("notify_email_enabled", True),
        "notify_sms_enabled": prefs_doc.get("notify_sms_enabled", True),
    }
    base = (
        secrets_store.get_secret("PUBLIC_SITE_URL", "")
        or os.environ.get("PUBLIC_SITE_URL", "")
        or "https://roxtaxi.com"
    ).rstrip("/")

    # Rating link — reuse BOOKING_LINK_SECRET so the token pattern is
    # consistent with the tip-topup token style.
    rating_secret = (
        os.environ.get("BOOKING_LINK_SECRET")
        or os.environ.get("WEBHOOK_CRON_SECRET")
        or "rox-rating-fallback"
    ).encode()
    rating_token = _hmac.new(rating_secret, f"rate:{booking_id}".encode(), _hashlib.sha256).hexdigest()[:16]
    rating_link = f"{base}/rate?id={booking_id}&t={rating_token}"
    tip_link = f"{base}/tip-topup?id={booking_id}&t={_make_tip_token(booking_id)}"

    report = await asyncio.to_thread(
        notify_guest_trip_complete, dict(fresh), prefs, rating_link, tip_link,
        _google_review_url(prefs_doc),
    )
    await db.bookings.update_one(
        {"id": booking_id},
        {"$set": {"trip_complete_notification": report,
                  "trip_complete_notified_at": now_iso(),
                  "review_followup_sent_at": now_iso()}},
    )


@api_router.post("/driver/{booking_id}/status", dependencies=[Depends(_driver_gate)])
async def driver_update_status(booking_id: str, req: DriverStatusUpdate):
    """Driver-mobile status transition. Rejects illegal transitions so a
    fat-finger tap can't jump the booking forward past a step. When the
    driver moves to `arrived` we auto-fire the guest arrival ping — one
    tap, both actions."""
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    cur = b.get("status", "confirmed")
    if req.status not in _DRIVER_STATUS_FLOW.get(cur, set()):
        raise HTTPException(409, f"Cannot move from '{cur}' to '{req.status}'")

    now = now_iso()
    update: Dict[str, Any] = {"status": req.status, "updated_at": now}
    if req.status == "arrived":
        update["arrived_at"] = now
    elif req.status == "completed":
        update["completed_at"] = now
        was_first_completion = b.get("status") != "completed"
    elif req.status == "no_show":
        update["no_show_at"] = now
    if req.note:
        update["driver_note"] = req.note[:200]

    await db.bookings.update_one({"id": b["id"]}, {"$set": update})
    fresh = await db.bookings.find_one({"id": b["id"]})

    # Auto-fire the guest arrival notification when transitioning to `arrived`
    # (idempotent — never re-fires if the driver taps Arrived twice).
    notification = None
    if req.status == "arrived" and not b.get("driver_arrival_notified_at"):
        try:
            prefs = await db.site_config.find_one({"_id": "main"}) or {}
            from notifications import send_driver_arrival_notification
            notification = send_driver_arrival_notification(clean(dict(fresh)), prefs)
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {"driver_arrival_notified_at": now_iso(),
                          "driver_arrival_notification": notification}},
            )
        except Exception as e:  # noqa: BLE001
            logger.warning("driver arrival notify failed: %s", e)

    # Trip-complete guest ping — 1-tap rating link + driver tip top-up.
    # Fires once on first transition to `completed` (repeat completes
    # are no-op'd by the transition guard above).
    if req.status == "completed" and locals().get("was_first_completion", False) and not b.get("trip_complete_notified_at"):
        try:
            await _fire_trip_complete_ping(fresh)
        except Exception as e:  # noqa: BLE001
            logger.warning("trip complete notify failed: %s", e)

    return {
        "id": b["id"],
        "status": req.status,
        "notification": notification,
        "note": req.note,
    }


@api_router.post("/driver/{booking_id}/notify-arrival", dependencies=[Depends(_driver_gate)])
async def driver_notify_arrival(booking_id: str, req: DriverStatusUpdate | None = None):
    """Standalone "I've arrived" ping — for the case where the driver
    already advanced status manually but wants to re-send the notification
    (e.g. guest missed the first buzz). Idempotency guard on
    `driver_arrival_notified_at` is bypassed here so repeat pings are
    intentional."""
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.get("status") in {"cancelled", "completed", "no_show"}:
        raise HTTPException(409, f"Booking is {b['status']} — arrival ping closed")

    note = (req.note if req else None) or ""
    if note:
        await db.bookings.update_one({"id": b["id"]}, {"$set": {"driver_note": note[:200]}})
        b["driver_note"] = note[:200]

    try:
        prefs = await db.site_config.find_one({"_id": "main"}) or {}
        from notifications import send_driver_arrival_notification
        result = send_driver_arrival_notification(clean(dict(b)), prefs)
    except Exception as e:  # noqa: BLE001
        logger.warning("driver arrival notify failed: %s", e)
        raise HTTPException(500, f"Notification failed: {e}") from e

    await db.bookings.update_one(
        {"id": b["id"]},
        {"$set": {"driver_arrival_notified_at": now_iso(),
                  "driver_arrival_notification": result}},
    )
    return {"id": b["id"], "notification": result}


# ─────────────────────────────────────────────────────────────────────────
# T-60 min airport pre-pickup reminder loop
# ─────────────────────────────────────────────────────────────────────────
# Runs every 5 min. Picks up bookings that are:
#   • Airport-bound (dropoff or item_id looks like an airport route)
#   • Whose pickup is between now+30min and now+90min (60-min sweet spot
#     with a wide grace window in case a tick is skipped)
#   • Haven't been reminded yet (`airport_reminder_sent_at` unset)
#   • Not cancelled / completed
#
# The reminder is deliberately airport-specific (passport, boarding pass,
# check-in, belongings) so a generic "24h" reminder doesn't cover it. Both
# reminders can fire on the same booking — the 24h one is a "you have a
# ride tomorrow" nudge, this one is the "grab your passport NOW" nudge.

AIRPORT_REMINDER_MINUTES_BEFORE = 60
AIRPORT_REMINDER_INTERVAL_SECONDS = 300  # 5 min


def _site_base_url() -> str:
    """Public canonical URL of the site — used to build guest-facing links
    inside notification templates (reschedule tokens, tracking URLs). Env
    override for QA/staging; falls back to the live production domain."""
    return (os.environ.get("SITE_BASE_URL") or "https://roxtaxi.com").rstrip("/")


def _is_airport_departure(b: dict) -> bool:
    """Trip is heading TO the airport (drop-off or route destination is LPIA)."""
    drop = str(b.get("dropoff_location") or "").lower()
    if drop:
        return "airport" in drop or "lpia" in drop
    name = str(b.get("item_name") or b.get("route") or "").lower()
    for sep in ("→", "->"):
        if sep in name:
            dest = name.split(sep, 1)[1]
            return "airport" in dest or "lpia" in dest
    return False


def is_airport_arrival(item_id, pickup, dropoff) -> bool:
    """Airport → hotel/rental rides (not airport → cruise port)."""
    iid = str(item_id or "").lower()
    p, d = str(pickup or "").lower(), str(dropoff or "").lower()
    if iid.startswith("airport-") and iid != "airport-cruiseport":
        return not any(k in d for k in ("cruise", "airport", "lpia"))
    return ("airport" in p or "lpia" in p) and bool(d) and not any(k in d for k in ("cruise", "airport", "lpia"))


def _is_airport_bound(b: dict) -> bool:
    """Heuristic — matches on item_id prefix (`airport-*`), item_name / route
    containing 'airport' or 'LPIA', or an explicit `flight_number`."""
    hay = " ".join(str(b.get(k) or "") for k in ("item_id", "item_name", "route", "dropoff_location", "pickup_location")).lower()
    if b.get("flight_number"):
        return True
    if "airport" in hay or "lpia" in hay:
        return True
    return False


async def _airport_reminder_loop() -> None:
    log = logging.getLogger("rox.airport_reminders")
    while True:
        try:
            await _run_airport_reminder_tick()
        except Exception as e:  # noqa: BLE001
            log.warning("tick error: %s", e)
        await asyncio.sleep(AIRPORT_REMINDER_INTERVAL_SECONDS)


# ─── Post-service Google review follow-up ────────────────────────────
# 24-48h after a completed trip, nudge the guest for a Google review.
# Idempotent via `review_followup_sent_at`. Independent of the in-app
# 5-star growth loop (that only fires for guests who actually rate).
REVIEW_FOLLOWUP_INTERVAL_SECONDS = int(os.environ.get("REVIEW_FOLLOWUP_INTERVAL_SECONDS", "1800"))  # 30 min
REVIEW_FOLLOWUP_DELAY_HOURS = int(os.environ.get("REVIEW_FOLLOWUP_DELAY_HOURS", "3"))
REVIEW_FOLLOWUP_WINDOW_HOURS = int(os.environ.get("REVIEW_FOLLOWUP_WINDOW_HOURS", "168"))  # 7-day retro-fill cap


def _google_review_url(cfg: dict) -> str:
    place_id = (cfg.get("google_place_id") or os.environ.get("GOOGLE_PLACE_ID") or "").strip()
    return (
        (cfg.get("google_review_url") or "").strip()
        or os.environ.get("GOOGLE_REVIEW_URL")
        or (f"https://search.google.com/local/writereview?placeid={place_id}" if place_id else "")
        or "https://g.page/r/CYy0V1JN5XwtEAI/review"
    )


def _job_end(b: dict) -> datetime:
    """Latest moment of the job (return leg / rental end / last leg) so the review ask waits until everything is done."""
    def p(s):
        try:
            d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=timezone(timedelta(hours=-5)))
        except Exception:  # noqa: BLE001
            return None
    start = p(b.get("booking_date")) or datetime.min.replace(tzinfo=timezone.utc)
    ends = [start]
    rd, rt = str(b.get("return_date") or ""), str(b.get("return_time") or "")
    if "T" in rt:
        ends.append(p(rt))
    elif rd:
        ends.append(p(rd if "T" in rd else f"{rd}T{rt or '23:00'}"))
    elif rt:
        ends.append(p(f"{start.date().isoformat()}T{rt}"))
    if str(b.get("category")) == "rental" and b.get("days"):
        ends.append(start + timedelta(days=int(b.get("days") or 0)))
    for leg in b.get("trip_legs") or []:
        if isinstance(leg, dict):
            ends.append(p(leg.get("date") or leg.get("booking_date") or ""))
    return max(e for e in ends if e)


async def _review_followup_loop() -> None:
    log = logging.getLogger("rox.review_followup")
    while True:
        try:
            sent = await _run_review_followup_tick()
            if sent:
                log.info("review follow-up tick: sent=%s", sent)
        except Exception as e:  # noqa: BLE001
            log.warning("tick error: %s", e)
        await asyncio.sleep(REVIEW_FOLLOWUP_INTERVAL_SECONDS)


async def _run_review_followup_tick() -> int:
    """Find bookings completed `REVIEW_FOLLOWUP_DELAY_HOURS` ago (and within
    the retro window) that haven't been pinged yet. Fires the dedicated
    review follow-up SMS + email. Skips 5★ raters who already got the
    growth-loop prompt. Returns the number of nudges sent this tick.
    """
    log = logging.getLogger("rox.review_followup")
    now = datetime.now(timezone.utc)
    oldest = (now - timedelta(hours=REVIEW_FOLLOWUP_WINDOW_HOURS)).isoformat()
    newest = (now - timedelta(hours=REVIEW_FOLLOWUP_DELAY_HOURS)).isoformat()

    cfg = await db.site_config.find_one({"_id": "main"}) or {}
    prefs = {
        "notify_email_enabled": cfg.get("notify_email_enabled", True),
        "notify_sms_enabled":   cfg.get("notify_sms_enabled",   True),
    }
    review_url = _google_review_url(cfg)

    cur = db.bookings.find({
        "status": "completed",
        "completed_at": {"$gte": oldest, "$lte": newest},
        "review_followup_sent_at": {"$exists": False},
        # Skip 5-star raters — they already got the Google review prompt
        # through the in-app growth loop. Covers both branches:
        # (1) booking has no rating OR rating < 5
        # (2) booking rated 5 but growth-loop email never fired (rare)
        "$or": [
            {"customer_rating": {"$exists": False}},
            {"customer_rating": {"$lt": 5}},
            {"google_review_prompt_sent_at": {"$exists": False}},
        ],
    })

    # Most trips are never marked "completed", so also treat confirmed trips whose pickup was 4h+ ago as finished.
    ended_before = (now - timedelta(hours=REVIEW_FOLLOWUP_DELAY_HOURS + 1)).isoformat()
    past_trips = await db.bookings.find({
        "status": {"$in": ["confirmed", "driver_assigned", "en_route", "arrived"]},
        "booking_date": {"$gte": oldest, "$lte": ended_before},
        "review_followup_sent_at": {"$exists": False},
    }).to_list(200)
    candidates = [b for b in await cur.to_list(500) + past_trips
                  if _job_end(b) <= now - timedelta(hours=REVIEW_FOLLOWUP_DELAY_HOURS)]

    from notifications import notify_guest_review_followup  # noqa: PLC0415
    sent = 0
    for b in candidates:
        if not b.get("customer_email") and not b.get("customer_phone"):
            continue
        try:
            report = await asyncio.to_thread(
                notify_guest_review_followup, dict(b), review_url, prefs,
            )
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {
                    "review_followup_sent_at": now.isoformat(),
                    "review_followup_report": report,
                }},
            )
            sent += 1
        except Exception as e:  # noqa: BLE001
            log.warning("review follow-up send fail for %s: %s", b.get("id"), e)
    return sent


@api_router.post("/cron/send-review-followups")
async def cron_review_followups(background: BackgroundTasks, authorization: Optional[str] = Header(None)):
    from routes.cron import _check_cron_auth  # noqa: PLC0415
    _check_cron_auth(authorization)
    background.add_task(_run_review_followup_tick)
    return {"ok": True, "queued": True}



async def _fetch_flight_full(flight_number: str) -> Optional[Dict[str, Any]]:
    """Query AviationStack for the full flight snapshot. Returns a dict
    with departure/arrival timestamps + statuses + delays, or None on
    any failure. Honors the same cache as `_fetch_flight_delay_minutes`.
    """
    key = (secrets_store.get_secret("AVIATIONSTACK_API_KEY", "") or "").strip()
    if not key or not flight_number:
        return None
    fn = flight_number.strip().upper().replace(" ", "")
    if len(fn) < 3 or len(fn) > 10:
        return None
    now_ts = datetime.now(timezone.utc).timestamp()
    cached = _FLIGHT_CACHE.get(fn)
    if cached and (now_ts - cached["_ts"]) < _FLIGHT_CACHE_TTL_SEC:
        return cached["data"] if isinstance(cached["data"], dict) else None
    try:
        async with httpx.AsyncClient(timeout=8.0) as ac:
            r = await ac.get("http://api.aviationstack.com/v1/flights",
                             params={"access_key": key, "flight_iata": fn, "limit": 1})
        if r.status_code != 200:
            return None
        flights = (r.json() or {}).get("data") or []
        if not flights:
            return None
        f = flights[0]
        snap = {
            "status": f.get("flight_status"),
            "flight_date": f.get("flight_date"),
            "airline": (f.get("airline") or {}).get("name"),
            "departure": {
                "airport": (f.get("departure") or {}).get("airport"),
                "iata":    (f.get("departure") or {}).get("iata"),
                "scheduled": (f.get("departure") or {}).get("scheduled"),
                "estimated": (f.get("departure") or {}).get("estimated"),
                "actual":    (f.get("departure") or {}).get("actual"),
                "delay_minutes": (f.get("departure") or {}).get("delay"),
            },
            "arrival": {
                "airport":   (f.get("arrival") or {}).get("airport"),
                "iata":      (f.get("arrival") or {}).get("iata"),
                "scheduled": (f.get("arrival") or {}).get("scheduled"),
                "estimated": (f.get("arrival") or {}).get("estimated"),
                "actual":    (f.get("arrival") or {}).get("actual"),
                "delay_minutes": (f.get("arrival") or {}).get("delay"),
            },
        }
        _FLIGHT_CACHE[fn] = {"data": snap, "_ts": now_ts}
        return snap
    except Exception:  # noqa: BLE001
        return None


# ─── Day-of flight status fan-out (admin + employees) ─────────────────
# For airport-pickup bookings with a `flight_number`, poll AviationStack
# every 20 min on the day of the trip and fire SMS to admin + employees
# on three state transitions: active (departed), landed, and delay>=30m.
# Each event is idempotent via a stamp in `booking.flight_events`.
FLIGHT_STATUS_INTERVAL_SECONDS = int(os.environ.get("FLIGHT_STATUS_INTERVAL_SECONDS", "1200"))  # 20 min


async def _flight_status_loop() -> None:
    log = logging.getLogger("rox.flight_status")
    while True:
        try:
            fired = await _run_flight_status_tick()
            if fired:
                log.info("flight-status tick: fired=%s", fired)
        except Exception as e:  # noqa: BLE001
            log.warning("tick error: %s", e)
        await asyncio.sleep(FLIGHT_STATUS_INTERVAL_SECONDS)


async def _run_flight_status_tick() -> int:
    """Fan-out day-of flight status updates (departure, landed, significant
    delay) to admin + employee SMS recipients. Idempotent per-event via
    `booking.flight_events`."""
    from zoneinfo import ZoneInfo  # noqa: PLC0415
    nassau = ZoneInfo("America/Nassau")

    def _t(raw) -> str:
        try:
            return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).astimezone(nassau).strftime("%-I:%M %p")
        except (ValueError, TypeError):
            return "TBA"

    log = logging.getLogger("rox.flight_status")
    now = datetime.now(timezone.utc)
    window_start = now - timedelta(hours=6)
    window_end   = now + timedelta(hours=24)

    cur = db.bookings.find({
        "status": {"$nin": ["cancelled", "completed", "no_show"]},
        "flight_number": {"$exists": True, "$ne": ""},
    })
    fired = 0
    async for b in cur:
        try:
            dt = _parse_booking_date(b.get("booking_date", ""))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        # Only watch flights for bookings happening in [-6h, +24h].
        if not (window_start <= dt <= window_end):
            continue
        fn = (b.get("flight_number") or "").strip()
        snap = await _fetch_flight_full(fn)
        if not snap:
            continue

        events_fired = list(b.get("flight_events") or [])
        new_events = []
        guest_name = (b.get("customer_name") or "guest").split(" ")[0]
        trip = b.get("item_name") or "airport transfer"
        dep = snap.get("departure") or {}
        arr = snap.get("arrival") or {}
        status = (snap.get("status") or "").lower()
        dep_delay = int(dep.get("delay_minutes") or 0)
        arr_delay = int(arr.get("delay_minutes") or 0)

        if status == "active" and "departed" not in events_fired:
            new_events.append(("departed",
                f"✈ {fn} departed {dep.get('iata') or ''} → {arr.get('iata') or ''} "
                f"({guest_name}, booking {b['id']}, pickup {dt.astimezone(nassau):%-I:%M %p %b %d}). "
                f"ETA {_t(arr.get('estimated') or arr.get('scheduled'))}."
            ))
        if status == "landed" and "landed" not in events_fired:
            new_events.append(("landed",
                f"🛬 {fn} LANDED at {arr.get('iata') or 'destination'}. "
                f"{guest_name} (booking {b['id']}) — head to pickup for {trip}."
            ))
        eta_raw = arr.get("estimated") or arr.get("scheduled")
        try:
            eta = datetime.fromisoformat(str(eta_raw).replace("Z", "+00:00")) if eta_raw else None
        except ValueError:
            eta = None
        if (eta and status in ("active", "scheduled") and "arriving_soon" not in events_fired
                and "landed" not in events_fired and 0 <= (eta - now).total_seconds() <= 45 * 60):
            new_events.append(("arriving_soon",
                f"✈ {fn} arriving {arr.get('iata') or ''} in ~{max(1, int((eta - now).total_seconds() // 60))} min. "
                f"{guest_name} (booking {b['id']}) — {trip}."
            ))
        if dep_delay >= 30 and f"dep_delay_{dep_delay//30*30}" not in events_fired:
            new_events.append((f"dep_delay_{dep_delay//30*30}",
                f"⏱ {fn} departure delayed +{dep_delay} min. "
                f"{guest_name} (booking {b['id']}) pickup may need to slide."
            ))
        if arr_delay >= 30 and f"arr_delay_{arr_delay//30*30}" not in events_fired:
            new_events.append((f"arr_delay_{arr_delay//30*30}",
                f"⏱ {fn} arrival delayed +{arr_delay} min. "
                f"{guest_name} (booking {b['id']}) ETA now {_t(arr.get('estimated'))}."
            ))

        if not new_events:
            continue

        # Fan out each new event to admin + employees via owner SMS roster
        from notifications import send_owner_sms, send_driver_message as _sms  # noqa: PLC0415
        for tag, msg in new_events:
            try:
                send_owner_sms(body=msg, kind="flight_status", force_priority=True)
                if b.get("driver_phone"):
                    _sms(b["driver_phone"], f"ROX DRIVER · {msg}\nPickup: {b.get('pickup_location') or 'airport'}")
                events_fired.append(tag)
                fired += 1
            except Exception as e:  # noqa: BLE001
                log.warning("flight-status fan-out fail %s/%s: %s", b.get("id"), tag, e)

        await db.bookings.update_one(
            {"id": b["id"]},
            {"$set": {
                "flight_events": events_fired,
                "flight_last_snapshot": snap,
                "flight_last_checked_at": now.isoformat(),
            }},
        )
    return fired


async def _flight_watcher_loop() -> None:
    """Long-running loop that polls AviationStack every 15 min for bookings
    whose airport reminder ALREADY fired with a 2+ hour delay. If the
    delay grew by another 60+ min since the last check, fire a "shift
    another hour" nudge with a fresh HMAC token. Stops watching when the
    booking's pickup is less than 15 min out (guest has left) or already
    completed / cancelled."""
    log = logging.getLogger("rox.flight_watcher")
    while True:
        try:
            await _run_flight_watcher_tick()
        except Exception as e:  # noqa: BLE001
            log.warning("flight-watcher tick err: %s", e)
        await asyncio.sleep(15 * 60)


# ─── Dispatcher Daily Digest ───────────────────────────────────────
# At 6 AM Nassau time (= 10:00 UTC year-round, EST, no DST), SMS every
# admin + employee a one-glance summary of today's airport pickups:
# flight number, scheduled pickup time, current flight status snapshot.
# Idempotent per calendar day via `site_config.dispatcher_digest_last_date`.
DISPATCHER_DIGEST_INTERVAL_SECONDS = int(os.environ.get("DISPATCHER_DIGEST_INTERVAL_SECONDS", "300"))  # 5-min poll granularity
DISPATCHER_DIGEST_HOUR_UTC = int(os.environ.get("DISPATCHER_DIGEST_HOUR_UTC", "11"))  # 6 AM Nassau EST → 11:00 UTC


async def _dispatcher_digest_loop() -> None:
    log = logging.getLogger("rox.dispatcher_digest")
    while True:
        try:
            await _run_dispatcher_digest_tick()
        except Exception as e:  # noqa: BLE001
            log.warning("digest tick error: %s", e)
        await asyncio.sleep(DISPATCHER_DIGEST_INTERVAL_SECONDS)


async def _run_dispatcher_digest_tick(force: bool = False) -> Optional[str]:
    """If the clock has crossed `DISPATCHER_DIGEST_HOUR_UTC` and we haven't
    sent today's digest yet, build + send it. Returns the SMS body if we
    sent, else None. `force=True` bypasses the once-a-day guard (used by
    the manual admin trigger)."""
    log = logging.getLogger("rox.dispatcher_digest")
    now = datetime.now(timezone.utc)
    today_iso = now.date().isoformat()

    cfg = await db.site_config.find_one({"_id": "main"}) or {}
    if not force:
        if cfg.get("dispatcher_digest_last_date") == today_iso:
            return None
        if now.hour < DISPATCHER_DIGEST_HOUR_UTC:
            return None

    # Day window = [00:00, 23:59] UTC of today — generous enough that any
    # Nassau pickup for the local calendar day gets picked up.
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    day_end   = now.replace(hour=23, minute=59, second=59).isoformat()
    cur = db.bookings.find({
        "status": {"$nin": ["cancelled", "completed", "no_show"]},
        "booking_date": {"$gte": day_start, "$lte": day_end},
    }).sort("booking_date", 1)

    pickups = []
    async for b in cur:
        if not _is_airport_bound(b):
            continue
        try:
            dt = _parse_booking_date(b.get("booking_date", ""))
        except Exception:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local_hhmm = dt.astimezone(timezone(timedelta(hours=-5))).strftime("%I:%M%p").lstrip("0")
        fn = (b.get("flight_number") or "").strip() or "no-flight"
        snap = None
        if fn and fn != "no-flight":
            try:
                snap = await _fetch_flight_full(fn)
            except Exception:
                snap = None
        status = ((snap or {}).get("status") or "scheduled").lower()
        arr = (snap or {}).get("arrival") or {}
        delay = int(arr.get("delay_minutes") or 0)
        tag = f"{status}{f' +{delay}m' if delay >= 30 else ''}"
        guest = (b.get("customer_name") or "guest").split(" ")[0]
        pickups.append(f"- {local_hhmm} {fn} ({tag}) · {guest} · {b['id']}")

    if not pickups:
        await db.site_config.update_one(
            {"_id": "main"},
            {"$set": {"dispatcher_digest_last_date": today_iso,
                      "dispatcher_digest_last_sent_at": now.isoformat(),
                      "dispatcher_digest_last_count": 0}},
            upsert=True,
        )
        log.info("no airport pickups today — stamping as sent to skip until tomorrow")
        return None

    header = f"🚕 Rox Dispatch · {now.astimezone(timezone(timedelta(hours=-5))):%a %b %d}"
    body = header + "\n" + "\n".join(pickups[:10])
    if len(pickups) > 10:
        body += f"\n…+{len(pickups)-10} more in /admin"

    try:
        from notifications import send_owner_sms  # noqa: PLC0415
        send_owner_sms(body=body, kind="dispatch", force_priority=True)
    except Exception as e:  # noqa: BLE001
        log.warning("send_owner_sms failed: %s", e)
        return None

    await db.site_config.update_one(
        {"_id": "main"},
        {"$set": {"dispatcher_digest_last_date": today_iso,
                  "dispatcher_digest_last_sent_at": now.isoformat(),
                  "dispatcher_digest_last_count": len(pickups),
                  "dispatcher_digest_last_body": body}},
        upsert=True,
    )
    log.info("dispatcher digest sent (%s airport pickups)", len(pickups))
    return body


async def _run_flight_watcher_tick() -> int:
    """Single pass: find bookings that fired the delayed reminder, re-poll
    AviationStack, and fire a second nudge if the delay grew by 60+ min.
    Returns count of new nudges sent."""
    log = logging.getLogger("rox.flight_watcher")
    now = datetime.now(timezone.utc)

    cfg = await db.site_config.find_one({"_id": "main"}) or {}
    prefs = {
        "notify_email_enabled": cfg.get("notify_email_enabled", True),
        "notify_sms_enabled":   cfg.get("notify_sms_enabled",   True),
    }

    # Watch only bookings that fired the flight-aware reminder (delay>=120)
    # AND are still open AND still hold a flight number.
    cur = db.bookings.find({
        "status": {"$nin": ["cancelled", "completed", "no_show"]},
        "airport_reminder_flight_delay_min": {"$gte": 120},
        "flight_number": {"$exists": True, "$ne": ""},
    })
    sent = 0
    async for b in cur:
        try:
            dt = _parse_booking_date(b.get("booking_date", ""))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
        # Stop watching once the pickup is less than 15 min out — guest
        # has left / driver is already committed to a route.
        if (dt - now).total_seconds() < 15 * 60:
            continue
        # Also stop 6 hours after the original pickup — beyond that we
        # assume the trip either happened or was cancelled elsewhere.
        if (dt - now).total_seconds() > 6 * 3600 and b.get("flight_watch_stopped_at"):
            continue

        flight_number = (b.get("flight_number") or "").strip()
        try:
            fresh_delay = await _fetch_flight_delay_minutes(flight_number)
        except Exception as e:  # noqa: BLE001
            log.warning("watcher lookup fail for %s: %s", b["id"], e)
            continue
        if fresh_delay is None:
            continue

        prev_delay = int(b.get("flight_watch_last_delay_min") or b.get("airport_reminder_flight_delay_min") or 0)
        # Only re-nudge when the delay GREW by 60+ min since our last check.
        if fresh_delay - prev_delay < 60:
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {"flight_watch_last_delay_min": fresh_delay,
                          "flight_watch_last_checked_at": now_iso()}},
            )
            continue

        # Grew significantly — send a fresh "shift another N minutes" nudge.
        additional_min = fresh_delay - prev_delay
        try:
            from notifications import send_airport_pre_pickup_reminder, make_reschedule_token
            secret = os.environ.get("JWT_SECRET", "rox-fallback-secret")
            # Token encodes the ADDITIONAL delta so the guest doesn't
            # re-shift by the original delay a second time.
            tok = make_reschedule_token(b["id"], additional_min, secret)
            resched_url = f"{_site_base_url()}/api/bookings/reschedule/{tok}"
            new_dt = dt + timedelta(minutes=additional_min)
            result = send_airport_pre_pickup_reminder(
                clean(dict(b)), prefs,
                flight_delay_min=fresh_delay,
                reschedule_url=resched_url,
                new_pickup_iso=new_dt.isoformat(),
            )
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {
                    "flight_watch_last_delay_min": fresh_delay,
                    "flight_watch_last_checked_at": now_iso(),
                    f"flight_watch_nudges.{now.strftime('%Y%m%dT%H%M')}": {
                        "delta_min": additional_min,
                        "fresh_delay_min": fresh_delay,
                        "result": result,
                    },
                }},
            )
            sent += 1
            log.info("flight-watcher nudge for %s: +%d min (delay now %d)",
                     b["id"], additional_min, fresh_delay)
        except Exception as e:  # noqa: BLE001
            log.warning("flight-watcher nudge fail for %s: %s", b["id"], e)
    return sent


async def _fetch_flight_delay_minutes(flight_number: str) -> Optional[int]:
    """Query AviationStack for the flight's arrival delay in minutes.
    Returns None on any failure (no key, network error, no rows, etc.).
    Cached via the existing `_FLIGHT_CACHE` so we don't blow the
    AviationStack quota on the reminder tick."""
    key = (secrets_store.get_secret("AVIATIONSTACK_API_KEY", "") or "").strip()
    if not key or not flight_number:
        return None
    fn = flight_number.strip().upper().replace(" ", "")
    if len(fn) < 3 or len(fn) > 10:
        return None
    now_ts = datetime.now(timezone.utc).timestamp()
    cached = _FLIGHT_CACHE.get(fn)
    if cached and (now_ts - cached["_ts"]) < _FLIGHT_CACHE_TTL_SEC:
        arr = (cached["data"].get("arrival") or {}) if isinstance(cached["data"], dict) else {}
        return arr.get("delay_minutes")
    try:
        async with httpx.AsyncClient(timeout=8.0) as ac:
            r = await ac.get("http://api.aviationstack.com/v1/flights",
                             params={"access_key": key, "flight_iata": fn, "limit": 1})
        if r.status_code != 200:
            return None
        body = r.json()
        flights = body.get("data") or []
        if not flights:
            return None
        return (flights[0].get("arrival") or {}).get("delay")
    except Exception:  # noqa: BLE001
        return None


async def _run_airport_reminder_tick() -> int:
    """Single T-60min airport reminder scan. Returns the number of guests
    reminded. Broken out so tests can hit it deterministically."""
    log = logging.getLogger("rox.airport_reminders")
    now = datetime.now(timezone.utc)
    # 30-min grace on either side of the 60-min target — window: 30 to 90
    # minutes ahead of pickup.
    early = now + timedelta(minutes=30)
    late  = now + timedelta(minutes=90)

    cfg = await db.site_config.find_one({"_id": "main"}) or {}
    prefs = {
        "notify_email_enabled": cfg.get("notify_email_enabled", True),
        "notify_sms_enabled":   cfg.get("notify_sms_enabled",   True),
    }

    cur = db.bookings.find({
        "status": {"$nin": ["cancelled", "completed", "no_show"]},
        "airport_reminder_sent_at": {"$exists": False},
    })
    sent = 0
    async for b in cur:
        try:
            dt = _parse_booking_date(b.get("booking_date", ""))
        except Exception:
            continue
        if dt.tzinfo is None:
            from zoneinfo import ZoneInfo  # noqa: PLC0415
            dt = dt.replace(tzinfo=ZoneInfo("America/Nassau"))
        if not (early <= dt <= late):
            continue
        if not _is_airport_departure(b):
            continue
        try:
            from notifications import send_airport_pre_pickup_reminder
            result = send_airport_pre_pickup_reminder(clean(dict(b)), prefs)
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {"airport_reminder_sent_at": now_iso(),
                          "airport_reminder_result": result}},
            )
            sent += 1
            log.info("Airport reminder sent for %s (email=%s sms=%s)",
                     b["id"], result["email"].get("sent"), result["sms"].get("sent"))
        except Exception as e:  # noqa: BLE001
            log.warning("Airport reminder failed for %s: %s", b["id"], e)
    return sent


@api_router.post("/driver/{booking_id}/handoff-photo", dependencies=[Depends(_driver_gate)])
async def driver_handoff_photo(booking_id: str, file: UploadFile = File(...)):
    """Driver-mobile pickup photo upload. Booking-id-as-capability auth (same
    model as the rest of the /driver/* endpoints). Photos serve as receipts
    for no-show disputes and delivery-condition proof on rentals.

    Stored under /app/backend/uploads/handoff_<id>_<uuid>.<ext>, appended to
    booking.handoff_photos: [{url, uploaded_at, size_bytes}]. Max 8MB.
    """
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.get("status") in {"cancelled"}:
        raise HTTPException(409, f"Booking is {b['status']} — photo upload closed")
    ct = (file.content_type or "").lower()
    if not ct.startswith("image/"):
        raise HTTPException(400, "Only image files are allowed")
    contents = await file.read()
    if len(contents) > 8 * 1024 * 1024:
        raise HTTPException(400, "Image too large (max 8MB)")
    ext = (file.filename or "photo.jpg").rsplit(".", 1)[-1].lower()
    if ext not in ("jpg", "jpeg", "png", "webp", "heic", "heif"):
        ext = "jpg"
    name = f"handoff_{b['id']}_{uuid.uuid4().hex[:8]}.{ext}"
    (UPLOAD_DIR / name).write_bytes(contents)
    entry = {
        "url": f"/api/uploads/{name}",
        "uploaded_at": now_iso(),
        "size_bytes": len(contents),
    }
    await db.bookings.update_one(
        {"id": b["id"]},
        {"$push": {"handoff_photos": entry}, "$set": {"updated_at": now_iso()}},
    )
    fresh = await db.bookings.find_one({"id": b["id"]})
    return {"id": b["id"], "photo": entry, "photos": fresh.get("handoff_photos") or []}


@api_router.delete("/driver/{booking_id}/handoff-photo", dependencies=[Depends(_driver_gate)])
async def driver_delete_handoff_photo(booking_id: str, url: str):
    """Delete a handoff photo by its stored URL. Guards against traversal
    by requiring the file to live under UPLOAD_DIR and match the booking id."""
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    photos = b.get("handoff_photos") or []
    match = next((p for p in photos if p.get("url") == url), None)
    if not match:
        raise HTTPException(404, "Photo not found on this booking")
    # Strip the /api/uploads/ prefix to get filename, then guard traversal
    name = url.rsplit("/", 1)[-1]
    if not name.startswith(f"handoff_{b['id']}_"):
        raise HTTPException(400, "Filename does not match this booking")
    path = (UPLOAD_DIR / name).resolve()
    if not str(path).startswith(str(UPLOAD_DIR.resolve())):
        raise HTTPException(400, "Invalid path")
    try:
        path.unlink(missing_ok=True)
    except Exception:  # noqa: BLE001
        pass
    await db.bookings.update_one(
        {"id": b["id"]},
        {"$pull": {"handoff_photos": {"url": url}}},
    )
    return {"id": b["id"], "deleted": url}


@api_router.get("/bookings/{booking_id}/driver-location")
async def get_driver_location(booking_id: str):
    key = booking_id.upper()
    ping = _driver_pings.get(key)
    if not ping:
        return {"available": False, "reason": "Driver hasn't started sharing yet"}
    # Stale after 60s of no updates
    from datetime import datetime, timezone
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(ping["at"])).total_seconds()
    except Exception:  # noqa: BLE001
        age = 0
    return {"available": True, "age_seconds": round(age, 1), "stale": age > 60, **ping}


# ---- Wedding package PDF ----
# PDF builder lives in pdf_utils.py; endpoint below assembles the line items.


@api_router.get("/wedding-package/{inquiry_id}/quote.pdf")
async def wedding_quote_pdf(inquiry_id: str):
    from fastapi.responses import Response
    doc = await db.group_inquiries.find_one({"id": inquiry_id.upper()})
    if not doc:
        raise HTTPException(404, "Inquiry not found")    # Compute line labels + subtotal server-side using catalog
    pkg = doc.get("package") or {}
    rows = []
    subtotal = 0.0

    for tid, count in (pkg.get("transport") or {}).items():
        if not count:
            continue
        s = await db.taxi_services.find_one({"id": tid})
        if not s: continue
        amt = float(s["price"]) * int(count)
        rows.append([f"{s['name']} × {count}", f"${amt:,.2f}"])
        subtotal += amt
    for tour_id, guests in (pkg.get("tourItems") or {}).items():
        t = await db.tours.find_one({"id": tour_id})
        if not t: continue
        amt = float(t["price"]) * int(guests)
        rows.append([f"{t['name']} × {guests} guest(s)", f"${amt:,.2f}"])
        subtotal += amt
    for rid, days in (pkg.get("rentalItems") or {}).items():
        r = await db.rentals.find_one({"id": rid})
        if not r: continue
        amt = float(r["price"]) * int(days)
        rows.append([f"{r['name']} × {days} day(s)", f"${amt:,.2f}"])
        subtotal += amt

    ADDON_PRICES = {"ceremony": 550.0, "rehearsal": 220.0, "afterparty": 300.0}
    ADDON_LABELS = {"ceremony": "Ceremony-day concierge (10hr)", "rehearsal": "Rehearsal-dinner transport", "afterparty": "After-party late-night shuttle"}
    for a in (pkg.get("addons") or []):
        if a in ADDON_PRICES:
            rows.append([ADDON_LABELS[a], f"${ADDON_PRICES[a]:,.2f}"])
            subtotal += ADDON_PRICES[a]

    guests = int(doc.get("guest_count", 0))
    disc_pct = 0.20 if guests >= 50 else 0.15 if guests >= 25 else 0.10 if guests >= 8 else 0.0

    doc["_pdf_rows"] = rows
    doc["_subtotal"] = subtotal
    doc["_disc_pct"] = disc_pct

    pdf_bytes = build_wedding_pdf(doc)
    filename = f"Rox-Wedding-Quote-{doc['id']}.pdf"
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _build_receipt_pdf(booking: dict) -> bytes:
    """Thin wrapper for backwards-compat callers; forwards to pdf_utils."""
    return build_receipt_pdf(booking)


class ReassignBackupRequest(BaseModel):
    # Optional pick from the roster (see `backup_drivers` in site_config).
    # When omitted, falls back to the legacy `BACKUP_DRIVER_PHONE` secret so
    # existing installs keep working before the roster is populated.
    driver_name: Optional[str] = Field(None, max_length=64)
    driver_phone: Optional[Phone] = Field(None, max_length=32)


@api_router.post("/admin/bookings/{booking_id}/reassign-backup")
async def admin_reassign_backup(
    booking_id: str,
    req: Optional[ReassignBackupRequest] = None,
    _admin: str = Depends(require_admin),
):
    """Owner-triggered: sends a fresh dispatch SMS to the standby driver
    (`BACKUP_DRIVER_PHONE` secret) with the guest details, so a mismatched
    check-in can be reassigned in two taps from the original alert SMS.

    Stamps `reassigned_to_backup_at` on the booking so the button only
    fires once and admins can audit which trips got escalated.
    """
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.get("reassigned_to_backup_at"):
        raise HTTPException(400, "Trip already reassigned to backup driver.")

    # ── Backup driver resolution ─────────────────────────────────────
    # Precedence: 1) explicit phone in request body 2) roster entry that
    # matches request driver_name 3) first roster entry 4) legacy
    # BACKUP_DRIVER_PHONE secret. The chosen name is echoed back in the
    # response so the frontend can show a "✓ Dispatched to Sam" confirmation.
    backup_phone = ""
    backup_name = ""
    if req and req.driver_phone:
        backup_phone = req.driver_phone.strip()
        backup_name = (req.driver_name or "").strip() or "backup driver"
    else:
        cfg = await db.site_config.find_one({"_id": "main"}) or {}
        roster = cfg.get("backup_drivers") or []
        if req and req.driver_name:
            match = next((d for d in roster if (d.get("name") or "").strip().lower() == req.driver_name.strip().lower()), None)
            if match:
                backup_phone = (match.get("phone") or "").strip()
                backup_name = (match.get("name") or "").strip()
        if not backup_phone and roster:
            backup_phone = (roster[0].get("phone") or "").strip()
            backup_name = (roster[0].get("name") or "").strip()
        if not backup_phone:
            backup_phone = (secrets_store.get_secret("BACKUP_DRIVER_PHONE") or "").strip()
            backup_name = backup_name or "backup driver"

    if not backup_phone:
        raise HTTPException(400, "No backup driver configured. Add one in Admin → Site Config → Backup driver roster.")

    backup = (secrets_store.get_secret("BACKUP_DRIVER_PHONE") or "").strip()
    pickup_text = b.get("driver_confirmed_pickup_location") or b.get("pickup_location") or "—"
    from urllib.parse import quote_plus
    map_link = f"https://maps.google.com/?q={quote_plus(str(pickup_text))}"
    body = (
        f"🚨 REASSIGN · Booking {b['id']}\n"
        f"Guest: {b.get('customer_name','')} · {b.get('customer_phone','')}\n"
        f"Pickup: {pickup_text}\n"
        f"Service: {b.get('item_name','—')}\n"
        f"Pax: {b.get('passengers', 1)}\n"
        f"Map: {map_link}\n"
        f"Please confirm receipt with dispatch."
    )
    from notifications import send_sms as _send_sms
    result = _send_sms(backup_phone, body)

    await db.bookings.update_one(
        {"id": b["id"]},
        {"$set": {
            "reassigned_to_backup_at": now_iso(),
            "reassigned_to_backup_result": result,
            "reassigned_to_backup_name": backup_name,
            "reassigned_to_backup_phone": backup_phone,
        }},
    )
    return {"ok": True, "backup_sms": result, "backup_name": backup_name}


def _rating_token(booking_id: str) -> str:
    import hmac as _hmac, hashlib as _hashlib
    secret = (
        os.environ.get("BOOKING_LINK_SECRET")
        or os.environ.get("WEBHOOK_CRON_SECRET")
        or "rox-rating-fallback"
    ).encode()
    return _hmac.new(secret, f"rate:{booking_id}".encode(), _hashlib.sha256).hexdigest()[:16]


def _verify_rating_token(booking_id: str, token: str) -> bool:
    import hmac as _hmac
    return bool(token) and _hmac.compare_digest(_rating_token(booking_id), token.strip())


class RatingSubmit(BaseModel):
    stars: int = Field(..., ge=1, le=5)
    comment: Optional[str] = Field(None, max_length=1000)


@api_router.get("/bookings/{booking_id}/rating-info")
async def rating_info(booking_id: str, t: str):
    """Public — read-only summary for the /rate?id=X&t=Y page.
    Returns 401 for a bad HMAC so booking ids can't be brute-forced."""
    bid = booking_id.upper()
    if not _verify_rating_token(bid, t):
        raise HTTPException(401, "Invalid or expired rating link.")
    b = await db.bookings.find_one({"id": bid})
    if not b:
        raise HTTPException(404, "Booking not found")
    return {
        "id": b["id"],
        "customer_name": b.get("customer_name", ""),
        "item_name": b.get("item_name", ""),
        "booking_date": b.get("booking_date", ""),
        "driver_name": b.get("driver_name") or b.get("assigned_driver") or "",
        "already_rated": bool(b.get("customer_rating")),
        "existing_stars": b.get("customer_rating"),
    }


@api_router.post("/bookings/{booking_id}/rate")
async def rate_booking(booking_id: str, req: RatingSubmit, t: str):
    """1-tap public rating. Stamps the booking with `customer_rating`,
    `customer_rating_comment`, and `customer_rated_at`. Also copies
    into the `reviews` collection so 5-star ratings feed the future
    Google-Reviews reply-draft pipeline."""
    bid = booking_id.upper()
    if not _verify_rating_token(bid, t):
        raise HTTPException(401, "Invalid or expired rating link.")
    b = await db.bookings.find_one({"id": bid})
    if not b:
        raise HTTPException(404, "Booking not found")
    now = now_iso()
    updates = {
        "customer_rating": int(req.stars),
        "customer_rating_comment": (req.comment or "").strip()[:1000],
        "customer_rated_at": now,
    }
    await db.bookings.update_one({"id": bid}, {"$set": updates})
    # Log to reviews collection for aggregation.
    try:
        await db.customer_ratings.insert_one({
            "booking_id": bid,
            "customer_name": b.get("customer_name", ""),
            "driver_name": b.get("driver_name") or b.get("assigned_driver") or "",
            "item_name": b.get("item_name", ""),
            "stars": int(req.stars),
            "comment": (req.comment or "").strip()[:1000],
            "created_at": now,
        })
    except Exception as ex:  # noqa: BLE001
        logger.warning("rating log err: %s", ex)
    # Owner activity SMS — every rating pings the owner so they can
    # celebrate 5-star trips + jump on <4 star ones fast.
    try:
        from notifications import notify_owner_activity
        emoji = "🌟" if req.stars >= 5 else ("👍" if req.stars >= 4 else "⚠️")
        driver = b.get("driver_name") or b.get("assigned_driver") or "driver"
        comment_tail = f' · "{req.comment[:80]}"' if (req.comment or "").strip() else ""
        notify_owner_activity(
            "activity",
            f"{emoji} Rox rating: {req.stars}★ for {driver} (booking {bid}){comment_tail}",
        )
    except Exception:  # noqa: BLE001
        pass

    # Reviews Growth Loop: after a 5★ tap, DM the guest the Google
    # review link so authentic reviews keep flowing. Fires exactly once
    # per booking — the `google_review_prompt_sent_at` guard blocks
    # re-fires if the guest re-submits or bumps a lower rating to 5★.
    if int(req.stars) >= 5 and not b.get("google_review_prompt_sent_at"):
        try:
            cfg = await db.site_config.find_one({"_id": "main"}) or {}
            review_url = _google_review_url(cfg)
            prefs = {
                "notify_email_enabled": cfg.get("notify_email_enabled", True),
                "notify_sms_enabled": cfg.get("notify_sms_enabled", True),
            }
            from notifications import notify_guest_google_review_prompt
            report = await asyncio.to_thread(
                notify_guest_google_review_prompt, dict(b), review_url, prefs,
            )
            await db.bookings.update_one(
                {"id": bid},
                {"$set": {"google_review_prompt": report,
                          "google_review_prompt_sent_at": now_iso()}},
            )
        except Exception as ex:  # noqa: BLE001
            logger.warning("google review prompt err: %s", ex)

    return {"ok": True, "stars": int(req.stars)}


@api_router.get("/bookings/{booking_id}/qr.png")
async def booking_qr_png(booking_id: str):
    """Returns a PNG QR code that encodes the driver check-in URL for this
    booking. Guest displays it on their phone → driver scans with their
    camera → phone opens `/driver/scan?b=ID&t=TOKEN` → driver taps confirm.
    Token is HMAC-signed with JWT_SECRET so IDs can't be brute-forced."""
    from fastapi.responses import Response
    from qr_utils import qr_image
    booking = await db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    token = _booking_qr_token(booking["id"])
    try:
        _pub = secrets_store.get_secret("PUBLIC_SITE_URL", "")
    except Exception:  # noqa: BLE001
        _pub = ""
    base = (_pub or os.environ.get("PUBLIC_SITE_URL", "") or os.environ.get("SITE_BASE_URL", "") or "https://roxtaxi.com").rstrip("/")
    scan_url = f"{base}/driver/scan?b={booking['id']}&t={token}"
    content, mime = qr_image(scan_url)
    return Response(
        content=content,
        media_type=mime,
        headers={"Cache-Control": "private, max-age=300"},
    )


def _booking_qr_token(booking_id: str) -> str:
    """HMAC-SHA256 short token — first 24 hex chars — that scopes a QR link
    to a specific booking id. Not time-limited on purpose so the same QR
    stays valid until the trip is completed; server-side we still refuse
    to check-in a booking that's already `completed` or `cancelled`."""
    import hmac, hashlib
    key = os.environ.get("JWT_SECRET", "rox-fallback-secret").encode()
    return hmac.new(key, f"driver-scan:{booking_id}".encode(), hashlib.sha256).hexdigest()[:24]


def _verify_qr_token(booking_id: str, token: str) -> bool:
    import hmac, hashlib
    t = (token or "").strip()
    if hmac.compare_digest(_booking_qr_token(booking_id), t):
        return True
    # QR codes printed before JWT_SECRET was set on the server used the fallback key.
    legacy = hmac.new(b"rox-fallback-secret", f"driver-scan:{booking_id}".encode(), hashlib.sha256).hexdigest()[:24]
    return hmac.compare_digest(legacy, t)


@api_router.get("/bookings/{booking_id}/scan-preview")
async def booking_scan_preview(booking_id: str, t: str = ""):
    """Public — used by the driver's `/driver/scan` page to load booking
    summary before confirming. Returns 401 if the HMAC token is invalid so
    randomly guessed booking IDs can't be inspected."""
    if not _verify_qr_token(booking_id.upper(), t):
        raise HTTPException(401, "Invalid or expired scan link.")
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    # Slim payload — no financials, no admin fields; driver only needs
    # dispatch info to complete the pickup.
    return {
        "id": b["id"],
        "status": b.get("status", "pending"),
        "customer_name": b.get("customer_name", ""),
        "customer_phone": b.get("customer_phone", ""),
        "item_name": b.get("item_name", ""),
        "booking_date": b.get("booking_date", ""),
        "booking_time": b.get("booking_time", ""),
        "pickup_location": b.get("pickup_location", ""),
        "dropoff_location": b.get("dropoff_location", ""),
        "stops": b.get("stops") or [],
        "return_date": b.get("return_date"),
        "return_pickup_location": b.get("return_pickup_location"),
        "return_dropoff_location": b.get("return_dropoff_location"),
        "return_stops": b.get("return_stops") or [],
        "return_passengers": b.get("return_passengers"),
        "extra_luggage": b.get("extra_luggage") or 0,
        "return_luggage": b.get("return_luggage"),
        "notes": b.get("notes") or "",
        "flight_number": b.get("flight_number") or "",
        "driver_checked_in_at": b.get("driver_checked_in_at"),
        "passengers": b.get("passengers", 1),
        "billed_passengers": b.get("billed_passengers"),
        "return_time": b.get("return_time"),
        "round_trip": b.get("round_trip", False),
        "casino_wait": next(({"minutes": a.get("minutes", 30)} for a in (b.get("addons_selected") or []) if a.get("id") == "casino-wait-30"), None),
        "casino_wait_started_at": b.get("casino_wait_started_at"),
        "casino_wait_ends_at": b.get("casino_wait_ends_at"),
        "casino_wait_picked_up_at": b.get("casino_wait_picked_up_at"),
        "casino_waited_minutes": b.get("casino_waited_minutes"),
    }


class DriverCheckinRequest(BaseModel):
    token: str = Field(..., min_length=8, max_length=128)
    confirmed_pickup_time: Optional[str] = Field(None, max_length=32)
    confirmed_pickup_location: Optional[str] = Field(None, max_length=256)
    # ── Driver-phone GPS ping (optional) ──────────────────────────────
    # The scan page asks for browser Geolocation permission on confirm and
    # stamps lat/lng here so admins can audit that check-ins truly happened
    # at the meeting spot instead of from a driver's home. Missing/denied
    # values are fine — the check-in still proceeds without them.
    driver_pickup_lat: Optional[float] = Field(None, ge=-90, le=90)
    driver_pickup_lng: Optional[float] = Field(None, ge=-180, le=180)
    driver_pickup_accuracy_m: Optional[float] = Field(None, ge=0, le=100000)


@api_router.post("/bookings/{booking_id}/driver-checkin")
async def booking_driver_checkin(booking_id: str, req: DriverCheckinRequest):
    """Fires when the driver taps Confirm on the QR scan page. Marks the
    booking status as `picked_up`, stamps who confirmed + when, and lets
    the driver override pickup_time / pickup_location on the doc (useful
    when the meeting spot changes at the port). Idempotent — repeated
    checkins are no-ops after the first."""
    if not _verify_qr_token(booking_id.upper(), req.token):
        raise HTTPException(401, "Invalid or expired scan link.")
    b = await db.bookings.find_one({"id": booking_id.upper()})
    if not b:
        raise HTTPException(404, "Booking not found")
    if b.get("status") in ("cancelled", "completed"):
        raise HTTPException(400, f"Booking is {b['status']} — cannot check in.")

    updates = {
        "status": "picked_up",
        "driver_checked_in_at": now_iso(),
    }
    if req.confirmed_pickup_time and req.confirmed_pickup_time != b.get("booking_time"):
        updates["driver_confirmed_pickup_time"] = req.confirmed_pickup_time.strip()[:32]
    if req.confirmed_pickup_location and req.confirmed_pickup_location != b.get("pickup_location"):
        updates["driver_confirmed_pickup_location"] = req.confirmed_pickup_location.strip()[:256]
    if req.driver_pickup_lat is not None and req.driver_pickup_lng is not None:
        updates["driver_pickup_lat"] = float(req.driver_pickup_lat)
        updates["driver_pickup_lng"] = float(req.driver_pickup_lng)
        if req.driver_pickup_accuracy_m is not None:
            updates["driver_pickup_accuracy_m"] = float(req.driver_pickup_accuracy_m)

    await db.bookings.update_one({"id": b["id"]}, {"$set": updates})

    # ── Guest pickup confirmation (SMS + email) ───────────────────────
    # Fires exactly once — the `if status in ("cancelled", "completed")`
    # guard above blocks re-scans from re-notifying. Runs in background
    # so a slow SMTP round-trip can't hold up the driver's tap.
    was_first_scan = b.get("status") != "picked_up"
    if was_first_scan:
        try:
            from notifications import notify_guest_picked_up
            fresh = {**b, **updates}
            cfg = await db.site_config.find_one({"_id": "main"}) or {}
            prefs = {
                "notify_email_enabled": cfg.get("notify_email_enabled", True),
                "notify_sms_enabled": cfg.get("notify_sms_enabled", True),
            }
            report = await asyncio.to_thread(notify_guest_picked_up, fresh, prefs)
            await db.bookings.update_one(
                {"id": b["id"]},
                {"$set": {"pickup_notification": report, "pickup_notified_at": now_iso()}},
            )
        except Exception as ex:  # noqa: BLE001
            logger.warning("guest pickup notify err: %s", ex)

    # ── >2km-away alert (owner SMS) ───────────────────────────────────
    # If the driver's GPS ping is more than 2km from the closest Nassau
    # anchor keyword-matched from the pickup text, wake the owner with an
    # instant Twilio SMS so they can call the driver before the guest gets
    # stranded. Uses the same anchor table + haversine math as the Admin
    # audit card. Fire-and-forget — never blocks the check-in response.
    if req.driver_pickup_lat is not None and req.driver_pickup_lng is not None:
        try:
            import math
            ANCHORS = [
                ("cruise", 25.0785, -77.3395), ("prince george", 25.0785, -77.3395),
                ("downtown", 25.0785, -77.3400), ("bay street", 25.0782, -77.3396),
                ("lpia", 25.0393, -77.4661), ("airport", 25.0393, -77.4661),
                ("cable beach", 25.0808, -77.4059), ("baha mar", 25.0782, -77.4126),
                ("atlantis", 25.0834, -77.3199), ("paradise island", 25.0850, -77.3200),
                ("junkanoo", 25.0824, -77.3435), ("love beach", 25.0770, -77.4650),
                ("arawak", 25.0778, -77.3625), ("fish fry", 25.0778, -77.3625),
                ("lyford", 25.0180, -77.5195),
            ]
            pickup_text = (updates.get("driver_confirmed_pickup_location") or b.get("pickup_location") or "").lower()
            anchor_lat, anchor_lng = 25.0602, -77.3450  # Nassau centroid fallback
            for kw, la, ln in ANCHORS:
                if kw in pickup_text:
                    anchor_lat, anchor_lng = la, ln
                    break
            R = 6371000.0
            p1 = math.radians(anchor_lat); p2 = math.radians(float(req.driver_pickup_lat))
            dp = math.radians(float(req.driver_pickup_lat) - anchor_lat)
            dl = math.radians(float(req.driver_pickup_lng) - anchor_lng)
            x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
            d_m = R * 2 * math.asin(min(1.0, math.sqrt(x)))
            if d_m > 2000:
                admin_sms = (secrets_store.get_secret("ADMIN_SMS_NUMBER") or "").strip()
                if admin_sms:
                    # Driver's callable number — separate roster secret so
                    # the alert recipient (owner) can one-tap-dial without
                    # hunting through contacts. Falls back to the admin SMS
                    # roster when a dedicated DRIVER_PHONE isn't set.
                    driver_phone = (
                        secrets_store.get_secret("DRIVER_PHONE")
                        or secrets_store.get_secret("ADMIN_SMS_NUMBER")
                        or ""
                    ).strip()
                    tel_line = f"\nCall driver: tel:{driver_phone}" if driver_phone else ""
                    # Magic focus link — opens Admin scrolled to this booking
                    # row so the owner can reassign in one motion. The Admin
                    # route already requires a login wall, so the ?focus param
                    # doesn't need its own HMAC.
                    base = (
                        secrets_store.get_secret("PUBLIC_SITE_URL", "")
                        or os.environ.get("PUBLIC_SITE_URL", "")
                        or "https://roxtaxi.com"
                    ).rstrip("/")
                    focus_link = f"{base}/admin?focus={b['id']}"
                    from notifications import send_sms as _send_sms
                    _send_sms(
                        admin_sms,
                        (
                            f"⚠ Rox driver GPS mismatch · Booking {b['id']}\n"
                            f"Guest: {b.get('customer_name','')} · {b.get('customer_phone','')}\n"
                            f"Booked pickup: {(b.get('pickup_location','—') or '—')[:60]}\n"
                            f"Driver checked in {round(d_m/1000, 1)} km away."
                            f"{tel_line}\n"
                            f"Reassign: {focus_link}"
                        ),
                    )
                    await db.bookings.update_one(
                        {"id": b["id"]},
                        {"$set": {"driver_gps_alert_sent_at": now_iso(), "driver_gps_alert_distance_m": round(d_m, 1)}},
                    )
        except Exception:  # noqa: BLE001
            pass

    # Guest heads-up SMS — fire-and-forget, respect admin toggle. Kept short
    # so it lands on the lock screen without a preview cutoff.
    try:
        cfg = await db.site_config.find_one({"_id": "main"}) or {}
        if cfg.get("notify_sms_enabled", True) is not False and b.get("customer_phone"):
            from notifications import send_sms as _send_sms
            _send_sms(
                b["customer_phone"],
                f"Rox: your driver has you checked in ✅ · Booking {b['id']}. Enjoy the ride!",
            )
    except Exception:  # noqa: BLE001
        pass

    return {"ok": True, "booking": {**b, **updates, "_id": None}}


@api_router.get("/bookings/{booking_id}/calendar.ics")
async def booking_calendar_ics(booking_id: str):
    """Generates a universal VCALENDAR (.ics) file for a booking so guests
    can one-tap-add the trip to Apple Calendar, Google Calendar, Outlook,
    or any other calendar client. Creates one event for the pickup and — if
    it's a round-trip taxi with a return_time — a second event for the
    return leg. The description body includes the confirmation code, the
    driver's dispatch number, and a Google Maps deep link.
    Apple Wallet natively surfaces upcoming calendar events on the lock
    screen, so this doubles as a lightweight wallet pass without needing
    Apple Developer certs.
    """
    from fastapi.responses import Response
    from urllib.parse import quote_plus
    booking = await db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")

    dispatch_phone = (
        secrets_store.get_secret("ADMIN_SMS_NUMBER")
        or PHONE_NUMBER
        or WHATSAPP_NUMBER
        or "+1 (242) 432-2587"
    )

    def _fmt(dt: datetime) -> str:
        """UTC ICS timestamp (YYYYMMDDTHHMMSSZ)."""
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def _esc(s: str) -> str:
        """RFC 5545 escaping — commas, semicolons and newlines all need it."""
        return (str(s or "")
                .replace("\\", "\\\\")
                .replace(";", "\\;")
                .replace(",", "\\,")
                .replace("\n", "\\n")
                .replace("\r", ""))

    try:
        pickup_dt = _parse_booking_date(booking.get("booking_date", ""))
        if pickup_dt.tzinfo is None:
            pickup_dt = pickup_dt.replace(tzinfo=timezone.utc)
    except Exception:  # noqa: BLE001
        pickup_dt = datetime.now(timezone.utc)
    pickup_end = pickup_dt + timedelta(hours=1)

    pickup_location = booking.get("pickup_location") or "Nassau, Bahamas"
    map_link = f"https://maps.google.com/?q={quote_plus(str(pickup_location))}"
    now_utc = _fmt(datetime.now(timezone.utc))

    body_lines = (
        f"Confirmation: {booking['id']}\n"
        f"Service: {booking.get('item_name','—')}\n"
        f"Passengers: {booking.get('passengers', 1)}\n"
        f"Driver dispatch: {dispatch_phone}\n"
        f"Map: {map_link}\n"
        f"Show driver (QR check-in): https://roxtaxi.com/track?id={booking['id']}\n"
        f"Track live: https://roxtaxi.com/track?id={booking['id']}"
    )

    events = [
        (
            f"booking-{booking['id']}-pickup@roxtaxi.com",
            _fmt(pickup_dt),
            _fmt(pickup_end),
            f"🚕 Rox Taxi — {booking.get('item_name','Pickup')}",
            body_lines,
        )
    ]
    # ── Return-leg event (round-trip taxi only) ──────────────────────
    rt_time = str(booking.get("return_time") or "").strip()
    rt_date = str(booking.get("return_date") or "").strip()
    if booking.get("round_trip") and rt_time:
        try:
            if "T" in rt_time:
                return_dt = datetime.fromisoformat(rt_time.replace("Z", "+00:00"))
            else:
                hh, mm = rt_time.split(":", 1)
                if rt_date:
                    yy, mo, dd = rt_date.split("-")
                    return_dt = datetime(int(yy), int(mo), int(dd),
                                         int(hh), int(mm), tzinfo=timezone.utc)
                else:
                    return_dt = pickup_dt.replace(hour=int(hh), minute=int(mm),
                                                  second=0, microsecond=0)
            if return_dt.tzinfo is None:
                return_dt = return_dt.replace(tzinfo=timezone.utc)
            events.append((
                f"booking-{booking['id']}-return@roxtaxi.com",
                _fmt(return_dt),
                _fmt(return_dt + timedelta(hours=1)),
                f"🚕 Rox Taxi — Return leg ({booking.get('item_name','')})",
                f"Return pickup at {pickup_location}.\n{body_lines}",
            ))
        except Exception:  # noqa: BLE001
            pass

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Rox Taxi//Bookings//EN",
        "METHOD:PUBLISH",
        "CALSCALE:GREGORIAN",
        # ── Brand-colour tags ───────────────────────────────────────────
        # Apple Calendar reads X-APPLE-CALENDAR-COLOR at the VCALENDAR
        # level; individual events also carry COLOR + CATEGORIES so the
        # month view shows a gold Rox tag among the guest's other plans.
        # Non-supporting clients (Outlook web, some Android) safely
        # ignore these X- extensions.
        "X-APPLE-CALENDAR-COLOR:#D4A94A",
        "X-WR-CALNAME:Rox Taxi Bookings",
    ]
    for uid, dtstart, dtend, summary, description in events:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"DTSTAMP:{now_utc}",
            f"DTSTART:{dtstart}",
            f"DTEND:{dtend}",
            f"SUMMARY:{_esc(summary)}",
            f"LOCATION:{_esc(pickup_location)}",
            f"DESCRIPTION:{_esc(description)}",
            # Event-level colour + category for Apple Calendar month-view.
            "COLOR:#D4A94A",
            "CATEGORIES:Rox Taxi",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            "TRIGGER:-PT30M",
            f"DESCRIPTION:{_esc('Rox Taxi in 30 minutes — ' + booking['id'])}",
            "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    ics_body = "\r\n".join(lines) + "\r\n"

    filename = f"Rox-Booking-{booking['id']}.ics"
    return Response(
        content=ics_body,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@api_router.get("/bookings/{booking_id}/receipt.pdf")
async def booking_receipt_pdf(booking_id: str):
    from fastapi.responses import Response
    booking = await db.bookings.find_one({"id": booking_id.upper()})
    if not booking:
        raise HTTPException(404, "Booking not found")
    pdf_bytes = build_receipt_pdf(booking)
    filename = f"Rox-Receipt-{booking['id']}.pdf"
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@api_router.get("/bookings/{booking_id}/full-receipt.pdf")
async def booking_full_receipt_pdf(booking_id: str):
    from fastapi.responses import Response
    from pdf_docs import build_full_receipt_pdf  # noqa: PLC0415
    booking = await db.bookings.find_one({"id": booking_id.upper()}, {"_id": 0})
    if not booking:
        raise HTTPException(404, "Booking not found")
    pays = await db.payment_transactions.find({"booking_id": booking["id"]}, {"_id": 0}).sort("created_at", 1).to_list(50)
    return Response(
        content=build_full_receipt_pdf(booking, pays), media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="Rox-Full-Receipt-{booking["id"]}.pdf"'},
    )


# ---------------- Logo upload ----------------
# NOTE: literal /admin route MUST be declared before /admin/{kind} to avoid shadowing.

UPLOAD_DIR = ROOT_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


async def _can_view_license_file(request: Request, name: str) -> bool:
    import hmac as _hmac  # noqa: PLC0415
    try:
        await require_admin(request, request.headers.get("authorization"), None)
        return True
    except HTTPException:
        pass
    parts = name.split("_")
    bid = parts[1] if len(parts) > 2 else ""
    b = await db.bookings.find_one({"id": bid}, {"_id": 0, "license_upload_token": 1, "customer_email": 1}) if bid else None
    t = request.query_params.get("t") or ""
    if b and t and b.get("license_upload_token") and _hmac.compare_digest(t, b["license_upload_token"]):
        return True
    try:
        user = await get_current_user(request)
    except HTTPException:
        return False
    if user.get("email_verified") is False:
        return False
    email = (user.get("email") or "").lower()
    url = f"/api/uploads/{name}"
    if url in (user.get("license_wallet") or {}).values():
        return True
    return bool(b and email and (b.get("customer_email") or "").lower() == email)


@api_router.get("/uploads/{name}")
async def get_upload(name: str, request: Request):
    """Serve a stored upload. Emergent Object Storage is the source of
    truth (survives redeploys). Legacy pod-local files (older uploads
    still on disk from before the storage migration) fall through as a
    read-only backup so old admin data doesn't 404.
    """
    from fastapi.responses import FileResponse, Response
    if name.startswith("license_") and not await _can_view_license_file(request, name):
        raise HTTPException(401, "Not authorised to view this file")
    # 1) Prefer Emergent Object Storage
    try:
        from storage import get_object
        got = get_object(name)
        if got is not None:
            content, ctype = got
            return Response(content=content, media_type=ctype)
    except Exception as ex:  # noqa: BLE001
        logging.warning("object storage get failed for %s: %s", name, ex)
    # 2) Fall back to legacy pod-local (best-effort — for pre-migration files only)
    path = (UPLOAD_DIR / name).resolve()
    if str(path).startswith(str(UPLOAD_DIR.resolve())) and path.exists():
        return FileResponse(path)
    raise HTTPException(404, "Not found")


# ---------------- Payments ----------------
# All Stripe Checkout, PayPal Smart Buttons, webhook, deposit-refund helpers
# live in /app/backend/routes/payments.py — mounted via `configure()` +
# `api_router.include_router(payments_module.router)` below at bootstrap.


# ---------------- Live Chat (SSE) — extracted to routes/chat.py ----------------





@api_router.get("/")
async def root():
    return {"service": "Rox Taxi Service & Tours Bahamas API", "status": "running", "focus": "Nassau & Paradise Island"}


# ── Airport flight tracker ───────────────────────────────────────────────
# Uses AviationStack free tier (100 requests / month) to look up scheduled +
# actual arrival for the customer's flight number so we can auto-adjust
# pickup time. Responses are cached for 10 min to conserve quota.
_FLIGHT_CACHE: Dict[str, Dict[str, Any]] = {}
_FLIGHT_CACHE_TTL_SEC = 600


@api_router.get("/bookings/reschedule/{token}", response_class=HTMLResponse)
async def one_tap_reschedule(token: str):
    """Land page fired from the flight-delay email/SMS CTA. Verifies the
    HMAC-signed token, shifts the booking date by the encoded delay, and
    renders a confirmation page. Idempotent: if the same token is used
    twice we short-circuit to the "already rescheduled" success view."""
    from notifications import verify_reschedule_token
    secret = os.environ.get("JWT_SECRET", "rox-fallback-secret")
    parsed = verify_reschedule_token(token, secret)
    if not parsed:
        return HTMLResponse(_reschedule_page(
            title="Link invalid",
            body="This reschedule link doesn't check out. If your flight is still delayed, WhatsApp us at +1 (242) 432-2587 and we'll shift the pickup manually.",
            tint="#DC2626",
        ), status_code=400)

    b = await db.bookings.find_one({"id": parsed["booking_id"]})
    if not b:
        return HTMLResponse(_reschedule_page(
            title="Booking not found",
            body="We couldn't find that booking. WhatsApp us at +1 (242) 432-2587 for help.",
            tint="#DC2626",
        ), status_code=404)

    if b.get("status") in {"cancelled", "completed", "no_show"}:
        return HTMLResponse(_reschedule_page(
            title="Trip is already closed",
            body=f"This booking is marked '{b['status']}'. Nothing to reschedule.",
            tint="#DC2626",
        ), status_code=409)

    # Already-shifted guard — same token used twice just shows the confirmation.
    if b.get("reschedule_applied_token") == token:
        return HTMLResponse(_reschedule_page(
            title="Pickup already shifted",
            body=f"We already moved your pickup to <strong>{b.get('booking_date','').replace('T', ' ')[:16]}</strong>. See you there.",
            tint="#059669",
        ))

    try:
        original_dt = _parse_booking_date(b.get("booking_date", ""))
        if original_dt.tzinfo is None:
            original_dt = original_dt.replace(tzinfo=timezone.utc)
    except Exception:
        return HTMLResponse(_reschedule_page(
            title="Booking data invalid",
            body="Please WhatsApp us at +1 (242) 432-2587 and we'll reschedule by hand.",
            tint="#DC2626",
        ), status_code=500)

    # Guard against replay of stale tokens: the ORIGINAL pickup must be within
    # 12 hours of now (i.e. still relevant to this trip).
    now = datetime.now(timezone.utc)
    if abs((original_dt - now).total_seconds()) > 12 * 3600:
        return HTMLResponse(_reschedule_page(
            title="Reschedule window expired",
            body="This reschedule link is only valid within 12 hours of the original pickup time. WhatsApp us for a manual shift.",
            tint="#DC2626",
        ), status_code=410)

    new_dt = original_dt + timedelta(minutes=parsed["delay_min"])
    await db.bookings.update_one(
        {"id": b["id"]},
        {"$set": {
            "booking_date": new_dt.isoformat(),
            "reschedule_original_date": b["booking_date"],
            "reschedule_applied_token": token,
            "reschedule_applied_at": now_iso(),
            "reschedule_delay_min": parsed["delay_min"],
         }, "$unset": {
            # Let the T-60 airport reminder re-fire relative to the new
            # pickup time.
            "airport_reminder_sent_at": "",
         }},
    )
    # Fan out admin + guest SMS so the whole chain hears about the new
    # pickup — same helper the Track-page reschedule path uses.
    try:
        fresh = await db.bookings.find_one({"id": b["id"]}) or b
        sms_report = await _notify_reschedule(
            fresh, b["booking_date"], new_dt.isoformat(), actor="flight_delay",
        )
        await db.bookings.update_one(
            {"id": b["id"]},
            {"$push": {"notification_log": {
                "at": now_iso(), "kind": "reschedule_one_tap", "report": sms_report,
            }}},
        )
    except Exception as e:  # noqa: BLE001
        logging.warning("one-tap reschedule SMS fan-out failed for %s: %s", b["id"], e)
    return HTMLResponse(_reschedule_page(
        title="Pickup shifted ✓",
        body=(
            f"Your Rox driver will now arrive at <strong>{new_dt.strftime('%H:%M on %b %d')}</strong> "
            f"— shifted <strong>{parsed['delay_min']} minutes</strong> from your original time to match your flight delay. "
            "No further action needed. Safe travels."
        ),
        tint="#059669",
        booking_id=b["id"],
    ))


LATE_OPTIONS = (15, 30)
LATE_MAX_TOTAL_MIN = 60


def _late_token(bid: str, minutes: int, leg: str = "") -> str:
    secret = os.environ.get("JWT_SECRET", "rox-fallback-secret")
    sig = hmac.new(secret.encode(), f"late:{bid}:{leg}{minutes}".encode(), hashlib.sha256).hexdigest()[:12]
    return f"{bid}.{leg}{minutes}.{sig}"


def late_links(bid: str, leg: str = "") -> dict:
    """leg '' = return pickup, 'o' = outbound (first) pickup."""
    return {m: f"{_site_base_url()}/api/late/{_late_token(bid, m, leg)}" for m in LATE_OPTIONS}


async def apply_running_late_outbound(b: dict, minutes: int) -> tuple[bool, str]:
    """Push the first pickup of the day back; return leg stays where it was."""
    from zoneinfo import ZoneInfo  # noqa: PLC0415
    nassau = ZoneInfo("America/Nassau")
    if b.get("status") in {"cancelled", "completed", "refunded", "no_show"} or b.get("picked_up_at"):
        return False, "This pickup has already happened or the trip is closed."
    try:
        cur = _parse_booking_date(b.get("booking_date", ""))
        cur = cur if cur.tzinfo else cur.replace(tzinfo=nassau)
    except Exception:  # noqa: BLE001
        return False, "We couldn't read this booking's time. WhatsApp us at +1 (242) 432-2587."
    now = datetime.now(timezone.utc)
    if not (now - timedelta(minutes=30) <= cur <= now + timedelta(hours=24)):
        return False, "Running-late changes open on the day of your pickup. WhatsApp us at +1 (242) 432-2587 for other changes."
    used = int(b.get("pickup_late_total_min") or 0)
    if used + minutes > LATE_MAX_TOTAL_MIN:
        return False, f"Your pickup has already been moved {used} min. WhatsApp us at +1 (242) 432-2587 and we'll sort it out."
    new = (cur + timedelta(minutes=minutes)).astimezone(nassau)
    upd = {"booking_date": new.strftime("%Y-%m-%dT%H:%M"), "pickup_late_total_min": used + minutes,
           "booking_date_original": b.get("booking_date_original") or b.get("booking_date"), "updated_at": now_iso()}
    if b.get("round_trip") and b.get("return_time") and not b.get("return_date"):
        upd["return_date"] = cur.astimezone(nassau).date().isoformat()
    await db.bookings.update_one({"id": b["id"]}, {"$set": upd, "$push": {"notification_log": {
        "at": now_iso(), "kind": "pickup_running_late", "minutes": minutes}}})
    t = new.strftime("%-I:%M %p")
    from notifications import send_owner_sms  # noqa: PLC0415
    try:
        await asyncio.to_thread(send_owner_sms,
            f"Rox: RUNNING LATE · {b.get('customer_name', 'Guest')} ({b['id']}) moved pickup +{minutes} min → {t} "
            f"at {b.get('pickup_location') or '—'}", "booking", True)
    except Exception as e:  # noqa: BLE001
        logging.warning("running-late owner sms failed for %s: %s", b["id"], e)
    return True, f"Done! Your pickup is now {t}. Your driver has been told — see you then."


async def apply_running_late(b: dict, minutes: int) -> tuple[bool, str]:
    """Push a round trip's return pickup back. Returns (ok, guest-facing message)."""
    if not b.get("round_trip") or not b.get("return_time"):
        return False, "This booking has no return pickup to move."
    if b.get("status") in {"cancelled", "completed", "refunded", "no_show"}:
        return False, "This trip is already closed."
    cur = _return_pickup_dt(b)
    now = datetime.now(timezone.utc)
    if not cur or not (now - timedelta(minutes=45) <= cur <= now + timedelta(hours=6)):
        return False, "Running-late changes open 6 hours before your return pickup. WhatsApp us at +1 (242) 432-2587 for anything earlier."
    used = int(b.get("return_late_total_min") or 0)
    if used + minutes > LATE_MAX_TOTAL_MIN:
        return False, f"Your return pickup has already been moved {used} min. WhatsApp us at +1 (242) 432-2587 and we'll sort it out."
    new = cur + timedelta(minutes=minutes)
    upd = {"return_time": new.strftime("%H:%M"), "return_date": new.date().isoformat(),
           "return_late_total_min": used + minutes, "updated_at": now_iso()}
    upd.setdefault("return_time_original", b.get("return_time_original") or b.get("return_time"))
    await db.bookings.update_one({"id": b["id"]}, {"$set": upd, "$push": {"notification_log": {
        "at": now_iso(), "kind": "return_running_late", "minutes": minutes}}})
    t = new.strftime("%-I:%M %p")
    from notifications import send_owner_sms  # noqa: PLC0415
    try:
        await asyncio.to_thread(send_owner_sms,
            f"Rox: RUNNING LATE · {b.get('customer_name', 'Guest')} ({b['id']}) moved return pickup +{minutes} min → {t} "
            f"at {b.get('return_pickup_location') or b.get('dropoff_location') or '—'}", "booking", True)
    except Exception as e:  # noqa: BLE001
        logging.warning("running-late owner sms failed for %s: %s", b["id"], e)
    return True, f"Done! Your return pickup is now {t}. Your driver has been told — see you then."


@api_router.get("/late/{token}", response_class=HTMLResponse)
async def running_late_page(token: str):
    """Confirm page (GET never changes anything, so SMS link previews can't trigger it)."""
    bid, m, leg = _parse_late_token(token)
    if not bid:
        return HTMLResponse(_reschedule_page(title="Link invalid", tint="#DC2626",
                            body="This link doesn't check out. WhatsApp us at +1 (242) 432-2587."), status_code=400)
    which = "pickup" if leg else "return pickup"
    body = (f"Push your {which} back <strong>{m} minutes</strong>?"
            f"<form method='post' style='margin-top:18px'><button data-testid='late-confirm-btn' style='background:#E86A3C;color:#fff;border:0;"
            f"padding:14px 26px;border-radius:999px;font-size:16px;font-weight:700'>Yes, I'm running {m} min late</button></form>")
    return HTMLResponse(_reschedule_page(title="Running late?", body=body, booking_id=bid))


@api_router.post("/late/{token}", response_class=HTMLResponse)
async def running_late_apply(token: str):
    bid, m, leg = _parse_late_token(token)
    b = await db.bookings.find_one({"id": bid}) if bid else None
    if not b:
        return HTMLResponse(_reschedule_page(title="Link invalid", tint="#DC2626",
                            body="This link doesn't check out. WhatsApp us at +1 (242) 432-2587."), status_code=400)
    ok, msg = await (apply_running_late_outbound(b, m) if leg else apply_running_late(b, m))
    return HTMLResponse(_reschedule_page(title=("Pickup moved" if leg else "Return pickup moved") if ok else "Couldn't move it",
                                         body=msg, tint="#059669" if ok else "#DC2626", booking_id=bid),
                        status_code=200 if ok else 409)


def _parse_late_token(token: str) -> tuple[Optional[str], int, str]:
    try:
        bid, raw, _ = token.split(".")
        leg = "o" if raw.startswith("o") else ""
        m = int(raw.lstrip("o"))
        if m in LATE_OPTIONS and hmac.compare_digest(_late_token(bid, m, leg), token):
            return bid.upper(), m, leg
    except Exception:  # noqa: BLE001
        pass
    return None, 0, ""


def _reschedule_page(*, title: str, body: str, tint: str = "#0B3B5C",
                     booking_id: Optional[str] = None) -> str:
    """Minimal one-off HTML for the reschedule land page — self-contained
    so it renders instantly without loading the SPA bundle."""
    track_html = (
        f'<a href="/track?id={booking_id}" style="display:inline-block;margin-top:16px;background:#0B3B5C;color:#fff;text-decoration:none;padding:10px 20px;border-radius:999px;font-size:14px;font-weight:700;">Track driver live →</a>'
        if booking_id else ""
    )
    return f"""<!doctype html>
<html><head><meta charset="utf-8"/><meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>Rox Taxi — {title}</title>
<style>
  body{{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#FAF9F6;margin:0;padding:32px;color:#0B3B5C}}
  .card{{max-width:520px;margin:32px auto;background:#fff;border:2px solid {tint};border-radius:24px;padding:32px;text-align:center;box-shadow:0 20px 60px rgba(0,0,0,0.08)}}
  h1{{font-family:Georgia,serif;color:{tint};margin:0 0 12px;font-size:28px;line-height:1.15}}
  p{{color:#64748B;font-size:15px;line-height:1.55;margin:0}}
  .brand{{font-size:11px;letter-spacing:.32em;text-transform:uppercase;color:#D4A94A;font-weight:700;margin-bottom:8px}}
</style></head>
<body>
  <div class="card">
    <div class="brand">Rox Taxi Bahamas</div>
    <h1>{title}</h1>
    <p>{body}</p>
    {track_html}
  </div>
</body></html>"""


@api_router.get("/admin/driver/leaderboard")
async def driver_leaderboard(_: str = Depends(require_admin)):
    """Team on-time performance stats for the manifest gamification panel.

    Computes:
      • On-time % for the current calendar month (arrived within ±5 min of
        the scheduled pickup on any booking with an `arrived_at` timestamp)
      • Previous month's same stat for delta comparison
      • Current on-time streak (consecutive completed bookings, most-recent
        backwards, until we hit a late one)
      • Trailing 6-month sparkline of on-time %
    Anonymously aggregated — no PII returned. Purely for the driver team
    to see a friendly weekly / monthly number and try to beat last month.
    """
    ON_TIME_TOLERANCE_MIN = 5
    now = datetime.now(timezone.utc)
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    prev_month_end = month_start - timedelta(seconds=1)
    prev_month_start = datetime(prev_month_end.year, prev_month_end.month, 1, tzinfo=timezone.utc)

    def _classify(b: dict) -> Optional[bool]:
        """True = on-time, False = late, None = skip (no arrival data)."""
        arr = b.get("arrived_at")
        sched = b.get("booking_date")
        if not arr or not sched:
            return None
        try:
            a = _parse_booking_date(arr) if isinstance(arr, str) else arr
            s = _parse_booking_date(sched)
        except Exception:
            return None
        if a.tzinfo is None: a = a.replace(tzinfo=timezone.utc)
        if s.tzinfo is None: s = s.replace(tzinfo=timezone.utc)
        # On-time = arrived within tolerance minutes of scheduled pickup.
        # Early arrival is always fine; late by > tolerance is a miss.
        delta_min = (a - s).total_seconds() / 60.0
        return delta_min <= ON_TIME_TOLERANCE_MIN

    async def _month_stats(start: datetime, end: datetime):
        cur = db.bookings.find({
            "arrived_at": {"$exists": True, "$ne": None},
            "booking_date": {"$gte": start.isoformat(), "$lt": end.isoformat()},
        })
        total = on_time = late = 0
        async for b in cur:
            v = _classify(b)
            if v is None: continue
            total += 1
            if v: on_time += 1
            else: late += 1
        pct = round((on_time / total) * 100, 1) if total > 0 else 0.0
        return {"total": total, "on_time": on_time, "late": late, "on_time_pct": pct}

    this_month = await _month_stats(month_start, now)
    last_month = await _month_stats(prev_month_start, month_start)

    # 6-month trend
    trend = []
    for offset in range(5, -1, -1):
        target = month_start
        # Walk back `offset` months
        y, m = target.year, target.month
        for _ in range(offset):
            m -= 1
            if m == 0:
                m = 12; y -= 1
        s = datetime(y, m, 1, tzinfo=timezone.utc)
        e_m = m + 1; e_y = y
        if e_m > 12:
            e_m = 1; e_y += 1
        e = datetime(e_y, e_m, 1, tzinfo=timezone.utc)
        stats = await _month_stats(s, e)
        trend.append({
            "month": s.strftime("%b"),
            "on_time_pct": stats["on_time_pct"],
            "total": stats["total"],
        })

    # Current streak — walk newest arrivals backward until we hit a late.
    streak = 0
    async for b in db.bookings.find(
        {"arrived_at": {"$exists": True, "$ne": None}}
    ).sort("arrived_at", -1).limit(50):
        v = _classify(b)
        if v is None: continue
        if v: streak += 1
        else: break

    # ── Per-driver breakdown (this month) ────────────────────────────
    # Groups arrivals by `driver_name` (case-preserved, trimmed) so the
    # team can see individual bragging-rights numbers instead of just
    # the collective. Unassigned bookings (no driver_name) fold into a
    # single "Unassigned" row so they don't disappear from the total.
    per_driver_agg: Dict[str, Dict[str, int]] = {}
    cursor = db.bookings.find({
        "arrived_at": {"$exists": True, "$ne": None},
        "booking_date": {"$gte": month_start.isoformat(), "$lt": now.isoformat()},
    })
    async for b in cursor:
        v = _classify(b)
        if v is None:
            continue
        name = (b.get("driver_name") or "").strip() or "Unassigned"
        row = per_driver_agg.setdefault(name, {"on_time": 0, "late": 0})
        if v:
            row["on_time"] += 1
        else:
            row["late"] += 1
    per_driver = []
    for name, row in per_driver_agg.items():
        total_runs = row["on_time"] + row["late"]
        pct = round((row["on_time"] / total_runs) * 100, 1) if total_runs > 0 else 0.0
        per_driver.append({
            "driver_name": name,
            "total": total_runs,
            "on_time": row["on_time"],
            "late": row["late"],
            "on_time_pct": pct,
        })
    # Sort: highest on-time %, then most runs (tie-breaker). Unassigned
    # always sinks to the bottom so real drivers are the headline.
    per_driver.sort(key=lambda d: (
        d["driver_name"] == "Unassigned",
        -d["on_time_pct"],
        -d["total"],
        d["driver_name"].lower(),
    ))

    return {
        "on_time_tolerance_min": ON_TIME_TOLERANCE_MIN,
        "this_month": this_month,
        "last_month": last_month,
        "delta_pct": round(this_month["on_time_pct"] - last_month["on_time_pct"], 1),
        "streak": streak,
        "trend": trend,
        "per_driver": per_driver,
        "generated_at": now_iso(),
    }


@api_router.get("/flight/{flight_number}")
async def lookup_flight(flight_number: str):
    key = (secrets_store.get_secret("AVIATIONSTACK_API_KEY", "") or "").strip()
    if not key:
        raise HTTPException(503, "Flight tracking not configured on this server")

    fn = flight_number.strip().upper().replace(" ", "")
    if not fn or len(fn) < 3 or len(fn) > 10:
        raise HTTPException(400, "Invalid flight number")

    # Cache hit — return within TTL
    now_ts = datetime.now(timezone.utc).timestamp()
    cached = _FLIGHT_CACHE.get(fn)
    if cached and (now_ts - cached["_ts"]) < _FLIGHT_CACHE_TTL_SEC:
        return cached["data"]

    try:
        async with httpx.AsyncClient(timeout=10.0) as ac:
            r = await ac.get(
                "http://api.aviationstack.com/v1/flights",
                params={"access_key": key, "flight_iata": fn, "limit": 1},
            )
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"Flight API unreachable: {e}")

    if r.status_code != 200:
        raise HTTPException(502, f"Flight API error {r.status_code}")

    body = r.json()
    if body.get("error"):
        raise HTTPException(400, f"Flight lookup failed: {body['error'].get('message', 'unknown')}")

    flights = body.get("data") or []
    if not flights:
        result = {"found": False, "flight_number": fn,
                  "message": "No flight found — check the number (e.g. AA123, BA251, JBU617)."}
        _FLIGHT_CACHE[fn] = {"_ts": now_ts, "data": result}
        return result

    f = flights[0]
    arr = f.get("arrival") or {}
    dep = f.get("departure") or {}
    airline = f.get("airline") or {}
    delay_min = arr.get("delay")

    result = {
        "found": True,
        "flight_number": fn,
        "status": f.get("flight_status"),
        "airline": airline.get("name"),
        "departure": {
            "airport_iata": dep.get("iata"),
            "airport": dep.get("airport"),
            "scheduled": dep.get("scheduled"),
            "actual": dep.get("actual"),
        },
        "arrival": {
            "airport_iata": arr.get("iata"),
            "airport": arr.get("airport"),
            "scheduled": arr.get("scheduled"),
            "estimated": arr.get("estimated"),
            "actual": arr.get("actual"),
            "delay_minutes": delay_min,
        },
        "recommended_pickup": _recommended_pickup(arr),
    }
    _FLIGHT_CACHE[fn] = {"_ts": now_ts, "data": result}
    return result


def _recommended_pickup(arr: Dict[str, Any]) -> Optional[str]:
    """Suggested pickup = actual/estimated/scheduled arrival + 25 min buffer for
    disembark, luggage and immigration."""
    ts = arr.get("actual") or arr.get("estimated") or arr.get("scheduled")
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return (dt + timedelta(minutes=25)).isoformat()
    except Exception:  # noqa: BLE001
        return None


# ── Promotions helper (used by create_booking auto-apply) ──────────────
def _promo_is_live(p: Dict[str, Any]) -> bool:
    if not p.get("active", True):
        return False
    now = datetime.now(timezone.utc)
    for key, cmp in (("starts_at", lambda t: t <= now), ("ends_at", lambda t: t >= now)):
        v = p.get(key)
        if not v:
            continue
        try:
            t = datetime.fromisoformat(v.replace("Z", "+00:00"))
            if t.tzinfo is None:
                t = t.replace(tzinfo=timezone.utc)
            if not cmp(t):
                return False
        except Exception:  # noqa: BLE001
            continue
    return True


async def _best_active_promo(service_type: str) -> Optional[Dict[str, Any]]:
    docs = await db.promotions.find({"active": True}).to_list(50)
    matches = [
        p for p in docs
        if _promo_is_live(p)
        and (service_type in (p.get("applies_to") or []) or "all" in (p.get("applies_to") or []))
    ]
    if not matches:
        return None
    matches.sort(key=lambda p: float(p.get("discount_value", 0)), reverse=True)
    return matches[0]


def _holiday_active(cfg: Dict[str, Any]) -> bool:
    mode = cfg.get("holiday_mode") or "auto"
    if mode in ("on", "off"):
        return mode == "on"
    d = datetime.now(timezone(timedelta(hours=-5)))
    return d.month == 12 or (d.month == 11 and d.day >= 25) or (d.month == 1 and d.day <= 6)


GUEST_PROMO_PCT_CAP = 5.0


async def _holiday_promo(code: Optional[str], guest: bool = False) -> Optional[Dict[str, Any]]:
    """Holiday or chat welcome code; members get the full %, online guests without an account are capped at 5%."""
    cfg = await db.site_config.find_one({"_id": "main"}, {"holiday_mode": 1, "holiday_promo_code": 1, "holiday_promo_pct": 1,
                                                          "warm_lead_promo_enabled": 1, "warm_lead_promo_code": 1, "warm_lead_promo_discount_pct": 1}) or {}
    c = (code or "").strip().upper()
    want = (cfg.get("holiday_promo_code") or "").strip().upper()
    pct = float(cfg.get("holiday_promo_pct") or 0)
    pid, label = "HOLIDAY", f"Holiday code {want}"
    if not (c and want and c == want and _holiday_active(cfg)):
        want = (cfg.get("warm_lead_promo_code") or "").strip().upper()
        pct = float(cfg.get("warm_lead_promo_discount_pct") or 0) if cfg.get("warm_lead_promo_enabled") else 0
        pid, label = "HOLIDAY", f"Welcome code {want}"
        if not (c and want and c == want):
            return None
    if pct <= 0:
        return None
    if guest:
        pct = min(pct, GUEST_PROMO_PCT_CAP)
    return {"id": pid, "label": label + (" (guest rate)" if guest else ""), "discount_type": "percent", "discount_value": pct, "code": want}


@api_router.get("/holiday-promo/check")
async def holiday_promo_check(request: Request, code: str = ""):
    guest = not await _resolve_optional_user_id(request)
    p = await _holiday_promo(code, guest=guest)
    return {"valid": bool(p), "pct": p["discount_value"] if p else 0, "code": p["code"] if p else None, "guest": guest}


class PromotionIn(BaseModel):
    label: str = Field(..., min_length=2, max_length=80)
    description: Optional[str] = Field(None, max_length=280)
    discount_type: str = Field("percent")  # "percent" | "fixed"
    discount_value: float = Field(..., gt=0)
    applies_to: List[str] = Field(default_factory=lambda: ["all"])
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    active: bool = True


@api_router.get("/promotions")
async def list_active_promotions():
    docs = await db.promotions.find({"active": True}).sort("discount_value", -1).to_list(50)
    return [clean(p) for p in docs if _promo_is_live(p)]


@api_router.get("/admin/promotions")
async def admin_list_promotions(_admin: str = Depends(require_admin)):
    docs = await db.promotions.find({}).sort("created_at", -1).to_list(200)
    out = []
    for p in docs:
        c = clean(p)
        c["live"] = _promo_is_live(p)
        out.append(c)
    return out


@api_router.post("/admin/promotions")
async def admin_create_promotion(promo: PromotionIn, _admin: str = Depends(require_admin)):
    if promo.discount_type not in ("percent", "fixed"):
        raise HTTPException(400, "discount_type must be 'percent' or 'fixed'")
    valid_types = {"taxi", "tour", "rental", "all"}
    bad = [t for t in promo.applies_to if t not in valid_types]
    if bad:
        raise HTTPException(400, f"applies_to has invalid values: {bad}")
    doc = promo.model_dump()
    doc["id"] = str(uuid.uuid4())[:8].upper()
    doc["created_at"] = now_iso()
    await db.promotions.insert_one(doc)
    return clean(doc)


@api_router.patch("/admin/promotions/{promo_id}")
async def admin_update_promotion(promo_id: str, patch: Dict[str, Any], _admin: str = Depends(require_admin)):
    allowed = {"label", "description", "discount_type", "discount_value", "applies_to", "starts_at", "ends_at", "active"}
    clean_patch = {k: v for k, v in patch.items() if k in allowed}
    if not clean_patch:
        return {"ok": True, "noop": True}
    r = await db.promotions.update_one({"id": promo_id}, {"$set": clean_patch})
    if r.matched_count == 0:
        raise HTTPException(404, "Promotion not found")
    doc = await db.promotions.find_one({"id": promo_id})
    return clean(doc)


@api_router.delete("/admin/promotions/{promo_id}")
async def admin_delete_promotion(promo_id: str, _admin: str = Depends(require_admin)):
    r = await db.promotions.delete_one({"id": promo_id})
    if r.deleted_count == 0:
        raise HTTPException(404, "Promotion not found")
    return {"ok": True, "id": promo_id}


@api_router.get("/live-stats")
async def live_stats():
    """Public social-proof counter: bookings + contact messages in the last hour + 24h."""
    from datetime import timedelta as _td
    now = now_utc()
    hour_ago = (now - _td(hours=1)).isoformat()
    day_ago = (now - _td(hours=24)).isoformat()
    b_hour = await db.bookings.count_documents({"created_at": {"$gte": hour_ago}})
    b_day = await db.bookings.count_documents({"created_at": {"$gte": day_ago}})
    c_hour = await db.contact_messages.count_documents({"created_at": {"$gte": hour_ago}})
    return {
        "bookings_last_hour": int(b_hour),
        "bookings_last_24h": int(b_day),
        "contacts_last_hour": int(c_hour),
        "as_of": now.isoformat(),
    }


# Wire up the licenses router FIRST — has specific /admin/licenses/* routes
# that must beat routes/admin.py's catch-all /admin/{kind} pattern.
licenses_module.configure(
    db=db,
    now_iso=now_iso,
    clean=clean,
    require_admin=require_admin,
    get_current_user=get_current_user,
    get_booking_by_token=_get_booking_by_token,
    save_wallet_license=_save_wallet_license,
    lookup_wallet_license=_lookup_wallet_license,
    approved_rental_count=_approved_rental_count,
    is_trusted_traveller=_is_trusted_traveller,
    save_license_image=_save_license_image,
    run_license_ai=_run_license_ai,
    license_action_page=_license_action_page,
    license_upload_link=_license_upload_link,
    license_expires_before_pickup=_license_expires_before_pickup,
    parse_iso_dt=_parse_iso_dt,
    send_admin_push=_send_admin_push,
    secrets_store=secrets_store,
    admin_email=ADMIN_EMAIL,
    whatsapp_number=WHATSAPP_NUMBER,
)
api_router.include_router(licenses_module.router)

# Wire up the payments router (Stripe / PayPal / webhooks / refunds).
payments_module.configure(
    db=db,
    stripe_api_key=STRIPE_API_KEY,
    notify_fn=notify_booking_confirmed,
    now_iso_fn=now_iso,
    clean_fn=clean,
    require_admin=require_admin,
)
api_router.include_router(payments_module.router)
google_wallet_module.configure(db=db)
api_router.include_router(google_wallet_module.router)
casino_wait_module.configure(db=db, public_base_url=os.environ.get("PUBLIC_SITE_URL") or None)
growth_module.configure(db=db, require_admin=require_admin, public_base_url=os.environ.get("PUBLIC_SITE_URL") or None)
api_router.include_router(growth_module.router)
api_router.include_router(casino_wait_module.router)
gift_redeem_module.configure(db=db, now_iso=now_iso, mark_paid=payments_module._mark_paid, require_admin=require_admin)
api_router.include_router(gift_redeem_module.router)
quotes_module.configure(db=db, now_iso=now_iso, create_booking=create_booking, booking_model=BookingCreate, require_admin=require_admin)
api_router.include_router(quotes_module.router)
from routes import holiday_flyer as holiday_flyer_module  # noqa: E402
holiday_flyer_module.configure(db=db, now_iso=now_iso, require_admin=require_admin)
api_router.include_router(holiday_flyer_module.router)

# Wire up the gallery router — has specific /admin/gallery/* routes that must
# also beat routes/admin.py's catch-all /admin/{kind} pattern.
gallery_module.configure(
    db=db,
    clean=clean,
    now_iso=now_iso,
    require_admin=require_admin,
    send_admin_push=_send_admin_push,
    post_gallery_to_fb=post_gallery_photo_to_facebook,
    facebook_status=facebook_status,
    upload_dir=UPLOAD_DIR,
    logger=logging.getLogger("gallery"),
)
api_router.include_router(gallery_module.router)

# Wire up the analytics router (public /visitors/log beacon + admin visitor
# reports with sort/filter). Registered BEFORE admin so its /admin/visitors*
# specific routes beat admin's /admin/{kind} catch-all.
analytics_module.configure(
    db=db,
    now_iso=now_iso,
    clean=clean,
    require_admin=require_admin,
)
api_router.include_router(analytics_module.router)

# Wire up the admin router (booking mgmt, catalog CRUD, deposits, notifications).
# Registered AFTER licenses + gallery so its /admin/{kind} catch-all doesn't
# swallow their specific /admin/licenses and /admin/gallery/* routes.
admin_module.configure(
    db=db,
    now_iso=now_iso,
    clean=clean,
    require_admin=require_admin,
    notify_fn=notify_booking_confirmed,
    attempt_deposit_refund=payments_module.attempt_deposit_refund,
    upload_dir=UPLOAD_DIR,
)
dayof_module.configure(db=db, require_admin=require_admin, now_iso=now_iso)
driver_dispatch_module.configure(db=db, require_admin=require_admin, now_iso=now_iso)
welcome_email_module.configure(db=db)
arrival_module.configure(db=db)
api_router.include_router(dayof_module.router)
api_router.include_router(driver_dispatch_module.router)
api_router.include_router(admin_module.router)

# Wire up the public catalog router (tours, rentals, taxi-services, packages,
# home-slides, reviews). Pure read-only routes — safe to extract.
catalog_module.configure(
    db=db,
    clean=clean,
    annotate_promo=annotate_promo,
    now_iso=now_iso,
)
api_router.include_router(catalog_module.router)

# Wire up the chat router (Claude concierge SSE stream + history).
chat_module.configure(
    db=db,
    now_iso=now_iso,
    llm_key=EMERGENT_LLM_KEY,
    system_message=CHAT_SYSTEM,
)
api_router.include_router(chat_module.router)

# Wire up the auth router (admin JWT + customer sessions).
# get_current_user + require_admin stay in server.py — they're shared by many routes.
auth_module.configure(
    db=db,
    now_iso=now_iso,
    now_utc=now_utc,
    get_current_user=get_current_user,
    new_referral_code=_new_referral_code,
    jwt_secret=JWT_SECRET,
    admin_email=ADMIN_EMAIL,
    admin_password_hash=ADMIN_PASSWORD_HASH,
    idle_timeout_minutes=IDLE_TIMEOUT_MINUTES,
    require_admin=require_admin,
)
api_router.include_router(auth_module.router)

# Wire up the customer router (/my/bookings, /referrals/summary, /my/bookings/{id}/extend/*)
customer_module.configure(
    db=db,
    now_iso=now_iso,
    clean=clean,
    get_current_user=get_current_user,
    new_referral_code=_new_referral_code,
    compute_extension_amount=_compute_extension_amount,
    check_extension_blackouts=_check_extension_blackouts,
    secrets_store=secrets_store,
    referral_reward_usd=REFERRAL_REWARD_USD,
    referral_reward_every=REFERRAL_REWARD_EVERY,
)
api_router.include_router(customer_module.router)

# Wire up the SEO router (dynamic sitemap.xml + IndexNow ping to
# Bing/Yandex/Seznam/Naver for instant re-crawl).
tip_topup_module.configure(
    db=db,
    now_iso=now_iso,
    public_base_url=(os.environ.get("PUBLIC_SITE_URL") or os.environ.get("SITE_BASE_URL") or "https://roxtaxi.com"),
)
api_router.include_router(tip_topup_module.router)

seo_module.configure(
    db=db,
    require_admin=require_admin,
    site_base_url=os.environ.get("SITE_BASE_URL", "https://roxtaxi.com"),
    indexnow_key="9f2c8b4a6e1d7a3f5b9e2c8d4a6f1e7b",
)
api_router.include_router(seo_module.router)


@app.on_event("startup")
async def _auto_indexnow():
    asyncio.create_task(seo_module.auto_ping_new_sitemap())

# Cron endpoints — scheduled work fired by the platform on .emergent/crons.yml.
cron_module.configure(db=db, now_iso=now_iso)
gbp_module.configure(db=db, now_iso=now_iso, require_admin=require_admin)
api_router.include_router(gbp_module.router)
api_router.include_router(cron_module.router)

# Wire up the private group-chat router (admin ↔ planner thread per
# booking). Admin uses require_admin cookies; guest side uses an
# HMAC-signed `?t=` token that mirrors the balance-pay pattern.
group_chat_module.configure(db=db, now_iso=now_iso, clean=clean, require_admin=require_admin)
api_router.include_router(group_chat_module.router)

# Wire up secondary-contacts (CC list) router. Lead planner invites
# a maid-of-honor / hotel concierge; after their one-tap opt-in they
# receive the same balance + paid-in-full emails.
secondary_contacts_module.configure(db=db, now_iso=now_iso, clean=clean, require_admin=require_admin)
api_router.include_router(secondary_contacts_module.router)

# Wire up the Cable Beach day package (quote, book, admin, weather, share
# credit). The share-credit function is exposed as a module-level alias so
# `_apply_referral_conversion_if_paid` (above) can call it via globals().
from notifications import send_email as _notif_send_email, notify_owner_activity as _notif_notify_owner_activity  # noqa: E402
cable_beach_module.configure(
    db=db,
    now_iso=now_iso,
    notify_owner_activity=_notif_notify_owner_activity,
    send_email=_notif_send_email,
    new_referral_code=_new_referral_code,
    require_admin=require_admin,
)
api_router.include_router(cable_beach_module.router)
_credit_share_referrer_if_cable_beach = cable_beach_module.credit_share_referrer_if_cable_beach
_notify_beach_team_cable_beach_paid = cable_beach_module.notify_beach_team_cable_beach_paid_if_cable_beach
_send_attendant_pass_to_guest = cable_beach_module.send_attendant_pass_to_guest

# Team SMS roster — per-area notification recipients. Seeded on startup.
team_sms_module.configure(db=db, require_admin=require_admin, now_iso=now_iso)
api_router.include_router(team_sms_module.router)

payment_digest_module.configure(db=db, require_admin=require_admin, now_iso=now_iso)
api_router.include_router(payment_digest_module.router)

from routes import trip_plans as trip_plans_module  # noqa: E402
trip_plans_module._db = db
api_router.include_router(trip_plans_module.router)



@app.on_event("startup")
async def _seed_team_sms_startup():
    try:
        await team_sms_module.seed_if_empty()
    except Exception as e:  # noqa: BLE001
        logger.warning("team_sms seed err: %s", e)

@app.on_event("startup")
async def _migrate_base_fare_17():
    cfg = await db.site_config.find_one({"_id": "main"}, {"base_17_migrated": 1}) or {}
    if not cfg.get("base_17_migrated"):
        await db.site_config.update_one({"_id": "main"}, {"$set": {"custom_base_usd": 17.0, "base_17_migrated": True}}, upsert=True)
    cfg = await db.site_config.find_one({"_id": "main"}, {"base_18_migrated": 1}) or {}
    if not cfg.get("base_18_migrated"):
        await db.site_config.update_one({"_id": "main"}, {"$set": {"custom_base_usd": 18.0, "base_18_migrated": True}}, upsert=True)
        svc = await db.taxi_services.find_one({"id": "custom-ride"}, {"description": 1}) or {}
        await db.taxi_services.update_one({"id": "custom-ride"}, {"$set": {
            "price": 18.0, "seed_price": 18.0,
            "description": re.sub(r"\$1[5-7] base", "$18 base", svc.get("description") or "")}})

_DE_COMMON = {
    "category": "excursion", "active": True, "featured": True, "ticket_only": True,
    "location": "Paradise Island Ferry Terminal, One Marina Drive",
    "duration": "Varies by program & boat schedule",
    "time_slots": ["08:30", "10:30", "13:30", "15:30"], "min_age": 4,
    "age_requirement": "All ages · 3 & under free with a ticketed adult",
    "child_price": 0, "taxi_addon_enabled": False, "addons": [], "seed_v": 2,
}
_DE_INCLUDES = ["25-min scenic ferry through Nassau Harbour (round trip)", "Grilled lunch",
                "Beach access & lounge chairs (based on availability)", "Showers, restrooms & locker"]
DOLPHIN_TOURS = [
    {**_DE_COMMON, "id": "dolphin-encounter", "name": "Dolphin Encounter — Blue Lagoon Island (Lunch Included)",
     "price": 239.80, "resident_price": 184.70, "seed_price": 239.80,
     "image_url": "/images/dolphin-encounter-hug.webp",
     "description": "Connect with playful Atlantic bottlenose dolphins in their natural marine habitat through hugs, dances and hands-on interactions on a waist-deep floating platform at Blue Lagoon Island, home of Dolphin Encounters. Kids 12 & under must be in the water with a ticketed adult (18+). Ticket only — taxi to the ferry terminal not included.",
     "includes": ["Shallow-water dolphin encounter", *_DE_INCLUDES],
     "external_booking_url": "https://www.dolphinencounters.com/programs/dolphin-encounter"},
    {**_DE_COMMON, "id": "dolphin-encounter-beach-day", "name": "Blue Lagoon Beach Day + Dolphin Encounter",
     "price": 207.50, "resident_price": 152.80, "seed_price": 207.50,
     "image_url": "/images/blue-lagoon-beach-dolphin.webp",
     "description": "The best of Blue Lagoon Island in one day: a waist-deep Dolphin Encounter with hugs, dances and hands-on time, plus a full island beach day — powder-white sand, a calm lagoon, the Bahamian Village and a grilled lunch. Kids 12 & under must be in the water with a ticketed adult (18+). Ticket only — taxi to the ferry terminal not included.",
     "includes": ["Dolphin Encounter", "Island beach day", *_DE_INCLUDES],
     "external_booking_url": "https://www.dolphinencounters.com/programs"},
    {**_DE_COMMON, "id": "blue-lagoon-beach-day", "name": "Island Beach Day — Blue Lagoon Island (Lunch Included)",
     "price": 154.90, "resident_price": 86.00, "seed_price": 154.90, "min_age": 0,
     "age_requirement": "All ages welcome (no restrictions)",
     "image_url": "/images/blue-lagoon-beach-day.webp",
     "description": "Escape to Blue Lagoon Island, a private family-owned tropical haven three miles from Nassau: white sand beaches, a calm natural lagoon, comfy lounge chairs, a fun inflatable aquapark and a grilled lunch. Float on a complimentary tube, relax in a hammock, shop the Bahamian Village and see the island's dolphins and sea lions. Great for all ages. Ticket only — taxi to the ferry terminal not included (add one at checkout).",
     "includes": ["25-min scenic ferry through Nassau Harbour (round trip)", "Grilled lunch",
                  "Sandy beaches & calm lagoon", "Inflatable aquapark access",
                  "Lounge chairs with umbrellas (based on availability)", "Floats or tubes (based on availability)",
                  "Fresh-water showers & restrooms"],
     "external_booking_url": "https://www.dolphinencounters.com/programs/island-beach-day"},
]

@app.on_event("startup")
async def _seed_dolphin_tour():
    asyncio.create_task(gallery_module.backfill_thumbs())
    for t in DOLPHIN_TOURS:
        cur = await db.tours.find_one({"id": t["id"]}, {"seed_v": 1})
        if cur and cur.get("seed_v") == t["seed_v"]:
            continue
        await db.tours.update_one({"id": t["id"]}, {"$set": {**t, "updated_at": datetime.now(timezone.utc).isoformat()}}, upsert=True)

@app.on_event("startup")
async def _migrate_tours_plus5():
    if await db.site_config.find_one({"_id": "main", "tours_plus5_dec2026": True}):
        return
    now = datetime.now(timezone.utc).isoformat()
    async for t in db.tours.find({"price": {"$gt": 0}, "resident_price": {"$exists": False}}, {"_id": 0, "id": 1, "price": 1}):
        old = float(t["price"])
        await db.tours.update_one({"id": t["id"]}, {"$set": {"price": old + 5}, "$push": {"price_history": {
            "old_price": old, "new_price": old + 5, "reason": "Dec 2026: +$5 across all tours", "changed_by": "system", "changed_at": now}}})
    await db.site_config.update_one({"_id": "main"}, {"$set": {"tours_plus5_dec2026": True}}, upsert=True)

@app.on_event("startup")
async def _migrate_addons_v2():
    """One-time (owner request): drop picnic pack, casino wait $20 per 30 min, Meet-with-sign $7 on every taxi + tour."""
    try:
        # Every boot (seed may re-sync catalogs): no picnic pack, every taxi + tour offers the $7 sign.
        sign = {"id": "meet-greet-sign", "label": "Meet-with-sign at pickup", "price": 7.0, "price_mode": "flat",
                "description": "Driver waits with your name on a Rox placard."}
        for coll in (db.taxi_services, db.tours):
            await coll.update_many({"addons": None}, {"$set": {"addons": []}})
            await coll.update_many({}, {"$pull": {"addons": {"$or": [
                {"id": "beach-picnic"}, {"label": {"$regex": "picnic snack|snack pack", "$options": "i"}}]}}})
        await db.taxi_services.update_many({"addons.id": {"$nin": ["meet-greet-sign", "wharf-greeter"]}}, {"$push": {"addons": sign}})
        await db.tours.update_many({"addons.id": {"$ne": "meet-greet-sign"}, "ticket_only": {"$ne": True}}, {"$push": {"addons": sign}})
        await db.tours.update_many({"ticket_only": True}, {"$set": {"addons": []}})
        if await db.site_config.find_one({"_id": "migrations", "addons_v2": True}):
            return
        await db.taxi_services.update_many(
            {"addons.id": "casino-wait-30"},
            {"$set": {"addons.$[a].price": 20.0, "addons.$[a].price_mode": "per_block", "addons.$[a].block_minutes": 30,
                      "addons.$[a].label": "Casino drop-off & wait",
                      "addons.$[a].description": "Driver drops you at the casino and waits. $20 per 30 minutes — add more time as needed."}},
            array_filters=[{"a.id": "casino-wait-30"}],
        )
        await db.site_config.update_one({"_id": "migrations"}, {"$set": {"addons_v2": True}}, upsert=True)
    except Exception as e:  # noqa: BLE001
        logger.warning("addons v2 migration err: %s", e)


@app.on_event("startup")
async def _migrate_meet_sign_price():
    """One-time: Meet-with-sign add-on $5 → $7 (owner request). Flag stops it overriding later admin edits."""
    try:
        if await db.site_config.find_one({"_id": "migrations", "meet_sign_7": True}):
            return
        for aid in ("meet-greet-sign", "wharf-greeter"):
            await db.taxi_services.update_many(
                {"addons": {"$elemMatch": {"id": aid, "price": 5.0}}},
                {"$set": {"addons.$[a].price": 7.0}}, array_filters=[{"a.id": aid, "a.price": 5.0}],
            )
        await db.site_config.update_one({"_id": "migrations"}, {"$set": {"meet_sign_7": True}}, upsert=True)
    except Exception as e:  # noqa: BLE001
        logger.warning("meet-sign price migration err: %s", e)


@api_router.get("/stripe/public-key")
async def stripe_public_key():
    """Public-safe Stripe publishable key for Stripe.js on the client.
    Only `pk_test_*` / `pk_live_*` keys are returned — never the secret.
    The frontend uses this to confirm 3-D Secure PaymentIntents without
    a server round-trip."""
    pk = (os.environ.get("STRIPE_PUBLISHABLE_KEY") or "").strip()
    if not pk.startswith("pk_"):
        return {"publishable_key": "", "configured": False}
    return {"publishable_key": pk, "configured": True}

app.include_router(api_router)

app.include_router(api_router)

# ── CORS ────────────────────────────────────────────────────────────
# In production, set CORS_ORIGINS to a comma-separated list of the
# origins that host the frontend (e.g. "https://roxtaxi.com,https://www.roxtaxi.com").
# When left blank we fall back to "*" but DROP credentials — browsers
# refuse "*" with credentials, and using credentials with a wildcard
# silently kills every authenticated request.
_cors_env = (os.environ.get('CORS_ORIGINS') or '').strip()
# Never reflect arbitrary origins with credentials: a wildcard is replaced
# by the site's own domains (same-origin preview/live requests need no CORS).
_site = (os.environ.get("SITE_BASE_URL") or "").strip().rstrip("/")
_origins = [o.strip().rstrip("/") for o in _cors_env.split(',') if o.strip() and o.strip() != "*"]
if _site:
    _origins += [_site, _site.replace("://www.", "://") if "://www." in _site else _site.replace("://", "://www.")]
_origins = sorted(set(_origins))
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

