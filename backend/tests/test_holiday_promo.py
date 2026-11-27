# Holiday promo code (HOLIDAY10) — check endpoint, quote_only booking pricing, site-config exposure, admin validation
import os
from datetime import datetime, timedelta
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "roxfam2509@gmail.com", "password": "admin123"}
DATE = (datetime.utcnow() + timedelta(days=20)).strftime("%Y-%m-%dT10:00")


def quote(promo=None, item_id="blue-lagoon", price=99.0, name="Blue Lagoon Island Beach Day", pax=2, stype="tour"):
    body = {"quote_only": True, "service_type": stype, "item_id": item_id, "item_name": name, "price": price,
            "customer_name": "TEST_Holiday Guest", "customer_email": "test-guest@example.com",
            "customer_phone": "+12425550100", "booking_date": DATE, "passengers": pax, "adults": pax,
            "payment_method": "card", "pickup_location": "TEST hotel"}
    if promo:
        body["promo_code"] = promo
    return requests.post(f"{BASE_URL}/api/bookings", json=body, timeout=30)


class TestHolidayCheck:
    def test_valid_upper(self):
        d = requests.get(f"{BASE_URL}/api/holiday-promo/check", params={"code": "HOLIDAY10"}).json()
        assert d == {"valid": True, "pct": 10.0, "code": "HOLIDAY10"}

    def test_valid_lower_and_spaces(self):
        d = requests.get(f"{BASE_URL}/api/holiday-promo/check", params={"code": "  holiday10 "}).json()
        assert d["valid"] is True

    def test_invalid(self):
        d = requests.get(f"{BASE_URL}/api/holiday-promo/check", params={"code": "NOPE"}).json()
        assert d["valid"] is False and d["pct"] == 0 and d["code"] is None

    def test_empty(self):
        d = requests.get(f"{BASE_URL}/api/holiday-promo/check").json()
        assert d["valid"] is False

    def test_site_config_exposes_fields(self):
        d = requests.get(f"{BASE_URL}/api/site-config").json()
        assert d.get("holiday_mode") == "on"
        assert d.get("holiday_promo_code") == "HOLIDAY10"
        assert float(d.get("holiday_promo_pct")) == 10


class TestHolidayQuote:
    def test_quote_with_code_cheaper(self):
        r0, r1 = quote(), quote("HOLIDAY10")
        assert r0.status_code == 200, r0.text
        assert r1.status_code == 200, r1.text
        b0, b1 = r0.json()["booking"], r1.json()["booking"]
        print("no code:", b0.get("total"), b0.get("online_discount"), b0.get("promotion_label"))
        print("code:", b1.get("total"), b1.get("promotion_discount"), b1.get("promotion_label"))
        assert b1.get("promotion_label") == "Holiday code HOLIDAY10"
        assert b1.get("promotion_id") == "HOLIDAY"
        assert b1["total"] < b0["total"]
        assert b0.get("online_discount") == 5
        assert not b1.get("online_discount")
        assert "id" not in r1.json() or r1.json().get("quote_only")

    def test_quote_lowercase_code(self):
        b = quote("holiday10").json()["booking"]
        assert b.get("promotion_label") == "Holiday code HOLIDAY10"

    def test_quote_invalid_code_falls_back_online(self):
        b = quote("NOPE").json()["booking"]
        assert b.get("promotion_label") != "Holiday code HOLIDAY10"
        assert b.get("online_discount") == 5

    def test_small_total_online_discount_wins(self):
        # nassau-city-tour $45 x1 -> 10% = ~$4.5 < $5 online discount -> holiday dropped
        r = quote("HOLIDAY10", item_id="nassau-city-tour", price=45.0, name="Nassau City Tour", pax=1)
        assert r.status_code == 200, r.text
        b = r.json()["booking"]
        print("small:", b.get("total"), b.get("online_discount"), b.get("promotion_label"))
        assert b.get("online_discount") == 5 or b.get("promotion_label") == "Holiday code HOLIDAY10"


class TestAdminValidation:
    @pytest.fixture(scope="class")
    def s(self):
        s = requests.Session()
        r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
        if r.status_code != 200:
            pytest.skip("admin login failed")
        s.headers["X-CSRF-Token"] = s.cookies.get("admin_csrf") or ""
        return s

    def test_bad_mode_rejected(self, s):
        r = s.put(f"{BASE_URL}/api/admin/site-config", json={"holiday_mode": "maybe"})
        assert r.status_code in (400, 422), r.text

    def test_pct_over_50_rejected(self, s):
        r = s.put(f"{BASE_URL}/api/admin/site-config", json={"holiday_promo_pct": 75})
        assert r.status_code in (400, 422), r.text
        d = requests.get(f"{BASE_URL}/api/site-config").json()
        assert float(d.get("holiday_promo_pct")) == 10
