# mark_plan_paid(session_id): marks checkout + plan paid, runs _mark_paid once per booking (stubbed: no real notifications)
import asyncio
import os
import sys
import types
import uuid

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

sys.path.insert(0, "/app/backend")
load_dotenv("/app/backend/.env")


def test_mark_plan_paid_idempotent():
    async def run():
        from routes import trip_plans
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        trip_plans._db = db
        calls = []
        fake = types.ModuleType("routes.payments")

        async def _mark_paid(sid, bid):
            calls.append((sid, bid))
        fake._mark_paid = _mark_paid
        real = sys.modules.get("routes.payments")
        sys.modules["routes.payments"] = fake
        sid, pid = f"cs_TEST_{uuid.uuid4().hex[:8]}", f"TP-TEST{uuid.uuid4().hex[:4]}"
        uid = "TEST_mpp_user"
        try:
            await db.trip_plans.insert_one({"id": pid, "user_id": uid, "status": "draft", "rides": []})
            await db.trip_plan_checkouts.insert_one({"session_id": sid, "plan_id": pid, "user_id": uid,
                                                     "booking_ids": ["TESTB1", "TESTB2"], "total": 99.5, "status": "checkout"})
            assert await trip_plans.mark_plan_paid(sid) is True
            assert calls == [(sid, "TESTB1"), (sid, "TESTB2")]
            co = await db.trip_plan_checkouts.find_one({"session_id": sid})
            assert co["status"] == "paid" and co.get("paid_at")
            p = await db.trip_plans.find_one({"id": pid})
            assert p["status"] == "paid" and p["booking_ids"] == ["TESTB1", "TESTB2"] and p["total"] == 99.5 and p["session_id"] == sid
            assert await trip_plans.mark_plan_paid(sid) is False
            assert len(calls) == 2
            assert await trip_plans.mark_plan_paid("cs_TEST_missing") is False
        finally:
            if real is not None:
                sys.modules["routes.payments"] = real
            else:
                sys.modules.pop("routes.payments", None)
            await db.trip_plans.delete_one({"id": pid})
            await db.trip_plan_checkouts.delete_one({"session_id": sid})
    asyncio.run(run())
