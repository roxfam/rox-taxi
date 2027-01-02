# Changelog

## 2026-12-30
- Trip planner fixes: totals show "—" + reason instead of $0.00 in leg mode; Save accepts unfinished rides; plan stays a draft through Stripe (cancel keeps rides, re-checkout cancels old unpaid bookings via trip_plan_checkouts); checkout rolls back bookings on failure; plan bookings get user_id; return legs numbered from 1, real leg count in discount line; Paradise toll on return points.
- Taxi page: adding stops no longer switches off round trip.
- Trip planner: "Extra bags" per ride ($3 each, priced into the ride fare and the booking's extra_luggage).
- Trip itinerary PDF: GET /api/trip-plans/itinerary.pdf (draft, or ?plan_id= for paid plan) — branded day-by-day table (pickup time, route with stops, guests, bags, booking no./driver). Buttons trip-planner-itinerary and trip-planner-paid-itinerary.
- Return trip bags: BookingCreate.return_luggage (defaults to outbound count); round-trip luggage fee = (outbound + return extra bags) × $3; control in ReturnLegExtras (taxi-return-bags*).

## 2027-01-01
- Texts back on: Twilio account active again; TEXTS_ENABLED now defaults to true (set 'false' to switch off). Guest booking texts (notify_booking_received) and owner booking/payment texts resume.
- Pickup texts: run_hour_before_texts (dayof_loop, every 2 min) texts each guest ~1 hour (40–80 min window; skipped for airport departures which get the T-60 airport reminder) and ~30 min (20–38 min) before every pickup, incl. round-trip return legs; fields hour_/half_reminder[_return]_sent_at. Includes driver name/phone, balance link if unpaid, track + running-late links.
- Pay links: "Text + WhatsApp pay link" — admin_text_pay_link texts via Twilio AND returns wa.me links for every recipient; dialog shows WhatsApp buttons after the text (or if it failed). Payment request + new booking dialogs likewise; email unchanged.
- Driver 1-hour texts: run_driver_nudges now covers pending bookings too (was confirmed/assigned only); no driver → admin gets "NO DRIVER ASSIGNED — PICKUP IN 1 HOUR" trip sheet; round-trip return nudges go to admin when no driver; return sheet now includes stops, return guests/bags, seats, allergies, requests, notes; all driver/admin sheets pass through no_money (no $ amounts).
- Same-day bookings: run_sameday_catchup (dayof_loop) — bookings for today made after the morning day-of run get the guest "see you today" text + email, and the owner gets a copy.
- Round trips: owner phone gets a copy of the 1-hour guest reminder for first and return pickups (with driver or NOT ASSIGNED).
- Emails: send_email → _polish_email for every email: Christmas wording/emojis → New Year (not in image URLs), "Hi X," → "Dear X," (not "Hi there"), "— The Rox team" → formal team sign-off, New Year banner at top (holiday_on: Dec 26–Jan 31) and a professional footer (Warm regards, The Rox Taxi Service & Tours Team + contacts + New Year wish); owner/admin emails only get the Christmas cleanup. PDFs: Christmas lights/holly replaced with gold fireworks + "Happy New Year {year}"; note box reworded.
- 2027-01-02: Flyer picker Christmas flyers replaced with 6 New Year flyers built from real stock photos (Unsplash/Pexels) + gold Rox branding: Elegant (fireworks over water), Junkanoo, Modern 2027, Harbour fireworks, Jet ski, Luxury ride. Same flyer ids kept so existing blasts use the new images; "Holiday thank-you" preset → "New Year thank-you".
- 2027-01-02: Flyers redesigned: large gold Rox logo on navy header, script "Happy New Year" + Cinzel "2027", real photo band (champagne toast on beach, Junkanoo drummer in Nassau, sparkler, fireworks over palms, jet ski, black SUV at sunset, Atlantis/Paradise Island aerial), fancier italic verse, gold frame. Added "paradise" flyer.






## 2026-12-31
- Add to calendar: GET /api/trip-plans/calendar.ics (draft or ?plan_id=) — one event per ride (Nassau → UTC) with 1-hour alert; buttons trip-planner-calendar / trip-planner-paid-calendar (share sheet on phones, download elsewhere).
- Itinerary by email: on paid plan (mark_plan_paid → _email_itinerary) guest gets PDF + .ics once (itinerary_emailed_at guard).
- Admin payment request dialog now shows real per-channel result (email/text handed off or failed + reason) with "Send by WhatsApp from my phone" and "Copy link" fallbacks; deliverability badge shows "—" when no data instead of 0%.
- Investigated: QR scan (booking pass + driver check-in) and payment-request email work in preview; live issue needs user details (which QR / what shows; delivery status of failed guest).
- Trip-plan evening reminders: run_plan_eve_reminders (routes/trip_plans.py) from dayof_loop — after 6 PM Nassau, one text per guest phone listing all paid trip-plan rides tomorrow with pickup times; guarded by plan_eve_reminder_sent_at.
- QR scan: /driver/scan now auto-confirms pickup on open (no admin step), shows full trip details (date/time, route + stops, return leg, guests, bags, notes); scan-preview returns those fields; QR tokens made with the legacy fallback key also accepted.
- Messaging diagnosis: Twilio account (from preview keys) returns 20003 "account not active" → no texts can send. Added GET /api/admin/messaging-health + red admin banner (messaging-health-banner). SMTP emails now include Date + Message-ID headers (missing before → spam risk). roxtaxi242.com has SPF but no DKIM/DMARC.
- Email backup: send_email = SMTP mailbox first → SendGrid backup (_send_sendgrid, SENDGRID_API_KEY + verified SENDGRID_FROM_EMAIL; Reply-To = category sender). messaging-health reports email_backup (validates key has mail.send). SENDGRID_API_KEY not yet provided.
- Unpaid pay-link follow-up: Pay page beacon POST /api/bookings/{id}/pay-opened (pay_link_opened_at/open_count); run_unpaid_link_followup (dayof_loop, 8am–9pm Nassau) emails admins + owner SMS a digest of links sent 24h–7d ago still unpaid, Never opened first; once per booking (pay_followup_sent_at). Payment requests list shows Opened / Not opened.
- Gift cards: .gift-bounce (staggered squash-and-hop, faster hop on hover) on home New Year lineup + gift theme picker; .gift-pop on preview card when theme changes; respects reduced motion.
- Twilio off by default: TEXTS_ENABLED setting (default false) — _send_sms_only / send_whatsapp / send_owner_sms return provider "off". admin_text_pay_link returns mode "whatsapp" + wa.me links (notifications.wa_link) instead of sending; admin UI buttons renamed "WhatsApp pay link" (TextPayLinkButton, PaymentRequestDialog, NewBookingDialog toast action). messaging-health reports texts off as OK. Emails unchanged (SMTP confirmation@roxtaxi242.com), verified sending to pjcocozza15@gmail.com.
- Owner alerts by email: with texts off, send_owner_sms emails every admin (ADMIN_EMAIL list) via _email_owner_alert ("Rox <kind title>: …"); callers that already email the owner pass emailed=True (activity, booking created, payment, driver assigned) so no duplicates.
- WhatsApp pickup reminders: GET /api/admin/whatsapp-reminders?day=today|tomorrow (outbound + round-trip returns, wa.me link with time/route/track/pay-if-unpaid) and POST /api/admin/whatsapp-reminders/{id}/sent {leg, day} (wa_reminders map). Admin panel WhatsAppRemindersPanel under the stats (wa-reminders-panel).
- WhatsApp driver jobs: send-to-driver returns mode "whatsapp" + wa_url (no_money trip sheet) when texts off; SendToDriverDialog opens WhatsApp. GET /api/admin/whatsapp-driver-jobs?day=today|tomorrow groups assigned trips (incl. returns) per driver with per-trip wa_url + all_wa_url (summary + jobs link); POST /api/admin/whatsapp-driver-jobs/{id}/sent. Panel DriverWhatsAppPanel (driver-wa-panel).
- Admin reschedule: RescheduleButton (pages/admin/RescheduleButton.jsx) in each admin booking row (reschedule-btn-{id}) and booking detail window (reschedule-btn-{id}-detail). Dialog edits first pickup date/time and, for round trips, return date/time (keeps return locations); PATCH /admin/bookings/{id}/details with notify_guest → guest email; price unchanged; reminders reset.
- Larger logo: PDF header band 1.3→1.45in with logo 0.95→1.3in (quotes, invoices, receipts, itinerary); web CompanyLetterhead logo h-16→h-20/sm:h-24; email letterhead logo 88→124px.
- Reschedule WhatsApp notice: after saving, the dialog shows a "Rescheduled" panel (reschedule-admin-saved) with a green WhatsApp button (reschedule-admin-whatsapp) — wa.me message with new pickup (+ return) time/place and track link (window.location.origin); "no phone" hint otherwise.
- Text links: every SMS/WhatsApp body now gets https:// added to bare roxtaxi.com / wa.me links (`notifications._linkify`), so phones make them tappable.
- Broken link paths fixed (App.js): /admin/bookings/:id → /admin?focus=ID&open=1 (opens booking detail), /my/bookings → /my-bookings, /attendant/pass/:id → /booking/:id/pass, /groups/checkout → /groups/book, unknown paths → home (no more blank page).
- Admin login keeps the original link (`?next=`) and returns there after sign-in (Dashboard, Manage, Quotes).
- Email sender names: quotes show "Rox Taxi Service Quote", all other emails "Rox Taxi Booking" (`_display_name` in notifications.send_email; guest quote emails use category "quotes").
- Earlier this cycle: separate return guest count, stops both ways, trip planner (/account/trip-planner) with combined checkout. Open issues from iteration_57: $0 total with no message when legs can't be priced; Save plan silent 422; Paradise Island bridge toll not added on return legs; plan lost if Stripe is cancelled; return leg labels numbering.
