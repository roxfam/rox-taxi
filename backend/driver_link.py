"""Signed per-booking capability for the driver mobile page (/driver/{id}?k=...)."""
import hashlib
import hmac
import os


def driver_link_key(booking_id: str) -> str:
    key = os.environ["JWT_SECRET"].encode()
    return hmac.new(key, f"driver-link:{booking_id.upper()}".encode(), hashlib.sha256).hexdigest()[:32]


def driver_key_ok(booking_id: str, k: str | None) -> bool:
    return bool(k) and hmac.compare_digest(k, driver_link_key(booking_id))


def driver_link_url(booking_id: str) -> str:
    bid = booking_id.upper()
    return f"{_base()}/driver/{bid}?k={driver_link_key(bid)}"


def phone_digits(phone: str | None) -> str:
    return "".join(ch for ch in str(phone or "") if ch.isdigit())


def jobs_key(phone: str) -> str:
    key = os.environ["JWT_SECRET"].encode()
    return hmac.new(key, f"driver-jobs:{phone_digits(phone)}".encode(), hashlib.sha256).hexdigest()[:32]


def jobs_key_ok(phone: str | None, k: str | None) -> bool:
    return bool(k) and bool(phone_digits(phone)) and hmac.compare_digest(k, jobs_key(phone))


def jobs_link_url(phone: str) -> str:
    d = phone_digits(phone)
    return f"{_base()}/driver/jobs?p={d}&k={jobs_key(d)}"


def _base() -> str:
    try:
        import secrets_store  # noqa: PLC0415
        base = secrets_store.get_secret("PUBLIC_SITE_URL", "") or ""
    except Exception:  # noqa: BLE001
        base = ""
    return (base or os.environ.get("PUBLIC_SITE_URL") or os.environ.get("SITE_BASE_URL") or "https://roxtaxi.com").rstrip("/")
