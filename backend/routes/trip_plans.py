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
    notes: Optional[str] = Field(None, max_length=300)


class PlanIn(BaseModel):
    rides: List[PlanRide] = Field(default_factory=list, max_length=20)


class PlanCheckoutIn(BaseModel):
    origin_url: str = Field(..., max_length=300)
    phone: str = Field(..., min_length=5, max_length=40)


async def _price(rides: List[PlanRide]) -> dict:
    from server import _price_multi_stop  # noqa: PLC0415
    out, total = [], 0.0
    for r in rides:
        q = await _price_multi_stop([r.pickup, *[s for s in r.stops if s.strip()], r.dropoff], r.passengers)
        out.append({"ok": q["ok"], "error": q.get("error"), "fare": q["total"], "legs": q["legs"]})
        total += q["total"] if q["ok"] else 0
    return {"rides": out, "total": round(total, 2), "ok": all(x["ok"] for x in out) and bool(out)}


@router.post("/trip-plans/quote")
async def quote_plan(body: PlanIn):
    return await _price(body.rides)


@router.get("/trip-plans/mine")
async def my_plan(user=Depends(_user)):
    p = await _db.trip_plans.find_one({"user_id": user["user_id"], "status": "draft"}, {"_id": 0})
    return p or {"rides": [], "status": "draft"}


@router.put("/trip-plans/mine")
async def save_plan(body: PlanIn, user=Depends(_user)):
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
    rides = [PlanRide(**r) for r in plan["rides"]]
    priced = await _price(rides)
    if not priced["ok"]:
        bad = next(i for i, x in enumerate(priced["rides"]) if not x["ok"])
        raise HTTPException(400, f"Ride {bad + 1}: {priced['rides'][bad]['error']}")
    svc = await _db.taxi_services.find_one({"id": "custom-ride"}) or {}
    ids, total = [], 0.0
    for r in rides:
        req = server.BookingCreate(
            service_type="taxi", item_id="custom-ride", item_name=svc.get("name") or "Custom ride", price=float(svc.get("price") or 0),
            booking_date=r.date, booking_time=r.time, passengers=r.passengers, pickup_location=r.pickup, dropoff_location=r.dropoff,
            stops=[s for s in r.stops if s.strip()] or None, notes=r.notes, customer_name=user.get("name") or user.get("email"),
            customer_email=user["email"], customer_phone=body.phone, payment_method="stripe", trip_plan_id=plan["id"])
        res = await server.create_booking(req, request)
        b = res if isinstance(res, dict) else res.model_dump()
        ids.append(b["id"])
        total += float(b.get("total") or 0)
    page = f"{body.origin_url.rstrip('/')}/account/trip-planner"
    s = await _stripe(str(request.base_url)).create_checkout_session(CheckoutSessionRequest(
        amount=round(total, 2), currency="usd", success_url=f"{page}?plan_session={{CHECKOUT_SESSION_ID}}", cancel_url=page,
        metadata={"type": "trip_plan", "plan_id": plan["id"], "email": user["email"]}))
    await _db.trip_plans.update_one({"_id": plan["_id"]}, {"$set": {
        "status": "checkout", "booking_ids": ids, "total": round(total, 2), "session_id": s.session_id, "updated_at": _now()}})
    return {"checkout_url": s.url, "booking_ids": ids, "total": round(total, 2)}


async def mark_plan_paid(session_id: str) -> bool:
    plan = await _db.trip_plans.find_one_and_update({"session_id": session_id, "status": "checkout"},
                                                    {"$set": {"status": "paid", "paid_at": _now()}})
    if not plan:
        return False
    from routes.payments import _mark_paid  # noqa: PLC0415
    for bid in plan.get("booking_ids") or []:
        await _mark_paid(session_id, bid)
    return True


@router.get("/trip-plans/checkout/{session_id}")
async def plan_status(session_id: str, request: Request, user=Depends(_user)):
    plan = await _db.trip_plans.find_one({"session_id": session_id, "user_id": user["user_id"]}, {"_id": 0})
    if not plan:
        raise HTTPException(404, "Trip plan not found")
    if plan["status"] == "checkout":
        from routes.tip_topup import _stripe  # noqa: PLC0415
        st = await _stripe(str(request.base_url)).get_checkout_status(session_id)
        if st.payment_status == "paid" and await mark_plan_paid(session_id):
            plan["status"] = "paid"
    return {"status": plan["status"], "booking_ids": plan.get("booking_ids", []), "total": plan.get("total")}


@router.get("/trip-plans/history")
async def plan_history(user=Depends(_user)):
    return await _db.trip_plans.find({"user_id": user["user_id"], "status": {"$ne": "draft"}}, {"_id": 0}).sort("updated_at", -1).to_list(20)
