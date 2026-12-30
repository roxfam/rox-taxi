# Iter56: NY gift themes validation, pay-link-delivery endpoint, text-pay-link include_guest guard
import os
import uuid
import pytest
import requests
from datetime import datetime, timezone
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
MONGO_URL = os.environ.get("MONGO_URL")
DB_NAME = os.environ.get("DB_NAME")


def _db():
    return MongoClient(MONGO_URL)[DB_NAME]


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json={"email": "roxfam2509@gmail.com", "password": "admin123"})
    if r.status_code != 200:
        pytest.skip(f"admin login failed {r.status_code}")
    tok = r.json().get("token") or r.json().get("access_token")
    if tok:
        s.headers["Authorization"] = f"Bearer {tok}"
    csrf = s.cookies.get("admin_csrf")
    if csrf:
        s.headers["X-CSRF-Token"] = csrf
    return s


@pytest.fixture(scope="module")
def test_booking():
    bid = "TEST" + uuid.uuid4().hex[:6].upper()
    now = datetime.now(timezone.utc).isoformat()
    doc = {"id": bid, "customer_name": "TEST_Delivery Guest", "customer_email": "test_delivery@example.com",
           "customer_phone": "+15550000000", "item_name": "TEST ride", "total": 10, "status": "pending",
           "payment_status": "unpaid", "created_at": now, "booking_date": "2027-01-05T10:00",
           "pay_text_last_sent_at": now,
           "pay_text_log": [{"at": now, "to": "+15550000000", "sms_sid": None, "sms_error": "x", "wa_sid": None, "wa_error": None}]}
    _db().bookings.insert_one(doc)
    yield bid
    _db().bookings.delete_one({"id": bid})


# Gift card theme pattern
class TestGiftThemes:
    @pytest.mark.parametrize("theme", ["ny_fireworks", "ny_champagne", "ny_junkanoo"])
    def test_ny_theme_accepted_by_model(self, theme):
        # amount=10 invalid -> 422 for amount only; theme must not be in errors
        r = requests.post(f"{BASE_URL}/api/gift-cards/purchase", json={
            "amount": 10, "buyer_name": "TEST_b", "buyer_email": "t@example.com", "recipient_email": "r@example.com",
            "origin_url": BASE_URL, "theme": theme})
        assert r.status_code == 422
        locs = [e.get("loc", [])[-1] for e in r.json().get("detail", [])]
        assert "theme" not in locs and "amount" in locs

    def test_bad_theme_rejected(self):
        r = requests.post(f"{BASE_URL}/api/gift-cards/purchase", json={
            "amount": 50, "buyer_name": "TEST_b", "buyer_email": "t@example.com", "recipient_email": "r@example.com",
            "origin_url": BASE_URL, "theme": "ny_bogus"})
        assert r.status_code == 422
        assert "theme" in [e.get("loc", [])[-1] for e in r.json().get("detail", [])]


# Pay link delivery
class TestPayLinkDelivery:
    def test_unknown_404(self, admin):
        r = admin.get(f"{BASE_URL}/api/admin/bookings/NOPE999XYZ/pay-link-delivery")
        assert r.status_code == 404

    def test_requires_admin(self, test_booking):
        r = requests.get(f"{BASE_URL}/api/admin/bookings/{test_booking}/pay-link-delivery")
        assert r.status_code in (401, 403)

    def test_failed_text_reported(self, admin, test_booking):
        r = admin.get(f"{BASE_URL}/api/admin/bookings/{test_booking}/pay-link-delivery")
        assert r.status_code == 200
        d = r.json()
        assert d["emails"] == []
        assert len(d["texts"]) == 1
        t = d["texts"][0]
        assert t["to"] == "+15550000000"
        assert t["sms"] == {"state": "failed", "detail": "x"}
        assert t["whatsapp"] is None

    def test_real_booking_shape(self, admin):
        b = _db().bookings.find_one({"pay_text_last_sent_at": {"$exists": True}, "id": {"$not": {"$regex": "^TEST"}}}, {"id": 1})
        if not b:
            pytest.skip("no real booking with pay text")
        r = admin.get(f"{BASE_URL}/api/admin/bookings/{b['id']}/pay-link-delivery")
        assert r.status_code == 200
        assert isinstance(r.json()["texts"], list) and isinstance(r.json()["emails"], list)


# include_guest=false with no extras must not text anyone
class TestTextPayLinkGuard:
    def test_no_recipients_400(self, admin, test_booking):
        r = admin.post(f"{BASE_URL}/api/admin/bookings/{test_booking}/text-pay-link", json={"extra_phones": [], "include_guest": False})
        assert r.status_code == 400
        assert "No number" in r.json().get("detail", "")
