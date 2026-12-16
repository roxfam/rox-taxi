# Wait-time charge ($1/min) on admin booking edit, GET pay-balance redirect, custom-ride round-trip pricing, manual quote phone normalisation
import os
import hmac
import hashlib
import pytest
import requests
from pymongo import MongoClient
from dotenv import dotenv_values

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "roxfam2509@gmail.com", "password": "admin123"}
ENV = dotenv_values("/app/backend/.env")
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
GUEST = {"customer_name": "TEST_Wait", "customer_email": "test_wait@example.com", "customer_phone": "+12425550100"}
created_bookings, created_quotes = [], []


@pytest.fixture(scope="module")
def admin():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code != 200:
        pytest.skip("admin login failed")
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}", "X-CSRF-Token": r.json()["csrf_token"]})
    yield s
    for qid in created_quotes:
        db.quotes.delete_one({"id": qid})
    for bid in created_bookings:
        s.delete(f"{BASE_URL}/api/admin/bookings/{bid}")
        db.bookings.delete_one({"id": bid})
        db.deleted_bookings.delete_one({"id": bid})


def _token(bid):
    secret = (ENV.get("BOOKING_LINK_SECRET") or ENV.get("WEBHOOK_CRON_SECRET") or "rox-balance-fallback").encode()
    return hmac.new(secret, f"balance:{bid}".encode(), hashlib.sha256).hexdigest()[:16]


def _make(admin, cost=35):
    body = {"service_type": "taxi", "item_name": "TEST_ Wait Taxi", **GUEST, "booking_date": "2027-03-12T09:00",
            "pickup_location": "LPIA Airport", "dropoff_location": "Cable Beach", "passengers": 1,
            "total": cost, "trip_cost": cost, "payment": "unpaid", "send_confirmation": False,
            "send_pay_link": False, "text_pay_link": False}
    r = admin.post(f"{BASE_URL}/api/admin/bookings/manual", json=body)
    assert r.status_code == 200, r.text
    b = r.json()["booking"]
    created_bookings.append(b["id"])
    return b


def _rate(b):
    sub = float(b.get("subtotal_before_tax") or 0)
    return (float(b.get("processing_fee") or 0) + float(b.get("vat_amount") or 0)) / sub if sub else 0


# Unpaid: 10 min adds 10*(1+rate) to total and persists
def test_wait_unpaid(admin):
    b = _make(admin)
    old = float(b["total"])
    exp = round(old + 10 * (1 + _rate(b)), 2)
    r = admin.patch(f"{BASE_URL}/api/admin/bookings/{b['id']}/details", json={"wait_minutes": 10, "notify_guest": False})
    assert r.status_code == 200, r.text
    nb = r.json()["booking"]
    print("unpaid", old, "->", nb["total"])
    assert abs(nb["total"] - exp) < 0.02
    assert nb["wait_minutes"] == 10 and nb["wait_charge"] == 10
    g = db.bookings.find_one({"id": b["id"]})
    assert abs(g["total"] - exp) < 0.02
    # reduce to 4 -> only difference removed
    r = admin.patch(f"{BASE_URL}/api/admin/bookings/{b['id']}/details", json={"wait_minutes": 4, "notify_guest": False})
    assert abs(r.json()["booking"]["total"] - round(old + 4 * (1 + _rate(b)), 2)) < 0.02


# Paid: 20 min -> balance_due 21 (5% fee), stays paid, pay link; then 25 -> charges only difference
def test_wait_paid_balance_and_link(admin):
    b = _make(admin)
    db.bookings.update_one({"id": b["id"]}, {"$set": {"payment_status": "paid"}})
    r = admin.patch(f"{BASE_URL}/api/admin/bookings/{b['id']}/details", json={"wait_minutes": 20})
    assert r.status_code == 200, r.text
    d = r.json()
    nb = d["booking"]
    exp = round(20 * (1 + _rate(b)), 2)
    print("paid resp", nb.get("balance_due"), nb.get("payment_status"), d.get("wait_pay_link_sent"), nb.get("wait_notice_last"))
    assert abs(nb["balance_due"] - exp) < 0.02
    assert nb["payment_status"] == "paid"
    assert d["wait_pay_link_sent"] is True
    r = admin.patch(f"{BASE_URL}/api/admin/bookings/{b['id']}/details", json={"wait_minutes": 25, "notify_guest": False})
    nb2 = r.json()["booking"]
    assert abs(nb2["balance_due"] - round(25 * (1 + _rate(b)), 2)) < 0.03, nb2["balance_due"]
    # GET pay-balance -> 303 to Stripe
    g = requests.get(f"{BASE_URL}/api/bookings/{b['id']}/pay-balance", params={"t": _token(b["id"])}, allow_redirects=False)
    print("pay-balance", g.status_code, g.headers.get("location"))
    assert g.status_code == 303 and "stripe.com" in g.headers.get("location", "")
    bad = requests.get(f"{BASE_URL}/api/bookings/{b['id']}/pay-balance", params={"t": "deadbeef"}, allow_redirects=False)
    assert bad.status_code == 403


# No balance -> 409 on GET link
def test_pay_balance_no_balance(admin):
    b = _make(admin)
    g = requests.get(f"{BASE_URL}/api/bookings/{b['id']}/pay-balance", params={"t": _token(b["id"])}, allow_redirects=False)
    assert g.status_code == 409


# Distance fare LPIA -> Port New Providence (one way 65)
def test_custom_ride_quote():
    r = requests.post(f"{BASE_URL}/api/taxi/custom-quote", json={"from_location": "LPIA Airport", "to_location": "Port New Providence"})
    assert r.status_code == 200
    d = r.json()
    print("custom-quote", d.get("fare"), d.get("km"))
    assert d["ok"] and d["fare"] == 65


# Manual quote with spaced local phone -> E.164
def test_manual_quote_phone_normalised(admin):
    body = {"service_type": "taxi", "item_name": "TEST_ Quote phone", "customer_name": "TEST_Phone",
            "customer_email": "test_phone@example.com", "customer_phone": "242 555 0100",
            "booking_date": "2027-03-12T09:00", "pickup_location": "LPIA Airport", "dropoff_location": "Cable Beach",
            "passengers": 1, "trip_cost": 35}
    r = admin.post(f"{BASE_URL}/api/admin/quotes/manual", json=body)
    assert r.status_code == 200, r.text
    q = r.json()
    created_quotes.append(q["id"])
    assert db.quotes.find_one({"id": q["id"]})["customer_phone"] == "+12425550100"
