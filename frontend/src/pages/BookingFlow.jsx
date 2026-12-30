import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { CreditCard, Wallet, CheckCircle2, Copy, X, AlertTriangle, HandCoins, Calendar, Lock } from "lucide-react";
import { PayPalScriptProvider, PayPalButtons } from "@paypal/react-paypal-js";
import { normalizePhone, PhoneHint } from "../lib/phone";
import { PhoneCountryInput } from "../components/PhoneCountryInput";
import { api, money, BACKEND_URL } from "../lib/api";
import { TaxiTooSoonNotice, minutesUntilNassau } from "../components/TaxiTooSoonNotice";
import { CruiseShipPicker } from "../components/CruiseShipPicker";
import { DateTimePicker } from "../components/DateTimePicker";
import { PaymentBrandRow } from "../components/PaymentBrands";
import { GiftCodeBox } from "../components/GiftCodeBox";
import { HolidayCodeBox } from "../components/HolidayCodeBox";
import { MemberUpsell } from "../components/MemberUpsell";
import { isHolidayActive } from "../components/Holiday";
import { DiscountBadge, activeDiscount } from "../components/DiscountBadge";
import { isQuoteMode } from "../components/QuoteModeBanner";
import { AirportPerksBox, isAirportArrival } from "../components/AirportPerks";
import { BoatTimePicker, DolphinGuests, residentTourTotal, DockTaxiBox, useDockQuote } from "../components/DolphinBooking";
import { useAuth } from "../lib/auth";
import { trackLead, trackPurchase, trackInitiateCheckout } from "../lib/fbpixel";

// Rental 2-day minimum — module-scoped so linters see it inside submit()
// without stale-scope false-positives.
const RENTAL_MIN_DAYS = 2;


// Public weekend-surcharge banner — fetches the live admin config and
// surfaces the "+$X Sunday" note the moment a guest selects a Sunday
// pickup. Silent for non-applicable services or when the admin has
// toggled the surcharge off. Cached in-memory so repeated opens of the
// booking modal don't fire the request every time.
let _ws_cache = null;
async function _loadWsConfig() {
  if (_ws_cache) return _ws_cache;
  try {
    const { data } = await api.get("/public/weekend-surcharge");
    _ws_cache = data;
    return data;
  } catch {
    return { enabled: false, amount_usd: 0, service_types: [] };
  }
}

function WeekendSurchargePreview({ bookingDate, serviceType }) {
  const [cfg, setCfg] = useState(null);
  useEffect(() => { _loadWsConfig().then(setCfg); }, []);
  if (!cfg || !cfg.enabled || !bookingDate) return null;
  const services = (cfg.service_types || []).map((s) => s.toLowerCase());
  if (!services.includes((serviceType || "").toLowerCase())) return null;
  let isSunday = false;
  try { isSunday = new Date(bookingDate).getDay() === 0; } catch { return null; }
  if (!isSunday) return null;
  return (
    <div
      className="mt-2 flex items-start gap-2 rounded-lg border border-[#D4A94A]/40 bg-[#FBF7EF] px-3 py-2"
      data-testid="weekend-surcharge-preview"
    >
      <Calendar className="w-4 h-4 text-[#D4A94A] shrink-0 mt-0.5" />
      <div className="text-xs text-[#0B3B5C] leading-snug">
        <span className="font-bold">Sunday pickup · +${Number(cfg.amount_usd).toFixed(0)} surcharge</span>
        <span className="text-[#64748B]"> — weekend dispatch availability is limited. Already included in the total shown.</span>
      </div>
    </div>
  );
}

function isClosedDate(dateStr, days = 1) {
  if (!dateStr) return false;
  try {
    const d = new Date(dateStr);
    for (let i = 0; i < Math.max(1, days); i++) {
      const day = new Date(d);
      day.setDate(d.getDate() + i);
      if (day.getDay() === 6) return true; // Saturday
    }
  } catch { /* ignore */ }
  return false;
}

/**
 * BookingModal — used by Taxi, Tours and Rentals pages.
 * Props:
 *  - item: { id, name, price, image_url }
 *  - serviceType: "taxi" | "tour" | "rental"
 *  - extraFields: (formState, setFormState) => JSX (pickup/dropoff for taxi, days for rental etc)
 *  - defaultDays?: number
 *  - onClose: () => void
 */
// Taxi items that aren't A→B rides; a guest's map pin doesn't switch them to distance pricing (mirrors server NO_PIN_PRICING).
const NO_PIN_PRICING = ["hourly-charter", "van-group", "grocery-run", "city-tour", "blue-hole-roundtrip"];

