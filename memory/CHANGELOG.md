# Changelog

## 2026-12-30
- Text links: every SMS/WhatsApp body now gets https:// added to bare roxtaxi.com / wa.me links (`notifications._linkify`), so phones make them tappable.
- Broken link paths fixed (App.js): /admin/bookings/:id → /admin?focus=ID&open=1 (opens booking detail), /my/bookings → /my-bookings, /attendant/pass/:id → /booking/:id/pass, /groups/checkout → /groups/book, unknown paths → home (no more blank page).
- Admin login keeps the original link (`?next=`) and returns there after sign-in (Dashboard, Manage, Quotes).
- Email sender names: quotes show "Rox Taxi Service Quote", all other emails "Rox Taxi Booking" (`_display_name` in notifications.send_email; guest quote emails use category "quotes").
- Earlier this cycle: separate return guest count, stops both ways, trip planner (/account/trip-planner) with combined checkout. Open issues from iteration_57: $0 total with no message when legs can't be priced; Save plan silent 422; Paradise Island bridge toll not added on return legs; plan lost if Stripe is cancelled; return leg labels numbering.
