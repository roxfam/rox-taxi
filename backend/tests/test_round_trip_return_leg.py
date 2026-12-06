# Round-trip return leg (date/time/pickup/drop-off) across manual booking, manual quote, catalogue quote and quote→booking conversion
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "roxfam2509@gmail.com", "password": "admin123"}
RET = {"return_date": "2027-03-12", "return_time": "17:30",
       "return_pickup_location": "Cable Beach", "return_dropoff_location": "LPIA Airport"}
GUEST = {"customer_name": "TEST_RoundTrip", "customer_email": "test_rt@example.com", "customer_phone": "+12425550100"}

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
        s.post(f"{BASE_URL}/api/admin/quotes/{qid}/cancel")
    for bid in created_bookings:
        s.delete(f"{BASE_URL}/api/admin/bookings/{bid}")


def _get_booking(s, bid):
    r = s.get(f"{BASE_URL}/api/admin/bookings/{bid}")
    if r.status_code == 200:
        return r.json().get("booking", r.json())
    r = s.get(f"{BASE_URL}/api/bookings/{bid}")
    assert r.status_code == 200, r.text
    return r.json()


def _assert_ret(b):
    assert b.get("round_trip") is True
    for k, v in RET.items():
        assert str(b.get(k) or "")[: len(v)] == v, (k, b.get(k))


# Manual booking: trip_cost 35 + round trip -> subtotal 70, fields stored
def test_manual_booking_round_trip(admin):
    body = {"service_type": "taxi", "item_name": "TEST_ Taxi RT", **GUEST, "booking_date": "2027-03-12T09:00",
            "pickup_location": "LPIA Airport", "dropoff_location": "Cable Beach", "passengers": 1,
            "total": 70, "trip_cost": 35, "round_trip": True, "return_fare": 35, **RET,
            "payment": "unpaid", "send_confirmation": False, "send_pay_link": False, "text_pay_link": False}
    r = admin.post(f"{BASE_URL}/api/admin/bookings/manual", json=body)
    assert r.status_code == 200, r.text
    b = r.json()["booking"]
    created_bookings.append(b["id"])
    assert b["subtotal_before_tax"] == 70
    _assert_ret(_get_booking(admin, b["id"]))


# Manual booking for a tour: return fields are dropped
def test_manual_booking_tour_drops_return(admin):
    body = {"service_type": "tour", "item_name": "TEST_ Tour", **GUEST, "booking_date": "2027-03-12T09:00",
            "total": 50, "round_trip": True, **RET, "payment": "unpaid", "send_confirmation": False}
    r = admin.post(f"{BASE_URL}/api/admin/bookings/manual", json=body)
    assert r.status_code == 200, r.text
    b = r.json()["booking"]
    created_bookings.append(b["id"])
    assert "round_trip" not in b and "return_date" not in b


# Manual quote with round trip -> Return trip line, and conversion keeps return fields
def test_manual_quote_round_trip_and_book(admin):
    body = {"service_type": "taxi", "item_name": "TEST_ Taxi RT quote", **GUEST, "booking_date": "2027-03-12T09:00",
            "pickup_location": "LPIA Airport", "dropoff_location": "Cable Beach", "passengers": 1,
            "trip_cost": 35, "round_trip": True, "return_fare": 35, **RET}
    r = admin.post(f"{BASE_URL}/api/admin/quotes/manual", json=body)
    assert r.status_code == 200, r.text
    q = r.json()
    created_quotes.append(q["id"])
    rl = [ln for ln in q["lines"] if ln["label"].startswith("Return trip")]
    assert rl and rl[0]["amount"] == 35 and "2027-03-12 17:30" in rl[0]["label"], q["lines"]
    assert q["round_trip"] is True
    pub = requests.get(f"{BASE_URL}/api/quotes/{q['id']}").json()
    assert pub.get("round_trip") is True and pub.get("return_time") == "17:30"
    r = requests.post(f"{BASE_URL}/api/quotes/{q['id']}/book", json={})
    assert r.status_code == 200, r.text
    bid = r.json()["booking_id"]
    created_bookings.append(bid)
    b = _get_booking(admin, bid)
    _assert_ret(b)
    assert b["subtotal_before_tax"] == 70, b.get("subtotal_before_tax")
    # total booked equals quote total (no double-adding of the return fare)
    assert abs(float(b["total"]) - float(q["total"])) < 0.01, (b["total"], q["total"])


# Catalogue quote (airport-cablebeach $35) round trip -> 10% off both legs, conversion keeps return fields
def test_catalogue_quote_round_trip_and_book(admin):
    payload = {"service_type": "taxi", "item_id": "airport-cablebeach", "item_name": "Airport → Cable Beach", "price": 35,
               **GUEST, "booking_date": "2027-03-12T09:00", "pickup_location": "LPIA Airport", "dropoff_location": "Cable Beach",
               "stops": [], "passengers": 1, "extra_luggage": 0, "car_seats": 0, "days": 1, "payment_method": "stripe",
               "tip_amount": 0, "round_trip": True, **RET}
    r = admin.post(f"{BASE_URL}/api/admin/quotes", json={"payload": payload, "text_guest": False})
    assert r.status_code == 200, r.text
    q = r.json()
    created_quotes.append(q["id"])
    print("catalogue quote lines", q.get("lines"), q.get("total"))
    fare = [ln for ln in q["lines"] if ln["label"] == "Fare / service"]
    assert fare and fare[0]["amount"] == 63.0, q["lines"]  # 35*2 - 10%
    r = requests.post(f"{BASE_URL}/api/quotes/{q['id']}/book", json={})
    assert r.status_code == 200, r.text
    bid = r.json()["booking_id"]
    created_bookings.append(bid)
    b = _get_booking(admin, bid)
    _assert_ret(b)
    assert b.get("round_trip_discount") == 7.0, b.get("round_trip_discount")
    assert abs(float(b["total"]) - float(q["total"])) < 0.01, (b["total"], q["total"])
