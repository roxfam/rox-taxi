# Payment requests (custom/balance), paid-booking balance on edit, booked-quote edit sync, custom taxi rate
import os
import pytest
import requests
from pymongo import MongoClient

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
API = f"{BASE_URL}/api"
EMAIL = "test@example.com"
CREATED = {"bookings": [], "quotes": []}


def _mongo():
    env = dict(l.strip().split("=", 1) for l in open("/app/backend/.env") if "=" in l and not l.startswith("#"))
    c = MongoClient(env["MONGO_URL"].strip('"'))
    return c[env["DB_NAME"].strip('"')]


@pytest.fixture(scope="module")
def s():
    ses = requests.Session()
    r = ses.post(f"{API}/auth/login", json={"email": "roxfam2509@gmail.com", "password": "admin123"}, timeout=20)
    if r.status_code != 200:
        pytest.skip("admin login failed")
    ses.headers.update({"X-CSRF-Token": r.json()["csrf_token"]})
    yield ses
    db = _mongo()
    for bid in CREATED["bookings"]:
        ses.delete(f"{API}/admin/bookings/{bid}", timeout=20)
        db.bookings_deleted.delete_many({"id": bid})
    for qid in CREATED["quotes"]:
        db.quotes.delete_one({"id": qid})


def _paid_booking(s, total=40.0):
    r = s.post(f"{API}/admin/bookings/manual", json={
        "service_type": "taxi", "item_name": "TEST_Airport transfer", "customer_name": "TEST_Paid Guest",
        "customer_email": EMAIL, "booking_date": "2027-03-10T10:00", "pickup_location": "Airport",
        "dropoff_location": "Baha Mar", "passengers": 2, "total": total, "payment": "cash",
        "send_confirmation": False}, timeout=30)
    assert r.status_code == 200, r.text
    b = r.json()["booking"]
    CREATED["bookings"].append(b["id"])
    return b


class TestPaymentRequests:
    def test_phone_guest_request_no_booking(self, s):
        r = s.post(f"{API}/admin/payment-requests", json={"amount": 25, "reason": "Airport run booked by phone",
                   "customer_name": "TEST_Phone Guest", "customer_email": EMAIL, "send_email": False, "send_text": False}, timeout=30)
        # with both sends off backend demands a destination
        assert r.status_code == 400
        r = s.post(f"{API}/admin/payment-requests", json={"amount": 25, "reason": "Airport run booked by phone",
                   "customer_name": "TEST_Phone Guest", "customer_email": EMAIL, "send_email": True, "send_text": False}, timeout=40)
        assert r.status_code == 200, r.text
        d = r.json()
        CREATED["bookings"].append(d["id"])
        assert d["id"].startswith("PR") and d["amount"] == 25
        assert d["pay_url"].endswith(f"/pay/{d['id']}")
        assert d["text"] is None
        pub = requests.get(f"{API}/bookings/{d['id']}", timeout=20)
        if pub.status_code == 200:
            assert float(pub.json().get("total")) == 25

    def test_unknown_booking(self, s):
        r = s.get(f"{API}/admin/payment-requests/lookup/ZZ-NOPE999", timeout=20)
        assert r.status_code == 404
        r = s.post(f"{API}/admin/payment-requests", json={"amount": 5, "reason": "Extra stop", "booking_id": "zz-nope999",
                   "customer_name": "TEST_X", "customer_email": EMAIL, "send_text": False}, timeout=20)
        assert r.status_code == 404
        assert r.json()["detail"] == "Booking ZZ-NOPE999 not found"

    def test_validation(self, s):
        r = s.post(f"{API}/admin/payment-requests", json={"amount": 0, "reason": "abc", "customer_name": "TEST_X",
                   "customer_email": EMAIL}, timeout=20)
        assert r.status_code == 422
        r = s.post(f"{API}/admin/payment-requests", json={"amount": 5, "reason": "abc", "customer_email": EMAIL, "send_text": False}, timeout=20)
        assert r.status_code == 400

    def test_paid_edit_balance_and_linked_request(self, s):
        b = _paid_booking(s, 40.0)
        assert b["payment_status"] == "paid"
        r = s.patch(f"{API}/admin/bookings/{b['id']}/details", json={"total": 52.5, "notify_guest": False}, timeout=30)
        assert r.status_code == 200, r.text
        fresh = r.json()["booking"]
        exp = round(52.5 - float(b["total"]), 2)  # manual booking stores total incl. fees (40 -> 42)
        assert fresh["balance_due"] == exp and fresh["balance_status"] == "due"
        lk = s.get(f"{API}/admin/payment-requests/lookup/{b['id'].lower()}", timeout=20).json()
        assert lk["customer_name"] == "TEST_Paid Guest" and lk["customer_email"] == EMAIL and lk["balance_due"] == exp
        r = s.post(f"{API}/admin/payment-requests", json={"amount": 12.5, "reason": "Balance owed", "booking_id": b["id"].lower(),
                   "send_email": True, "send_text": False}, timeout=40)
        assert r.status_code == 200, r.text
        rid = r.json()["id"]
        CREATED["bookings"].append(rid)
        lst = s.get(f"{API}/admin/payment-requests", params={"booking_id": b["id"]}, timeout=20).json()["requests"]
        assert any(x["id"] == rid and x["parent_booking_id"] == b["id"] for x in lst)
        db = _mongo()
        parent = db.bookings.find_one({"id": b["id"]})
        assert any(p["id"] == rid for p in parent.get("payment_requests", []))
        pr = db.bookings.find_one({"id": rid})
        assert pr["customer_name"] == "TEST_Paid Guest" and pr["total"] == 12.5
        # lowering total back reduces balance
        r = s.patch(f"{API}/admin/bookings/{b['id']}/details", json={"total": 40, "notify_guest": False}, timeout=30)
        assert r.json()["booking"]["balance_due"] == 0


