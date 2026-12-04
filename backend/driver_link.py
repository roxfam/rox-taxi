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
    try:
        import secrets_store  # noqa: PLC0415
        base = secrets_store.get_secret("PUBLIC_SITE_URL", "") or ""
    except Exception:  # noqa: BLE001
        base = ""
    base = (base or os.environ.get("PUBLIC_SITE_URL") or os.environ.get("SITE_BASE_URL") or "https://roxtaxi.com").rstrip("/")
    bid = booking_id.upper()
    return f"{base}/driver/{bid}?k={driver_link_key(bid)}"
