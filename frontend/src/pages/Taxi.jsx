import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, money } from "../lib/api";
import BookingModal from "./BookingFlow";
import RouteQuoteWidget from "../components/RouteQuoteWidget";
import FlightTrackerCard from "../components/FlightTrackerCard";
import Seo from "../components/Seo";
import { alternatesFor } from "../lib/seoLocales";

const ALT = alternatesFor("taxi");
import { Car, ArrowRight, Plane, Anchor, ShoppingBag, Utensils, Palmtree, MapPin, Ship, Hotel, ChevronDown, Trophy } from "lucide-react";
import { SeoFaq } from "../components/SeoFaq";
import ReturnLegExtras from "../components/ReturnLegExtras";

const TAXI_FAQS = [
  ["How much is a taxi from Nassau airport (LPIA)?", "Fixed routes start from $35 to Cable Beach and the West Bay hotels. Any other pickup or drop-off in Nassau is priced by distance: a $18 base plus $2 per km, with the $2 Paradise Island bridge toll added only when you cross the bridge."],
  ["Do you pick up from Airbnbs and neighbourhoods, not just hotels?", "Yes — choose from popular Airbnb and vacation-rental areas such as Sears Hill, Sea Breeze, Emerald Wave and West Wind Club on West Bay Street, Mackey Street Airbnb rentals, Love Beach, Old Fort Bay, Lyford Cay and Paradise Island, or type your own address and see the fare instantly."],
  ["Is there a round-trip taxi price in Nassau?", "Tick Round trip and the return leg is added at the same fare — online bookings save 5% on the round trip."],
  ["What do I get on an airport-to-hotel ride?", "Complimentary snacks and bottled water, plus an optional free 15-minute stop to pick up drinks on the way; extra stop time is $1 per minute."],
  ["Can you take us to the Blue Lagoon Island ferry?", "Yes — we drop guests at the Paradise Island Ferry Terminal (One Marina Drive) for Dolphin Encounters and Blue Lagoon beach days, priced by distance."],
  ["Do you track my flight?", "Yes. Add your flight number and your licensed driver watches it live, so delays and early arrivals are covered at no extra cost."],
];
import { PromoPrice } from "../components/PromoPrice";
import { PinLocationButtons } from "../components/PinLocationButtons";
import { OnlineSaveBadge } from "../components/OnlineSaveBadge";
import { AirportPerksBadge, isAirportArrival } from "../components/AirportPerks";
import { splitPlaces, matchesPlace } from "../lib/placeGroups";
import PlaceSearch from "../components/PlaceSearch";

/**
 * Popular Nassau destinations. Each entry is mapped to the taxi service that
 * best fits the route so tapping a destination pre-fills the booking modal
 * with the right service AND the dropoff location.
 */
const NASSAU_DESTINATIONS = [
  { name: "Atlantis Paradise Island",         area: "Paradise Island",          match: "atlantis",            Icon: Hotel },
  { name: "Baha Mar Resort",                  area: "Cable Beach",              match: "baha mar",            Icon: Hotel },
  { name: "Downtown Nassau / Bay Street",     area: "Nassau",                   match: "downtown",            Icon: ShoppingBag },
  { name: "LPIA — Nassau Airport",            area: "Airport transfer",         match: "lpia",                Icon: Plane },
  { name: "Cable Beach",                      area: "West Nassau",              match: "cable beach",         Icon: Palmtree },
  { name: "Cruise Port / Prince George Wharf", area: "Downtown",                match: "cruise",              Icon: Ship },
  { name: "Fish Fry — Arawak Cay",            area: "Nassau",                   match: "fish fry",            Icon: Utensils },
  { name: "Paradise Island Beach",            area: "Paradise Island",          match: "paradise island",     Icon: Palmtree },
  { name: "British Colonial Hilton",          area: "Downtown Nassau",          match: "downtown",            Icon: Hotel },
  { name: "Junkanoo Beach",                   area: "West Bay Street",          match: "cable beach",         Icon: Palmtree },
  { name: "Love Beach",                       area: "West Nassau",              match: "love beach",          Icon: Palmtree },
  { name: "Humes House @ Hillcrest",          area: "Airport transfer",         match: "humes house",         Icon: Hotel },
  { name: "Palm Cay",                         area: "East Nassau",              match: "palm cay",            Icon: Palmtree },
  { name: "Sandy Toes / Rose Island",         area: "Boat departure · Marina",  match: "hourly",              Icon: Anchor },
  { name: "Custom stop — pick anywhere",      area: "Hourly charter",           match: "hourly",              Icon: MapPin },
];

