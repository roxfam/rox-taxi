# Round trip leg-by-leg pricing (return guests / return stops) + guest Trip Planner API
# Requires `python tests/tp_session_setup.py up` (TEST_tp_token session) before running; `down <ids>` after.
import os

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
AUTH = {"Authorization": "Bearer TEST_tp_token"}
GUEST = {"customer_name": "TEST_ RTLegs", "customer_email": "test_rtlegs@example.com", "customer_phone": "+12425550100"}
CREATED = []


def _book(**kw):
    body = {"service_type": "taxi", "item_id": "airport-nassau", "item_name": "LPIA Airport → Downtown Nassau", "price": 45,
            "booking_date": "2027-03-12", "booking_time": "10:00", "pickup_location": "LPIA Airport",
            "dropoff_location": "Downtown Nassau", "payment_method": "stripe", **GUEST, **kw}
    r = requests.post(f"{BASE_URL}/api/bookings", json=body)
    if r.status_code == 200:
        CREATED.append(r.json()["id"])
        print("CREATED", r.json()["id"])
    return r


# Round trip with different return guest count -> leg-by-leg pricing + 5% saving
def test_rt_return_pax_differs():
    r = _book(passengers=4, round_trip=True, return_passengers=6, return_date="2027-03-14", return_time="15:00")
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["round_trip"] is True
    assert b["return_passengers"] == 6
    legs = b["trip_legs"]
    assert [lg["fare"] for lg in legs] == [55.0, 60.0]
    assert legs[1].get("return_leg") is True
    assert b["round_trip_discount"] == 5.75
    assert b.get("passenger_fee", 0) == 0
    print("subtotal", b.get("subtotal_before_tax"), "total", b.get("total"))


# Round trip with return stop -> 3 legs, return_stops stored
def test_rt_with_return_stop_and_outbound_stop():
    r = _book(passengers=2, round_trip=True, stops=["Cable Beach"], return_stops=["Paradise Island"])
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["stops"] == ["Cable Beach"]
    assert b["return_stops"] == ["Paradise Island"]
    assert len(b["trip_legs"]) == 4
    base = sum(lg["fare"] for lg in b["trip_legs"])
    assert b["round_trip_discount"] == round(base * 0.05, 2)
    print("legs", [(lg["from"], lg["to"], lg["fare"]) for lg in b["trip_legs"]], "toll", b.get("bridge_toll_fee"))


# Trip plan quote is public and prices each ride
def test_quote_plan_no_auth():
    r = requests.post(f"{BASE_URL}/api/trip-plans/quote", json={"rides": [
        {"date": "2027-03-12", "time": "10:00", "pickup": "LPIA Airport", "dropoff": "Downtown Nassau", "passengers": 4},
        {"date": "2027-03-14", "time": "15:00", "pickup": "Downtown Nassau", "dropoff": "LPIA Airport", "passengers": 6, "stops": [""]}]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ok"] is True
    assert [x["fare"] for x in d["rides"]] == [55.0, 60.0]
    assert d["total"] == 115.0


def test_quote_plan_empty_not_ok():
    r = requests.post(f"{BASE_URL}/api/trip-plans/quote", json={"rides": []})
    assert r.status_code == 200
    assert r.json()["ok"] is False


@pytest.mark.parametrize("method", ["get", "put"])
def test_mine_requires_auth(method):
    r = getattr(requests, method)(f"{BASE_URL}/api/trip-plans/mine", json={"rides": []})
    assert r.status_code == 401


def test_checkout_requires_auth():
    r = requests.post(f"{BASE_URL}/api/trip-plans/mine/checkout", json={"origin_url": BASE_URL, "phone": "+12425550100"})
    assert r.status_code == 401


# Save -> GET persists
def test_save_and_get_plan():
    rides = [{"date": "2027-03-12", "time": "10:00", "pickup": "LPIA Airport", "dropoff": "Downtown Nassau", "passengers": 3, "stops": []}]
    r = requests.put(f"{BASE_URL}/api/trip-plans/mine", json={"rides": rides}, headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["id"].startswith("TP-")
    g = requests.get(f"{BASE_URL}/api/trip-plans/mine", headers=AUTH)
    assert g.status_code == 200
    assert g.json()["rides"][0]["passengers"] == 3
    assert g.json()["rides"][0]["dropoff"] == "Downtown Nassau"


# Saving a half-filled ride (blank date/pickup, as the UI's blank ride) -> 422
def test_save_incomplete_ride_rejected():
    r = requests.put(f"{BASE_URL}/api/trip-plans/mine", json={"rides": [
        {"date": "", "time": "10:00", "pickup": "", "dropoff": "", "passengers": 2, "stops": []}]}, headers=AUTH)
    print("incomplete save status", r.status_code)
    assert r.status_code == 422


# Checkout -> one booking per ride + Stripe URL (do not pay)
def test_checkout_plan():
    requests.put(f"{BASE_URL}/api/trip-plans/mine", json={"rides": [
        {"date": "2027-03-12", "time": "10:00", "pickup": "LPIA Airport", "dropoff": "Downtown Nassau", "passengers": 4, "stops": []}]}, headers=AUTH)
    r = requests.post(f"{BASE_URL}/api/trip-plans/mine/checkout", json={"origin_url": BASE_URL, "phone": "+12425550100"}, headers=AUTH)
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED.extend(d["booking_ids"])
    assert d["checkout_url"].startswith("https://")
    assert len(d["booking_ids"]) == 1
    assert d["total"] > 55
    print("checkout", d)
    # draft is consumed: GET mine now returns empty draft
    g = requests.get(f"{BASE_URL}/api/trip-plans/mine", headers=AUTH)
    print("mine after checkout", g.json())
    h = requests.get(f"{BASE_URL}/api/trip-plans/history", headers=AUTH)
    assert h.status_code == 200 and h.json()[0]["status"] == "checkout"


def test_checkout_empty_plan_400():
    r = requests.post(f"{BASE_URL}/api/trip-plans/mine/checkout", json={"origin_url": BASE_URL, "phone": "+12425550100"}, headers=AUTH)
    assert r.status_code == 400


def test_zz_print_created():
    print("ALL_CREATED", " ".join(CREATED))
