"""Guest trip planner: a signed-in guest lists every ride of their stay, sees the total and pays once."""
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter()
_db = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _user(request: Request):
    from server import get_current_user  # noqa: PLC0415
    return await get_current_user(request)


class PlanRide(BaseModel):
    date: str = Field(..., min_length=8, max_length=16)
    time: str = Field(..., min_length=3, max_length=8)
    pickup: str = Field(..., min_length=2, max_length=300)
    dropoff: str = Field(..., min_length=2, max_length=300)
    stops: List[str] = Field(default_factory=list, max_length=10)
    passengers: int = Field(2, ge=1, le=20)
    extra_luggage: int = Field(0, ge=0, le=10)
    notes: Optional[str] = Field(None, max_length=300)


class PlanIn(BaseModel):
    rides: List[PlanRide] = Field(default_factory=list, max_length=20)


class DraftRide(BaseModel):
    date: str = Field("", max_length=16)
    time: str = Field("", max_length=8)
    pickup: str = Field("", max_length=300)
    dropoff: str = Field("", max_length=300)
    stops: List[str] = Field(default_factory=list, max_length=10)
    passengers: int = Field(2, ge=1, le=20)
    extra_luggage: int = Field(0, ge=0, le=10)
    notes: Optional[str] = Field(None, max_length=300)


class DraftIn(BaseModel):
    rides: List[DraftRide] = Field(default_factory=list, max_length=20)


class PlanCheckoutIn(BaseModel):
    origin_url: str = Field(..., max_length=300)
    phone: str = Field(..., min_length=5, max_length=40)


async def _price(rides: List[PlanRide]) -> dict:
    from server import _price_multi_stop, LUGGAGE_FEE_USD  # noqa: PLC0415
    out, total = [], 0.0
    for r in rides:
        q = await _price_multi_stop([r.pickup, *[s for s in r.stops if s.strip()], r.dropoff], r.passengers)
        bags = r.extra_luggage * LUGGAGE_FEE_USD
        fare = round(q["total"] + bags, 2)
        out.append({"ok": q["ok"], "error": q.get("error"), "fare": fare, "luggage_fee": bags, "legs": q["legs"]})
        total += fare if q["ok"] else 0
    return {"rides": out, "total": round(total, 2), "ok": all(x["ok"] for x in out) and bool(out)}


@router.post("/trip-plans/quote")
async def quote_plan(body: PlanIn):
    return await _price(body.rides)


@router.get("/trip-plans/mine")
async def my_plan(user=Depends(_user)):
    p = await _db.trip_plans.find_one({"user_id": user["user_id"], "status": "draft"}, {"_id": 0})
    return p or {"rides": [], "status": "draft"}


@router.put("/trip-plans/mine")
async def save_plan(body: DraftIn, user=Depends(_user)):
    rides = [r.model_dump() for r in body.rides]
    await _db.trip_plans.update_one(
        {"user_id": user["user_id"], "status": "draft"},
        {"$set": {"rides": rides, "updated_at": _now()},
         "$setOnInsert": {"id": f"TP-{uuid.uuid4().hex[:8].upper()}", "user_id": user["user_id"], "status": "draft", "created_at": _now()}},
        upsert=True)
    return await my_plan(user)


@router.post("/trip-plans/mine/checkout")
async def checkout_plan(body: PlanCheckoutIn, request: Request, user=Depends(_user)):
    """Creates one booking per ride (grouped by plan id) and a single Stripe checkout for the total."""
    import server  # noqa: PLC0415
    from routes.tip_topup import _stripe  # noqa: PLC0415
    from emergentintegrations.payments.stripe.checkout import CheckoutSessionRequest  # noqa: PLC0415
    plan = await _db.trip_plans.find_one({"user_id": user["user_id"], "status": "draft"})
    if not plan or not plan.get("rides"):
        raise HTTPException(400, "Add at least one ride to your trip plan first.")
    rides = []
    for i, r in enumerate(plan["rides"]):
        try:
            rides.append(PlanRide(**r))
        except Exception:  # noqa: BLE001
            raise HTTPException(400, f"Ride {i + 1}: fill in the date, time, pickup and drop-off.")
    priced = await _price(rides)
    if not priced["ok"]:
        bad = next(i for i, x in enumerate(priced["rides"]) if not x["ok"])
        raise HTTPException(400, f"Ride {bad + 1}: {priced['rides'][bad]['error']}")
    await _release_pending(plan)
    svc = await _db.taxi_services.find_one({"id": "custom-ride"}) or {}
    ids, total = [], 0.0
    try:
        for r in rides:
            req = server.BookingCreate(
                service_type="taxi", item_id="custom-ride", item_name=svc.get("name") or "Custom ride", price=float(svc.get("price") or 0),
                booking_date=r.date, booking_time=r.time, passengers=r.passengers, extra_luggage=r.extra_luggage, pickup_location=r.pickup, dropoff_location=r.dropoff,
                stops=[s for s in r.stops if s.strip()] or None, notes=r.notes, customer_name=user.get("name") or user.get("email"),
                customer_email=user["email"], customer_phone=body.phone, payment_method="stripe", trip_plan_id=plan["id"])
            res = await server.create_booking(req, request)
            b = res if isinstance(res, dict) else res.model_dump()
            ids.append(b["id"])
            total += float(b.get("total") or 0)
        await _db.bookings.update_many({"id": {"$in": ids}}, {"$set": {"user_id": user["user_id"]}})
        page = f"{body.origin_url.rstrip('/')}/account/trip-planner"
        s = await _stripe(str(request.base_url)).create_checkout_session(CheckoutSessionRequest(
            amount=round(total, 2), currency="usd", success_url=f"{page}?plan_session={{CHECKOUT_SESSION_ID}}", cancel_url=f"{page}?cancelled=1",
            metadata={"type": "trip_plan", "plan_id": plan["id"], "email": user["email"]}))
    except Exception as e:  # noqa: BLE001
        await _cancel_bookings(ids)
        detail = e.detail if isinstance(e, HTTPException) else "Couldn't start checkout. Nothing was booked — please try again."
        raise HTTPException(400, detail)
    # Plan stays a draft until paid, so backing out of Stripe keeps every ride.
    await _db.trip_plan_checkouts.insert_one({"session_id": s.session_id, "plan_id": plan["id"], "user_id": user["user_id"],
                                              "booking_ids": ids, "total": round(total, 2), "status": "checkout", "created_at": _now()})
    await _db.trip_plans.update_one({"_id": plan["_id"]}, {"$set": {
        "pending_booking_ids": ids, "total": round(total, 2), "session_id": s.session_id, "updated_at": _now()}})
    return {"checkout_url": s.url, "booking_ids": ids, "total": round(total, 2)}