export default function BookingModal({ item, serviceType, extraFields, defaultDays = 1, initialDropoff = "", initialPickup = "", initialAddonIds = [], initialStops = [], onClose }) {
  // Deep-link support: /taxi?driver=Reagan pre-checks the "Request
  // Reagan" checkbox on the taxi booking modal so guests coming from
  // the /drivers/reagan spotlight page land in the flow with him
  // already selected. Strips the query so a refresh doesn't re-apply.
  const [urlParams, setUrlParams] = typeof window !== "undefined" && window.location
    ? [new URLSearchParams(window.location.search), null]
    : [new URLSearchParams(""), null];
  const initialRequestedDriver = serviceType === "taxi" ? (urlParams.get("driver") || "") : "";
  const nav = useNavigate();
  // Prefill adults from a "group size" chosen on the marketing banner (e.g. the
  // "Groups of 6+ save 10%" quick-picker on /tours). sessionStorage key is set
  // by the banner before scrolling into the booking modal — we consume + clear
  // it here so refreshing the page doesn't sticky an inflated group size.
  const groupPrefill = (() => {
    if (typeof window === "undefined") return 1;
    try {
      const stored = sessionStorage.getItem("rox_group_size");
      if (stored) {
        sessionStorage.removeItem("rox_group_size");
        const n = parseInt(stored, 10);
        if (Number.isFinite(n) && n > 0) return Math.min(40, n);
      }
    } catch { /* ignore private-mode failures */ }
    return 1;
  })();

  const [form, setForm] = useState({
    customer_name: "",
    customer_email: "",
    customer_phone: "",
    booking_date: "",
    pickup_location: initialPickup,
    dropoff_location: initialDropoff,
    stops: initialStops,
    passengers: groupPrefill,
    adults: groupPrefill,
    kids: 0,
    toddlers: 0,
    days: defaultDays,
    extra_luggage: 0,
    additional_drivers: 0,
    baby_seats: 0,
    car_seats: 0,
    round_trip: false,
    return_time: "",
    wait_minutes: 0,
    return_date: "",
    flight_number: "",
    cruise_ship: "",
    notes: "",
    taxi_addon_selected: false,
    rental_airport_dropoff: false,
    selected_addon_ids: Array.isArray(initialAddonIds) ? [...initialAddonIds] : [],
    requested_driver: initialRequestedDriver,
  });
  const LUGGAGE_FEE = 3;
  const PASSENGER_FEE = 5;
  const PASSENGER_INCLUDED = 2;
  const RENTAL_DEPOSIT = 150;
  const RENTAL_AIRPORT_DROPOFF_FEE = 25;
  const ADDITIONAL_DRIVER_FEE = 25;
  const ADDITIONAL_DRIVER_MAX = 4;
  const BABY_SEAT_FEE = 7;
  const BABY_SEAT_MAX = 3;
  const BABY_SEAT_FREE_AFTER_DAYS = 14;
  const CAR_SEAT_FEE = 2;
  const [payMethod, setPayMethod] = useState("stripe");
  const [step, setStep] = useState(1); // 1=details, 2=payment, 3=zelle-confirmation
  const quoteMode = isQuoteMode();
  const [loading, setLoading] = useState(false);
  const [booking, setBooking] = useState(null);
  const [gift, setGift] = useState(null);
  const [holidayCode, setHolidayCode] = useState(null);
  const { user: authUser } = useAuth();
  useEffect(() => {
    if (!authUser) return;
    setForm((f) => ({
      ...f,
      customer_name: f.customer_name || authUser.name || "",
      customer_email: f.customer_email || authUser.email || "",
      customer_phone: f.customer_phone || authUser.profile?.phone || authUser.phone || "",
    }));
  }, [authUser]);
  const [siteCfg, setSiteCfg] = useState({ zelle_email: "payments@roxtaxi.com", zelle_phone: "+1-242-000-0000", taxi_addon_master_enabled: true });
  const [paypalCfg, setPaypalCfg] = useState({ client_id: "", configured: false, mode: "sandbox" });

  useEffect(() => {
    api.get("/paypal/config").then((r) => setPaypalCfg(r.data)).catch(() => {});
    api.get("/site-config").then((r) => setSiteCfg((c) => ({ ...c, ...r.data }))).catch(() => {});
  }, []);

  // ─── Resume-checkout hook ─────────────────────────────────────────
  // When BookingFlow mounts with `?resume=1&t=…&e=…` it re-fetches the
  // stored intent, pre-fills the guest fields + date, and jumps straight
  // to step 2 so the guest never has to re-enter anything. Strips the
  // query so a refresh doesn't re-trigger. Non-blocking — invalid tokens
  // just land the user on a fresh step 1.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const sp = new URLSearchParams(window.location.search);
    if (sp.get("resume") !== "1") return;
    const t = sp.get("t"), e = sp.get("e");
    if (!t || !e) return;
    (async () => {
      try {
        const { data } = await api.get(`/checkout/intent/${encodeURIComponent(t)}`, { params: { email: e } });
        setForm((prev) => ({
          ...prev,
          customer_name: data.customer_name || prev.customer_name,
          customer_email: data.customer_email || prev.customer_email,
          customer_phone: data.customer_phone || prev.customer_phone,
          booking_date: data.booking_date || prev.booking_date,
          passengers: data.pax || prev.passengers,
          adults: data.pax || prev.adults,
        }));
        setStep(2);
        toast.success("Welcome back — your quote is still live.");
      } catch (err) {
        // 410 / 404 handled on /resume-checkout; here we silently fall back
        // to a fresh booking so a stale link doesn't leave the user stuck.
      } finally {
        try {
          const u = new URL(window.location.href);
          ["resume", "t", "e", "item"].forEach((k) => u.searchParams.delete(k));
          window.history.replaceState(null, "", u.pathname + (u.search ? u.search : "") + u.hash);
        } catch { /* older browsers — leave the URL as-is */ }
      }
    })();
  }, []);

  const setF = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const ROUND_TRIP_DISCOUNT_PCT = 0.05;
  const stopsList = serviceType === "taxi" ? (form.stops || []) : [];
  const hasStops = stopsList.length > 0;
  const [multiQuote, setMultiQuote] = useState(null);
  const [bridgeToll, setBridgeToll] = useState(0);
  const tollKey = serviceType === "taxi" ? JSON.stringify([item?.name, form.pickup_location, form.dropoff_location, ...(form.stops || []),
    ...(form.round_trip ? [form.return_pickup_location, form.return_dropoff_location, ...(form.return_stops || [])] : [])]) : "";
  useEffect(() => {
    if (!tollKey) { setBridgeToll(0); return undefined; }
    const t = setTimeout(() => {
      api.post("/taxi/bridge-toll", { points: JSON.parse(tollKey).filter(Boolean) })
        .then((r) => setBridgeToll(Number(r.data?.toll || 0))).catch(() => {});
    }, 300);
    return () => clearTimeout(t);
  }, [tollKey]);
  const stopsKey = JSON.stringify([form.pickup_location, ...stopsList, form.dropoff_location, form.passengers]);
  useEffect(() => {
    if (!hasStops) { setMultiQuote(null); return undefined; }
    const pts = [form.pickup_location, ...stopsList, form.dropoff_location];
    if (pts.some((p) => !String(p || "").trim())) { setMultiQuote({ ok: false, error: "Fill in pickup, every stop and dropoff to see the price.", legs: [], total: 0 }); return undefined; }
    const t = setTimeout(() => {
      api.post("/taxi/multi-quote", { points: pts, passengers: Number(form.passengers) || 1 })
        .then((r) => setMultiQuote(r.data)).catch(() => setMultiQuote({ ok: false, error: "Couldn't price this trip.", legs: [], total: 0 }));
    }, 350);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stopsKey, hasStops]);
  const isRoundTrip = serviceType === "taxi" && !!form.round_trip;
  const returnStops = isRoundTrip ? (form.return_stops || []).filter((s) => String(s || "").trim()) : [];
  const returnPax = Number(form.return_passengers || form.passengers || 1);
  const rtLegs = isRoundTrip && (hasStops || returnStops.length > 0 || returnPax !== Number(form.passengers || 1));
  const [rtQuote, setRtQuote] = useState(null);
  const rtKey = rtLegs ? JSON.stringify([form.pickup_location, ...stopsList, form.dropoff_location, form.passengers,
    form.return_pickup_location || form.dropoff_location, ...returnStops, form.return_dropoff_location || form.pickup_location, returnPax]) : "";
  useEffect(() => {
    if (!rtKey) { setRtQuote(null); return undefined; }
    const out = [form.pickup_location, ...stopsList, form.dropoff_location];
    const ret = [form.return_pickup_location || form.dropoff_location, ...returnStops, form.return_dropoff_location || form.pickup_location];
    if ([...out, ...ret].some((p) => !String(p || "").trim())) { setRtQuote({ ok: false, error: "Fill in every pickup, stop and drop-off to see the price.", total: 0 }); return undefined; }
    const t = setTimeout(() => {
      Promise.all([
        api.post("/taxi/multi-quote", { points: out, passengers: Number(form.passengers) || 1 }),
        api.post("/taxi/multi-quote", { points: ret, passengers: returnPax }),
      ]).then(([a, b]) => setRtQuote({ ok: a.data.ok && b.data.ok, error: a.data.error || b.data.error, total: Number(a.data.total || 0) + Number(b.data.total || 0), out: a.data, ret: b.data }))
        .catch(() => setRtQuote({ ok: false, error: "Couldn't price this trip.", total: 0 }));
    }, 400);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rtKey]);
  const legQ = rtLegs ? rtQuote : hasStops ? multiQuote : null;
  const legsPending = (rtLegs || hasStops) && !legQ;
  const legsError = legQ && !legQ.ok ? (legQ.error || "We couldn't price one of these legs. Please pick a different place.") : "";
  const legsBlocked = legsPending || !!legsError;
  const singleFare = Number(item?.price || 0);
  // Per-person taxi routes (beach runs) — fare × pax instead of flat.
  const pinRe = /-?\d{1,2}\.\d{3,}\s*,\s*-?\d{1,3}\.\d{3,}/;
  const pinPriceable = !NO_PIN_PRICING.includes(item?.id) && !/hour/i.test(item?.route || "");
  const hasPin = serviceType === "taxi" && pinPriceable && (pinRe.test(String(form.pickup_location || "")) || pinRe.test(String(form.dropoff_location || "")));
  const isPerPersonTaxi = serviceType === "taxi" && !hasPin && (item?.pricing_mode || "flat").toLowerCase() === "per_person";
  // Round-trip price override — some flat-fare routes ship a specific RT
  // price (e.g. Queen's Staircase $30 RT bundles the driver-wait cost) so
  // the 10% auto-discount doesn't apply. When set, the RT base is exactly
  // this value (extra-passenger surcharge still layered on top).
  const rtPriceOverride = !isPerPersonTaxi ? Number(item?.round_trip_price_override || 0) : 0;
  const hasRtOverride = isRoundTrip && rtPriceOverride > 0;
  // Per-person routes can advertise a cheaper round-trip rate (e.g.
  // Paradise → Love Beach: $40 one-way, $35 pp round-trip = $70 for 2).
  // When set, we use the override directly instead of fare × 2 × (1 - 10%).
  const rtPricePerPax = isPerPersonTaxi ? Number(item?.round_trip_price_per_pax || 0) : 0;
  const hasRtPerPaxOverride = isRoundTrip && rtPricePerPax > 0;

  // Per-person pricing (e.g. Nassau City Tour) — activates only when the
  // catalog item ships a `child_price`. Adults × fare + Kids × child_price
  // + toddlers × 0. Falls back to the flat-fare model for everything else.
  const hasChildPricing = Number(item?.child_price || 0) > 0;
  const isResidentTour = serviceType === "tour" && Number(item?.resident_price || 0) > 0;
  const boatSlots = serviceType === "tour" ? (item?.time_slots || []) : [];
  const [tourGuests, setTourGuests] = useState([{ name: "", resident: false, id_number: "" }]);
  const [dock, setDock] = useState({ on: false, pickup: "", round_trip: true });
  const { q: dockQuote, fee: dockTaxiFee } = useDockQuote(dock);
  const childPrice     = Number(item?.child_price || 0);
  const childAgeMax    = Number(item?.child_age_max || 12);
  const childFreeUnder = Number(item?.child_free_under || 3);
  const numAdults   = Math.max(1, Number(form.adults || 1));
  const numKids     = Math.max(0, Number(form.kids || 0));
  const numToddlers = Math.max(0, Number(form.toddlers || 0));
  const perPersonBase = hasChildPricing
    ? (numAdults * singleFare) + (numKids * childPrice)
    : null;

  // Group discount — 10% off the per-person subtotal when 6+ paying passengers
  // book together on a per-person tour. Toddlers don't count (they ride free).
  const GROUP_DISCOUNT_PCT = 0.10;
  const GROUP_DISCOUNT_MIN_PAX = 6;
  const payingPassengers = hasChildPricing ? (numAdults + numKids) : 0;
  const groupDiscountActive = hasChildPricing && payingPassengers >= GROUP_DISCOUNT_MIN_PAX;
  const groupDiscount = groupDiscountActive ? (perPersonBase * GROUP_DISCOUNT_PCT) : 0;

  // Per-person taxi routes have a 2-person minimum — solo travelers still
  // pay for 2 seats so the trip stays economical for the driver. The UI
  // shows a small "2-person minimum" note on the passenger picker.
  const PER_PERSON_TAXI_MIN_PAX = 2;
  const perPersonBilledPax = isPerPersonTaxi
    ? Math.max(PER_PERSON_TAXI_MIN_PAX, Number(form.passengers || 1))
    : Number(form.passengers || 1);
  const perPersonTaxiBase = isPerPersonTaxi
    ? singleFare * perPersonBilledPax
    : null;
  const isDistanceRide = serviceType === "taxi" && (item?.pricing_mode === "distance" || hasPin) && !hasStops;
  const [distQuote, setDistQuote] = useState(null);
  useEffect(() => {
    if (!isDistanceRide) { setDistQuote(null); return undefined; }
    const a = String(form.pickup_location || "").trim();
    const b = String(form.dropoff_location || "").trim();
    if (!a || !b) { setDistQuote({ ok: false, error: "Enter pickup and dropoff to see the distance fare." }); return undefined; }
    const t = setTimeout(() => {
      api.post("/taxi/custom-quote", { from_location: a, to_location: b })
        .then((r) => setDistQuote(r.data)).catch(() => setDistQuote({ ok: false, error: "Couldn't price this trip." }));
    }, 400);
    return () => clearTimeout(t);
  }, [isDistanceRide, form.pickup_location, form.dropoff_location]);
  const carSeatCount = serviceType === "taxi" ? Number(form.car_seats || 0) : 0;
  const airportArrival = serviceType === "taxi" && isAirportArrival(item?.id, form.pickup_location, form.dropoff_location);
  const carSeatFee = carSeatCount * CAR_SEAT_FEE;
  const rawBase = rtLegs
    ? Number(rtQuote?.total || 0)
    : hasStops
    ? Number(multiQuote?.total || 0)
    : isDistanceRide
    ? Number(distQuote?.fare || item?.price || 0) * (isRoundTrip ? 2 : 1)
    : isResidentTour
    ? residentTourTotal(tourGuests, item)
    : hasChildPricing
    ? perPersonBase
    : serviceType === "rental"
      ? singleFare * Math.max(1, Number(form.days || 1))
      : isPerPersonTaxi
        ? (hasRtPerPaxOverride
            ? rtPricePerPax * perPersonBilledPax
            : (isRoundTrip ? perPersonTaxiBase * 2 : perPersonTaxiBase))
        : hasRtOverride
          ? rtPriceOverride
          : isRoundTrip
            ? singleFare * 2
            : singleFare;
  // Round-trip discount doesn't apply to per-person tours (not routes) OR
  // to routes with an explicit round_trip_price_override / per-pax override
  // — the override IS the discounted price.
  const roundTripDiscount = rtLegs ? rawBase * ROUND_TRIP_DISCOUNT_PCT : (isRoundTrip && !hasChildPricing && !hasRtOverride && !hasRtPerPaxOverride) ? rawBase * ROUND_TRIP_DISCOUNT_PCT : 0;
  const base = rawBase - roundTripDiscount - groupDiscount;
  const returnBags = isRoundTrip ? Number(form.return_luggage ?? form.extra_luggage ?? 0) : 0;
  const luggageFee = serviceType === "taxi" && !hasChildPricing ? (Number(form.extra_luggage || 0) + returnBags) * LUGGAGE_FEE : 0;
  // Extra-passenger surcharge (+$5/pax over 2) only applies to flat-fare
  // taxi routes. Per-person routes skip it because each rider already
  // pays their own share.
  const passengerFee = serviceType === "taxi" && !rtLegs && !hasStops && !hasChildPricing && !isPerPersonTaxi && Number(form.passengers || 0) > PASSENGER_INCLUDED
    ? (Number(form.passengers) - PASSENGER_INCLUDED) * PASSENGER_FEE * (isRoundTrip ? 2 : 1)
    : 0;
  const rentalDeposit = serviceType === "rental" ? RENTAL_DEPOSIT : 0;
  const additionalDriverFee = serviceType === "rental" ? Number(form.additional_drivers || 0) * ADDITIONAL_DRIVER_FEE : 0;
  const rentalDays = Number(form.days || 1);
  const babySeatCount = serviceType === "rental" ? Number(form.baby_seats || 0) : 0;
  const babySeatFree = serviceType === "rental" && rentalDays >= BABY_SEAT_FREE_AFTER_DAYS;
  const babySeatFee = babySeatFree ? 0 : babySeatCount * BABY_SEAT_FEE * Math.max(1, rentalDays);

  // Optional taxi add-on (tours only). Surfaces when the tour has it
  // enabled AND the site-wide master switch is on. `taxi_addon_forced`
  // auto-includes with no guest choice (checkbox locked ON + disabled).
  const masterAddonOn = siteCfg.taxi_addon_master_enabled !== false;
  const tourAddonEnabled = !!item?.taxi_addon_enabled;
  const addonForced = !!item?.taxi_addon_forced;
  const showTaxiAddon = serviceType === "tour" && masterAddonOn && tourAddonEnabled;
  const taxiAddonSelected = showTaxiAddon && (addonForced || !!form.taxi_addon_selected);
  const addonPrice = Number(item?.taxi_addon_price || 0);
  const addonMode = (item?.taxi_addon_price_mode || "flat").toLowerCase();
  // A/B label — deterministic 50/50 assignment per visitor (localStorage
  // survives page reloads so the same guest never sees the label flip).
  // We only pick a variant when the tour has A/B enabled and Variant B
  // has a non-empty label; otherwise Variant A is the default.
  const abEnabled = showTaxiAddon && !!item?.taxi_addon_ab_enabled && !!(item?.taxi_addon_label_b || "").trim();
  const [addonVariant] = useState(() => {
    if (typeof window === "undefined") return "A";
    try {
      let v = localStorage.getItem("rox_addon_ab");
      if (v !== "A" && v !== "B") {
        v = Math.random() < 0.5 ? "A" : "B";
        localStorage.setItem("rox_addon_ab", v);
      }
      return v;
    } catch { return "A"; }
  });
  const addonLabel = abEnabled && addonVariant === "B"
    ? (item?.taxi_addon_label_b || "Round-trip taxi add-on")
    : (item?.taxi_addon_label || "Round-trip taxi add-on");
  const totalPaxForAddon = hasChildPricing ? (numAdults + numKids + numToddlers) : Number(form.passengers || 1);
  const taxiAddonFee = taxiAddonSelected
    ? (addonMode === "per_person" ? addonPrice * Math.max(1, totalPaxForAddon) : addonPrice)
    : 0;

  // ── Popular Add-ons (taxi only). Server re-prices these from the
  // service's own `addons` catalog so this only drives the UI + total.
  const taxiAddonsCatalog = (serviceType === "taxi" || serviceType === "tour") && Array.isArray(item?.addons) ? item.addons : [];
  const selectedAddonIds = Array.isArray(form.selected_addon_ids) ? form.selected_addon_ids : [];
  const addonQty = form.addon_qty || {};
  const blocksOf = (a) => Math.max(1, Math.min(12, Number(addonQty[a.id] || 1)));
  const taxiPaxForAddons = Number(form.passengers || 1);
  const addonLineFee = (a) => {
    const price = Number(a.price || 0);
    const mode = (a.price_mode || "flat").toLowerCase();
    if (mode === "per_person") return price * Math.max(1, taxiPaxForAddons);
    if (mode === "per_block") return price * blocksOf(a);
    return price;
  };
  const taxiExtrasFee = taxiAddonsCatalog
    .filter((a) => selectedAddonIds.includes(a.id))
    .reduce((sum, a) => sum + addonLineFee(a), 0);

  const rentalAirportDropoff = serviceType === "rental" && !!form.rental_airport_dropoff;
  const rentalAirportDropoffFee = rentalAirportDropoff ? RENTAL_AIRPORT_DROPOFF_FEE : 0;

  // ── Taxable subtotal ───────────────────────────────────────────────
  // Everything the guest is actually being charged for, EXCLUDING the
  // refundable deposit and the driver tip (deposit is a hold, tip is a
  // gratuity — neither is VAT-taxable).
  const waitMinutes = serviceType === "taxi" ? Number(form.wait_minutes || 0) : 0;
  const waitFee = Math.max(0, waitMinutes - 5);
  const rawSubtotal = base + luggageFee + carSeatFee + passengerFee + additionalDriverFee + bridgeToll
    + babySeatFee + taxiAddonFee + taxiExtrasFee + rentalAirportDropoffFee + waitFee + (item?.ticket_only ? dockTaxiFee : 0);

  // ── Friend-of-friend referral discount ──────────────────────────────
  // Captured by <ReferralCatcher> in Layout when the guest lands via
  // `/?ref=<code>&from=<name>`. We deduct 10% off the pre-tip subtotal
  // as a "Friend-of-{name}" line item and pass the code + sharer name
  // into the booking payload so admin can see attribution.
  const referral = (() => {
    if (typeof window === "undefined") return null;
    try {
      const raw = localStorage.getItem("rox_referral");
      if (!raw) return null;
      const data = JSON.parse(raw);
      return data?.code ? data : null;
    } catch { return null; }
  })();
  const referralDiscount = referral ? Math.round(rawSubtotal * 0.10 * 100) / 100 : 0;
  const subtotal = Math.max(0, rawSubtotal - referralDiscount);

  // ── Driver gratuity ─────────────────────────────────────────────────
  // Optional tip pre-charged with the booking so the driver takes home
  // 100% (business absorbs no card-fee gap — Stripe processes tip inside
  // the same PaymentIntent). Rentals don't offer tipping (no driver).
  const supportsTip = serviceType !== "rental" && (!item?.ticket_only || dock.on);
  const [tipMode, setTipMode] = useState(() => {
    if (!supportsTip) return 0;
    if (typeof window === "undefined") return 18;
    try {
      const stored = localStorage.getItem("rox_last_tip");
      if (stored === null) return 18; // first-timer default
      if (stored === "custom") return "custom";
      const n = Number(stored);
      if ([0, 15, 18, 20].includes(n)) return n;
    } catch { /* ignore private-mode failures */ }
    return 18;
  });
  const [customTip, setCustomTip] = useState(() => {
    if (typeof window === "undefined") return "";
    try { return localStorage.getItem("rox_last_tip_custom") || ""; }
    catch { return ""; }
  });
  const tipAmount = (() => {
    if (!supportsTip) return 0;
    if (tipMode === "custom") {
      const n = Number(customTip);
      if (!Number.isFinite(n) || n <= 0) return 0;
      return Math.min(1000, Math.max(0, n));
    }
    const pct = Number(tipMode) || 0;
    if (pct <= 0) return 0;
    return subtotal * (pct / 100);
  })();

  // Processing fee for taxi + city tours, VAT for everything else (matches backend fees.py)
  const BAHAMAS_VAT_PCT = Number(siteCfg.vat_pct ?? 10) / 100;
  const PROCESSING_FEE_PCT = Number(siteCfg.processing_fee_pct ?? 5) / 100;
  const processingKind = serviceType === "taxi" || (serviceType === "tour" && (item?.city_tour ?? /city tour/i.test(item?.name || "")));
  const vatApplies = !processingKind;
  const vatAmount = vatApplies ? subtotal * BAHAMAS_VAT_PCT : 0;
  const processingFee = processingKind ? subtotal * PROCESSING_FEE_PCT : 0;

  // Deposit + tip layer on AFTER VAT/processing so they aren't taxed.
  const total = subtotal + vatAmount + processingFee + rentalDeposit + tipAmount;
  const acctDiscount = activeDiscount(authUser);
  const discountPct = acctDiscount ? Number(acctDiscount.pct || 10) : 0;
  const welcomeAmt = acctDiscount ? Math.round(Math.max(0, total - rentalDeposit - tipAmount) * discountPct) / 100 : 0;
  const ONLINE_PCT = siteCfg.online_discount_enabled === false ? 0 : Number(siteCfg.online_discount_pct ?? 5);
  const ONLINE_DISCOUNT_MIN = Number(siteCfg.online_discount_min_usd ?? 40);
  const ONLINE_DISCOUNT = Math.round(Math.max(0, total - rentalDeposit - tipAmount) * ONLINE_PCT) / 100;
  const onlineEligible = ONLINE_DISCOUNT > 0 && (serviceType === "taxi" || serviceType === "tour") && (total - rentalDeposit - tipAmount) >= ONLINE_DISCOUNT_MIN;
  const holidayRaw = holidayCode ? Math.round(Math.max(0, total - rentalDeposit - tipAmount) * holidayCode.pct) / 100 : 0;
  const onlineAmt = onlineEligible && welcomeAmt <= ONLINE_DISCOUNT && holidayRaw < ONLINE_DISCOUNT ? ONLINE_DISCOUNT : 0;
  const holidayAmt = onlineAmt ? 0 : holidayRaw;
  const discountAmt = onlineAmt ? 0 : welcomeAmt;
  const giftAmt = gift ? Math.min(gift.balance, Math.max(0, total - discountAmt - onlineAmt - holidayAmt)) : 0;
  const payTotal = Math.max(0, total - discountAmt - onlineAmt - holidayAmt - giftAmt);
  const savings = discountAmt + onlineAmt + holidayAmt + giftAmt;
  const memberAmt = authUser ? 0 : Math.round(Math.max(0, total - rentalDeposit - tipAmount) * 10) / 100;
  const memberExtra = Math.round((memberAmt - onlineAmt - holidayAmt) * 100) / 100;

  const taxiTooSoon = serviceType === "taxi" && (() => { const m = minutesUntilNassau(form.booking_date); return m !== null && m < 60; })();

  const submit = async () => {
    if (!form.customer_name || !form.customer_email || !form.customer_phone || !form.booking_date) {
      toast.error("Please fill in your name, email, phone and date.");
      return;
    }
    if (taxiTooSoon) {
      toast.error("Pickups less than 1 hour away can't be booked online. Please call or WhatsApp us.");
      return;
    }
    if (!form.passengers || Number(form.passengers) < 1) {
      toast.error("Please enter the number of passengers.");
      return;
    }
    // Saturdays are an off day for every online booking
    if (isClosedDate(form.booking_date, serviceType === "rental" ? Number(form.days) || 1 : 1)) {
      toast.error("We're closed on Saturdays. Please choose another day, or WhatsApp us for special requests.");
      return;
    }
    // Enforce rental 2-day minimum
    if (serviceType === "rental" && Number(form.days || 0) < RENTAL_MIN_DAYS) {
      toast.error(`Car rentals have a ${RENTAL_MIN_DAYS}-day minimum. Please increase the number of days.`);
      return;
    }
    if (rtLegs && !rtQuote?.ok) {
      toast.error(rtQuote?.error || "Please check your round-trip legs.");
      return;
    }
    if (hasStops && !rtLegs && !multiQuote?.ok) {
      toast.error(multiQuote?.error || "Please check your stops.");
      return;
    }
    if (isDistanceRide && !distQuote?.ok) {
      toast.error(distQuote?.error || "Please check your addresses.");
      return;
    }
    if (item?.ticket_only && dock.on && !dockQuote?.ok) {
      toast.error(dockQuote?.error || "Please enter your hotel or pickup location for the taxi.");
      return;
    }
    if (boatSlots.length && !boatSlots.includes(String(form.booking_date).slice(11, 16))) {
      toast.error("Please pick a boat departure time.");
      return;
    }
    if (isResidentTour && tourGuests.some((g) => g.name.trim().length < 2 || (g.resident && !String(g.id_number || "").trim()))) {
      toast.error("Please enter every guest's name, and the ID number for each resident.");
      return;
    }
    setLoading(true);
    try {
      const cfg = await api.get("/site-config").then((r) => r.data).catch(() => siteCfg);
      setSiteCfg(cfg);

      const payload = {
        service_type: serviceType,
        item_id: item.id,
        item_name: item.name,
        price: item.price,
        customer_name: form.customer_name,
        customer_email: form.customer_email,
        customer_phone: normalizePhone(form.customer_phone),
        booking_date: form.booking_date,
        pickup_location: form.pickup_location || null,
        dropoff_location: form.dropoff_location || null,
        stops: hasStops ? stopsList : null,
        passengers: isResidentTour
          ? tourGuests.length
          : hasChildPricing
          ? (numAdults + numKids + numToddlers)
          : (Number(form.passengers) || 1),
        tour_guests: isResidentTour ? tourGuests.map((g) => ({ name: g.name.trim(), resident: !!g.resident, id_number: g.resident ? String(g.id_number || "").trim() : null })) : undefined,
        dock_taxi_pickup: item?.ticket_only && dock.on ? dock.pickup : undefined,
        dock_taxi_round_trip: item?.ticket_only && dock.on ? !!dock.round_trip : undefined,
        adults: hasChildPricing ? numAdults : undefined,
        kids: hasChildPricing ? numKids : undefined,
        toddlers: hasChildPricing ? numToddlers : undefined,
        group_discount: groupDiscountActive ? Number(groupDiscount.toFixed(2)) : 0,
        processing_fee: Number(processingFee.toFixed(2)),
        taxi_addon_selected: !!taxiAddonSelected,
        taxi_addon_variant: abEnabled ? addonVariant : null,
        days: Number(form.days) || 1,
        extra_luggage: Number(form.extra_luggage) || 0,
        return_luggage: isRoundTrip ? returnBags : null,
        car_seats: carSeatCount,
        drinks_stop: airportArrival && !!form.drinks_stop,
        additional_drivers: Number(form.additional_drivers) || 0,
        baby_seats: Number(form.baby_seats) || 0,
        rental_airport_dropoff: !!rentalAirportDropoff,
        notes: form.notes || null,
        payment_method: payMethod,
        round_trip: !!form.round_trip,
        return_time: form.round_trip ? (form.return_time || "") : "",
        return_date: form.round_trip ? (form.return_date || "") : "",
        return_pickup_location: form.round_trip ? (form.return_pickup_location || form.dropoff_location || null) : null,
        return_dropoff_location: form.round_trip ? (form.return_dropoff_location || form.pickup_location || null) : null,
        return_passengers: isRoundTrip ? returnPax : null,
        return_stops: isRoundTrip && returnStops.length ? returnStops : null,
        flight_number: form.flight_number ? form.flight_number.trim().toUpperCase().replace(/\s+/g, "") : null,
        cruise_ship: form.cruise_ship?.trim() || null,
        selected_addon_ids: (serviceType === "taxi" || serviceType === "tour") ? selectedAddonIds : undefined,
        addon_qty: (serviceType === "taxi" || serviceType === "tour") ? addonQty : undefined,
        wait_minutes: waitMinutes || 0,
        requested_driver: serviceType === "taxi" && form.requested_driver ? form.requested_driver.trim() : undefined,
        tip_amount: tipAmount > 0 ? Number(tipAmount.toFixed(2)) : 0,
        referral_code: referral?.code || undefined,
        referred_by_name: referral?.from || undefined,
        referral_discount: referralDiscount > 0 ? Number(referralDiscount.toFixed(2)) : 0,
        promo_code: holidayCode?.code || undefined,
      };
      if (quoteMode) {
        const { data: q } = await api.post("/quotes", { payload });
        toast.success(`Quote ${q.id} is ready — we've emailed you a copy.`);
        onClose?.();
        nav(`/quote/${q.id}`);
        return;
      }
      let { data: b } = await api.post("/bookings", payload);
      if (gift?.code) {
        const { data: g } = await api.post(`/bookings/${b.id}/apply-gift`, { code: gift.code });
        b = g.booking;
        if (g.paid) {
          toast.success("Paid in full with your gift card — booking confirmed!");
          onClose?.();
          nav(`/pay/${b.id}`);
          return;
        }
      }
      setBooking(b);

      // Persist the tip choice so returning guests see the same default
      // next time (first-timers stay on the 18% starter until they change
      // it explicitly). Runs only after a successful booking POST so
      // failed submissions don't stick a bad default.
      if (supportsTip && typeof window !== "undefined") {
        try {
          const persistedMode = tipMode === "custom" ? "custom" : String(Number(tipMode) || 0);
          localStorage.setItem("rox_last_tip", persistedMode);
          if (tipMode === "custom") {
            localStorage.setItem("rox_last_tip_custom", String(customTip || ""));
          } else {
            localStorage.removeItem("rox_last_tip_custom");
          }
        } catch { /* ignore private-mode failures */ }
      }

      // Meta Pixel — visitor completed the booking form. Fires once per
      // successful booking (regardless of payment method chosen next).
      trackLead({
        value: Number(b.total || total || 0),
        currency: "USD",
        contentName: item?.name,
        contentCategory: serviceType,
      });

      if (payMethod === "stripe") {
        trackInitiateCheckout({
          value: Number(b.total || total || 0),
          currency: "USD",
          contentName: item?.name,
        });
        const { data: c } = await api.post("/payments/checkout", {
          booking_id: b.id,
          origin_url: window.location.origin,
        });
        window.location.href = c.checkout_url;
      } else if (payMethod === "paypal_checkout") {
        // Booking is reserved — show the official yellow PayPal button (PayPal pop-up)
        setStep(5);
      } else if (payMethod === "paypal") {
        const paypalUrl = (cfg.paypal_me_url || "https://www.paypal.com/paypalme/roxtaxiservice") + `/${Number(b.total ?? total).toFixed(2)}`;
        setStep(4);
        window.open(paypalUrl, "_blank", "noopener,noreferrer");
      } else {
        setStep(3);
      }
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Booking failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[100] bg-[#0B192C]/70 backdrop-blur-sm flex items-end sm:items-center justify-center p-4" data-testid="booking-modal">
      <div className="w-full max-w-2xl bg-white rounded-3xl shadow-2xl overflow-hidden max-h-[92vh] flex flex-col">
        <div className="relative p-6 sm:p-8 border-b border-[#E2E8F0]">
          <button onClick={onClose} className="absolute top-5 right-5 w-9 h-9 rounded-full hover:bg-[#F1F5F9] flex items-center justify-center" data-testid="booking-modal-close">
            <X className="w-5 h-5 text-[#0B3B5C]" />
          </button>
          <div className="text-xs tracking-[0.3em] uppercase text-[#64748B]">Booking</div>
          <h2 className="serif text-2xl sm:text-3xl text-[#0B3B5C] mt-1">{item.name}</h2>
          <div className="mt-2 mono text-[#E86A3C] font-semibold">{money(item.price)}{serviceType === "rental" ? " / day" : ""}</div>
          {item.age_requirement && (
            <div
              className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-[#0B3B5C]/5 border border-[#0B3B5C]/15 px-3 py-1 text-[11px] font-semibold text-[#0B3B5C]"
              data-testid="booking-item-age-req"
            >
              {item.age_requirement}
            </div>
          )}
          {Array.isArray(item.includes) && item.includes.length > 0 && (
            <div
              className="mt-4 rounded-xl bg-[#FBF7EF] border border-[#D4A94A]/30 p-3"
              data-testid="booking-item-includes"
            >
              <div className="text-[10.5px] tracking-[0.2em] uppercase text-[#0B3B5C] font-black mb-1.5">
                What's included
              </div>
              <ul className="space-y-1 text-[12.5px] text-[#334155] leading-snug">
                {item.includes.map((inc, idx) => (
                  <li key={idx} className="flex items-start gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-[#059669] shrink-0 mt-0.5" />
                    <span>{inc}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>

        <div className="overflow-y-auto p-6 sm:p-8 space-y-5">
          {step === 1 && (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Field label="Full name *" val={form.customer_name} on={setF("customer_name")} testid="booking-name" />
                <Field label="Email *" type="email" val={form.customer_email} on={setF("customer_email")} testid="booking-email" />
                <div>
                  <label className="block text-xs tracking-[0.2em] uppercase text-[#64748B] mb-2">Phone * (pick your country)</label>
                  <PhoneCountryInput value={form.customer_phone} onChange={(v) => setForm((x) => ({ ...x, customer_phone: v }))} testid="booking-phone" />
                  <PhoneHint value={form.customer_phone} testid="booking-phone-hint" />
                </div>
                <div>
                  <label className="block text-xs tracking-[0.2em] uppercase text-[#64748B] mb-2">
                    {serviceType === "rental" ? "Pickup date *" : boatSlots.length ? "Date & boat time *" : "Date & time *"}
                  </label>
                  {boatSlots.length ? (
                    <BoatTimePicker value={form.booking_date} onChange={(v) => setForm({ ...form, booking_date: v })} slots={boatSlots} />
                  ) : (
                  <DateTimePicker
                    value={form.booking_date}
                    onChange={(v) => setForm({ ...form, booking_date: v })}
                    includeTime={serviceType !== "rental"}
                    testid="booking-date"
                    placeholder={serviceType === "rental" ? "Select pickup date" : "Select date & time"}
                  />
                  )}
                  <WeekendSurchargePreview
                    bookingDate={form.booking_date}
                    serviceType={serviceType}
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs tracking-[0.2em] uppercase text-[#64748B] mb-2">
                    {isResidentTour ? "Guest names & rate *" : hasChildPricing ? "Passenger breakdown *" : "Passengers *"}
                  </label>
                  {isResidentTour ? (
                    <>
                    <DolphinGuests guests={tourGuests} setGuests={setTourGuests} item={item} />
                    {item?.ticket_only && <div className="mt-3"><DockTaxiBox dock={dock} setDock={setDock} quote={dockQuote} fee={dockTaxiFee} /></div>}
                    </>
                  ) : hasChildPricing ? (
                    <div
                      className="rounded-2xl border border-[#D4A94A]/30 bg-[#FBF7EF] p-4 space-y-3"
                      data-testid="pax-breakdown-picker"
                    >
                      <div className="text-[11px] text-[#64748B] leading-relaxed">
                        This tour is priced per person. Kids under {childFreeUnder} ride free.
                      </div>
                      <PaxRow
                        label="Adults"
                        sub={`$${singleFare} each`}
                        value={numAdults}
                        min={1}
                        max={20}
                        testid="pax-adults"
                        onChange={(v) => setForm({ ...form, adults: v })}
                      />
                      <PaxRow
                        label={`Kids (${childFreeUnder}-${childAgeMax})`}
                        sub={`$${childPrice} each`}
                        value={numKids}
                        min={0}
                        max={20}
                        testid="pax-kids"
                        onChange={(v) => setForm({ ...form, kids: v })}
                      />
                      <PaxRow
                        label={`Toddlers (under ${childFreeUnder})`}
                        sub="Free"
                        value={numToddlers}
                        min={0}
                        max={10}
                        testid="pax-toddlers"
                        onChange={(v) => setForm({ ...form, toddlers: v })}
                      />
                      <div className="pt-3 border-t border-[#D4A94A]/25 flex items-center justify-between text-sm">
                        <span className="text-[#64748B]">
                          {numAdults + numKids + numToddlers} {(numAdults + numKids + numToddlers) === 1 ? "passenger" : "passengers"} total
                        </span>
                        <span className="mono font-bold text-[#0B3B5C]" data-testid="pax-breakdown-subtotal">
                          {money(perPersonBase)}
                        </span>
                      </div>
                      {groupDiscountActive && (
                        <div
                          className="rounded-xl bg-[#059669]/10 border border-[#059669]/30 px-3 py-2 text-xs flex items-center justify-between"
                          data-testid="group-discount-banner"
                        >
                          <span className="text-[#065f46] font-semibold">
                            🎉 Group discount applied — 10% off for {payingPassengers} paying passengers
                          </span>
                          <span className="mono font-bold text-[#059669]">
                            −{money(groupDiscount)}
                          </span>
                        </div>
                      )}
                      {!groupDiscountActive && payingPassengers >= 4 && (
                        <div className="text-[10.5px] text-[#64748B] leading-relaxed">
                          Book {GROUP_DISCOUNT_MIN_PAX - payingPassengers} more paying passenger{GROUP_DISCOUNT_MIN_PAX - payingPassengers === 1 ? "" : "s"} and save 10% with our group discount.
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="flex items-center gap-2">
                      <button type="button" onClick={() => setForm({ ...form, passengers: Math.max(1, Number(form.passengers) - 1) })} className="w-10 h-10 rounded-full border border-[#E2E8F0] text-lg hover:border-[#0B3B5C] active:scale-95" data-testid="pax-minus">−</button>
                      <input type="number" min={1} max={20} required value={form.passengers} onChange={(e) => setForm({ ...form, passengers: Math.max(1, Math.min(20, parseInt(e.target.value || "1"))) })} className="w-20 text-center rounded-xl border border-[#E2E8F0] py-2.5 text-sm mono" data-testid="booking-passengers" />
                      <button type="button" onClick={() => setForm({ ...form, passengers: Math.min(20, Number(form.passengers) + 1) })} className="w-10 h-10 rounded-full border border-[#E2E8F0] text-lg hover:border-[#0B3B5C] active:scale-95" data-testid="pax-plus">+</button>
                      {serviceType === "taxi" && !isPerPersonTaxi && !rtLegs && !hasStops && Number(form.passengers) > PASSENGER_INCLUDED && (
                        <span className="text-xs text-[#E86A3C] font-semibold" data-testid="pax-fee-note">+ ${passengerFee} · {Number(form.passengers) - PASSENGER_INCLUDED} extra passenger(s) × ${PASSENGER_FEE}{isRoundTrip ? " × 2 legs" : ""}</span>
                      )}
                      {isPerPersonTaxi && (
                        <span
                          className={`text-xs font-semibold ${Number(form.passengers) < PER_PERSON_TAXI_MIN_PAX ? "text-[#E86A3C]" : "text-[#64748B]"}`}
                          data-testid="per-person-min-note"
                        >
                          {Number(form.passengers) < PER_PERSON_TAXI_MIN_PAX
                            ? `2-person minimum — you'll be billed as ${PER_PERSON_TAXI_MIN_PAX} passengers`
                            : `Priced per passenger · billed for ${perPersonBilledPax}`}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </div>
              {extraFields && !item?.ticket_only && extraFields(form, setForm)}

              {/* Request-a-driver checkbox — taxi only. Auto-checked
                  when the guest lands here from /drivers/:slug via the
                  ?driver= deep-link. Free-text so the owner can adjust
                  the roster from admin without a code change. */}
              {serviceType === "taxi" && (
                <label
                  className={`flex items-start gap-3 rounded-2xl border p-4 cursor-pointer transition-all ${
                    form.requested_driver
                      ? "border-[#D4A94A] bg-gradient-to-br from-[#FBF7EF] to-white shadow-[0_6px_18px_rgba(212,169,74,0.15)]"
                      : "border-[#EFE7D5] bg-white hover:border-[#D4A94A]/60"
                  }`}
                  data-testid="taxi-request-driver-row"
                >
                  <input
                    type="checkbox"
                    checked={!!form.requested_driver}
                    onChange={(e) => setForm({
                      ...form,
                      requested_driver: e.target.checked ? (form.requested_driver || "Reagan") : "",
                    })}
                    className="mt-1 w-4 h-4 accent-[#D4A94A] shrink-0"
                    data-testid="taxi-request-driver-checkbox"
                  />
                  <span className="flex-1 min-w-0">
                    <span className="flex items-center gap-2 text-sm font-semibold text-[#0B3B5C]">
                      Request a specific driver
                      {form.requested_driver && (
                        <span className="inline-flex items-center gap-1 text-[9px] uppercase tracking-widest font-black text-white bg-gradient-to-r from-[#D4A94A] to-[#c99738] px-2 py-0.5 rounded-full">
                          {form.requested_driver}
                        </span>
                      )}
                    </span>
                    <span className="block text-[11px] text-[#64748B] mt-1 leading-relaxed">
                      We'll try to match you — if they're not on shift, another Rox-trained driver picks you up.
                    </span>
                    {form.requested_driver && (
                      <input
                        type="text"
                        value={form.requested_driver}
                        onChange={(e) => setForm({ ...form, requested_driver: e.target.value.slice(0, 64) })}
                        onClick={(e) => e.preventDefault() || e.stopPropagation()}
                        placeholder="Driver name (e.g. Reagan)"
                        className="mt-2 w-full rounded-lg border border-[#EFE7D5] bg-white px-3 py-2 text-sm text-[#0B3B5C] outline-none focus:border-[#D4A94A]"
                        data-testid="taxi-request-driver-input"
                      />
                    )}
                  </span>
                </label>
              )}

              {/* Popular Add-ons picker — taxi only, when the service ships
                  an `addons` catalog. Selecting/unselecting recomputes the
                  total live. Server re-prices from the catalog on submit. */}
              {(serviceType === "taxi" || serviceType === "tour") && !item?.ticket_only && taxiAddonsCatalog.length > 0 && (
                <div
                  className="rounded-2xl border border-[#EFE7D5] bg-gradient-to-br from-[#FBF7EF] to-white p-4"
                  data-testid="taxi-popular-addons"
                >
                  <div className="flex items-center justify-between gap-3 mb-3">
                    <div>
                      <div className="text-[10px] tracking-[0.28em] uppercase text-[#D4A94A] font-black flex items-center gap-1.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#D4A94A]" /> Popular add-ons
                      </div>
                      <div className="text-xs text-[#64748B] mt-0.5 leading-relaxed">
                        Bolt on small extras — driver handles the rest.
                      </div>
                    </div>
                    {taxiExtrasFee > 0 && (
                      <span
                        className="mono font-bold text-[#E86A3C] text-sm shrink-0"
                        data-testid="taxi-addons-total"
                      >
                        +${taxiExtrasFee.toFixed(2)}
                      </span>
                    )}
                  </div>
                  <div className="space-y-2">
                    {taxiAddonsCatalog.map((a) => {
                      const picked = selectedAddonIds.includes(a.id);
                      const mode = (a.price_mode || "flat").toLowerCase();
                      const price = Number(a.price || 0);
                      const lineFee = addonLineFee(a);
                      return (
                        <label
                          key={a.id}
                          className={`flex items-start gap-3 rounded-xl border p-3 cursor-pointer transition-all ${
                            picked
                              ? "border-[#D4A94A] bg-white shadow-[0_6px_18px_rgba(212,169,74,0.15)]"
                              : "border-[#EFE7D5] bg-white/70 hover:border-[#D4A94A]/60 hover:bg-white"
                          }`}
                          data-testid={`taxi-addon-row-${a.id}`}
                        >
                          <input
                            type="checkbox"
                            checked={picked}
                            onChange={(e) => {
                              const next = e.target.checked
                                ? [...selectedAddonIds, a.id]
                                : selectedAddonIds.filter((x) => x !== a.id);
                              setForm({ ...form, selected_addon_ids: next });
                            }}
                            className="mt-1 w-4 h-4 accent-[#D4A94A] shrink-0"
                            data-testid={`taxi-addon-checkbox-${a.id}`}
                          />
                          <span className="flex-1 min-w-0">
                            <span className="flex items-center justify-between gap-2 flex-wrap">
                              <span className="text-sm font-semibold text-[#0B3B5C]">{a.label}</span>
                              <span className="mono font-semibold text-[#E86A3C] text-sm shrink-0">
                                +${lineFee.toFixed(2)}
                                {mode === "per_person" && <span className="ml-1 text-[9px] uppercase tracking-widest text-[#94a3b8]">/pax × {Math.max(1, taxiPaxForAddons)}</span>}
                              </span>
                            </span>
                            {a.description && (
                              <span className="block text-[11px] text-[#64748B] mt-0.5 leading-relaxed">
                                {a.description}
                              </span>
                            )}
                            {mode === "per_block" && picked && (
                              <span className="mt-2 inline-flex items-center gap-2" data-testid={`taxi-addon-time-${a.id}`} onClick={(e) => e.preventDefault()}>
                                <button type="button" aria-label="Less time" disabled={blocksOf(a) <= 1}
                                  onClick={() => setForm({ ...form, addon_qty: { ...addonQty, [a.id]: blocksOf(a) - 1 } })}
                                  className="w-7 h-7 rounded-full border border-[#E2E8F0] text-[#0B3B5C] font-bold disabled:opacity-40" data-testid={`taxi-addon-time-minus-${a.id}`}>−</button>
                                <span className="mono text-sm font-semibold text-[#0B3B5C] min-w-[64px] text-center" data-testid={`taxi-addon-time-value-${a.id}`}>{blocksOf(a) * Number(a.block_minutes || 30)} min</span>
                                <button type="button" aria-label="More time" disabled={blocksOf(a) >= 12}
                                  onClick={() => setForm({ ...form, addon_qty: { ...addonQty, [a.id]: blocksOf(a) + 1 } })}
                                  className="rounded-full border border-[#D4A94A] text-[#0B3B5C] text-xs font-semibold px-3 h-7 hover:bg-[#D4A94A]/15 disabled:opacity-40" data-testid={`taxi-addon-time-plus-${a.id}`}>+ 30 min</button>
                              </span>
                            )}
                          </span>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Optional taxi add-on — surfaces on tours only, when master
                  switch + per-tour toggle are both ON. Forced mode auto-adds
                  the fee (checkbox locked/disabled). */}
              {showTaxiAddon && (
                <div className="rounded-xl border border-[#D4A94A]/40 bg-[#FBF7EF] p-4" data-testid="taxi-addon-section">
                  <label className="flex items-start gap-3 cursor-pointer">
                    <input
                      type="checkbox"
                      className="mt-1 accent-[#D4A94A] w-4 h-4"
                      checked={!!taxiAddonSelected}
                      disabled={addonForced}
                      onChange={(e) => setForm({ ...form, taxi_addon_selected: e.target.checked })}
                      data-testid="taxi-addon-checkbox"
                    />
                    <div className="flex-1">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div className="text-sm font-semibold text-[#0B3B5C]" data-testid="taxi-addon-label">
                          {addonLabel}
                          {addonForced && <span className="ml-2 text-[10px] uppercase tracking-widest text-[#D4A94A] font-black">Included</span>}
                          {abEnabled && (
                            <span className="ml-2 text-[9px] uppercase tracking-widest text-[#94a3b8] font-black" data-testid="taxi-addon-variant-badge">
                              · v{addonVariant}
                            </span>
                          )}
                        </div>
                        <span className="mono font-semibold text-[#E86A3C] text-sm" data-testid="taxi-addon-fee">
                          +${taxiAddonFee.toFixed(2)}
                        </span>
                      </div>
                      <div className="text-[11px] text-[#64748B] mt-1 leading-relaxed">
                        {addonMode === "per_person"
                          ? `$${addonPrice.toFixed(2)} × ${totalPaxForAddon} passenger${totalPaxForAddon === 1 ? "" : "s"}`
                          : `Flat ${addonPrice ? `$${addonPrice.toFixed(2)}` : "fee"} added to your booking.`}
                        {addonForced && " · Auto-included with this tour."}
                      </div>
                    </div>
                  </label>
                </div>
              )}

              {taxiTooSoon && <TaxiTooSoonNotice />}

              {isClosedDate(form.booking_date, serviceType === "rental" ? Number(form.days) || 1 : 1) && (
                <div className="rounded-xl border border-[#E86A3C]/30 bg-[#E86A3C]/10 text-[#7a2d10] px-4 py-3 flex items-start gap-2 text-sm" data-testid="closed-saturday-warning">
                  <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0 text-[#E86A3C]" />
                  <div>
                    <div className="font-semibold">We're closed on Saturdays.</div>
                    <div className="text-xs text-[#78716c] mt-0.5">Please pick another day. {serviceType === "rental" ? "Rental drop-offs on Saturday ARE allowed. " : ""}WhatsApp us for special requests.</div>
                    <div>Please pick a different date — this booking cannot be completed on a Saturday.</div>
                  </div>
                </div>
              )}

              {serviceType === "rental" && (
                <div className="rounded-xl border border-[#D4A94A]/30 bg-[#D4A94A]/8 p-4" data-testid="rental-deposit-section" style={{ backgroundColor: "rgba(212,169,74,0.08)" }}>
                  <div className="flex items-start gap-3">
                    <div className="w-9 h-9 rounded-full bg-[#D4A94A]/15 flex items-center justify-center shrink-0">
                      <AlertTriangle className="w-4 h-4 text-[#D4A94A]" />
                    </div>
                    <div className="flex-1">
                      <div className="text-sm font-semibold text-[#0B3B5C]">Refundable security deposit</div>
                      <div className="text-xs text-[#64748B] mt-1 leading-relaxed">
                        A <span className="mono font-semibold text-[#D4A94A]">$150</span> hold is added automatically to every car rental. It's fully refunded after the vehicle is returned undamaged, with a full tank and on time.
                      </div>
                    </div>
                    <div className="mono font-semibold text-[#0B3B5C] text-sm shrink-0" data-testid="rental-deposit-amount">+${RENTAL_DEPOSIT.toFixed(2)}</div>
                  </div>
                </div>
              )}

              {serviceType === "rental" && (
                <div className="rounded-xl border border-[#0B3B5C]/15 bg-white p-4" data-testid="additional-drivers-section">
                  <div className="flex items-start gap-3">
                    <div className="w-9 h-9 rounded-full bg-[#0B3B5C]/10 flex items-center justify-center shrink-0">
                      <svg className="w-4 h-4 text-[#0B3B5C]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div>
                          <div className="text-sm font-semibold text-[#0B3B5C]">Additional drivers</div>
                          <div className="text-xs text-[#64748B] mt-1 leading-relaxed">
                            The primary driver is included. Each additional registered driver is <span className="mono font-semibold text-[#0B3B5C]">${ADDITIONAL_DRIVER_FEE}</span> flat.
                          </div>
                        </div>
                        <div className="inline-flex items-center gap-2" data-testid="additional-drivers-stepper">
                          <button
                            type="button"
                            onClick={() => setForm({ ...form, additional_drivers: Math.max(0, Number(form.additional_drivers || 0) - 1) })}
                            disabled={Number(form.additional_drivers || 0) <= 0}
                            className="w-8 h-8 rounded-full border border-[#E2E8F0] text-[#0B3B5C] text-lg font-bold hover:bg-[#F1F5F9] active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
                            data-testid="additional-drivers-decrement"
                            aria-label="Remove additional driver"
                          >−</button>
                          <span className="mono w-8 text-center text-base font-bold text-[#0B3B5C]" data-testid="additional-drivers-count">{Number(form.additional_drivers || 0)}</span>
                          <button
                            type="button"
                            onClick={() => setForm({ ...form, additional_drivers: Math.min(ADDITIONAL_DRIVER_MAX, Number(form.additional_drivers || 0) + 1) })}
                            disabled={Number(form.additional_drivers || 0) >= ADDITIONAL_DRIVER_MAX}
                            className="w-8 h-8 rounded-full border border-[#E2E8F0] text-[#0B3B5C] text-lg font-bold hover:bg-[#F1F5F9] active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
                            data-testid="additional-drivers-increment"
                            aria-label="Add additional driver"
                          >+</button>
                        </div>
                      </div>
                      {Number(form.additional_drivers || 0) > 0 && (
                        <div className="mt-3 flex items-center justify-between text-xs pt-3 border-t border-[#F1F5F9]" data-testid="additional-drivers-line">
                          <span className="text-[#64748B]">{Number(form.additional_drivers)} additional {Number(form.additional_drivers) === 1 ? "driver" : "drivers"} × ${ADDITIONAL_DRIVER_FEE}</span>
                          <span className="mono font-semibold text-[#0B3B5C]" data-testid="additional-drivers-fee">+${additionalDriverFee.toFixed(2)}</span>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {serviceType === "rental" && (
                <div className="rounded-xl border border-[#E86A3C]/25 bg-white p-4" data-testid="baby-seats-section">
                  <div className="flex items-start gap-3">
                    <div className="w-9 h-9 rounded-full bg-[#E86A3C]/12 flex items-center justify-center shrink-0" aria-hidden>
                      <svg className="w-4 h-4 text-[#E86A3C]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="6" r="3"/><path d="M6 21v-2a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v2"/><path d="M12 12v3"/></svg>
                    </div>
                    <div className="flex-1">
                      <div className="flex items-center justify-between gap-3 flex-wrap">
                        <div>
                          <div className="text-sm font-semibold text-[#0B3B5C]">Baby / child seat</div>
                          <div className="text-xs text-[#64748B] mt-1 leading-relaxed">
                            <span className="mono font-semibold text-[#E86A3C]">${BABY_SEAT_FEE}</span>/seat/day.{" "}
                            <span className="font-semibold text-[#059669]">Free on rentals of {BABY_SEAT_FREE_AFTER_DAYS}+ days.</span>
                          </div>
                        </div>
                        <div className="inline-flex items-center gap-2" data-testid="baby-seats-stepper">
                          <button
                            type="button"
                            onClick={() => setForm({ ...form, baby_seats: Math.max(0, Number(form.baby_seats || 0) - 1) })}
                            disabled={Number(form.baby_seats || 0) <= 0}
                            className="w-8 h-8 rounded-full border border-[#E2E8F0] text-[#0B3B5C] text-lg font-bold hover:bg-[#F1F5F9] active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
                            data-testid="baby-seats-decrement"
                            aria-label="Remove baby seat"
                          >−</button>
                          <span className="mono w-8 text-center text-base font-bold text-[#0B3B5C]" data-testid="baby-seats-count">{Number(form.baby_seats || 0)}</span>
                          <button
                            type="button"
                            onClick={() => setForm({ ...form, baby_seats: Math.min(BABY_SEAT_MAX, Number(form.baby_seats || 0) + 1) })}
                            disabled={Number(form.baby_seats || 0) >= BABY_SEAT_MAX}
                            className="w-8 h-8 rounded-full border border-[#E2E8F0] text-[#0B3B5C] text-lg font-bold hover:bg-[#F1F5F9] active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
                            data-testid="baby-seats-increment"
                            aria-label="Add baby seat"
                          >+</button>
                        </div>
                      </div>
                      {Number(form.baby_seats || 0) > 0 && (
                        <div className="mt-3 flex items-center justify-between text-xs pt-3 border-t border-[#F1F5F9]" data-testid="baby-seats-line">
                          <span className="text-[#64748B]">
                            {Number(form.baby_seats)} × ${BABY_SEAT_FEE} × {Math.max(1, rentalDays)} day{Math.max(1, rentalDays) === 1 ? "" : "s"}
                            {babySeatFree && <span className="ml-1 text-[#059669] font-semibold">(free — 14+ day rental)</span>}
                          </span>
                          <span className={`mono font-semibold ${babySeatFree ? "text-[#059669]" : "text-[#0B3B5C]"}`} data-testid="baby-seats-fee">
                            {babySeatFree ? "FREE" : `+$${babySeatFee.toFixed(2)}`}
                          </span>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {serviceType === "taxi" && (
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4" data-testid="luggage-section">
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <div className="text-sm font-semibold text-[#0B3B5C]">Extra luggage</div>
                      <div className="text-xs text-[#64748B] mt-0.5">First checked bag + 1 carry-on <span className="text-[#D4A94A] font-semibold">free</span>. Additional bags <span className="mono font-semibold text-[#E86A3C]">${LUGGAGE_FEE}</span> each.</div>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setForm({ ...form, extra_luggage: Math.max(0, Number(form.extra_luggage) - 1) })}
                        className="w-9 h-9 rounded-full border border-[#E2E8F0] text-lg hover:border-[#0B3B5C] active:scale-95"
                        data-testid="luggage-minus"
                      >−</button>
                      <input
                        type="number"
                        min={0}
                        max={10}
                        value={form.extra_luggage}
                        onChange={(e) => setForm({ ...form, extra_luggage: Math.max(0, Math.min(10, parseInt(e.target.value || "0"))) })}
                        className="w-14 text-center rounded-lg border border-[#E2E8F0] py-2 text-sm mono"
                        data-testid="luggage-count"
                      />
                      <button
                        type="button"
                        onClick={() => setForm({ ...form, extra_luggage: Math.min(10, Number(form.extra_luggage) + 1) })}
                        className="w-9 h-9 rounded-full border border-[#E2E8F0] text-lg hover:border-[#0B3B5C] active:scale-95"
                        data-testid="luggage-plus"
                      >+</button>
                    </div>
                  </div>
                  {Number(form.extra_luggage) + returnBags > 0 && (
                    <div className="mt-3 text-xs text-[#64748B] flex justify-between border-t border-[#E2E8F0] pt-2" data-testid="luggage-fee-line">
                      <span>{isRoundTrip ? `${Number(form.extra_luggage) || 0} there + ${returnBags} back` : form.extra_luggage} extra bag(s) × ${LUGGAGE_FEE}</span>
                      <span className="mono font-semibold text-[#E86A3C]">+${((Number(form.extra_luggage) + returnBags) * LUGGAGE_FEE).toFixed(2)}</span>
                    </div>
                  )}
                  <div className="mt-3 flex items-center justify-between gap-3 border-t border-[#E2E8F0] pt-3" data-testid="taxi-car-seats">
                    <span className="text-sm text-[#0B3B5C]">Baby car seats <span className="text-xs text-[#64748B]">+${CAR_SEAT_FEE} each</span></span>
                    <span className="flex items-center gap-2">
                      <button type="button" onClick={() => setForm({ ...form, car_seats: Math.max(0, carSeatCount - 1) })} disabled={carSeatCount <= 0}
                        className="w-8 h-8 rounded-full border border-[#E2E8F0] disabled:opacity-40" data-testid="car-seats-minus">−</button>
                      <span className="mono w-5 text-center" data-testid="car-seats-count">{carSeatCount}</span>
                      <button type="button" onClick={() => setForm({ ...form, car_seats: Math.min(4, carSeatCount + 1) })} disabled={carSeatCount >= 4}
                        className="w-8 h-8 rounded-full border border-[#E2E8F0] disabled:opacity-40" data-testid="car-seats-plus">+</button>
                    </span>
                  </div>
                  {airportArrival && <AirportPerksBox checked={!!form.drinks_stop} onChange={(v) => setForm({ ...form, drinks_stop: v })} />}
                  {isDistanceRide && (
                    <div className="mt-2 text-xs border-t border-[#E2E8F0] pt-2" data-testid="distance-fare-info">
                      {distQuote?.ok
                        ? <span className="text-[#0B3B5C]">Distance fare: {distQuote.km} km × ${distQuote.per_km} + ${distQuote.base} base = <b className="mono">${Number(distQuote.fare).toFixed(2)}</b> (up to 2 guests)</span>
                        : <span className="text-[#DC2626] font-semibold">{distQuote?.error || "Calculating…"}</span>}
                    </div>
                  )}
                  {(hasStops || rtLegs) && (
                    <div className="mt-2 text-xs border-t border-[#E2E8F0] pt-2 space-y-1" data-testid="multi-stop-legs">
                      {(rtLegs ? [...(rtQuote?.out?.legs || []).map((l, k) => ({ ...l, num: k + 1 })), ...(rtQuote?.ret?.legs || []).map((l, k) => ({ ...l, back: true, num: k + 1 }))] : (multiQuote?.legs || []).map((l, k) => ({ ...l, num: k + 1 }))).map((lg, n) => (
                        <div key={`${lg.from}-${n}`} className="flex justify-between gap-3" data-testid={`multi-stop-leg-${n}`}>
                          <span className="text-[#64748B]">{lg.back ? "Return" : "Leg"} {lg.num}: {lg.from} → {lg.to} ({lg.back ? returnPax : form.passengers} guests)</span>
                          <span className="mono font-semibold text-[#0B3B5C]">${Number(lg.fare).toFixed(2)}</span>
                        </div>
                      ))}
                      {legsPending
                        ? <div className="text-[#64748B]" data-testid="multi-stop-pending">Calculating your legs…</div>
                        : legsError && <div className="text-[#DC2626] font-semibold" data-testid="multi-stop-error">{legsError}</div>}
                    </div>
                  )}
                  {bridgeToll > 0 && (
                    <div className="mt-2 text-xs text-[#64748B] flex justify-between" data-testid="bridge-toll-line">
                      <span>Paradise Island bridge toll pass</span>
                      <span className="mono font-semibold text-[#E86A3C]">+${bridgeToll.toFixed(2)}</span>
                    </div>
                  )}
                  {passengerFee > 0 && (
                    <div className="mt-2 text-xs text-[#64748B] flex justify-between">
                      <span>Group fee ({form.passengers} passengers{isRoundTrip ? " · both legs" : ""})</span>
                      <span className="mono font-semibold text-[#E86A3C]">+${passengerFee.toFixed(2)}</span>
                    </div>
                  )}
                  {isRoundTrip && (
                    <div className="mt-2 text-xs flex justify-between border-t border-[#E2E8F0] pt-2" data-testid="round-trip-summary-line">
                      <span className="text-[#64748B]">Round trip — {rtLegs ? (rtQuote?.out?.legs?.length || 0) + (rtQuote?.ret?.legs?.length || 0) || 2 : 2} legs (5% off)</span>
                      <span className="mono font-semibold text-[#D4A94A]">−${roundTripDiscount.toFixed(2)}</span>
                    </div>
                  )}
                </div>
              )}

              {/* Group discount + processing fee — shown for every booking so
                  customers see the exact total before they hit "Continue to Payment". */}
              {(groupDiscountActive || processingFee > 0 || vatAmount > 0 || referralDiscount > 0) && (
                <div className="rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4 space-y-2 text-xs" data-testid="fees-summary">
                  {groupDiscountActive && (
                    <div className="flex justify-between" data-testid="group-discount-line">
                      <span className="text-[#065f46] font-semibold">
                        Group discount ({payingPassengers} paying passengers, 10% off)
                      </span>
                      <span className="mono font-bold text-[#059669]">−{money(groupDiscount)}</span>
                    </div>
                  )}
                  {referralDiscount > 0 && (
                    <div className="flex justify-between" data-testid="referral-discount-line">
                      <span className="text-[#065f46] font-semibold">
                        Friend-of-{referral?.from || "friend"} discount (10% off)
                      </span>
                      <span className="mono font-bold text-[#059669]">−{money(referralDiscount)}</span>
                    </div>
                  )}
                  {tipAmount > 0 && (
                    <div className="flex justify-between" data-testid="tip-line">
                      <span className="text-[#0B3B5C] font-semibold">
                        Driver gratuity{tipMode !== "custom" && Number(tipMode) > 0 ? ` (${tipMode}%)` : ""}
                      </span>
                      <span className="mono font-bold text-[#0B3B5C]">+{money(tipAmount)}</span>
                    </div>
                  )}
                  {processingFee > 0 && (
                    <div className="flex justify-between" data-testid="processing-fee-line">
                      <span className="text-[#64748B]">Processing fee ({+(PROCESSING_FEE_PCT * 100).toFixed(2)}%)</span>
                      <span className="mono font-semibold text-[#0B3B5C]">+{money(processingFee)}</span>
                    </div>
                  )}
                  {vatAmount > 0 && (
                    <div className="flex justify-between" data-testid="vat-line">
                      <span className="text-[#64748B]">VAT ({+(BAHAMAS_VAT_PCT * 100).toFixed(2)}%)</span>
                      <span className="mono font-semibold text-[#0B3B5C]">+{money(vatAmount)}</span>
                    </div>
                  )}
                </div>
              )}

              {/* Driver gratuity picker — taxi + tour bookings only.
                  Sits above the notes so guests see it during the review,
                  not tucked away on the payment step. Quick chips + custom $. */}
              {supportsTip && (
                <div
                  className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3"
                  data-testid="tip-picker"
                >
                  <div className="flex items-center gap-2">
                    <HandCoins className="w-4 h-4 text-[#D4A94A]" />
                    <div className="flex-1">
                      <div className="text-xs tracking-[0.2em] uppercase text-[#0B3B5C] font-bold">
                        Add a tip for your driver
                      </div>
                      <div className="text-[11px] text-[#64748B] mt-0.5">
                        100% passed to your driver — pre-charged with the booking so they don't need to ask.
                      </div>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {[
                      { label: "No tip", value: 0, testid: "tip-none" },
                      { label: "15%", value: 15, testid: "tip-15" },
                      { label: "18%", value: 18, testid: "tip-18" },
                      { label: "20%", value: 20, testid: "tip-20" },
                      { label: "Custom", value: "custom", testid: "tip-custom" },
                    ].map((chip) => {
                      const active = tipMode === chip.value;
                      return (
                        <button
                          key={String(chip.value)}
                          type="button"
                          data-testid={chip.testid}
                          onClick={() => {
                            setTipMode(chip.value);
                            if (chip.value !== "custom") setCustomTip("");
                          }}
                          className={`rounded-full border px-4 py-1.5 text-xs font-bold transition-colors ${
                            active
                              ? "bg-[#0B3B5C] border-[#0B3B5C] text-white shadow-[0_4px_10px_rgba(11,59,92,0.25)]"
                              : "bg-white border-[#E2E8F0] text-[#0B3B5C] hover:border-[#D4A94A]"
                          }`}
                        >
                          {chip.label}
                          {typeof chip.value === "number" && chip.value > 0 && subtotal > 0 && (
                            <span className={`ml-1.5 text-[10px] ${active ? "text-white/70" : "text-[#94a3b8]"}`}>
                              ${((subtotal * chip.value) / 100).toFixed(0)}
                            </span>
                          )}
                        </button>
                      );
                    })}
                  </div>
                  {tipMode === "custom" && (
                    <div className="flex items-center gap-2">
                      <span className="mono text-lg text-[#64748B]">$</span>
                      <input
                        type="number"
                        min="0"
                        max="1000"
                        step="1"
                        inputMode="decimal"
                        value={customTip}
                        onChange={(e) => setCustomTip(e.target.value)}
                        placeholder="Enter tip amount"
                        data-testid="tip-custom-input"
                        className="w-full rounded-xl border border-[#E2E8F0] bg-white px-4 py-2.5 text-sm mono focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20"
                      />
                    </div>
                  )}
                </div>
              )}

              {serviceType === "taxi" && (
                <div className="rounded-xl border border-[#E2E8F0] p-4" data-testid="taxi-wait-time">
                  <div className="text-xs tracking-[0.2em] uppercase text-[#64748B] mb-1">Driver wait time (optional)</div>
                  <div className="text-[11px] text-[#64748B] mb-3">Need the driver to wait at your stop? First 5 minutes are free, then $1 per minute.</div>
                  <div className="flex flex-wrap gap-2">
                    {[0, 15, 30, 45, 60, 90].map((m) => (
                      <button key={m} type="button" onClick={() => setForm({ ...form, wait_minutes: m })} data-testid={`taxi-wait-${m}`}
                        className={`rounded-full px-3.5 py-1.5 text-xs font-semibold border transition-colors ${Number(form.wait_minutes || 0) === m ? "bg-[#0B3B5C] text-white border-[#0B3B5C]" : "border-[#E2E8F0] text-[#0B3B5C] hover:border-[#D4A94A]"}`}>
                        {m === 0 ? "No wait" : `${m} min · $${m - 5}`}
                      </button>
                    ))}
                  </div>
                  {waitFee > 0 && <div className="text-[11px] text-[#0B3B5C] mt-2" data-testid="taxi-wait-fee">Wait {waitMinutes} min: 5 free + {waitMinutes - 5} × $1 = <b>${waitFee.toFixed(2)}</b></div>}
                </div>
              )}

              <div>
                <label className="block text-xs tracking-[0.2em] uppercase text-[#64748B] mb-2">Cruise ship (optional)</label>
                <input
                  value={form.cruise_ship}
                  onChange={setF("cruise_ship")}
                  maxLength={60}
                  className="w-full rounded-xl border border-[#E2E8F0] bg-white px-4 py-3 text-sm focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20"
                  placeholder="e.g. Wonder of the Seas"
                  data-testid="booking-cruise-ship"
                />
                <CruiseShipPicker bookingDate={form.booking_date} value={form.cruise_ship} onPick={(n) => setForm((f) => ({ ...f, cruise_ship: n }))} />
              </div>

              <div>
                <label className="block text-xs tracking-[0.2em] uppercase text-[#64748B] mb-2">Notes (optional)</label>
                <textarea
                  value={form.notes}
                  onChange={setF("notes")}
                  rows={2}
                  className="w-full rounded-xl border border-[#E2E8F0] bg-white px-4 py-3 text-sm focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20"
                  placeholder="Flight number, hotel, special requests…"
                  data-testid="booking-notes"
                />
              </div>

              {!onlineAmt && <DiscountBadge variant="checkout" />}
              {!authUser && <MemberUpsell extra={memberExtra} memberAmt={memberAmt} />}
              {(serviceType === "taxi" || serviceType === "tour") && ONLINE_PCT > 0 && !onlineAmt && !discountAmt && !holidayAmt && (
                <div className="text-[11px] text-[#64748B]" data-testid="online-discount-hint">Bookings of ${ONLINE_DISCOUNT_MIN}+ save {ONLINE_PCT}% when booked online.</div>
              )}

              {((isHolidayActive(siteCfg) && siteCfg.holiday_promo_code) || (siteCfg.warm_lead_promo_enabled && siteCfg.warm_lead_promo_code)) && (
                <HolidayCodeBox applied={holidayCode} amount={holidayAmt} onChange={setHolidayCode} />
              )}
              <GiftCodeBox applied={gift ? { code: gift.code, amount: giftAmt } : null} onChange={setGift} />

              <div className="pt-4 border-t border-[#E2E8F0] flex items-center justify-between">
                <div>
                  <div className="text-xs text-[#64748B]">{savings > 0 ? "You pay" : "Total"}</div>
                  {savings > 0 && <div className="mono text-xs text-[#94a3b8] line-through" data-testid="booking-total-original">{money(total)}</div>}
                  <div className="serif text-2xl text-[#0B3B5C]" data-testid="booking-total">{legsBlocked ? "—" : money(payTotal)}</div>
                  {legsBlocked && <div className="text-[11px] text-[#DC2626]" data-testid="booking-total-hint">{legsError || "Calculating…"}</div>}
                  {onlineAmt > 0 && (
                    <div className="text-[11px] text-[#059669] font-semibold mt-0.5" data-testid="booking-online-discount">Booked online: −{money(onlineAmt)}</div>
                  )}
                  {holidayAmt > 0 && (
                    <div className="text-[11px] text-[#059669] font-semibold mt-0.5" data-testid="booking-holiday-discount">Promo code {holidayCode.code}: −{money(holidayAmt)}</div>
                  )}
                  {discountAmt > 0 && (
                    <div className="text-[11px] text-[#059669] font-semibold mt-0.5" data-testid="booking-savings-discount">{discountPct}% off: −{money(discountAmt)}</div>
                  )}
                  {giftAmt > 0 && (
                    <div className="text-[11px] text-[#059669] font-semibold mt-0.5" data-testid="booking-total-after-gift">Gift card: −{money(giftAmt)}</div>
                  )}
                  {savings > 0 && (
                    <div className="text-[11px] text-[#065F46] mt-0.5" data-testid="booking-savings-total">You save {money(savings)}</div>
                  )}
                  {serviceType === "rental" && (
                    <div className="text-[11px] text-[#64748B] mt-0.5" data-testid="booking-total-deposit-note">Includes ${RENTAL_DEPOSIT} refundable deposit</div>
                  )}
                </div>
                <button
                  onClick={() => {
                    if (quoteMode) { submit(); return; }
                    setStep(2);
                    // Checkout abandonment capture — fire-and-forget POST to
                    // the backend so the nudge cron has a quote to resurrect
                    // if the guest closes the tab before submitting.
                    try {
                      api.post("/checkout/intent", {
                        service_type: serviceType,
                        item_id: item?.id || item?.item_id || "",
                        item_name: item?.name || item?.item_name || "Rox booking",
                        customer_email: form.customer_email,
                        customer_name: form.customer_name,
                        customer_phone: normalizePhone(form.customer_phone),
                        booking_date: form.booking_date || null,
                        pax: Number(form.passengers || form.adults || 0) || null,
                        total: Number(total || 0),
                        quote: { total, item, serviceType, form },
                      }).catch(() => {});
                    } catch (_) { /* non-blocking */ }
                  }}
                  className="btn-shine rounded-full bg-[#0B3B5C] text-white px-6 py-3 text-sm font-semibold hover:bg-[#132a4a] active:scale-95"
                  data-testid="booking-continue-payment-btn"
                >
                  {quoteMode ? (loading ? "Preparing quote…" : "Get my quote") : "Continue to Payment"}
                </button>
              </div>
            </>
          )}

          {step === 2 && (
            <>
              {/* Trust signal strip — one glance tells the guest their
                  card details are encrypted and never touch our server.
                  Mobile: subtitle wraps under the icon instead of truncating. */}
              <div
                className="flex items-center gap-2.5 sm:gap-3 rounded-xl bg-gradient-to-r from-[#F0FDF4] to-[#ECFEFF] border border-emerald-200 px-3 sm:px-4 py-2.5"
                data-testid="checkout-trust-strip"
              >
                <div className="w-8 h-8 rounded-full bg-emerald-500 text-white flex items-center justify-center shrink-0">
                  <Lock className="w-4 h-4" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="text-[13px] font-semibold text-[#064E3B]">Secure checkout — 256-bit SSL</div>
                  <div className="text-[11px] text-[#047857] leading-snug">Card details are tokenised by Stripe. We never see or store your card number.</div>
                </div>
              </div>

              <div className="mt-5 flex items-baseline justify-between gap-3">
                <h3 className="serif text-lg sm:text-xl text-[#0B3B5C]">Choose how to pay</h3>
                <span className="text-[10px] tracking-[0.2em] uppercase text-[#64748B] font-bold whitespace-nowrap">Step 2 of 2</span>
              </div>

              <div className="grid gap-3 mt-3 pb-32 sm:pb-0">
                <PayCard
                  active={payMethod === "stripe"}
                  onClick={() => setPayMethod("stripe")}
                  icon={<CreditCard className="w-5 h-5" />}
                  title="Credit or Debit Card"
                  desc="Visa, Mastercard, Amex, Discover · Apple Pay & Google Pay at checkout"
                  badges={<PaymentBrandRow />}
                  right={<span className="rounded-full bg-[#D4A94A]/15 text-[#8a6a1a] px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider">Recommended</span>}
                  testid="pay-method-stripe"
                />
                {paypalCfg.configured && (
                  <PayCard
                    active={payMethod === "paypal_checkout"}
                    onClick={() => setPayMethod("paypal_checkout")}
                    icon={<PayPalGlyph />}
                    title="PayPal"
                    desc="Official PayPal button — pay with your PayPal account, Pay Later or a card. Opens in a secure PayPal window."
                    testid="pay-method-paypal-checkout"
                  />
                )}
                <PayCard
                  active={payMethod === "zelle"}
                  onClick={() => setPayMethod("zelle")}
                  icon={<HandCoins className="w-5 h-5" />}
                  title="Zelle"
                  desc="Reserve now, send via Zelle, confirm within minutes. No processing fee."
                  testid="pay-method-zelle"
                />
              </div>

              {/* Order summary bar.
                    Mobile (<sm): sticks to the bottom of the viewport over the
                    modal content with a safe-area inset, so the "Pay" button
                    is always thumb-reachable without scrolling.
                    Desktop:     flows inline under the method cards. */}
              <div
                className="
                  mt-6 rounded-2xl bg-gradient-to-br from-[#0B3B5C] to-[#132a4a] text-white
                  p-4 sm:p-5
                  fixed sm:static inset-x-3 bottom-3 sm:inset-auto sm:bottom-auto
                  shadow-[0_12px_30px_-10px_rgba(0,0,0,.5)] sm:shadow-none
                  z-10
                "
                style={{ paddingBottom: "max(1rem, env(safe-area-inset-bottom))" }}
                data-testid="checkout-order-summary"
              >
                <div className="flex items-center sm:items-start justify-between gap-3 sm:gap-4">
                  <div className="min-w-0">
                    <div className="text-[9px] sm:text-[10px] tracking-[0.22em] sm:tracking-[0.24em] uppercase text-[#D4A94A] font-bold">Order total</div>
                    <div className="serif text-2xl sm:text-3xl mt-0.5 sm:mt-1 leading-none" data-testid="checkout-grand-total">{money(Math.max(0, total - onlineAmt - discountAmt))}</div>
                    {onlineAmt > 0 && <div className="text-[10px] sm:text-[11px] text-[#6EE7B7] font-semibold mt-0.5" data-testid="checkout-online-discount">{money(onlineAmt)} online discount applied</div>}
                    <div className="hidden sm:block text-[11px] text-white/60 mt-0.5">{vatApplies ? `Includes ${+(BAHAMAS_VAT_PCT * 100).toFixed(2)}% VAT` : `Includes ${+(PROCESSING_FEE_PCT * 100).toFixed(2)}% processing fee · no VAT`} · all fees final</div>
                    <div className="sm:hidden text-[10px] text-white/60 mt-0.5">{vatApplies ? "VAT included" : "Processing fee included · no VAT"}</div>
                  </div>
                  <button
                    onClick={submit}
                    disabled={loading}
                    className="btn-shine shrink-0 rounded-full bg-[#E86A3C] text-white px-4 sm:px-6 py-2.5 sm:py-3 text-xs sm:text-sm font-bold hover:bg-[#d55a30] active:scale-95 disabled:opacity-60 inline-flex items-center gap-1.5 sm:gap-2 whitespace-nowrap"
                    data-testid="booking-submit-payment-btn"
                  >
                    {loading ? (
                      <>
                        <span className="w-3.5 h-3.5 rounded-full border-2 border-white/40 border-t-white animate-spin" />
                        <span className="hidden sm:inline">Processing…</span>
                        <span className="sm:hidden">…</span>
                      </>
                    ) : (
                      <>
                        <Lock className="w-3.5 h-3.5" />
                        <span className="hidden sm:inline">
                          {payMethod === "stripe" ? "Pay securely"
                            : payMethod === "paypal_checkout" ? "Continue to PayPal"
                            : payMethod === "paypal" ? "Reserve & pay via PayPal"
                            : "Reserve & see Zelle details"}
                        </span>
                        <span className="sm:hidden">
                          {payMethod === "stripe" ? "Pay now"
                            : payMethod === "paypal_checkout" ? "PayPal"
                            : payMethod === "paypal" ? "Reserve"
                            : "Reserve"}
                        </span>
                      </>
                    )}
                  </button>
                </div>
                <div className="mt-3 sm:mt-4 pt-3 sm:pt-4 border-t border-white/10 flex items-center justify-between text-[10px] sm:text-[11px] text-white/70">
                  <button
                    onClick={() => setStep(1)}
                    className="hover:text-white transition flex items-center gap-1"
                    data-testid="booking-back-btn"
                  >
                    ← Edit details
                  </button>
                  <div className="flex items-center gap-2 sm:gap-3">
                    <span className="inline-flex items-center gap-1"><Lock className="w-3 h-3" /> SSL</span>
                    <span className="hidden sm:inline">·</span>
                    <span className="hidden sm:inline">Powered by Stripe</span>
                    <span className="sm:hidden">Stripe</span>
                  </div>
                </div>
              </div>
            </>
          )}

          {step === 3 && booking && (
            <div data-testid="zelle-instructions">
              <div className="flex items-center gap-2 text-[#D4A94A]">
                <CheckCircle2 className="w-6 h-6" />
                <span className="font-semibold">Booking reserved!</span>
              </div>
              <p className="text-sm text-[#64748B] mt-2">Your confirmation code:</p>
              <div className="mt-2 flex items-center gap-2">
                <code className="mono text-2xl bg-[#F1F5F9] px-4 py-2 rounded-lg text-[#0B3B5C]" data-testid="zelle-booking-code">{booking.id}</code>
                <button
                  onClick={() => { navigator.clipboard.writeText(booking.id); toast.success("Copied"); }}
                  className="p-2 rounded-lg hover:bg-[#F1F5F9]"
                  data-testid="zelle-copy-code"
                >
                  <Copy className="w-4 h-4" />
                </button>
              </div>

              <BoardingQrCard bookingId={booking.id} data-testid="zelle-boarding-qr" />

              <div className="mt-6 rounded-2xl border border-[#E2E8F0] p-5">
                <h4 className="serif text-lg text-[#0B3B5C]">Send Zelle payment to:</h4>
                <ul className="mt-3 space-y-2 text-sm">
                  <li><span className="text-[#64748B]">Email:</span> <span className="mono text-[#0B3B5C]" data-testid="zelle-email">{siteCfg.zelle_email}</span></li>
                  <li><span className="text-[#64748B]">Phone:</span> <span className="mono text-[#0B3B5C]" data-testid="zelle-phone">{siteCfg.zelle_phone}</span></li>
                  <li><span className="text-[#64748B]">Amount:</span> <span className="mono text-[#E86A3C] font-semibold">{money(booking.total ?? total)}</span></li>
                  <li><span className="text-[#64748B]">Memo:</span> <span className="mono text-[#0B3B5C]">Booking {booking.id}</span></li>
                </ul>
                <p className="text-xs text-[#64748B] mt-4 leading-relaxed">
                  Include your booking code in the Zelle memo so we can match your payment. Once received, we'll
                  update your booking status. You can track progress on the Track page anytime.
                </p>
                <p className="text-xs text-[#94a3b8] mt-3 leading-relaxed border-t border-[#E2E8F0] pt-3">
                  <strong>Cancellation policy:</strong> Plans change? Cancel 24+ hours before pickup and your payment becomes Rox travel credit, valid 12 months (processing fee excluded). Late cancellations (under 24 hours) and no-shows can't be credited. Free date changes up to 2 hours before. By paying you agree to our <a href="/refund-policy" target="_blank" rel="noreferrer" className="underline">cancellation &amp; refund policy</a>.
                </p>
              </div>

              <div className="mt-6 flex gap-3 justify-end flex-wrap">
                <a
                  href={`${process.env.REACT_APP_BACKEND_URL}/api/bookings/${booking.id}/calendar.ics`}
                  target="_blank" rel="noreferrer"
                  data-testid="zelle-add-to-calendar"
                  className="inline-flex items-center gap-2 rounded-full border-2 border-[#D4A94A] bg-white text-[#0B3B5C] px-5 py-2.5 text-sm font-semibold hover:bg-[#FBF7EF]"
                >
                  📅 Add to Wallet / Calendar
                </a>
                <button onClick={onClose} className="rounded-full border border-[#E2E8F0] px-5 py-2.5 text-sm" data-testid="zelle-close-btn">Close</button>
                <button
                  onClick={() => nav(`/track?id=${booking.id}`)}
                  className="btn-shine rounded-full bg-[#0B3B5C] text-white px-6 py-2.5 text-sm font-semibold"
                  data-testid="zelle-track-btn"
                >
                  Track Booking
                </button>
              </div>
            </div>
          )}

          {step === 4 && booking && (
            <div data-testid="paypal-instructions">
              <div className="flex items-center gap-2 text-[#003087]">
                <CheckCircle2 className="w-6 h-6" />
                <span className="font-semibold">Booking reserved — complete payment on PayPal.</span>
              </div>
              <p className="text-sm text-[#64748B] mt-2">Your confirmation code:</p>
              <div className="mt-2 flex items-center gap-2">
                <code className="mono text-2xl bg-[#F1F5F9] px-4 py-2 rounded-lg text-[#0B3B5C]" data-testid="paypal-booking-code">{booking.id}</code>
                <button onClick={() => { navigator.clipboard.writeText(booking.id); toast.success("Copied"); }} className="p-2 rounded-lg hover:bg-[#F1F5F9]" data-testid="paypal-copy-code"><Copy className="w-4 h-4" /></button>
              </div>

              <BoardingQrCard bookingId={booking.id} data-testid="paypal-boarding-qr" />

              <div className="mt-6 rounded-2xl border border-[#E2E8F0] p-5">
                <h4 className="serif text-lg text-[#0B3B5C]">Pay via PayPal directly</h4>
                <p className="text-sm text-[#64748B] mt-2">A PayPal window opened in a new tab. If it didn't:</p>
                <a
                  href={(siteCfg.paypal_me_url || "https://www.paypal.com/paypalme/roxtaxiservice") + `/${Number(booking.total ?? total).toFixed(2)}`}
                  target="_blank" rel="noreferrer"
                  data-testid="paypal-open-link"
                  className="mt-3 inline-flex items-center gap-2 rounded-full bg-[#003087] text-white px-5 py-3 text-sm font-semibold hover:bg-[#00266b]"
                >
                  Open PayPal — {money(booking.total ?? total)}
                </a>
                <p className="text-xs text-[#64748B] mt-4 leading-relaxed">
                  Add "Booking {booking.id}" in the PayPal note. We'll confirm the moment your payment lands.
                </p>
                <p className="text-xs text-[#94a3b8] mt-3 leading-relaxed border-t border-[#E2E8F0] pt-3">
                  <strong>Cancellation policy:</strong> Plans change? Cancel 24+ hours before pickup and your payment becomes Rox travel credit, valid 12 months (processing fee excluded). Late cancellations (under 24 hours) and no-shows can't be credited. Free date changes up to 2 hours before. By paying you agree to our <a href="/refund-policy" target="_blank" rel="noreferrer" className="underline">cancellation &amp; refund policy</a>.
                </p>
              </div>
              <div className="mt-6 flex gap-3 justify-end">
                <button onClick={onClose} className="rounded-full border border-[#E2E8F0] px-5 py-2.5 text-sm" data-testid="paypal-close-btn">Close</button>
                <button onClick={() => nav(`/track?id=${booking.id}`)} className="btn-shine rounded-full bg-[#0B3B5C] text-white px-6 py-2.5 text-sm font-semibold" data-testid="paypal-track-btn">Track Booking</button>
              </div>
            </div>
          )}
          {step === 5 && booking && (
            <div data-testid="paypal-checkout-step">
              <div className="flex items-center gap-2 text-[#003087]">
                <CheckCircle2 className="w-6 h-6" />
                <span className="font-semibold">Booking reserved — complete payment with PayPal.</span>
              </div>
              <p className="text-sm text-[#64748B] mt-2">
                Confirmation code <code className="mono bg-[#F1F5F9] px-2 py-0.5 rounded text-[#0B3B5C]" data-testid="paypal-checkout-code">{booking.id}</code>
                {" · "}
                <span className="mono text-[#E86A3C] font-semibold">{money(booking.total ?? total)}</span>
              </p>

              <div className="mt-6 rounded-2xl border border-[#E2E8F0] p-5 bg-[#FBF7EF]/60" data-testid="paypal-buttons-wrapper">
                {paypalCfg.client_id ? (
                  <PayPalScriptProvider
                    options={{
                      clientId: paypalCfg.client_id,
                      currency: "USD",
                      intent: "capture",
                      components: "buttons",
                    }}
                  >
                    <PayPalButtons
                      style={{ layout: "vertical", shape: "pill", color: "gold", label: "paypal", height: 48 }}
                      createOrder={async () => {
                        const { data } = await api.post("/paypal/create-order", { booking_id: booking.id });
                        return data.order_id;
                      }}
                      onApprove={async (data) => {
                        try {
                          const { data: res } = await api.post(`/paypal/capture-order/${data.orderID}`);
                          if (res?.payment_status === "paid") {
                            // Meta Pixel — actual paid conversion (PayPal path)
                            trackPurchase({
                              value: Number(booking.total || total || 0),
                              currency: "USD",
                              contentName: item?.name,
                              contentCategory: serviceType,
                              orderId: data.orderID,
                            });
                            toast.success("Payment received! Your booking is confirmed.");
                            nav(`/payment/success?booking_id=${booking.id}&provider=paypal`);
                          } else {
                            toast.error("Payment could not be verified. Please contact us.");
                          }
                        } catch (err) {
                          toast.error(err?.response?.data?.detail || "PayPal capture failed.");
                        }
                      }}
                      onError={(err) => {
                        console.error("PayPal error:", err);
                        toast.error("PayPal error — please try another payment method.");
                      }}
                      onCancel={() => {
                        toast.info("PayPal payment cancelled. Your booking is still reserved.");
                      }}
                    />
                  </PayPalScriptProvider>
                ) : (
                  <div className="text-sm text-[#64748B]">PayPal is not configured. Please choose another payment method.</div>
                )}
                {paypalCfg.mode === "sandbox" && paypalCfg.show_sandbox_note && (
                  <div className="mt-3 text-[11px] text-[#94a3b8] leading-relaxed" data-testid="paypal-sandbox-note">
                    Sandbox mode — use a PayPal sandbox buyer account (e.g. sb-*@personal.example.com).
                    Real cards will not be charged.
                  </div>
                )}
                <p className="text-xs text-[#94a3b8] mt-4 leading-relaxed border-t border-[#E2E8F0] pt-3">
                  <strong>Cancellation policy:</strong> Plans change? Cancel 24+ hours before pickup and your payment becomes Rox travel credit, valid 12 months (processing fee excluded). Late cancellations (under 24 hours) and no-shows can't be credited. Free date changes up to 2 hours before. By paying you agree to our <a href="/refund-policy" target="_blank" rel="noreferrer" className="underline">cancellation &amp; refund policy</a>.
                </p>
              </div>

              <div className="mt-6 flex gap-3 justify-end">
                <button
                  onClick={() => setStep(2)}
                  className="rounded-full border border-[#E2E8F0] px-5 py-2.5 text-sm hover:border-[#0B3B5C]"
                  data-testid="paypal-checkout-change-method"
                >
                  ← Change payment method
                </button>
                <button
                  onClick={onClose}
                  className="rounded-full border border-[#E2E8F0] px-5 py-2.5 text-sm"
                  data-testid="paypal-checkout-close"
                >
                  Close
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function PayPalGlyph() {
  return (
    <svg viewBox="0 0 24 24" className="w-5 h-5" aria-hidden="true">
      <path fill="#003087" d="M7.076 21.337H4.5l2.4-14.674h4.276c2.16 0 3.66.44 4.5 1.32.84.88.98 2.06.42 3.54-.14.36-.32.7-.54 1.02-.22.32-.48.62-.78.9a5 5 0 0 1-1.72.94c-.7.24-1.5.36-2.4.36H8.176l-1.1 6.594z" />
      <path fill="#0070E0" d="M18.9 8.72c-.2 1.24-.68 2.28-1.44 3.12-.76.84-1.72 1.48-2.88 1.92-1.16.44-2.52.66-4.08.66h-.9l-.98 6.02c-.04.24-.24.42-.5.42h-2.14a.4.4 0 0 1-.4-.48l.36-2.24 1.1-6.594h2.482c.9 0 1.7-.12 2.4-.36a5 5 0 0 0 1.72-.94c.3-.28.56-.58.78-.9.22-.32.4-.66.54-1.02.56-1.48.42-2.66-.42-3.54.12.12.24.24.36.36.98.98 1.28 2.36.82 4.16z" />
      <path fill="#003087" d="M15.196 6.663c-.14-.06-.28-.12-.44-.16-.16-.06-.32-.1-.5-.14-.62-.14-1.3-.2-2.04-.2H8.6a.5.5 0 0 0-.5.42l-1.98 12.234-.06.34a.5.5 0 0 0 .5.6h2.646l.66-4.184-.02.14.06-.34a.5.5 0 0 1 .5-.42h1.16c2.4 0 4.28-.98 4.82-3.8v-.02c.02-.08.04-.16.04-.24.16-1-.02-1.68-.56-2.28-.16-.16-.36-.32-.58-.44z" />
    </svg>
  );
}

/**
 * BoardingQrCard — rendered on every post-booking confirmation screen so the
 * guest can save/scan their QR + boarding pass link without hunting through
 * the confirmation email. Uses the backend-rendered QR PNG so it works even
 * if JS fails to load for some reason.
 */
function BoardingQrCard({ bookingId }) {
  const src = `${BACKEND_URL}/api/bookings/${bookingId}/qr.png`;
  return (
    <div
      className="mt-6 rounded-2xl bg-[#0B3B5C] text-white p-5 flex items-center gap-4"
      data-testid="booking-qr-card"
    >
      <div className="shrink-0 bg-white rounded-xl p-2.5">
        <img src={src} alt="Scan at pickup" className="allow-save w-32 h-32 bg-white rounded-lg [image-rendering:pixelated]" data-testid="booking-qr-image" />
      </div>
      <div className="flex-1 min-w-0">
        <div className="text-[10px] tracking-[0.28em] uppercase text-[#D4A94A] font-black">Rox boarding pass</div>
        <div className="serif text-lg mt-1">Show this QR to your driver at pickup</div>
        <p className="text-xs text-white/70 mt-1 leading-relaxed">
          Driver scans the code and you're on your way — no fumbling for the booking ID.
        </p>
        <a
          href={`/booking/${bookingId}/pass`}
          target="_blank"
          rel="noreferrer"
          className="inline-block mt-2 text-xs font-black uppercase tracking-wider text-[#D4A94A] hover:underline"
          data-testid="booking-qr-fullscreen-link"
        >
          Open full boarding pass →
        </a>
      </div>
    </div>
  );
}

export function Field({ label, val, on, type = "text", testid }) {
  return (
    <div>
      <label className="block text-xs tracking-[0.2em] uppercase text-[#64748B] mb-2">{label}</label>
      <input
        type={type}
        value={val}
        onChange={on}
        data-testid={testid}
        className="w-full rounded-xl border border-[#E2E8F0] bg-white px-4 py-3 text-sm focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20"
      />
    </div>
  );
}

/**
 * PaxRow — single-line +/- picker for a passenger tier (adults, kids, toddlers).
 * Used inside the "Passenger breakdown" panel that appears when the catalog
 * item has per-person pricing (child_price > 0).
 */
function PaxRow({ label, sub, value, min = 0, max = 20, onChange, testid }) {
  const clamp = (v) => Math.max(min, Math.min(max, v));
  return (
    <div className="flex items-center justify-between gap-3">
      <div className="flex-1 min-w-0">
        <div className="text-sm font-semibold text-[#0B3B5C]">{label}</div>
        {sub && <div className="text-[11px] text-[#64748B]">{sub}</div>}
      </div>
      <div className="flex items-center gap-1.5 shrink-0">
        <button
          type="button"
          onClick={() => onChange(clamp(Number(value) - 1))}
          className="w-8 h-8 rounded-full border border-[#E2E8F0] text-base hover:border-[#0B3B5C] active:scale-95 disabled:opacity-40"
          disabled={Number(value) <= min}
          data-testid={`${testid}-minus`}
          aria-label={`Decrease ${label}`}
        >−</button>
        <input
          type="number"
          min={min}
          max={max}
          value={Number(value)}
          onChange={(e) => onChange(clamp(parseInt(e.target.value || String(min))))}
          className="w-14 text-center rounded-lg border border-[#E2E8F0] py-1.5 text-sm mono"
          data-testid={`${testid}-input`}
        />
        <button
          type="button"
          onClick={() => onChange(clamp(Number(value) + 1))}
          className="w-8 h-8 rounded-full border border-[#E2E8F0] text-base hover:border-[#0B3B5C] active:scale-95 disabled:opacity-40"
          disabled={Number(value) >= max}
          data-testid={`${testid}-plus`}
          aria-label={`Increase ${label}`}
        >+</button>
      </div>
    </div>
  );
}

function _FieldLegacy_removed_see_export_above() { return null; }

function PayCard({ active, onClick, icon, title, desc, testid, badges = null, right = null }) {
  // Modernised payment method tile — larger tap target, animated check,
  // optional right-side price/offer chip, optional bottom row of brand
  // badges (Visa/MC/Amex, Apple Pay, Google Pay, etc.).
  return (
    <button
      type="button"
      onClick={onClick}
      data-testid={testid}
      className={`group relative w-full text-left rounded-2xl border transition-all duration-200 overflow-hidden ${
        active
          ? "border-[#0B3B5C] bg-white shadow-[0_4px_20px_-8px_rgba(11,59,92,.3)] ring-1 ring-[#0B3B5C]/10"
          : "border-[#E2E8F0] bg-white hover:border-[#0B3B5C]/40 hover:shadow-sm"
      }`}
    >
      <div className="flex items-start gap-4 p-4">
        <div className={`shrink-0 w-11 h-11 rounded-xl flex items-center justify-center transition ${
          active ? "bg-[#0B3B5C] text-white" : "bg-[#F1F5F9] text-[#64748B] group-hover:bg-[#0B3B5C]/5 group-hover:text-[#0B3B5C]"
        }`}>
          {icon}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-semibold text-[#0B3B5C] text-[15px]">{title}</span>
            {right}
          </div>
          <p className="text-[13px] text-[#64748B] mt-0.5 leading-snug">{desc}</p>
          {badges && (
            <div className="mt-2.5 flex items-center gap-1.5 flex-wrap">{badges}</div>
          )}
        </div>
        <div className={`shrink-0 w-5 h-5 rounded-full border-2 flex items-center justify-center transition ${
          active ? "bg-[#0B3B5C] border-[#0B3B5C]" : "border-[#CBD5E1]"
        }`}>
          {active && <CheckCircle2 className="w-4 h-4 text-white" strokeWidth={3} />}
        </div>
      </div>
    </button>
  );
}

// (Legacy ASCII BrandBadge removed — see components/PaymentBrands.jsx
// for the real SVG mini-logos used on the Stripe PayCard.)
