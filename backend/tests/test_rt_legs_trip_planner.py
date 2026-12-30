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


# Saving a half-filled ride (blank date/pickup, as the UI's blank ride) -> now accepted as a draft
def test_save_incomplete_ride_accepted():
    r = requests.put(f"{BASE_URL}/api/trip-plans/mine", json={"rides": [
        {"date": "", "time": "10:00", "pickup": "", "dropoff": "", "passengers": 2, "stops": []}]}, headers=AUTH)
    assert r.status_code == 200, r.text
    g = requests.get(f"{BASE_URL}/api/trip-plans/mine", headers=AUTH).json()
    assert g["rides"][0]["pickup"] == "" and g["rides"][0]["time"] == "10:00"


# Checkout with an incomplete ride -> 400 with ride number
def test_checkout_incomplete_ride_400():
    requests.put(f"{BASE_URL}/api/trip-plans/mine", json={"rides": [
        {"date": "2027-03-12", "time": "10:00", "pickup": "LPIA Airport", "dropoff": "Downtown Nassau", "passengers": 2},
        {"date": "", "time": "10:00", "pickup": "Downtown Nassau", "dropoff": "", "passengers": 2}]}, headers=AUTH)
    r = requests.post(f"{BASE_URL}/api/trip-plans/mine/checkout", json={"origin_url": BASE_URL, "phone": "+12425550100"}, headers=AUTH)
    assert r.status_code == 400
    assert r.json()["detail"] == "Ride 2: fill in the date, time, pickup and drop-off."


def _db():
    from dotenv import load_dotenv
    from pymongo import MongoClient
    load_dotenv("/app/backend/.env")
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


# Checkout -> one booking per ride + Stripe URL (do not pay); plan stays draft; re-checkout supersedes
def test_checkout_plan_stays_draft_and_recheckout_cancels():
    rides = [{"date": "2027-03-12", "time": "10:00", "pickup": "LPIA Airport", "dropoff": "Downtown Nassau", "passengers": 4, "stops": []}]
    requests.put(f"{BASE_URL}/api/trip-plans/mine", json={"rides": rides}, headers=AUTH)
    r = requests.post(f"{BASE_URL}/api/trip-plans/mine/checkout", json={"origin_url": BASE_URL, "phone": "+12425550100"}, headers=AUTH)
    assert r.status_code == 200, r.text
    d = r.json()
    CREATED.extend(d["booking_ids"])
    assert d["checkout_url"].startswith("https://")
    assert len(d["booking_ids"]) == 1 and d["total"] > 55
    g = requests.get(f"{BASE_URL}/api/trip-plans/mine", headers=AUTH).json()
    assert g["status"] == "draft" and g["rides"][0]["dropoff"] == "Downtown Nassau"
    assert g["pending_booking_ids"] == d["booking_ids"]
    db = _db()
    b1 = db.bookings.find_one({"id": d["booking_ids"][0]})
    assert b1["user_id"] == "TEST_tp_user" and b1["trip_plan_id"] == g["id"]
    co = db.trip_plan_checkouts.find_one({"booking_ids": d["booking_ids"]}, {"_id": 0})
    assert co and co["plan_id"] == g["id"] and co["user_id"] == "TEST_tp_user" and co["status"] == "checkout" and co["total"] == d["total"]
    # status endpoint (unpaid)
    st = requests.get(f"{BASE_URL}/api/trip-plans/checkout/{co['session_id']}", headers=AUTH)
    assert st.status_code == 200, st.text
    assert st.json()["status"] == "checkout"
    assert requests.get(f"{BASE_URL}/api/trip-plans/checkout/{co['session_id']}").status_code == 401
    assert requests.get(f"{BASE_URL}/api/trip-plans/checkout/cs_nope_TEST", headers=AUTH).status_code == 404
    # second checkout cancels first unpaid booking
    r2 = requests.post(f"{BASE_URL}/api/trip-plans/mine/checkout", json={"origin_url": BASE_URL, "phone": "+12425550100"}, headers=AUTH)
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    CREATED.extend(d2["booking_ids"])
    assert d2["booking_ids"] != d["booking_ids"]
    assert db.bookings.find_one({"id": d["booking_ids"][0]})["status"] == "cancelled"
    assert db.bookings.find_one({"id": d2["booking_ids"][0]})["status"] != "cancelled"
    assert db.trip_plan_checkouts.find_one({"session_id": co["session_id"]})["status"] == "superseded"
    h = requests.get(f"{BASE_URL}/api/trip-plans/history", headers=AUTH)
    assert h.status_code == 200 and h.json() == []


# Paradise Island only as a return stop -> bridge toll applied
def test_rt_toll_return_stop_only():
    r = _book(passengers=2, round_trip=True, return_stops=["Paradise Island"])
    assert r.status_code == 200, r.text
    assert r.json().get("bridge_toll_fee") == 2


# Bridge toll check endpoint used by the modal for return-only points
@pytest.mark.parametrize("pts,toll", [(["LPIA Airport", "Downtown Nassau", "Atlantis", "LPIA Airport"], 2.0),
                                      (["LPIA Airport", "Downtown Nassau", "Downtown Nassau", "LPIA Airport"], 0.0)])
def test_bridge_toll_endpoint(pts, toll):
    r = requests.post(f"{BASE_URL}/api/taxi/bridge-toll", json={"points": pts})
    assert r.status_code == 200 and r.json()["toll"] == toll


def test_checkout_empty_plan_400():
    requests.put(f"{BASE_URL}/api/trip-plans/mine", json={"rides": []}, headers=AUTH)
    r = requests.post(f"{BASE_URL}/api/trip-plans/mine/checkout", json={"origin_url": BASE_URL, "phone": "+12425550100"}, headers=AUTH)
    assert r.status_code == 400


def test_zz_print_created():
    print("ALL_CREATED", " ".join(CREATED))
