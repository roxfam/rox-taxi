"""Create/delete TEST customer session for trip planner tests. Usage: python tp_session_setup.py up|down"""
import os
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
now = datetime.now(timezone.utc)
if sys.argv[1] == "up":
    db.users.update_one({"user_id": "TEST_tp_user"}, {"$set": {"user_id": "TEST_tp_user", "email": "test_tp@example.com",
                        "name": "TEST_ Planner", "profile_completed": True, "created_at": now.isoformat()}}, upsert=True)
    db.user_sessions.update_one({"session_token": "TEST_tp_token"}, {"$set": {"session_token": "TEST_tp_token", "user_id": "TEST_tp_user",
                                "expires_at": (now + timedelta(days=1)).isoformat(), "created_at": now.isoformat(),
                                "last_activity_at": now.isoformat()}}, upsert=True)
    print("up")
else:
    plans = list(db.trip_plans.find({"user_id": "TEST_tp_user"}))
    ids = [b for p in plans for b in (p.get("booking_ids") or []) + (p.get("pending_booking_ids") or [])]
    cos = list(db.trip_plan_checkouts.find({"user_id": "TEST_tp_user"}))
    ids += [b for c in cos for b in (c.get("booking_ids") or [])]
    extra = sys.argv[2:]  # explicit booking ids created by tests
    r1 = db.bookings.delete_many({"id": {"$in": ids + extra}})
    r2 = db.trip_plans.delete_many({"user_id": "TEST_tp_user"})
    db.trip_plan_checkouts.delete_many({"user_id": "TEST_tp_user"})
    db.payment_transactions.delete_many({"booking_id": {"$in": ids + extra}})
    db.user_sessions.delete_many({"user_id": "TEST_tp_user"})
    db.users.delete_many({"user_id": "TEST_tp_user"})
    print("down", r1.deleted_count, "bookings", r2.deleted_count, "plans", ids + extra)