async def _cancel_bookings(ids: list) -> None:
    if ids:
        await _db.bookings.update_many({"id": {"$in": ids}, "payment_status": {"$ne": "paid"}},
                                       {"$set": {"status": "cancelled", "cancel_reason": "Trip plan checkout not completed", "updated_at": _now()}})


async def _release_pending(plan: dict) -> None:
    """A new checkout replaces the unpaid bookings of the previous attempt."""
    old = await _db.trip_plan_checkouts.find_one_and_update({"plan_id": plan["id"], "status": "checkout"},
                                                            {"$set": {"status": "superseded"}})
    if old:
        await _cancel_bookings(old.get("booking_ids") or [])


async def mark_plan_paid(session_id: str) -> bool:
    co = await _db.trip_plan_checkouts.find_one_and_update({"session_id": session_id, "status": {"$in": ["checkout", "superseded"]}},
                                                           {"$set": {"status": "paid", "paid_at": _now()}})
    if not co:
        return False
    await _db.trip_plans.update_one({"id": co["plan_id"], "status": "draft"}, {"$set": {
        "status": "paid", "paid_at": _now(), "booking_ids": co["booking_ids"], "total": co["total"], "session_id": session_id}})
    from routes.payments import _mark_paid  # noqa: PLC0415
    for bid in co.get("booking_ids") or []:
        await _mark_paid(session_id, bid)
    return True


@router.get("/trip-plans/checkout/{session_id}")
async def plan_status(session_id: str, request: Request, user=Depends(_user)):
    co = await _db.trip_plan_checkouts.find_one({"session_id": session_id, "user_id": user["user_id"]}, {"_id": 0})
    if not co:
        raise HTTPException(404, "Trip plan not found")
    if co["status"] != "paid":
        from routes.tip_topup import _stripe  # noqa: PLC0415
        st = await _stripe(str(request.base_url)).get_checkout_status(session_id)
        if st.payment_status == "paid" and await mark_plan_paid(session_id):
            co["status"] = "paid"
    return {"status": co["status"], "booking_ids": co.get("booking_ids", []), "total": co.get("total"), "plan_id": co.get("plan_id")}


@router.get("/trip-plans/history")
async def plan_history(user=Depends(_user)):
    return await _db.trip_plans.find({"user_id": user["user_id"], "status": {"$ne": "draft"}}, {"_id": 0}).sort("updated_at", -1).to_list(20)


@router.get("/trip-plans/itinerary.pdf")
async def plan_itinerary(plan_id: Optional[str] = None, user=Depends(_user)):
    """Printable day-by-day itinerary of the guest's draft plan (or a given paid plan)."""
    from fastapi.responses import Response  # noqa: PLC0415
    from pdf_docs import build_itinerary_pdf  # noqa: PLC0415
    q = {"user_id": user["user_id"], **({"id": plan_id} if plan_id else {"status": "draft"})}
    plan = await _db.trip_plans.find_one(q, {"_id": 0})
    if not plan or not plan.get("rides"):
        raise HTTPException(404, "Add a ride to your trip plan first.")
    ids = plan.get("booking_ids") or []
    bks = {b["id"]: b async for b in _db.bookings.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "driver_name": 1})}
    pdf = build_itinerary_pdf(plan, {"name": user.get("name"), "email": user.get("email"), "phone": user.get("phone")}, bks)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="rox-itinerary-{plan.get("id", "plan")}.pdf"'})
