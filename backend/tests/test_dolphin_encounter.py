# Dolphin Encounters tour: seeded tour, resident/tourist pricing, boat-time slot validation, guest list persistence
import os
import pytest
import requests
from pymongo import MongoClient
from dotenv import dotenv_values

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN = {"email": "roxfam2509@gmail.com", "password": "admin123"}
ENV = dotenv_values("/app/backend/.env")
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]
created = []

GUESTS = [
    {"name": "TEST_Res One", "resident": True, "id_number": "TEST123"},
    {"name": "TEST_Tour Two", "resident": False},
    {"name": "TEST_Tour Three", "resident": False},
]


def body(**kw):
    b = {"service_type": "tour", "item_id": "dolphin-encounter", "item_name": "Dolphin Encounters — Swim with the Dolphins",
         "price": 1.0, "customer_name": "TEST_Dolphin", "customer_email": "test_dolphin@example.com",
         "customer_phone": "+12425550100", "booking_date": "2027-03-11T10:30", "passengers": 1,
         "payment_method": "cash", "tour_guests": GUESTS}
    b.update(kw)
    return b


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for bid in created:
        db.bookings.delete_one({"id": bid})
        db.deleted_bookings.delete_one({"id": bid})


def test_tour_seeded():
    r = requests.get(f"{BASE_URL}/api/tours")
    assert r.status_code == 200
    data = r.json()
    tours = data if isinstance(data, list) else data.get("tours", [])
    t = next(x for x in tours if x["id"] == "dolphin-encounter")
    assert t["price"] == 239.80 and t["resident_price"] == 184.70
    assert t["time_slots"] == ["08:30", "10:30", "13:30", "15:30"]


def test_quote_pricing_mixed():
    r = requests.post(f"{BASE_URL}/api/bookings", json=body(quote_only=True))
    assert r.status_code == 200, r.text
    b = r.json()["booking"]
    print({k: b.get(k) for k in ["subtotal_before_tax", "vat_amount", "processing_fee", "online_discount", "total", "passengers", "residents"]})
    assert b["passengers"] == 3 and b["residents"] == 1
    assert len(b["tour_guests"]) == 3


@pytest.mark.parametrize("t", ["09:00", "12:00", "08:31"])
def test_bad_slot_rejected(t):
    r = requests.post(f"{BASE_URL}/api/bookings", json=body(quote_only=True, booking_date=f"2027-03-11T{t}"))
    assert r.status_code == 400, r.text
    assert "boat" in r.text.lower()


def test_resident_without_id_rejected():
    g = [{"name": "TEST_NoId", "resident": True, "id_number": "  "}]
    r = requests.post(f"{BASE_URL}/api/bookings", json=body(quote_only=True, tour_guests=g))
    assert r.status_code == 400 and "ID" in r.text


def test_no_guests_rejected():
    r = requests.post(f"{BASE_URL}/api/bookings", json=body(quote_only=True, tour_guests=[]))
    assert r.status_code == 400


def test_whitespace_name_rejected():
    g = [{"name": "   ", "resident": False}]
    r = requests.post(f"{BASE_URL}/api/bookings", json=body(quote_only=True, tour_guests=g))
    print("whitespace name ->", r.status_code)
    assert r.status_code in (400, 422)


def test_saturday_rejected():
    r = requests.post(f"{BASE_URL}/api/bookings", json=body(quote_only=True, booking_date="2027-03-13T10:30"))
    assert r.status_code == 400


def test_create_booking_persisted():
    r = requests.post(f"{BASE_URL}/api/bookings", json=body())
    assert r.status_code == 200, r.text
    d = r.json()
    b = d.get("booking", d)
    created.append(b["id"])
    g = db.bookings.find_one({"id": b["id"]}, {"_id": 0})
    print({k: g.get(k) for k in ["subtotal_before_tax", "vat_amount", "processing_fee", "online_discount", "total", "passengers", "residents", "booking_date"]})
    assert g["passengers"] == 3 and g["residents"] == 1 and g["resident_price"] == 184.70
    assert [x["name"] for x in g["tour_guests"]] == [x["name"] for x in GUESTS]
    assert g["tour_guests"][0]["id_number"] == "TEST123"
    base = 184.70 + 2 * 239.80
    assert abs(g["subtotal_before_tax"] - base) < 0.01
    assert abs(g["vat_amount"] - round(base * 0.10, 2)) < 0.01
    # online discount (5%) is applied on the VAT-inclusive total, same as other tours
    assert abs(float(g.get("online_discount") or 0) - round(base * 1.10 * 0.05, 2)) < 0.02
    assert abs(g["total"] - round(base * 1.10 * 0.95, 2)) < 0.03


def test_admin_can_see_booking():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN)
    if r.status_code != 200:
        pytest.skip("admin login failed")
    s.headers.update({"Authorization": f"Bearer {r.json()['token']}"})
    assert created
    r = s.get(f"{BASE_URL}/api/admin/bookings")
    assert r.status_code == 200
    data = r.json()
    items = data if isinstance(data, list) else data.get("bookings", data.get("items", []))
    b = next((x for x in items if x["id"] == created[0]), None)
    assert b is not None and len(b.get("tour_guests") or []) == 3