class TestBookedQuoteEdit:
    def test_booked_quote_edit_syncs(self, s):
        r = s.post(f"{API}/admin/quotes/manual", json={"service_type": "taxi", "item_name": "TEST_Quote ride",
                   "customer_name": "TEST_Quote Guest", "customer_email": EMAIL, "booking_date": "2027-03-11T09:00",
                   "pickup_location": "West Wind", "dropoff_location": "Baha Mar", "passengers": 2, "trip_cost": 30}, timeout=30)
        assert r.status_code == 200, r.text
        q = r.json()
        CREATED["quotes"].append(q["id"])
        r = requests.post(f"{API}/quotes/{q['id']}/book", json={}, timeout=40)
        assert r.status_code == 200, r.text
        bid = r.json()["booking_id"]
        CREATED["bookings"].append(bid)
        old_total = _mongo().bookings.find_one({"id": bid})["total"]
        r = s.put(f"{API}/admin/quotes/{q['id']}", json={"customer_name": "TEST_Quote Guest Edited", "trip_cost": 40,
                  "notes": "TEST_note", "notify_guest": False}, timeout=40)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "booked"
        sync = d["booking_sync"]
        assert sync["booking_id"] == bid and sync["updated"] is True
        bk = _mongo().bookings.find_one({"id": bid})
        assert bk["customer_name"] == "TEST_Quote Guest Edited"
        assert bk["notes"] == "TEST_note"
        assert bk["total"] > old_total
        assert round(bk["total"] - old_total, 2) == round(d["total"] - q["total"], 2)


class TestCustomTaxi:
    def test_rate(self):
        r = requests.post(f"{API}/taxi/custom-quote", json={"from_location": "West Wind", "to_location": "Baha Mar"}, timeout=30)
        assert r.status_code == 200
        d = r.json()
        print(d)
        assert d.get("ok") and d.get("base") == 18
        assert d.get("fare") == 20 and abs(d.get("km") - 1.1) < 0.05
