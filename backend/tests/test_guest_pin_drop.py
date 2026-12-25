# Guest Pin Drop: custom-quote with pinned coords, out-of-island rejection, taxi booking distance pricing for pins
import os
import pytest
import requests
from pymongo import MongoClient
from dotenv import dotenv_values

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ENV = dotenv_values("/app/backend/.env")
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
ADMIN = {"email": "roxfam2509@gmail.com", "password": "admin123"}
PIN = "Pinned spot (25.07000, -77.47000)"
created = []


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code == 200:
        s.headers.update({"Authorization": f"Bearer {r.json()['token']}", "X-CSRF-Token": r.json().get("csrf_token", "")})
    for bid in created:
        s.delete(f"{BASE_URL}/api/admin/bookings/{bid}")
        db.bookings.delete_one({"id": bid})
        db.deleted_bookings.delete_one({"id": bid})


def _quote(a, b):
    r = requests.post(f"{BASE_URL}/api/taxi/custom-quote", json={"from_location": a, "to_location": b}, timeout=30)
    assert r.status_code == 200, r.text
    return r.json()


# custom-quote: pinned coords -> ok with km + fare = round(base + per_km*km)
def test_quote_pinned_ok():
    d = _quote(PIN, "Downtown Nassau")
    print(d)
    assert d["ok"] is True
    assert d["km"] > 5
    assert abs(d["fare"] - round(d["base"] + d["per_km"] * d["km"])) <= 1


# custom-quote: label with street prefix still parsed
def test_quote_pinned_with_label():
    d = _quote("Pinned spot near West Bay Street, Cable Beach (25.07000, -77.47000)", "Baha Mar")
    print(d)
    assert d["ok"] is True and d["fare"] > 0


# custom-quote: coords outside New Providence are not accepted as pins
@pytest.mark.parametrize("txt", ["Pinned spot (40.70000, -74.00000)", "Pinned spot (40.7, -74.0)", "40.7128, -74.0060"])
def test_quote_outside_island(txt):
    d = _quote(txt, "Downtown Nassau")
    print(txt, d)
    assert d["ok"] is False, f"Out-of-island coords priced: {d}"


def _book(pickup, item_id="airport-nassau", **kw):
    body = {"service_type": "taxi", "item_id": item_id, "item_name": "TEST_ pin booking", "price": 40,
            "customer_name": "TEST_PinGuest", "customer_email": "test@example.com", "customer_phone": "",
            "booking_date": "2027-03-12T09:00", "pickup_location": pickup, "dropoff_location": "Downtown Nassau",
            "passengers": 1, "payment_method": "cash", **kw}
    r = requests.post(f"{BASE_URL}/api/bookings", json=body, timeout=40)
    return r


# booking with pinned pickup on flat route stores distance mode + km, price = distance fare
def test_booking_pinned_distance():
    q = _quote(PIN, "Downtown Nassau")
    r = _book(PIN)
    print(r.status_code, r.text[:400])
    assert r.status_code == 200, r.text
    b = r.json().get("booking", r.json())
    created.append(b["id"])
    g = db.bookings.find_one({"id": b["id"]}, {"_id": 0})
    assert g["taxi_pricing_mode"] == "distance"
    assert abs(g["distance_km"] - q["km"]) < 1.0
    assert g["price"] == q["fare"]
    assert g["price"] != 40


# booking without pin keeps flat route price
def test_booking_flat_unchanged():
    r = _book("LPIA Airport", quote_only=True)
    assert r.status_code == 200, r.text
    b = r.json()["booking"]
    assert b.get("taxi_pricing_mode") != "distance"
    assert float(b["price"]) == 40.0


# booking with out-of-island coords is not distance-priced as a pin
def test_booking_outside_pin_not_distance():
    r = _book("Pinned spot (40.70000, -74.00000)", quote_only=True)
    print(r.status_code, r.text[:300])
    if r.status_code == 200:
        assert r.json()["booking"].get("taxi_pricing_mode") != "distance"


# pinned + round trip on route with RT override (Queen's Staircase $30) - check consistency
def test_pinned_round_trip_override_route():
    q = _quote(PIN, "Downtown Nassau")
    r = _book(PIN, item_id="port-queens-staircase", round_trip=True, quote_only=True)
    assert r.status_code == 200, r.text
    b = r.json()["booking"]
    print("RT override pinned:", q["fare"], b.get("price"), b.get("round_trip_price_override"), b.get("subtotal_before_tax"), b.get("total"))
    # frontend shows fare*2 for distance round trips; backend should match (not $30 override)
    assert b.get("round_trip_price_override") is None, f"RT override applied to distance fare: {b.get('round_trip_price_override')} vs fare {q['fare']}"