// Options exposed in the pickup/dropoff dropdowns inside the booking modal.
// Airport + cruise port are pinned to the top since they cover the vast
// majority of transfers.
const LOCATION_OPTIONS = [
  "LPIA — Nassau Airport",
  "Cruise Port / Prince George Wharf",
  "Atlantis Paradise Island",
  "Baha Mar Resort",
  "Cable Beach",
  "Downtown Nassau / Bay Street",
  "British Colonial Hilton",
  "Paradise Island Beach",
  "Junkanoo Beach",
  "Love Beach",
  "Humes House @ Hillcrest",
  "Palm Cay",
  "Fish Fry — Arawak Cay",
  "Sandy Toes / Rose Island",
];

function pickServiceFor(destName, services) {
  if (!services?.length) return null;
  const q = (destName || "").toLowerCase();
  // 1) direct substring match against service name/description
  const direct = services.find((s) =>
    (s.name || "").toLowerCase().includes(q) ||
    (s.description || "").toLowerCase().includes(q),
  );
  if (direct) return direct;
  // 2) fall back to any "hourly" service
  const hourly = services.find((s) => (s.name || "").toLowerCase().includes("hourly"));
  if (hourly) return hourly;
  return services[0];
}

export default function Taxi() {
  const [services, setServices] = useState([]);
  const [selected, setSelected] = useState(null);
  const [prefill, setPrefill] = useState({ dropoff: "", pickup: "", addonIds: [] });
  const [extraPlaces, setExtraPlaces] = useState([]);
  const placeOptions = useMemo(() => [...LOCATION_OPTIONS, ...extraPlaces.filter((p) => !LOCATION_OPTIONS.includes(p))], [extraPlaces]);
  useEffect(() => {
    api.get("/taxi/locations").then((r) => setExtraPlaces((r.data || []).filter((l) => l.distance_priced).map((l) => l.label))).catch(() => {});
  }, []);
  const [params, setParams] = useSearchParams();

  useEffect(() => {
    api.get("/taxi-services").then((r) => {
      setServices(r.data);
      // Deep-link support: /taxi?book=<service-id> pops the booking
      // modal for that service automatically. Used by the mobile-drawer
      // Native <select> picker so guests can pick a route and land
      // directly inside its booking flow.
      const bookId = params.get("book");
      if (bookId) {
        const svc = r.data.find((x) => x.id === bookId) || (window.history.state?.usr?.service?.id === bookId ? window.history.state.usr.service : null);
        if (svc) {
          setPrefill({ dropoff: params.get("dropoff") || "", pickup: params.get("pickup") || "", addonIds: [], stops: params.getAll("stop") });
          setSelected(svc);
        }
        // Strip the query so a refresh doesn't re-pop the modal.
        ["book", "pickup", "dropoff", "stop"].forEach((k) => params.delete(k));
        setParams(params, { replace: true });
      }
    }).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const bookDestination = (dest) => {
    // find a service whose name/description contains the match keyword
    const svc = pickServiceFor(dest.match, services) || services[0];
    if (!svc) return;
    setPrefill({ dropoff: dest.name, pickup: "", addonIds: [] });
    setSelected(svc);
  };

  const bookService = (svc, addonIds = []) => {
    setPrefill({ dropoff: "", pickup: "", addonIds });
    setSelected(svc);
  };

  const grouped = useMemo(() => NASSAU_DESTINATIONS, []);

  return (
    <div data-testid="taxi-page">
      <Seo
        title="Nassau Taxi Service Bahamas | LPIA Airport, Atlantis & Baha Mar Transfers 24/7"
        description="Book a licensed Nassau taxi in the Bahamas — LPIA airport transfers from $35, Atlantis & Paradise Island from $45, Cable Beach, Baha Mar, cruise-port pickups. Fixed Bahamian tariff, live GPS tracking, 24/7 dispatch."
        canonical="https://roxtaxi.com/taxi"
        alternates={ALT}
        keywords="Nassau taxi service, Nassau taxi Bahamas, LPIA airport taxi, taxi Nassau to Atlantis, Nassau to Paradise Island taxi, Baha Mar taxi, Cable Beach taxi, Nassau cruise port taxi, 24 hour Nassau taxi, licensed Bahamas taxi, book Nassau taxi online, Nassau airport shuttle, Rox Taxi Nassau, travel to Nassau, travel to Nassau Bahamas, Nassau vacation transportation, best way to get around Nassau, getting around Nassau, cruise stopover Nassau, Nassau layover taxi, Nassau day trip taxi, Nassau honeymoon transportation, Nassau family taxi, LPIA to Atlantis fare, Nassau tourist taxi, plan trip to Nassau, Sears Hill taxi, Sears Road taxi Nassau, Emerald Wave Cable Beach taxi, West Bay Street taxi, Sea Breeze taxi Nassau, Sea Breeze Estates taxi, eastern Nassau taxi, Airbnb taxi Nassau, vacation rental pickup Nassau, Paradise Island ferry terminal taxi, Blue Lagoon ferry taxi, taxi to Dolphin Encounters, Nassau taxi price per km, Nassau taxi fare calculator, how much is a taxi in Nassau, LPIA to Cable Beach taxi price, LPIA to Paradise Island taxi price, round trip taxi Nassau, Nassau taxi with drinks stop, airport taxi snacks water Nassau"
        ogImage="https://roxtaxi.com/og-cover.jpg"
        jsonLd={{
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "TaxiService",
              "@id": "https://roxtaxi.com/taxi#service",
              "name": "Nassau Taxi Service — LPIA Airport, Atlantis, Baha Mar, Cable Beach & Cruise Port Transfers",
              "url": "https://roxtaxi.com/taxi",
              "provider": { "@id": "https://roxtaxi.com/#business" },
              "areaServed": [
                { "@type": "City", "name": "Nassau" },
                { "@type": "AdministrativeArea", "name": "New Providence, Bahamas" },
                { "@type": "TouristDestination", "name": "Paradise Island" },
                { "@type": "TouristDestination", "name": "Atlantis Paradise Island" },
                { "@type": "TouristDestination", "name": "Baha Mar" },
                { "@type": "TouristDestination", "name": "Cable Beach" }
              ],
              "serviceType": ["Airport transfer", "Cruise port transfer", "Hotel transfer", "Private charter", "Group van transfer", "Wedding transportation"],
              "hoursAvailable": {
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"],
                "opens": "00:00", "closes": "23:59"
              },
              "offers": { "@type": "AggregateOffer", "lowPrice": "18", "highPrice": "175", "priceCurrency": "USD" },
              "aggregateRating": { "@type": "AggregateRating", "ratingValue": "4.9", "reviewCount": "187", "bestRating": "5" }
            },
            {
              "@type": "BreadcrumbList",
              "@id": "https://roxtaxi.com/taxi#breadcrumb",
              "itemListElement": [
                { "@type": "ListItem", "position": 1, "name": "Home", "item": "https://roxtaxi.com/" },
                { "@type": "ListItem", "position": 2, "name": "Nassau Taxi Service", "item": "https://roxtaxi.com/taxi" }
              ]
            }
          ]
        }}
      />
      <section className="bg-[#0B3B5C] text-white py-24">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 grid md:grid-cols-2 gap-10 items-end">
          <div>
            <span className="text-xs tracking-[0.3em] uppercase text-[#D4A94A]">Airport &amp; City Rides</span>
            <h1 className="serif text-6xl sm:text-7xl mt-3 leading-[0.9]">Bahamas <em className="italic text-[#F5E1A4]">taxi</em>, done right.</h1>
            <OnlineSaveBadge testid="taxi-online-save-badge" />
          </div>
          <p className="text-white/80 leading-relaxed max-w-md md:justify-self-end">
            Fixed, transparent pricing for airport transfers, hotel pickups, and hourly charters — driven by
            licensed local operators who know every road.
            <span className="block mt-3 text-[11px] text-white/55 leading-snug" data-testid="processing-fee-disclosure">
              A small processing fee is added at checkout. No VAT on taxi fares.
            </span>
          </p>
        </div>
      </section>

      {/* Custom-route instant quote — From/To picker with fallback request form */}
      <RouteQuoteWidget
        services={services}
        onBook={({ service, pickup, dropoff, stops }) => {
          setPrefill({ pickup: pickup || "", dropoff: dropoff || "", stops: stops || [] });
          setSelected(service);
        }}
      />

      {/* Popular Nassau destinations — quick booking picker */}
      <section
        className="max-w-7xl mx-auto px-6 lg:px-10 pt-20"
        data-testid="taxi-destinations-section"
      >
        <div className="flex items-end justify-between gap-6 mb-8 flex-wrap">
          <div>
            <span className="text-xs tracking-[0.3em] uppercase text-[#D4A94A]">Where to?</span>
            <h2 className="serif text-4xl sm:text-5xl text-[#0B3B5C] mt-3 leading-[0.95]">
              Popular <em className="italic text-[#D4A94A]">Nassau</em> destinations.
            </h2>
            <p className="text-sm text-[#64748B] mt-3 max-w-xl leading-relaxed">
              Tap a destination and we'll pre-fill your route with the right flat-rate service.
              Prefer a custom stop? Choose the hourly charter below.
            </p>
          </div>
          <a
            href="#taxi-services"
            className="text-xs tracking-[0.25em] uppercase text-[#0B3B5C]/70 hover:text-[#D4A94A] flex items-center gap-1.5"
            data-testid="taxi-jump-services"
          >
            Or browse all services <ArrowRight className="w-3.5 h-3.5" />
          </a>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4" data-testid="taxi-destinations-grid">
          {grouped.map((d, i) => {
            const svc = pickServiceFor(d.match, services);
            return (
              <button
                key={d.name}
                type="button"
                onClick={() => bookDestination(d)}
                disabled={!svc}
                data-testid={`taxi-destination-${d.match.replace(/\s+/g, "-")}`}
                className="group text-left rounded-2xl border border-[#EFE7D5] bg-white/80 backdrop-blur-sm hover:border-[#D4A94A] hover:bg-white hover:-translate-y-1 transition-all duration-300 hover:shadow-[0_18px_40px_rgba(212,169,74,0.18)] p-5 flex items-start gap-4 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0 relative overflow-hidden"
                style={{ animationDelay: `${0.03 * i}s` }}
              >
                <span className="pointer-events-none absolute -right-6 -top-6 w-24 h-24 rounded-full bg-[#D4A94A]/10 group-hover:scale-125 transition-transform duration-500" />
                <span className="relative w-12 h-12 rounded-xl bg-gradient-to-br from-[#D4A94A] to-[#A88235] text-white flex items-center justify-center shrink-0 shadow-[0_10px_25px_rgba(212,169,74,0.35)] group-hover:rotate-6 transition-transform duration-300">
                  <d.Icon className="w-5 h-5" />
                </span>
                <span className="relative flex-1 min-w-0">
                  <span className="block serif text-lg text-[#0B3B5C] leading-tight truncate">{d.name}</span>
                  <span className="block text-[11px] tracking-[0.15em] uppercase text-[#94a3b8] mt-1">{d.area}</span>
                  {svc && (
                    <span className="mt-2 inline-flex items-center gap-1 text-xs text-[#0B3B5C]/70 group-hover:text-[#E86A3C] transition-colors">
                      <span className="mono font-semibold text-[#E86A3C]">{money(svc.price)}</span>
                      <span className="text-[#94a3b8]">·</span>
                      <span className="truncate">{svc.name}</span>
                    </span>
                  )}
                </span>
                <ArrowRight className="relative w-4 h-4 text-[#0B3B5C]/40 group-hover:text-[#E86A3C] group-hover:translate-x-1 transition-all mt-2" />
              </button>
            );
          })}
        </div>
      </section>

      <section
        id="taxi-services"
        className="max-w-7xl mx-auto px-6 lg:px-10 py-24 grid md:grid-cols-2 lg:grid-cols-3 gap-6"
      >
        <div className="md:col-span-2 lg:col-span-3 flex items-end justify-between mb-2">
          <div>
            <span className="text-xs tracking-[0.3em] uppercase text-[#D4A94A]">All flat-rate services</span>
            <h2 className="serif text-4xl sm:text-5xl text-[#0B3B5C] mt-3 leading-[0.95]">
              Fixed <em className="italic text-[#D4A94A]">Nassau</em> taxi rates.
            </h2>
          </div>
        </div>
        {services.map((s) => (
          <div key={s.id} className="rounded-2xl border border-[#E2E8F0] bg-white p-6 hover:-translate-y-1 hover:shadow-[0_20px_40px_rgba(212,169,74,0.12)] transition-transform" data-testid={`taxi-service-${s.id}`}>
            <div className="w-12 h-12 rounded-xl bg-[#D4A94A]/10 flex items-center justify-center text-[#D4A94A]">
              <Car className="w-5 h-5" />
            </div>
            <h3 className="serif text-2xl text-[#0B3B5C] mt-4 leading-tight">{s.name}</h3>
            <p className="text-sm text-[#64748B] mt-2 leading-relaxed">{s.description}</p>
            {isAirportArrival(s.id) && <AirportPerksBadge className="mt-3" />}
            <div className="mt-5 flex items-center justify-between">
              <div className="flex items-baseline gap-1.5">
                <PromoPrice price={s.price} promo={s.promo} />
                {(s.pricing_mode || "").toLowerCase() === "per_person" && (
                  <span className="text-[10px] uppercase tracking-widest font-black text-[#94a3b8]" data-testid={`taxi-per-person-${s.id}`}>/ person</span>
                )}
              </div>
              <button
                onClick={() => bookService(s)}
                data-testid={`taxi-book-btn-${s.id}`}
                className="btn-shine inline-flex items-center gap-1 rounded-full bg-[#E86A3C] text-white px-5 py-2.5 text-sm font-semibold hover:bg-[#d55a30] active:scale-95"
              >
                Book <ArrowRight className="w-4 h-4" />
              </button>
            </div>
            {Array.isArray(s.addons) && s.addons.length > 0 && (
              <div
                className="mt-5 pt-4 border-t border-dashed border-[#EFE7D5]"
                data-testid={`taxi-addons-strip-${s.id}`}
              >
                <div className="text-[10px] tracking-[0.25em] uppercase text-[#94a3b8] font-black mb-2 flex items-center gap-1.5">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#D4A94A]" /> Popular add-ons
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {s.addons.slice(0, 4).map((a) => (
                    <button
                      key={a.id}
                      type="button"
                      onClick={() => bookService(s, [a.id])}
                      title={a.description || a.label}
                      data-testid={`taxi-addon-chip-${s.id}-${a.id}`}
                      className={`group relative inline-flex items-center gap-1.5 rounded-full border text-xs text-[#0B3B5C] px-3 py-1.5 transition-all active:scale-95 ${
                        a.recommended
                          ? "border-[#D4A94A] bg-gradient-to-r from-[#FBF7EF] to-white shadow-[0_4px_12px_rgba(212,169,74,0.28)] hover:shadow-[0_6px_16px_rgba(212,169,74,0.4)]"
                          : "border-[#EFE7D5] bg-[#FBF7EF] hover:bg-white hover:border-[#D4A94A] hover:shadow-[0_4px_12px_rgba(212,169,74,0.18)]"
                      }`}
                    >
                      {a.recommended && (
                        <span
                          className="absolute -top-2 -right-1.5 inline-flex items-center gap-0.5 text-[8px] uppercase tracking-widest font-black text-white bg-gradient-to-r from-[#D4A94A] to-[#c99738] px-1.5 py-0.5 rounded-full shadow-[0_4px_8px_rgba(212,169,74,0.4)]"
                          data-testid={`taxi-addon-chip-${s.id}-${a.id}-ribbon`}
                          title="Popular pick — 25%+ of guests add this"
                        >
                          <Trophy className="w-2 h-2" /> Top pick
                        </span>
                      )}
                      <span className="mono font-bold text-[#E86A3C]">+${Number(a.price).toFixed(0)}</span>
                      <span className="text-[#0B3B5C]/85 group-hover:text-[#0B3B5C] truncate max-w-[180px]">{a.label}</span>
                      {(a.price_mode || "flat").toLowerCase() === "per_person" && (
                        <span className="text-[9px] uppercase tracking-widest text-[#94a3b8] font-black">/pax</span>
                      )}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}
      </section>

      {selected && (
        <BookingModal
          item={selected}
          serviceType="taxi"
          initialDropoff={prefill.dropoff}
          initialPickup={prefill.pickup}
          initialAddonIds={prefill.addonIds}
          initialStops={prefill.stops || []}
          onClose={() => { setSelected(null); setPrefill({ dropoff: "", pickup: "", addonIds: [] }); }}
          extraFields={(form, setForm) => (
            <>
              <div className="grid sm:grid-cols-2 gap-4" data-testid="taxi-route-selector">
                <LocationSelect
                  label="Pickup location"
                  icon={<MapPin className="w-4 h-4 text-[#0B3B5C]" />}
                  value={form.pickup_location}
                  onChange={(v) => setForm({ ...form, pickup_location: v })}
                  options={placeOptions}
                  placeholder="Select pickup…"
                  testid="taxi-pickup"
                />
                <LocationSelect
                  label="Dropoff location"
                  icon={<ArrowRight className="w-4 h-4 text-[#E86A3C]" />}
                  value={form.dropoff_location}
                  onChange={(v) => setForm({ ...form, dropoff_location: v })}
                  options={placeOptions}
                  placeholder="Select dropoff…"
                  testid="taxi-dropoff"
                />
              </div>
              <StopsEditor form={form} setForm={setForm} options={placeOptions} />

              {!form.round_trip && !(form.stops || []).length && !selected?.round_trip_price_override && !selected?.round_trip_price_per_pax && (() => {
                const pax = Math.max(1, Number(form.passengers || 1));
                const perPerson = (selected?.pricing_mode || "") === "per_person";
                const leg = perPerson ? Number(selected?.price || 0) * pax : Number(selected?.price || 0);
                const save = Math.round(leg * 2 * 0.10 * 100) / 100;
                return (
                  <button type="button" onClick={() => setForm({ ...form, round_trip: true })}
                    className="w-full text-left flex items-center gap-3 rounded-xl border border-dashed border-[#059669]/50 bg-[#ECFDF5] p-3.5 hover:bg-[#D1FAE5] transition-colors"
                    data-testid="taxi-round-trip-suggestion">
                    <span className="w-8 h-8 rounded-full bg-[#059669] text-white flex items-center justify-center text-sm font-black shrink-0">%</span>
                    <span className="flex-1 text-xs text-[#065F46]">
                      <b className="block text-sm">Coming back too? Make it a round trip and save 5%</b>
                      Add the return ride{save > 0 ? ` and save about $${save.toFixed(2)}` : ""}. The discount is applied automatically.
                    </span>
                    <span className="rounded-full bg-[#059669] text-white px-3 py-1.5 text-[11px] font-bold shrink-0">Add return</span>
                  </button>
                );
              })()}

              {(
              <label
                className={`flex items-center gap-3 rounded-xl border p-4 cursor-pointer transition-colors ${
                  form.round_trip
                    ? "border-[#D4A94A] bg-[#D4A94A]/8"
                    : "border-[#E2E8F0] bg-white hover:border-[#D4A94A]/60"
                }`}
                style={form.round_trip ? { backgroundColor: "rgba(212,169,74,0.08)" } : undefined}
                data-testid="taxi-round-trip-toggle"
              >
                <input
                  type="checkbox"
                  checked={!!form.round_trip}
                  onChange={(e) => setForm({ ...form, round_trip: e.target.checked })}
                  className="w-5 h-5 accent-[#D4A94A] shrink-0"
                  data-testid="taxi-round-trip-checkbox"
                />
                <span className="flex-1">
                  <span className="block text-sm font-semibold text-[#0B3B5C]">Round trip (add your return ride)</span>
                  <span className="block text-xs text-[#64748B] mt-0.5">
                    Book pickup + return together and save 5% on the round trip. Perfect for cruise days, dinner runs, or airport with wait.
                  </span>
                </span>
                <span className="rounded-full bg-[#D4A94A] text-white px-2.5 py-1 text-[10px] font-black uppercase tracking-widest shrink-0" data-testid="taxi-round-trip-badge">
                  Save 5%
                </span>
              </label>
              )}

              {form.round_trip && (
                <div
                  className="rounded-xl border border-[#D4A94A]/50 bg-[#FBF7EF] p-4 -mt-2 animate-in fade-in slide-in-from-top-1 duration-300"
                  data-testid="taxi-return-time-block"
                >
                  <label className="block">
                    <span className="block text-[10px] tracking-[0.28em] uppercase text-[#D4A94A] font-black mb-1.5">Return pickup — date &amp; time</span>
                    <input
                      type="datetime-local"
                      value={
                        // Reconstruct an ISO-ish `YYYY-MM-DDTHH:MM` value from
                        // the two separate fields the booking payload uses.
                        // Blank until BOTH date and time are set so the
                        // picker shows its native placeholder.
                        form.return_date && form.return_time
                          ? `${form.return_date}T${form.return_time}`
                          : ""
                      }
                      onChange={(e) => {
                        // Split `YYYY-MM-DDTHH:MM` → separate `return_date`
                        // + `return_time` fields. Backend accepts them both;
                        // the time-only variant stays supported for guests
                        // on legacy browsers that render datetime-local as
                        // a text input.
                        const [d, t] = (e.target.value || "").split("T");
                        setForm({ ...form, return_date: d || "", return_time: t || "" });
                      }}
                      data-testid="taxi-return-datetime-input"
                      className="w-full rounded-xl border border-[#EFE7D5] bg-white px-3.5 py-2.5 text-sm text-[#0B3B5C] focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20 mono"
                    />
                    <span className="block text-[11px] text-[#64748B] mt-1.5 leading-relaxed">
                      Pick the date and time you'd like us back for the return leg — same day for cruise days + dinner runs, next-day for airport runs. We'll radio the driver so they swing back on the dot. Leave blank if flexible.
                    </span>
                  </label>
                  <div className="grid sm:grid-cols-2 gap-3 mt-3" data-testid="taxi-return-route">
                    <LocationSelect
                      label="Return pickup from"
                      icon={<MapPin className="w-4 h-4 text-[#0B3B5C]" />}
                      value={form.return_pickup_location || form.dropoff_location}
                      onChange={(v) => setForm({ ...form, return_pickup_location: v })}
                      options={placeOptions}
                      placeholder="Where we collect you…"
                      testid="taxi-return-pickup"
                    />
                    <LocationSelect
                      label="Return drop-off at"
                      icon={<ArrowRight className="w-4 h-4 text-[#E86A3C]" />}
                      value={form.return_dropoff_location || form.pickup_location}
                      onChange={(v) => setForm({ ...form, return_dropoff_location: v })}
                      options={placeOptions}
                      placeholder="Where we take you…"
                      testid="taxi-return-dropoff"
                    />
                  </div>
                  <ReturnLegExtras form={form} setForm={setForm} placeOptions={placeOptions} Select={LocationSelect} />
                </div>
              )}

              <FlightTrackerCard
                value={form.flight_number}
                onChange={(v) => setForm({ ...form, flight_number: v })}
                pickupDate={form.booking_date}
                onSuggestPickup={(iso) => {
                  // Convert to local datetime-local string YYYY-MM-DDTHH:MM
                  const d = new Date(iso);
                  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
                  setForm({ ...form, booking_date: local });
                }}
              />
            </>
          )}
        />
      )}
      <SeoFaq testid="taxi-faq" eyebrow="Nassau taxi FAQ" title="Taxi fares & rides around Nassau, Bahamas" faqs={TAXI_FAQS}
        intro="Rox Taxi Service runs licensed 24/7 taxis across New Providence and Paradise Island — LPIA airport transfers, Nassau cruise port (Prince George Wharf) pickups, Atlantis, Baha Mar, Cable Beach, Downtown Nassau, Sears Hill, Sea Breeze, Emerald Wave and West Wind Club on West Bay Street, Mackey Street Airbnb rentals, Love Beach, Old Fort Bay, Lyford Cay, Airbnbs and vacation rentals, and the Paradise Island ferry terminal for Blue Lagoon Island and Dolphin Encounters." />

    </div>
  );
}

/**
 * Dropdown of preset Nassau locations with a "Custom address" escape hatch.
 * Uses a native <select> so it plays nicely with mobile keyboards.
 */
function StopsEditor({ form, setForm, options }) {
  const stops = form.stops || [];
  const setStops = (next) => setForm({ ...form, stops: next, ...(next.length ? { round_trip: false } : {}) });
  return (
    <div className="space-y-3" data-testid="taxi-stops-editor">
      {stops.map((s, n) => (
        <div key={n} className="flex gap-2 items-end" data-testid={`taxi-stop-row-${n}`}>
          <div className="flex-1">
            <LocationSelect
              label={`Stop ${n + 1}`}
              icon={<MapPin className="w-4 h-4 text-[#D4A94A]" />}
              value={s}
              onChange={(v) => setStops(stops.map((x, k) => (k === n ? v : x)))}
              options={options}
              placeholder="Select a stop…"
              testid={`taxi-stop-${n}`}
            />
          </div>
          <button type="button" onClick={() => setStops(stops.filter((_, k) => k !== n))} aria-label={`Remove stop ${n + 1}`}
            className="mb-1 w-10 h-10 rounded-full border border-[#E2E8F0] text-[#DC2626] hover:bg-red-50 shrink-0" data-testid={`taxi-stop-remove-${n}`}>×</button>
        </div>
      ))}
      {stops.length < 25 && (
        <button type="button" onClick={() => setStops([...stops, ""])}
          className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0B3B5C] rounded-full border border-dashed border-[#0B3B5C]/40 px-4 py-2 hover:bg-[#0B3B5C]/5 transition-colors"
          data-testid="taxi-add-stop">
          + Add a stop {stops.length === 0 && <span className="font-normal text-[#64748B]">(each leg is charged at the standard taxi rate)</span>}
        </button>
      )}
    </div>
  );
}

export function LocationSelect({ label, icon, value, onChange, options, placeholder, testid }) {
  const preset = options.includes(value);
  const [mode, setMode] = useState(!value || preset ? "preset" : "custom");
  const [q, setQ] = useState("");
  const shown = useMemo(() => options.filter((o) => o === value || matchesPlace(o, q)), [options, q, value]);
  const matchCount = options.filter((o) => matchesPlace(o, q)).length;
  const pickFirst = () => {
    const { popular, hotels, rentals } = splitPlaces(options.filter((o) => matchesPlace(o, q)));
    const first = popular[0] || hotels[0] || rentals[0];
    if (first) { onChange(first); setQ(""); }
  };

  const handleSelect = (v) => {
    setQ("");
    if (v === "__custom__") {
      setMode("custom");
      onChange("");
      return;
    }
    setMode("preset");
    onChange(v);
  };

  return (
    <div>
      <label className="block text-xs tracking-[0.2em] uppercase text-[#64748B] mb-2 flex items-center gap-1.5">
        {icon} {label}
      </label>

      {mode === "preset" ? (
        <div className="relative">
          <PlaceSearch value={q} onChange={setQ} onEnter={pickFirst} count={matchCount} testid={testid} />
          <select
            value={preset ? value : ""}
            onChange={(e) => handleSelect(e.target.value)}
            data-testid={`${testid}-select`}
            className="w-full appearance-none rounded-xl border border-[#E2E8F0] bg-white px-4 py-3 pr-10 text-sm text-[#0B3B5C] focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20 cursor-pointer"
          >
            <option value="" disabled>{placeholder}</option>
            {(() => {
              const { popular, hotels, rentals } = splitPlaces(shown);
              return (
                <>
                  {popular.length > 0 && <optgroup label="Popular places">{popular.map((o) => <option key={o} value={o}>{o}</option>)}</optgroup>}
                  {hotels.length > 0 && <optgroup label="Hotels & Resorts">{hotels.map((o) => <option key={o} value={o}>{o}</option>)}</optgroup>}
                  {rentals.length > 0 && <optgroup label="Airbnb & Rentals">{rentals.map((o) => <option key={o} value={o}>{o}</option>)}</optgroup>}
                </>
              );
            })()}
            <option value="__custom__">Other — type a custom address…</option>
          </select>
          <ChevronDown className="pointer-events-none absolute right-3 bottom-3.5 w-4 h-4 text-[#94a3b8]" />
        </div>
      ) : (
        <div className="flex gap-2 items-start">
          <input
            type="text"
            value={value}
            onChange={(e) => onChange(e.target.value)}
            placeholder="Hotel, street or landmark"
            data-testid={`${testid}-custom-input`}
            className="flex-1 rounded-xl border border-[#E2E8F0] bg-white px-4 py-3 text-sm focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20"
          />
          <button
            type="button"
            onClick={() => { setMode("preset"); onChange(""); }}
            data-testid={`${testid}-back-to-list`}
            className="text-[10px] uppercase tracking-[0.15em] text-[#64748B] hover:text-[#0B3B5C] px-2 py-2"
          >
            ← List
          </button>
        </div>
      )}
      <PinLocationButtons testid={testid} onPick={(label) => { setMode("custom"); onChange(label); }} />
    </div>
  );
}
