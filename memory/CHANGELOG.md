# Changelog

## 2026-12-30
- Trip planner fixes: totals show "—" + reason instead of $0.00 in leg mode; Save accepts unfinished rides; plan stays a draft through Stripe (cancel keeps rides, re-checkout cancels old unpaid bookings via trip_plan_checkouts); checkout rolls back bookings on failure; plan bookings get user_id; return legs numbered from 1, real leg count in discount line; Paradise toll on return points.
- Taxi page: adding stops no longer switches off round trip.
- Trip planner: "Extra bags" per ride ($3 each, priced into the ride fare and the booking's extra_luggage).
- Trip itinerary PDF: GET /api/trip-plans/itinerary.pdf (draft, or ?plan_id= for paid plan) — branded day-by-day table (pickup time, route with stops, guests, bags, booking no./driver). Buttons trip-planner-itinerary and trip-planner-paid-itinerary.
- Return trip bags: BookingCreate.return_luggage (defaults to outbound count); round-trip luggage fee = (outbound + return extra bags) × $3; control in ReturnLegExtras (taxi-return-bags*).

## 2026-12-31
- Add to calendar: GET /api/trip-plans/calendar.ics (draft or ?plan_id=) — one event per ride (Nassau → UTC) with 1-hour alert; buttons trip-planner-calendar / trip-planner-paid-calendar (share sheet on phones, download elsewhere).
- Itinerary by email: on paid plan (mark_plan_paid → _email_itinerary) guest gets PDF + .ics once (itinerary_emailed_at guard).
- Admin payment request dialog now shows real per-channel result (email/text handed off or failed + reason) with "Send by WhatsApp from my phone" and "Copy link" fallbacks; deliverability badge shows "—" when no data instead of 0%.
- Investigated: QR scan (booking pass + driver check-in) and payment-request email work in preview; live issue needs user details (which QR / what shows; delivery status of failed guest).
- Trip-plan evening reminders: run_plan_eve_reminders (routes/trip_plans.py) from dayof_loop — after 6 PM Nassau, one text per guest phone listing all paid trip-plan rides tomorrow with pickup times; guarded by plan_eve_reminder_sent_at.
- QR scan: /driver/scan now auto-confirms pickup on open (no admin step), shows full trip details (date/time, route + stops, return leg, guests, bags, notes); scan-preview returns those fields; QR tokens made with the legacy fallback key also accepted.
- Messaging diagnosis: Twilio account (from preview keys) returns 20003 "account not active" → no texts can send. Added GET /api/admin/messaging-health + red admin banner (messaging-health-banner). SMTP emails now include Date + Message-ID headers (missing before → spam risk). roxtaxi242.com has SPF but no DKIM/DMARC.
- Text links: every SMS/WhatsApp body now gets https:// added to bare roxtaxi.com / wa.me links (`notifications._linkify`), so phones make them tappable.
- Broken link paths fixed (App.js): /admin/bookings/:id → /admin?focus=ID&open=1 (opens booking detail), /my/bookings → /my-bookings, /attendant/pass/:id → /booking/:id/pass, /groups/checkout → /groups/book, unknown paths → home (no more blank page).
- Admin login keeps the original link (`?next=`) and returns there after sign-in (Dashboard, Manage, Quotes).
- Email sender names: quotes show "Rox Taxi Service Quote", all other emails "Rox Taxi Booking" (`_display_name` in notifications.send_email; guest quote emails use category "quotes").
- Earlier this cycle: separate return guest count, stops both ways, trip planner (/account/trip-planner) with combined checkout. Open issues from iteration_57: $0 total with no message when legs can't be priced; Save plan silent 422; Paradise Island bridge toll not added on return legs; plan lost if Stripe is cancelled; return leg labels numbering.
