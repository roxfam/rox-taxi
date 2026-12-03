# QR code endpoints: booking qr.png, cable-beach qr.png, scan-preview, and qr_utils SVG fallback
import hashlib
import hmac
import io
import os
import sys
import xml.etree.ElementTree as ET

import pytest
import requests
from dotenv import dotenv_values

sys.path.insert(0, "/app/backend")
sys.path.insert(0, "/tmp/qrdec")  # optional zxing-cpp decoder

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL") or dotenv_values("/app/frontend/.env")["REACT_APP_BACKEND_URL"]
BASE_URL = BASE_URL.rstrip("/")
JWT_SECRET = dotenv_values("/app/backend/.env").get("JWT_SECRET", "rox-fallback-secret")
BOOKING_ID = os.environ.get("QR_TEST_BOOKING_ID", "3B578626")
CB_ID = os.environ.get("QR_TEST_CB_ID", "CB-1T0Z4XL3")


def _token(bid):
    return hmac.new(JWT_SECRET.encode(), f"driver-scan:{bid}".encode(), hashlib.sha256).hexdigest()[:24]


def _decode_png(content):
    try:
        import zxingcpp
        from PIL import Image
    except Exception:
        pytest.skip("zxing-cpp not available")
    res = zxingcpp.read_barcodes(Image.open(io.BytesIO(content)))
    assert res, "no QR decoded"
    return res[0].text


# --- Booking QR endpoint
def test_booking_qr_png_existing_decodes():
    r = requests.get(f"{BASE_URL}/api/bookings/{BOOKING_ID}/qr.png", timeout=20)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/png")
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    text = _decode_png(r.content)
    assert text == f"https://roxtaxi.com/driver/scan?b={BOOKING_ID}&t={_token(BOOKING_ID)}"


def test_booking_qr_lowercase_id():
    r = requests.get(f"{BASE_URL}/api/bookings/{BOOKING_ID.lower()}/qr.png", timeout=20)
    assert r.status_code == 200
    assert BOOKING_ID in _decode_png(r.content)


def test_booking_qr_unknown_404():
    r = requests.get(f"{BASE_URL}/api/bookings/ZZZZZZZZ/qr.png", timeout=20)
    assert r.status_code == 404
    assert r.json()["detail"] == "Booking not found"


# --- Scan preview
def test_scan_preview_valid_token():
    r = requests.get(f"{BASE_URL}/api/bookings/{BOOKING_ID}/scan-preview", params={"t": _token(BOOKING_ID)}, timeout=20)
    assert r.status_code == 200
    assert r.json()["id"] == BOOKING_ID


def test_scan_preview_bad_token_401():
    r = requests.get(f"{BASE_URL}/api/bookings/{BOOKING_ID}/scan-preview", params={"t": "deadbeef" * 3}, timeout=20)
    assert r.status_code == 401


# --- Cable beach QR
def test_cable_beach_qr_unknown_404():
    r = requests.get(f"{BASE_URL}/api/cable-beach/ZZZZZZZZ/qr.png", timeout=20)
    assert r.status_code == 404


def test_cable_beach_qr_non_cb_booking_404():
    r = requests.get(f"{BASE_URL}/api/cable-beach/{BOOKING_ID}/qr.png", timeout=20)
    assert r.status_code == 404


def test_cable_beach_qr_existing():
    r = requests.get(f"{BASE_URL}/api/cable-beach/{CB_ID}/qr.png", timeout=20)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/png")
    text = _decode_png(r.content)
    assert text.startswith(f"https://roxtaxi.com/attendant/scan?b={CB_ID}&t=")


# --- qr_utils in-process fallback
def test_qr_image_png_normal():
    import qr_utils
    content, mime = qr_utils.qr_image("https://roxtaxi.com/driver/scan?b=X&t=Y")
    assert mime == "image/png" and content[:4] == b"\x89PNG"


def test_qr_image_svg_fallback(monkeypatch):
    import qr_utils

    def boom(*a, **k):
        raise ImportError("simulated qrcode/Pillow failure")
    monkeypatch.setattr(qr_utils, "qr_png_bytes", boom)
    data = f"https://roxtaxi.com/driver/scan?b={BOOKING_ID}&t={_token(BOOKING_ID)}"
    content, mime = qr_utils.qr_image(data)
    assert mime == "image/svg+xml"
    root = ET.fromstring(content)
    assert root.tag.endswith("svg")
    rects = [e for e in root.iter() if e.tag.endswith("rect") or e.tag.endswith("path")]
    assert len(rects) > 50
    with open("/tmp/qr_fallback.svg", "wb") as f:
        f.write(content)
