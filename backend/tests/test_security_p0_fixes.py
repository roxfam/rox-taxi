# Security regression: P0-01 auth gating, P0-02 server-side pricing, P1-01 CORS
import os
import sys
import pytest
import requests
from dotenv import load_dotenv

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
from driver_link import driver_link_key  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
LIC_BOOKING = "AED01671"
LIC_FILE = "license_AED01671_front_2221ad.jpg"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{API}/auth/login", json={"email": "roxfam2509@gmail.com", "password": "admin123"})
    if r.status_code != 200:
        pytest.skip(f"admin login failed {r.status_code}")
    tok = r.json().get("token")
    assert tok
    return tok


@pytest.fixture(scope="module")
def H(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


# --- P0-01 admin deps ---
class TestAdminDeps:
    def test_licenses_anon_401(self):
        assert requests.get(f"{API}/admin/licenses").status_code == 401

    def test_licenses_admin_200(self, H):
        assert requests.get(f"{API}/admin/licenses", headers=H).status_code == 200

    def test_card_hold_status_anon_401(self):
        assert requests.get(f"{API}/admin/bookings/{LIC_BOOKING}/card-hold/status").status_code == 401

    def test_card_auth_release_anon_401(self):
        assert requests.post(f"{API}/admin/bookings/NOPE0000/card-auth/release").status_code == 401

    def test_card_hold_status_admin_not_401(self, H):
        r = requests.get(f"{API}/admin/bookings/{LIC_BOOKING}/card-hold/status", headers=H)
        assert r.status_code != 401, r.text


# --- P0-01 public booking view / availability / uploads ---
class TestPublicLeaks:
    def test_public_booking_no_license_or_tokens(self):
        r = requests.get(f"{API}/bookings/{LIC_BOOKING}")
        assert r.status_code == 200
        d = r.json()
        bad = [k for k in d if k == "license" or "token" in k or k.startswith("license_")]
        assert not bad, bad
        assert d["id"] == LIC_BOOKING

    def test_rental_availability_no_booking_id(self):
        for rid in ["chevy-spark", "spark-compact"]:
            r = requests.get(f"{API}/rentals/{rid}/availability")
            assert r.status_code == 200
            for b in r.json()["blackouts"]:
                assert "booking_id" not in b and "id" not in b

    def test_license_upload_anon_401(self):
        assert requests.get(f"{API}/uploads/{LIC_FILE}").status_code == 401

    def test_license_upload_admin_200(self, H):
        r = requests.get(f"{API}/uploads/{LIC_FILE}", headers=H)
        assert r.status_code == 200 and len(r.content) > 100

    def test_non_license_upload_public(self):
        files = [f for f in os.listdir("/app/backend/uploads") if f.startswith("guest_")]
        r = requests.get(f"{API}/uploads/{files[0]}")
        assert r.status_code == 200


# --- P0-01 driver capability links (read-only) ---
class TestDriverGate:
    def test_driver_view_no_k_401(self):
        assert requests.get(f"{API}/driver/{LIC_BOOKING}").status_code == 401

    def test_driver_view_bad_k_401(self):
        assert requests.get(f"{API}/driver/{LIC_BOOKING}", params={"k": "x" * 32}).status_code == 401

    def test_driver_view_valid_k(self):
        r = requests.get(f"{API}/driver/{LIC_BOOKING}", params={"k": driver_link_key(LIC_BOOKING)})
        assert r.status_code == 200, r.text

    def test_driver_view_lowercase_id_valid_k(self):
        r = requests.get(f"{API}/driver/{LIC_BOOKING.lower()}", params={"k": driver_link_key(LIC_BOOKING)})
        assert r.status_code == 200, r.text

    def test_driver_view_admin(self, H):
        assert requests.get(f"{API}/driver/{LIC_BOOKING}", headers=H).status_code == 200

    def test_driver_mutations_no_k_401(self):
        b = LIC_BOOKING
        assert requests.post(f"{API}/driver/{b}/status", json={"status": "completed"}).status_code == 401
        assert requests.post(f"{API}/driver/{b}/notify-arrival").status_code == 401
        assert requests.post(f"{API}/driver/{b}/handoff-photo").status_code == 401
        assert requests.delete(f"{API}/driver/{b}/handoff-photo").status_code == 401
        assert requests.post(f"{API}/driver/{b}/quick-reply", params={"kind": "on_way"}).status_code == 401

    def test_driver_chat_gate(self, H):
        b = LIC_BOOKING
        assert requests.get(f"{API}/driver/chat/{b}").status_code == 401
        assert requests.get(f"{API}/driver/chat/{b}", params={"k": driver_link_key(b)}).status_code == 200
        assert requests.get(f"{API}/driver/chat/{b}", headers=H).status_code == 200


# --- P0-02 server-side catalogue pricing (quote_only, nothing persisted) ---
def _quote(payload):
    base = {"customer_name": "TEST_Sec", "customer_email": "test-guest@example.com",
            "customer_phone": "+15555550100", "booking_date": "2027-03-10T10:00:00",
            "passengers": 2, "payment_method": "stripe", "quote_only": True,
            "pickup_location": "Lynden Pindling Airport"}
    base.update(payload)
    return requests.post(f"{API}/bookings", json=base)


class TestServerPricing:
    @pytest.mark.parametrize("stype,item,days,real", [
        ("tour", "blue-lagoon", 1, 99.0),
        ("taxi", "airport-nassau", 1, 40.0),
        ("rental", "spark-compact", 3, 65.0),
    ])
    def test_tampered_price_ignored(self, stype, item, days, real):
        r1 = _quote({"service_type": stype, "item_id": item, "item_name": item, "price": 1, "days": days})
        r2 = _quote({"service_type": stype, "item_id": item, "item_name": item, "price": real, "days": days})
        assert r1.status_code == 200, r1.text
        assert r2.status_code == 200, r2.text
        d1, d2 = r1.json()["booking"], r2.json()["booking"]
        assert float(d1["price"]) == real
        assert d1["total"] == d2["total"]

    def test_unknown_item_rejected(self):
        r = _quote({"service_type": "tour", "item_id": "TEST_nonexistent", "item_name": "x", "price": 1})
        assert r.status_code == 400

    def test_group_quote_uses_catalogue(self):
        p = {"service_type": "tour", "item_id": "blue-lagoon", "pax": 10, "booking_date": "2027-03-10T10:00:00"}
        r1 = requests.post(f"{API}/group-bookings/quote", json={**p, "base_price": 1})
        r2 = requests.post(f"{API}/group-bookings/quote", json={**p, "base_price": 99})
        assert r1.status_code == 200, r1.text
        assert r1.json() == r2.json()
        assert float(r1.json().get("base_price", 99)) == 99


# --- P1-01 CORS ---
class TestCORS:
    def test_evil_origin_no_acao(self):
        r = requests.options(f"{API}/tours", headers={"Origin": "https://evil.example",
                                                      "Access-Control-Request-Method": "GET"})
        assert "access-control-allow-origin" not in {k.lower() for k in r.headers}
        r = requests.get(f"{API}/tours", headers={"Origin": "https://evil.example"})
        assert r.headers.get("access-control-allow-origin") is None

    def test_site_origin_allowed(self):
        r = requests.get(f"{API}/tours", headers={"Origin": "https://roxtaxi.com"})
        assert r.headers.get("access-control-allow-origin") == "https://roxtaxi.com"
        assert r.headers.get("access-control-allow-credentials") == "true"
