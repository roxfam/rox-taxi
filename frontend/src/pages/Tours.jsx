import { useEffect, useMemo, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { api } from "../lib/api";
import BookingModal, { Field } from "./BookingFlow";
import Seo from "../components/Seo";
import { alternatesFor } from "../lib/seoLocales";

const ALT = alternatesFor("tours");
import { Clock, ArrowRight, ExternalLink, Car, ArrowUpDown, MapPin, Star, Users, Ship, X as XIcon, CheckCircle2, Share2, Camera, Waves } from "lucide-react";
import { SeoFaq } from "../components/SeoFaq";

const TOUR_FAQS = [
  ["How much is the Dolphin Encounter at Blue Lagoon Island?", "The Dolphin Encounter with lunch is $239.80 per tourist and $184.70 for Bahamas residents, plus 10% VAT. The Beach Day + Dolphin Encounter combo is $207.50 tourist / $152.80 resident, and the Island Beach Day is $154.90 tourist / $86.00 resident."],
  ["What time do the Blue Lagoon Island boats leave?", "Ferries leave the Paradise Island Ferry Terminal (One Marina Drive) at 8:30 AM, 10:30 AM, 1:30 PM and 3:30 PM. Arrive 30 minutes early — the scenic ride through Nassau Harbour takes about 25 minutes."],
  ["How do I get the Bahamas resident rate?", "Choose “Bahamas resident” for each local guest and enter their ID number. Residents must show a valid Bahamian government-issued photo ID at check-in, otherwise the tourist rate applies."],
  ["Can kids do the Dolphin Encounter?", "Yes — the waist-deep Dolphin Encounter welcomes all ages; children 3 and under are free with a ticketed adult, and kids 12 and under must be in the water with an adult. The Island Beach Day has no age restrictions."],
  ["Can you drive us to the Blue Lagoon ferry?", "Yes. Tick “Add a Rox taxi to the ferry terminal” when you book and we price the ride by distance from your hotel, Airbnb or cruise port, there & back or one way."],
  ["What Nassau excursions are best for cruise passengers?", "Blue Lagoon Island, Atlantis Aquaventure, Rose Island snorkeling and Paradise Island jet skis all fit a Nassau port day. Pick your ship on this page and we flag every tour that fits your port hours."],
];
import { toast } from "sonner";
import { cdn, cdnSrcSet } from "../lib/img";
import { PromoPrice } from "../components/PromoPrice";
import { OnlineSaveBadge } from "../components/OnlineSaveBadge";

// Inject an ItemList of Product schemas per tour so Google can pull them
// into rich results ("Nassau tours" carousel) with price, rating and image.
// Kept inline (rather than a separate lib) because it's tour-specific.
function useToursJsonLd(tours) {
  useEffect(() => {
    if (!tours || tours.length === 0) return;
    const items = tours.filter((t) => t.active).map((t, i) => ({
      "@type": "ListItem",
      "position": i + 1,
      "item": {
        "@type": "Product",
        "name": t.name,
        "description": t.description || t.name,
        "image": t.image_url,
        "brand": { "@type": "Brand", "name": "Rox Taxi Service & Tours" },
        "offers": {
          "@type": "Offer",
          "priceCurrency": "USD",
          "price": String(t.price || 0),
          "availability": "https://schema.org/InStock",
          "url": t.external_booking_url || `https://roxtaxi.com/tours#${t.id}`,
        },
        "aggregateRating": {
          "@type": "AggregateRating",
          "ratingValue": "4.9",
          "reviewCount": "187",
          "bestRating": "5",
        },
      },
    }));
    const schema = {
      "@context": "https://schema.org",
      "@type": "ItemList",
      "name": "Nassau Bahamas Tours & Excursions by Rox Taxi Service",
      "itemListElement": items,
    };
    const id = "tours-jsonld";
    document.getElementById(id)?.remove();
    const el = document.createElement("script");
    el.id = id;
    el.type = "application/ld+json";
    el.textContent = JSON.stringify(schema);
    document.head.appendChild(el);
    return () => { document.getElementById(id)?.remove(); };
  }, [tours]);
}

const SORTS = [
  { key: "featured", label: "Featured", cmp: (a, b) => (b.featured === true) - (a.featured === true) },
  { key: "price-asc", label: "Price ↑", cmp: (a, b) => a.price - b.price },
  { key: "price-desc", label: "Price ↓", cmp: (a, b) => b.price - a.price },
  { key: "duration", label: "Shortest first", cmp: (a, b) => (parseFloat(a.duration) || 99) - (parseFloat(b.duration) || 99) },
];

// Cruise-ship port hours in Nassau — sourced from typical published itineraries
// for each line's Bahamas-calling ships. Ranges are conservative (earliest
// realistic arrival, latest realistic all-aboard). Guests can also pick
// "Generic" for a rough 8am–4pm window when their exact ship isn't listed.
// The tour picker filters excursions whose `duration` fits INSIDE this window
// with a 90-minute safety buffer (transfer + boarding + queue).
const CRUISE_SHIPS = [
  { id: "generic",       label: "I'm on a cruise (generic)",         line: "Any",              arrive: "08:00", depart: "17:00" },
  { id: "carnival",      label: "Carnival (Sunrise · Elation · etc)", line: "Carnival",         arrive: "08:00", depart: "16:30" },
  { id: "royal",         label: "Royal Caribbean (Symphony · Utopia)", line: "Royal Caribbean", arrive: "07:00", depart: "18:00" },
  { id: "msc",           label: "MSC (Meraviglia · Seascape)",         line: "MSC Cruises",     arrive: "08:00", depart: "17:00" },
  { id: "norwegian",     label: "Norwegian (Escape · Joy · Getaway)",  line: "NCL",             arrive: "08:00", depart: "17:00" },
  { id: "disney",        label: "Disney (Magic · Wish · Dream)",       line: "Disney",          arrive: "09:00", depart: "17:00" },
  { id: "celebrity",     label: "Celebrity (Reflection · Silhouette)", line: "Celebrity",       arrive: "08:00", depart: "17:00" },
  { id: "princess",      label: "Princess (Enchanted · Regal)",        line: "Princess",        arrive: "07:00", depart: "16:00" },
  { id: "holland",       label: "Holland America (Rotterdam · Nieuw)", line: "Holland America", arrive: "08:00", depart: "17:00" },
  { id: "virgin",        label: "Virgin Voyages (Scarlet · Valiant)",  line: "Virgin Voyages",  arrive: "09:00", depart: "22:00" },
  { id: "not-cruising",  label: "Not on a cruise",                     line: "-",               arrive: null,    depart: null },
];

// Duration strings in the catalog look like "6 hours", "2.5 hours", "30
// minutes", "1 hour", "7 hours". Return the tour length in minutes, or 0
// when we can't parse (safest — 0 always fits any window).
function parseDurationMinutes(str) {
  if (!str || typeof str !== "string") return 0;
  const s = str.toLowerCase();
  const num = parseFloat(s.replace(/[^\d.]/g, "")) || 0;
  if (s.includes("min")) return Math.round(num);
  if (s.includes("hour") || s.includes("hr")) return Math.round(num * 60);
  return Math.round(num * 60); // default assume hours
}

// Turns "08:00"/"17:00" into a total window length in minutes. Handles same-day windows only.
function portWindowMinutes(ship) {
  if (!ship?.arrive || !ship?.depart) return 0;
  const [ah, am] = ship.arrive.split(":").map(Number);
  const [dh, dm] = ship.depart.split(":").map(Number);
  return Math.max(0, (dh * 60 + dm) - (ah * 60 + am));
}

const PORT_BUFFER_MIN = 90; // transfer + boarding queue safety net

// ── Cruise Tour Bundles ────────────────────────────────────────────────
// Ready-made 3-tour packages tuned to fit inside a typical cruise port
// window. Total duration is deliberately kept below the shortest port
// window (Princess @ 7am-4pm minus 90 min buffer = ~7.5h). Each bundle
// bakes in a 10% package discount vs booking the 3 items individually
// so guests see immediate value in the "book all three" flow.
const CRUISE_BUNDLES = [
  {
    id: "bundle-classic-nassau",
    name: "Classic Nassau Day",
    tagline: "Sightseeing → sandbar → sunset drink",
    total_minutes: 300,          // 5 hours end-to-end
    tour_ids: ["nassau-city-tour", "snorkel-rose", "junkanoo-party-bus"],
    hero_id: "snorkel-rose",
    save_pct: 10,
  },
  {
    id: "bundle-adrenaline",
    name: "Adrenaline Trio",
    tagline: "ATV → jet ski → beach cooldown",
    total_minutes: 360,          // 6 hours
    tour_ids: ["atv-tour-2hr", "jet-ski-1hr", "blue-lagoon"],
    hero_id: "atv-tour-2hr",
    save_pct: 10,
  },
];

// The Attraction Discovery Hub — 4 curated micro-landing pages we own.
// Each card links to /tours/<slug>. `cheapest_taxi_route_id` is used to pull
// live pricing from GET /api/taxi-services so the "from $XX" chip stays fresh.
const HUB_ATTRACTIONS = [
  {
    slug: "ardastra",
    name: "Ardastra Gardens & Zoo",
    tagline: "Marching flamingoes + 5 acres of tropical gardens in downtown Nassau.",
    hero_image: "https://customer-assets-gfyr7b9c.emergentagent.net/job_bahamas-taxi-tours/artifacts/ouo8o6m9_47-bmot-nassau-5fb1775b59eaf-1500x643.jpg",
    kicker: "The Bahamas' only zoo",
    cheapest_taxi_route_id: "downtown-ardastra",
  },
  {
    slug: "atlantis",
    name: "Atlantis Paradise Island",
    tagline: "141 acres of waterpark, aquarium, 11 pools and a casino — the icon.",
    hero_image: "https://customer-assets-gfyr7b9c.emergentagent.net/job_bahamas-taxi-tours/artifacts/u2ec81xe_Atlantis%20%281%29.jpg",
    kicker: "Paradise Island · Icon",
    cheapest_taxi_route_id: "downtown-paradise",
  },
  {
    slug: "blue-lagoon",
    name: "Blue Lagoon Island",
    tagline: "Ferry-only 250-acre private island — dolphins, hammocks and turquoise coves.",
    hero_image: "https://customer-assets-gfyr7b9c.emergentagent.net/job_bahamas-taxi-tours/artifacts/wfm658r1_bahamas-blue-lagoon-island-private-beach-paradise-aerial.jpg",
    kicker: "Ferry escape",
    cheapest_taxi_route_id: "downtown-paradise",
  },
  {
    slug: "baha-mar",
    name: "Baha Mar Resort",
    tagline: "$4.2B Cable Beach mega-resort — casino, Rosewood, Nicklaus golf, 40+ restaurants.",
    hero_image: "https://customer-assets-gfyr7b9c.emergentagent.net/job_bahamas-taxi-tours/artifacts/ofd8ubks_Grand-Hyatt-Baha-Mar-P743-Hotel-Exterior.16x9.webp",
    kicker: "Cable Beach · Luxury",
    cheapest_taxi_route_id: "cablebeach-downtown",
  },
];

export default function Tours() {
  const [tours, setTours] = useState([]);
  const [guestCounts, setGuestCounts] = useState({});
  const [taxiById, setTaxiById] = useState({});
  const [selected, setSelected] = useState(null);
  const [params] = useSearchParams();
  const [sortKey, setSortKey] = useState("featured");
  // Cruise-ship filter — persisted so guests who reload after picking their
  // ship keep the filtered view. `null` means "don't filter".
  const [shipId, setShipId] = useState(() => {
    try { return localStorage.getItem("rox_cruise_ship") || ""; } catch { return ""; }
  });
  const activeShip = CRUISE_SHIPS.find((s) => s.id === shipId) || null;
  const [hideNotFitting, setHideNotFitting] = useState(false);

  useEffect(() => {
    try {
      if (shipId) localStorage.setItem("rox_cruise_ship", shipId);
      else localStorage.removeItem("rox_cruise_ship");
    } catch { /* private mode */ }
  }, [shipId]);

  useToursJsonLd(tours);

  useEffect(() => {
    api.get("/tours").then((r) => {
      setTours(r.data);
      const bookId = params.get("book");
      if (bookId) {
        const t = r.data.find((x) => x.id === bookId);
        if (t) setSelected(t);
      }
    }).catch(() => {});
    api.get("/gallery").then(({ data }) => {
      const c = {};
      (data || []).forEach((p) => { if (p.category === "guests" && p.trip_id) c[p.trip_id] = (c[p.trip_id] || 0) + 1; });
      setGuestCounts(c);
    }).catch(() => {});
    // Fetch taxi routes once so the Hub cards show live "from $XX" pricing.
    api.get("/taxi-services").then((r) => {
      const map = {};
      (r.data || []).forEach((s) => { map[s.id] = s; });
      setTaxiById(map);
    }).catch(() => {});
  }, [params]);

  // Sort client-side so the network trip stays a single /tours call. Featured
  // is the default because it lifts the highest-margin curated excursions.
  const sortedTours = useMemo(() => {
    const cmp = SORTS.find((s) => s.key === sortKey)?.cmp;
    return cmp ? [...tours].sort(cmp) : tours;
  }, [tours, sortKey]);

  // Annotate every tour with a `fitsPort` flag driven by the active cruise
  // ship's arrive→depart window minus a 90-minute safety buffer. Tours with
  // no parseable duration default to `true` so we never hide them by accident.
  // Also picks a `__bestFit` — the LONGEST tour that still fits — so the UI
  // can spotlight "if you only book one thing, do this" for cruise guests.
  const filteredTours = useMemo(() => {
    const budget = activeShip && activeShip.arrive
      ? Math.max(0, portWindowMinutes(activeShip) - PORT_BUFFER_MIN)
      : null;
    const annotated = sortedTours.map((t) => {
      const dur = parseDurationMinutes(t.duration);
      const fits = budget == null ? true : (dur === 0 || dur <= budget);
      return { ...t, __fits: fits, __minutes: dur };
    });
    // Find the longest tour that fits AND is featured/curated (has an
    // image_url). Cruise-guests default to "get the biggest experience I
    // can fit" so longest-fits-within-budget is the right heuristic.
    let bestId = null;
    if (budget != null) {
      const eligible = annotated.filter((t) => t.__fits && t.__minutes > 0 && t.image_url);
      if (eligible.length > 0) {
        eligible.sort((a, b) => b.__minutes - a.__minutes);
        bestId = eligible[0].id;
      }
    }
    const withBest = annotated.map((t) => ({ ...t, __bestFit: t.id === bestId }));
    return hideNotFitting ? withBest.filter((t) => t.__fits) : withBest;
  }, [sortedTours, activeShip, hideNotFitting]);

  const fittingCount = filteredTours.filter((t) => t.__fits).length;
  const bestFitTour = filteredTours.find((t) => t.__bestFit);

  return (
    <div data-testid="tours-page">
      <Seo
        title="Nassau Tours & Excursions Bahamas | Dolphin Encounters, Blue Lagoon Island, Atlantis — Rox"
        description="Book Nassau Bahamas tours & excursions — Dolphin Encounter at Blue Lagoon Island, Island Beach Day, Atlantis Aquaventure, Rose Island snorkeling, Cabbage Beach jet ski, ATV tours. Bahamas resident & tourist rates, ferry boat times, optional taxi to the Paradise Island ferry terminal."
        canonical="https://roxtaxi.com/tours"
        alternates={ALT}
        keywords="Nassau tours, Bahamas excursions, Blue Lagoon Island tour, Atlantis Nassau day pass, Rose Island snorkeling, Cabbage Beach jet ski, ATV tours Nassau, Paradise Island tours, Nassau shore excursions, cruise excursions Bahamas, Junkanoo party bus, Baha Mar day pass, book Nassau tour online, travel to Nassau Bahamas, Nassau travel guide, Nassau attractions, Nassau things to do, one day in Nassau, Nassau itinerary, Nassau layover tour, cruise stopover Nassau, Nassau honeymoon activities, Nassau family activities, Bahamas vacation excursions, Nassau tourism, visit Nassau, plan trip to Nassau, Nassau day trip ideas, Dolphin Encounters Nassau, Dolphin Encounter Blue Lagoon Island, dolphin encounter Bahamas price, dolphin encounter Nassau resident rate, Bahamas resident dolphin rate, meet dolphins Nassau, kids dolphin encounter Bahamas, Blue Lagoon Island tickets, Blue Lagoon Island beach day, Blue Lagoon Island ferry times, Blue Lagoon Island price, Blue Lagoon aquapark Nassau, Blue Lagoon Island lunch included, Paradise Island ferry terminal, One Marina Drive ferry, beach day and dolphin encounter combo, best excursion Nassau for kids, private island day trip Nassau, Nassau cruise excursion dolphins, taxi to Blue Lagoon ferry, things to do in Nassau with kids, Bahamas locals rate excursions"
        ogImage="https://roxtaxi.com/og-cover.jpg"
        jsonLd={{
          "@context": "https://schema.org",
          "@type": "ItemList",
          "@id": "https://roxtaxi.com/tours#catalog",
          "name": "Nassau Bahamas Tours & Excursions Catalog",
          "url": "https://roxtaxi.com/tours",
          "itemListElement": [
            { "@type": "ListItem", "position": 1, "item": { "@type": "TouristTrip", "name": "Blue Lagoon Island Beach Day Tour", "url": "https://roxtaxi.com/tours/blue-lagoon", "touristType": "family, couples, cruisers", "offers": { "@type": "Offer", "price": "89", "priceCurrency": "USD" } } },
            { "@type": "ListItem", "position": 2, "item": { "@type": "TouristTrip", "name": "Atlantis Paradise Island Aquaventure Day Pass", "url": "https://roxtaxi.com/tours/atlantis", "touristType": "family, couples", "offers": { "@type": "Offer", "price": "195", "priceCurrency": "USD" } } },
            { "@type": "ListItem", "position": 3, "item": { "@type": "TouristTrip", "name": "Baha Mar Resort Day Pass", "url": "https://roxtaxi.com/tours/baha-mar", "touristType": "couples, families", "offers": { "@type": "Offer", "price": "150", "priceCurrency": "USD" } } },
            { "@type": "ListItem", "position": 4, "item": { "@type": "TouristTrip", "name": "Cabbage Beach Jet Ski Rental (1hr)", "touristType": "adventure travellers", "offers": { "@type": "Offer", "price": "120", "priceCurrency": "USD" } } },
            { "@type": "ListItem", "position": 5, "item": { "@type": "TouristTrip", "name": "ATV Off-Road Tour of Nassau (with Lunch)", "touristType": "adventure travellers", "offers": { "@type": "Offer", "price": "149", "priceCurrency": "USD" } } },
            { "@type": "ListItem", "position": 6, "item": { "@type": "TouristTrip", "name": "Dolphin Encounter — Blue Lagoon Island (Lunch Included)", "url": "https://roxtaxi.com/tours", "touristType": "families, kids, couples, cruisers", "offers": [{ "@type": "Offer", "name": "Tourist rate", "price": "239.80", "priceCurrency": "USD" }, { "@type": "Offer", "name": "Bahamas resident rate", "price": "184.70", "priceCurrency": "USD" }] } },
            { "@type": "ListItem", "position": 7, "item": { "@type": "TouristTrip", "name": "Blue Lagoon Beach Day + Dolphin Encounter", "url": "https://roxtaxi.com/tours", "touristType": "families, couples, cruisers", "offers": [{ "@type": "Offer", "name": "Tourist rate", "price": "207.50", "priceCurrency": "USD" }, { "@type": "Offer", "name": "Bahamas resident rate", "price": "152.80", "priceCurrency": "USD" }] } },
            { "@type": "ListItem", "position": 8, "item": { "@type": "TouristTrip", "name": "Island Beach Day — Blue Lagoon Island (Lunch Included)", "url": "https://roxtaxi.com/tours", "touristType": "families, all ages", "offers": [{ "@type": "Offer", "name": "Tourist rate", "price": "154.90", "priceCurrency": "USD" }, { "@type": "Offer", "name": "Bahamas resident rate", "price": "86.00", "priceCurrency": "USD" }] } }
          ]
        }}
      />
      <section className="bg-gradient-to-br from-[#D4A94A] to-[#A88235] text-white py-24 relative overflow-hidden">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 relative z-10">
          <span className="text-xs tracking-[0.3em] uppercase text-white/80">Bahamas Excursions</span>
          <h1 className="serif text-6xl sm:text-7xl mt-3 leading-[0.9] max-w-4xl">Discover Nassau, <em className="italic">one landmark at a time</em>.</h1>
          <OnlineSaveBadge testid="tours-online-save-badge" />
          <p className="mt-6 text-white/85 max-w-xl leading-relaxed">
            Explore Nassau's must-see attractions — Ardastra, Atlantis, Blue Lagoon and Baha Mar — then pair with a curated
            excursion. Every taxi and tour is priced up-front by local operators.
            <span className="block mt-3 text-[11px] text-white/70 leading-snug" data-testid="processing-fee-disclosure">
              Bahamas VAT is added at checkout (city tours get a small processing fee instead).
            </span>
          </p>
        </div>
      </section>

      {/* Group discount hero — marketing angle for cruise groups, reunions, weddings.
          Sits between the amber hero and the destination hub so it's the first thing
          a 6+ pax visitor sees when they land on /tours. */}
      <section
        className="relative -mt-8 mx-4 sm:mx-6 lg:mx-10 rounded-[28px] overflow-hidden shadow-[0_30px_80px_-30px_rgba(11,25,44,0.55)] z-10"
        data-testid="groups-hero-banner"
      >
        <div
          className="relative bg-gradient-to-br from-[#0B192C] via-[#0B3B5C] to-[#0B192C] text-white px-6 sm:px-10 py-8 md:py-10"
        >
          {/* Gold sparkle background glow */}
          <div
            aria-hidden
            className="absolute inset-0 opacity-40 pointer-events-none"
            style={{ background: "radial-gradient(circle at 15% 30%, rgba(212,169,74,0.5), transparent 60%), radial-gradient(circle at 85% 70%, rgba(212,169,74,0.35), transparent 55%)" }}
          />
          <div className="relative grid md:grid-cols-[1fr_auto] gap-6 items-center">
            <div>
              <div className="inline-flex items-center gap-2 rounded-full bg-[#D4A94A]/20 border border-[#D4A94A]/40 px-3 py-1 text-[10px] tracking-[0.25em] uppercase font-bold text-[#F5D57B]">
                <Users className="w-3.5 h-3.5" /> Cruise Groups · Reunions · Weddings
              </div>
              <h2 className="serif text-3xl sm:text-4xl md:text-5xl leading-tight mt-3">
                Groups of 6+ <em className="italic text-[#F5D57B]">save 10%</em>
              </h2>
              <p className="text-white/80 mt-3 max-w-2xl text-sm sm:text-base leading-relaxed">
                Book any per-person Nassau tour with 6 or more paying passengers and we'll auto-apply a 10% group discount at checkout. Perfect for cruise-ship shore excursions, family reunions, bridal parties and corporate retreats. Kids under 3 always ride free.
              </p>
            </div>
            <div className="flex flex-col gap-3 md:min-w-[250px]" data-testid="groups-hero-picker">
              <div className="text-[10px] uppercase tracking-[0.22em] text-white/60 font-bold">
                How big is your group?
              </div>
              <div className="flex flex-wrap gap-2">
                {[6, 10, 20, 40].map((size) => (
                  <button
                    key={size}
                    type="button"
                    onClick={() => {
                      try { sessionStorage.setItem("rox_group_size", String(size)); } catch { /* ignore */ }
                      // Find the Nassau City Tour card (any per-person tour with $45 price + "City Tour" name)
                      // and click its Book button. Fallback: scroll to the tours grid.
                      const cards = Array.from(document.querySelectorAll("[data-testid='tour-card'], article, .tour-card"));
                      let target = null;
                      for (const el of cards) {
                        const txt = (el.textContent || "").toLowerCase();
                        if (txt.includes("nassau city tour") || txt.includes("city tour")) { target = el; break; }
                      }
                      if (!target) {
                        // fallback: use generic query
                        const all = Array.from(document.querySelectorAll("div, article"));
                        target = all.find((el) => {
                          const t = (el.textContent || "");
                          return t.startsWith("Nassau City Tour");
                        });
                      }
                      if (target) {
                        target.scrollIntoView({ behavior: "smooth", block: "center" });
                        setTimeout(() => {
                          const btn = Array.from(target.querySelectorAll("button, a")).find((b) => b.textContent.trim().toLowerCase().startsWith("book"));
                          if (btn) btn.click();
                        }, 850);
                      }
                    }}
                    data-testid={`groups-hero-size-${size}`}
                    className="px-4 py-2 rounded-full bg-white/10 border border-white/30 hover:bg-[#D4A94A] hover:text-[#0B192C] hover:border-[#D4A94A] font-black text-sm tracking-wide transition-colors active:scale-95"
                  >
                    {size === 40 ? "40+" : size}
                  </button>
                ))}
              </div>
              <a
                href="https://wa.me/12424322587?text=Hi%20Rox%2C%20we%27re%20a%20group%20of%20"
                target="_blank"
                rel="noopener noreferrer"
                data-testid="groups-hero-cta-whatsapp"
                className="inline-flex items-center justify-center gap-2 rounded-full bg-white/10 hover:bg-white/20 border border-white/30 text-white font-bold text-xs tracking-wide px-5 py-2.5 transition-colors"
              >
                Or ask on WhatsApp
              </a>
              <Link
                to="/cruise-groups-nassau"
                data-testid="groups-hero-cta-guide"
                className="text-[11px] text-white/60 hover:text-[#D4A94A] underline underline-offset-4 self-center transition-colors"
              >
                Full cruise-group guide →
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* ATTRACTION DISCOVERY HUB */}
      <section className="max-w-7xl mx-auto px-6 lg:px-10 pt-16 pb-8" data-testid="attractions-hub">
        <div className="flex items-end justify-between flex-wrap gap-4 mb-8">
          <div>
            <span className="inline-flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#D4A94A] font-bold">
              <Star className="w-3.5 h-3.5" /> Nassau's Must-See
            </span>
            <h2 className="serif text-4xl sm:text-5xl text-[#0B3B5C] mt-2 tracking-tight">
              Pick your <em className="italic font-black text-[#D4A94A]">destination</em>.
            </h2>
            <p className="text-[#64748B] mt-2 text-sm max-w-xl">
              Full guide + taxi routes + booking links to each attraction. Tap a card to see photos, hours, and fixed-fare pricing.
            </p>
          </div>
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5" data-testid="attractions-hub-grid">
          {HUB_ATTRACTIONS.map((a) => {
            const route = taxiById[a.cheapest_taxi_route_id];
            const fromPrice = route?.price;
            return (
              <Link
                to={`/tours/${a.slug}`}
                key={a.slug}
                data-testid={`hub-card-${a.slug}`}
                className="group relative overflow-hidden rounded-3xl bg-white border border-[#E2E8F0] hover:-translate-y-1 hover:shadow-[0_20px_50px_rgba(212,169,74,0.20)] transition-all"
              >
                <div className="aspect-[4/5] overflow-hidden relative">
                  <img
                    src={a.hero_image}
                    alt={a.name}
                    className="photo-enhance w-full h-full object-cover group-hover:scale-105 transition-transform duration-700"
                    style={{ filter: "brightness(1.04) contrast(1.05) saturate(1.12)" }}
                    loading="lazy"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-[#0B192C] via-[#0B192C]/25 to-transparent" />
                  {fromPrice && (
                    <div className="absolute top-3 right-3 glass rounded-full px-3 py-1 text-xs font-semibold text-[#0B3B5C] flex items-center gap-1" data-testid={`hub-card-price-${a.slug}`}>
                      <Car className="w-3 h-3 text-[#D4A94A]" />
                      Taxi from ${fromPrice}
                    </div>
                  )}
                  <div className="absolute bottom-0 left-0 right-0 p-5 text-white">
                    <span className="inline-flex items-center gap-1 text-[10px] font-bold tracking-widest uppercase text-[#D4A94A] drop-shadow">
                      <MapPin className="w-3 h-3" /> {a.kicker}
                    </span>
                    <h3 className="serif text-2xl leading-tight mt-1" style={{ textShadow: "0 4px 20px rgba(0,0,0,0.55)" }}>
                      {a.name}
                    </h3>
                    <p className="text-xs text-white/80 mt-1.5 leading-relaxed line-clamp-2">{a.tagline}</p>
                    <div className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[#D4A94A] group-hover:text-white transition-colors">
                      Explore attraction <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
                    </div>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      </section>

      {/* Add-on transfer banner — every excursion can be paired with Rox taxi pickup/dropoff. */}
      <div className="bg-[#0B3B5C] text-white" data-testid="tours-transfer-banner">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 py-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-full bg-[#D4A94A] text-[#0B192C] flex items-center justify-center">
              <Car className="w-4 h-4" />
            </div>
            <div className="text-sm">
              <span className="font-semibold">Add Rox taxi pickup &amp; dropoff to any excursion</span>
              <span className="text-white/70"> — hotel, LPIA, cruise port. Booked & tracked in one flow.</span>
            </div>
          </div>
          <a
            href="/taxi"
            data-testid="tours-transfer-cta"
            className="text-xs font-semibold text-[#D4A94A] hover:text-white underline decoration-dotted underline-offset-4"
          >
            See taxi rates →
          </a>
        </div>
      </div>

      <section className="max-w-7xl mx-auto px-6 lg:px-10 pt-14 pb-8">
        <div className="mb-6">
          <span className="inline-flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#D4A94A] font-bold">
            <Clock className="w-3.5 h-3.5" /> Curated Excursions
          </span>
          <h2 className="serif text-4xl sm:text-5xl text-[#0B3B5C] mt-2 tracking-tight">
            Full-day <em className="italic font-black text-[#D4A94A]">tours & adventures</em>.
          </h2>
        </div>

        {/* Cruise-ship filter — picks the guest's ship and auto-suggests
            excursions that fit inside their port window (arrival → all-aboard
            minus a 90-minute transfer + boarding buffer). */}
        <CruiseShipPicker
          shipId={shipId}
          setShipId={setShipId}
          activeShip={activeShip}
          fittingCount={fittingCount}
          totalCount={sortedTours.length}
          hideNotFitting={hideNotFitting}
          setHideNotFitting={setHideNotFitting}
          bestFitTour={bestFitTour}
          onPickBestFit={(t) => setSelected(t)}
        />

        {/* Cruise-ship bundles — only surfaces when the guest picked a ship
            AND at least one bundle fits their port window. Tapping a bundle
            drops the guest into a booking flow for the highlighted tour;
            future work: batch-book all three in one transaction. */}
        {activeShip?.arrive && (
          <CruiseBundlesStrip
            tours={tours}
            activeShip={activeShip}
            onPick={(bundle, hero) => setSelected(hero)}
          />
        )}

        <div className="flex items-center justify-between flex-wrap gap-3">
          <div className="text-sm text-[#64748B]" data-testid="tours-count">
            <span className="font-semibold text-[#0B3B5C]">{filteredTours.length}</span> excursion{filteredTours.length === 1 ? "" : "s"}
            {activeShip?.arrive && (
              <span className="ml-2 text-[11px] text-[#D4A94A]">· <span className="font-bold">{fittingCount}</span> fit your port hours</span>
            )}
          </div>
          <div className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-white p-1 text-xs" data-testid="tours-sort">
            <ArrowUpDown className="w-3.5 h-3.5 text-[#64748B] ml-2" />
            {SORTS.map((s) => (
              <button
                key={s.key}
                type="button"
                onClick={() => setSortKey(s.key)}
                data-testid={`tours-sort-${s.key}`}
                className={`px-3 py-1.5 rounded-full font-semibold transition-colors ${sortKey === s.key ? "bg-[#0B3B5C] text-white" : "text-[#0B3B5C] hover:bg-[#F1F5F9]"}`}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
      </section>

      {[["blue-lagoon", filteredTours.filter((t) => t.ticket_only)], ["all", filteredTours.filter((t) => !t.ticket_only)]].map(([g, list]) => list.length > 0 && (
      <div key={g}>
      {g === "blue-lagoon" && (
        <div className="max-w-7xl mx-auto px-6 lg:px-10 pb-6" data-testid="blue-lagoon-section">
          <div className="rounded-3xl bg-[#0B3B5C] text-white px-6 sm:px-10 py-8 relative overflow-hidden">
            <div className="absolute -right-16 -top-16 w-64 h-64 rounded-full bg-[#2BB3C0]/20 blur-3xl" />
            <span className="inline-flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#D4A94A] font-bold"><Waves className="w-3.5 h-3.5" /> Blue Lagoon Island · Dolphin Encounters</span>
            <h2 className="serif text-3xl sm:text-4xl mt-2 tracking-tight relative">Dolphins, beaches & <em className="italic text-[#D4A94A]">island days</em>.</h2>
            <p className="text-sm text-white/75 mt-3 max-w-2xl relative">Book your Blue Lagoon Island tickets with us — resident and tourist rates, boat times at 8:30, 10:30, 1:30 & 3:30, and an optional Rox taxi to the Paradise Island ferry terminal.</p>
          </div>
        </div>
      )}
      <section className={`max-w-7xl mx-auto px-6 lg:px-10 grid md:grid-cols-2 lg:grid-cols-3 gap-8 ${g === "all" ? "pb-24" : "pb-16"}`} data-testid={`tours-grid-${g}`}>
        {list.map((t) => (
          <div key={t.id} className={`group rounded-2xl overflow-hidden bg-white border transition-transform relative ${t.__fits ? "border-[#E2E8F0] hover:-translate-y-1 hover:shadow-[0_20px_50px_rgba(212,169,74,0.15)]" : "border-dashed border-[#E2E8F0] opacity-70"} ${t.__bestFit ? "ring-2 ring-[#D4A94A] shadow-[0_20px_50px_rgba(212,169,74,0.25)]" : ""}`} data-testid={`tour-card-${t.id}`}>
            {t.__bestFit && (
              <div
                className="absolute -top-3 left-4 z-10 rounded-full bg-[#D4A94A] text-[#0B192C] text-[10px] font-black uppercase tracking-widest px-3 py-1 shadow-[0_4px_12px_rgba(212,169,74,0.5)]"
                data-testid={`tour-best-fit-ribbon-${t.id}`}
              >
                ⭐ Best fit for your port
              </div>
            )}
            <div className={`aspect-[4/3] overflow-hidden relative ${t.id === "junkanoo-party-bus" ? "bg-gradient-to-br from-[#0B3B5C] to-[#0B192C]" : ""}`}>
              <img
                src={cdn(t.image_url, { w: 800 })}
                srcSet={cdnSrcSet(t.image_url, [400, 800, 1200])}
                sizes="(min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw"
                alt={t.name}
                loading="lazy"
                decoding="async"
                className={`w-full h-full ${t.id === "junkanoo-party-bus" ? "object-contain p-2 scale-125" : "object-cover"} group-hover:scale-105 transition-transform duration-500`}
              />
              <div className="absolute bottom-3 left-3 glass rounded-full px-3 py-1 text-xs text-[#0B3B5C] font-semibold flex items-center gap-1">
                <Clock className="w-3 h-3" /> {t.duration}
              </div>
              {activeShip?.arrive && t.__fits && (
                <div
                  className="absolute top-3 left-3 inline-flex items-center gap-1 rounded-full bg-[#059669] text-white text-[10px] font-black uppercase tracking-widest px-2.5 py-1 shadow-md"
                  data-testid={`tour-fits-badge-${t.id}`}
                  title={`Fits your ${activeShip.line} port window`}
                >
                  <CheckCircle2 className="w-3 h-3" /> Fits your port
                </div>
              )}
              {activeShip?.arrive && !t.__fits && (
                <div
                  className="absolute top-3 left-3 inline-flex items-center gap-1 rounded-full bg-[#DC2626] text-white text-[10px] font-black uppercase tracking-widest px-2.5 py-1 shadow-md"
                  data-testid={`tour-no-fit-badge-${t.id}`}
                  title="Tour is longer than your ship's port window minus 90-min boarding buffer"
                >
                  Too long for port
                </div>
              )}
              <ShareTourButton tour={t} />
              {guestCounts[t.id] > 0 && (
                <Link to={`/gallery?tour=${t.id}`} onClick={(e) => e.stopPropagation()} className="absolute bottom-3 right-3 inline-flex items-center gap-1 rounded-full bg-[#0B192C]/80 backdrop-blur text-white text-[11px] font-semibold px-3 py-1 hover:bg-[#0B192C]" data-testid={`tour-guest-photos-link-${t.id}`}>
                  <Camera className="w-3 h-3 text-[#D4A94A]" /> {guestCounts[t.id]} guest photo{guestCounts[t.id] > 1 ? "s" : ""}
                </Link>
              )}
            </div>
            <div className="p-6">
              <h3 className="serif text-2xl text-[#0B3B5C] leading-tight">{t.name}</h3>
              <p className="text-sm text-[#64748B] mt-2 leading-relaxed">{t.description}</p>
              {t.age_requirement && (
                <div
                  className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-[#0B3B5C]/5 border border-[#0B3B5C]/15 px-3 py-1 text-[11px] font-semibold text-[#0B3B5C]"
                  data-testid={`tour-age-req-${t.id}`}
                >
                  <Users className="w-3.5 h-3.5 text-[#D4A94A]" />
                  {t.age_requirement}
                </div>
              )}
              {Array.isArray(t.includes) && t.includes.length > 0 && (
                <div
                  className="mt-4 rounded-xl bg-[#FBF7EF] border border-[#D4A94A]/30 p-3"
                  data-testid={`tour-includes-${t.id}`}
                >
                  <div className="text-[10.5px] tracking-[0.2em] uppercase text-[#0B3B5C] font-black mb-1.5">
                    What's included
                  </div>
                  <ul className="space-y-1 text-[12.5px] text-[#334155] leading-snug">
                    {t.includes.map((inc, idx) => (
                      <li key={idx} className="flex items-start gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-[#059669] shrink-0 mt-0.5" />
                        <span>{inc}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              <div className="mt-6 flex items-center justify-between">
                <PromoPrice price={t.price} promo={t.promo} />
                <button
                  onClick={() => setSelected(t)}
                  data-testid={`tour-book-btn-${t.id}`}
                  className="btn-shine inline-flex items-center gap-1 rounded-full bg-[#0B3B5C] text-white px-5 py-2.5 text-sm font-semibold hover:bg-[#132a4a] active:scale-95"
                >
                  Book <ArrowRight className="w-4 h-4" />
                </button>
              </div>
              {t.external_booking_url && (
                <a
                  href={t.external_booking_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  data-testid={`tour-external-btn-${t.id}`}
                  className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-[#0B3B5C]/70 hover:text-[#D4A94A] transition-colors group/ext"
                  title="Book directly on the official operator site"
                >
                  <span className="underline decoration-dotted underline-offset-4">Or book on official operator site</span>
                  <ExternalLink className="w-3 h-3 group-hover/ext:translate-x-0.5 transition-transform" />
                </a>
              )}
              <div
                className="mt-3 pt-3 border-t border-dashed border-[#E2E8F0] flex items-center gap-1.5 text-[11px] text-[#64748B]"
                data-testid={`tour-transfer-note-${t.id}`}
              >
                <Car className="w-3.5 h-3.5 text-[#D4A94A]" />
                <span>
                  {t.ticket_only ? (
                    <><span className="font-semibold text-[#0B3B5C]">Ticket only</span> — add a Rox taxi to the ferry terminal at checkout, priced by distance.</>
                  ) : (
                    <><span className="font-semibold text-[#0B3B5C]">Add taxi pickup &amp; dropoff</span> — from $20 each way. Select at checkout.</>
                  )}
                </span>
              </div>
            </div>
          </div>
        ))}
      </section>
      </div>
      ))}

      <SeoFaq testid="tours-faq" eyebrow="Good to know" title="Dolphin Encounters & Nassau tours — FAQ" faqs={TOUR_FAQS}
        intro="Looking for the best things to do in Nassau, Bahamas? Book a Dolphin Encounter at Blue Lagoon Island, a full Island Beach Day with lunch and the inflatable aquapark, Atlantis Aquaventure, Rose Island snorkeling, Exuma day trips, jet skis on Cabbage Beach or an ATV adventure — with Rox Taxi Service & Tours handling your ride from the airport, cruise port, hotel or Airbnb anywhere on New Providence and Paradise Island." />

      {selected && (
        <BookingModal
          item={selected}
          serviceType="tour"
          onClose={() => setSelected(null)}
          extraFields={(form, setForm) => (
            <div className="grid sm:grid-cols-2 gap-4">
              <Field label="Hotel / Pickup location" val={form.pickup_location} on={(e) => setForm({ ...form, pickup_location: e.target.value })} testid="tour-pickup" />
            </div>
          )}
        />
      )}
    </div>
  );
}


// ── Cruise Ship Picker ─────────────────────────────────────────────────
// Standalone so the filter UI can be dropped in above the sort row without
// bloating the main Tours component. Fully controlled — parent owns state.
function CruiseBundlesStrip({ tours, activeShip, onPick }) {
  // Compute the usable port budget in minutes minus buffer.
  const budget = Math.max(0, portWindowMinutes(activeShip) - PORT_BUFFER_MIN);
  // For each bundle: resolve tour objects, compute total price, mark whether
  // it fits the port window, filter out bundles missing any tour.
  const resolved = useMemo(() => {
    const byId = Object.fromEntries(tours.map((t) => [t.id, t]));
    return CRUISE_BUNDLES.map((b) => {
      const items = b.tour_ids.map((id) => byId[id]).filter(Boolean);
      if (items.length !== b.tour_ids.length) return null;
      const raw = items.reduce((s, t) => s + Number(t.price || 0), 0);
      const bundle_price = Math.round(raw * (1 - b.save_pct / 100));
      const savings = Math.round(raw - bundle_price);
      const hero = byId[b.hero_id] || items[0];
      return {
        ...b,
        items,
        raw,
        bundle_price,
        savings,
        hero,
        fits: b.total_minutes <= budget,
      };
    }).filter(Boolean);
  }, [tours, budget]);

  if (resolved.length === 0) return null;

  return (
    <div className="mb-6" data-testid="cruise-bundles-strip">
      <div className="flex items-center justify-between mb-3">
        <div className="text-[10px] tracking-[0.28em] uppercase text-[#D4A94A] font-black">
          One-tap cruise-day bundles
        </div>
        <div className="text-[11px] text-[#64748B]">
          Save 10% vs booking each tour individually
        </div>
      </div>
      <div className="grid md:grid-cols-3 gap-4">
        {resolved.map((b) => (
          <button
            key={b.id}
            type="button"
            onClick={() => onPick && onPick(b, b.hero)}
            disabled={!b.fits}
            data-testid={`bundle-card-${b.id}`}
            className={`text-left rounded-2xl overflow-hidden border transition-all group ${
              b.fits
                ? "border-[#D4A94A]/40 bg-white hover:border-[#D4A94A] hover:shadow-[0_20px_50px_rgba(212,169,74,0.25)] hover:-translate-y-1"
                : "border-dashed border-[#E2E8F0] bg-[#FBF7EF] opacity-60 cursor-not-allowed"
            }`}
          >
            <div className="aspect-[16/9] overflow-hidden relative">
              <img
                src={cdn(b.hero.image_url, { w: 800 })}
                alt={b.name}
                loading="lazy"
                decoding="async"
                className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-500"
              />
              <div className="absolute top-3 left-3 rounded-full bg-[#D4A94A] text-[#0B192C] text-[10px] font-black uppercase tracking-widest px-2.5 py-1 shadow-md">
                Bundle · Save ${b.savings}
              </div>
              {!b.fits && (
                <div className="absolute inset-0 bg-black/50 flex items-center justify-center">
                  <span className="text-white text-xs font-bold uppercase tracking-widest">Too long for {activeShip?.line || 'your ship'}</span>
                </div>
              )}
            </div>
            <div className="p-4">
              <div className="serif text-lg text-[#0B3B5C] leading-tight">{b.name}</div>
              <div className="text-[12px] text-[#64748B] mt-1">{b.tagline}</div>
              <div className="mt-3 flex items-baseline gap-2">
                <span className="text-2xl font-black text-[#0B3B5C]">${b.bundle_price}</span>
                <span className="text-xs text-[#94a3b8] line-through">${b.raw}</span>
                <span className="ml-auto text-[10px] tracking-widest uppercase font-bold text-[#D4A94A]">
                  {(b.total_minutes / 60).toFixed(1)}h total
                </span>
              </div>
              <ul className="mt-3 space-y-1 text-[12px] text-[#0B3B5C]">
                {b.items.map((t) => (
                  <li key={t.id} className="flex items-start gap-1.5">
                    <CheckCircle2 className="w-3.5 h-3.5 text-[#059669] shrink-0 mt-0.5" />
                    <span className="line-clamp-1">{t.name}</span>
                  </li>
                ))}
              </ul>
              {b.fits && (
                <div className="mt-3 text-[11px] font-bold text-[#D4A94A] inline-flex items-center gap-1">
                  Start booking <ArrowRight className="w-3.5 h-3.5 group-hover:translate-x-0.5 transition-transform" />
                </div>
              )}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}


// One-tap "share this tour" — pushes the /api/og/tour/<id> URL to the
// native share sheet (or clipboard) so WhatsApp / Facebook / Twitter link
// previews render the bespoke OG image + name + price instead of the
// generic site logo.
function ShareTourButton({ tour }) {
  const [busy, setBusy] = useState(false);
  const share = async (e) => {
    e.preventDefault(); e.stopPropagation();
    if (busy) return;
    setBusy(true);
    const shareUrl = `${window.location.origin}/api/og/tour/${tour.id}`;
    const payload = {
      title: tour.name,
      text: `${tour.name}${tour.price ? ` — from $${tour.price}` : ""} · Rox Taxi Bahamas`,
      url: shareUrl,
    };
    try {
      if (navigator.share) {
        await navigator.share(payload);
      } else {
        await navigator.clipboard.writeText(shareUrl);
        toast.success("Link copied — paste anywhere for a proper preview card.");
      }
    } catch {
      /* user cancelled */
    } finally {
      setBusy(false);
    }
  };
  return (
    <button
      type="button"
      onClick={share}
      disabled={busy}
      data-testid={`tour-share-${tour.id}`}
      className="absolute top-3 right-3 w-9 h-9 rounded-full bg-white/90 backdrop-blur text-[#0B3B5C] flex items-center justify-center hover:bg-white active:scale-95 shadow-md z-10"
      title="Share this tour — link preview shows the actual excursion"
      aria-label="Share this tour"
    >
      <Share2 className="w-4 h-4" />
    </button>
  );
}


function CruiseShipPicker({ shipId, setShipId, activeShip, fittingCount, totalCount, hideNotFitting, setHideNotFitting, bestFitTour, onPickBestFit }) {
  const budget = activeShip && activeShip.arrive
    ? Math.max(0, portWindowMinutes(activeShip) - PORT_BUFFER_MIN)
    : null;
  const budgetHours = budget != null ? (budget / 60).toFixed(1) : null;

  return (
    <div
      className="mb-6 rounded-2xl border border-[#D4A94A]/30 bg-gradient-to-r from-[#0B3B5C] via-[#0B192C] to-[#0B192C] text-white p-5 sm:p-6"
      data-testid="cruise-ship-picker"
    >
      <div className="flex items-start gap-4 flex-wrap">
        <div className="w-11 h-11 rounded-xl bg-[#D4A94A]/20 text-[#D4A94A] flex items-center justify-center flex-shrink-0">
          <Ship className="w-5 h-5" />
        </div>
        <div className="flex-1 min-w-[260px]">
          <div className="text-[10px] tracking-[0.32em] uppercase text-[#D4A94A] font-black">
            Cruising in? Pick your ship
          </div>
          <div className="serif text-lg sm:text-xl leading-tight mt-1">
            We'll auto-flag every excursion that fits your port hours.
          </div>
          <div className="mt-3 flex items-center gap-2 flex-wrap">
            <select
              value={shipId}
              onChange={(e) => setShipId(e.target.value)}
              data-testid="cruise-ship-select"
              aria-label="Cruise ship"
              className="rounded-full bg-white text-[#0B192C] text-sm font-semibold px-4 py-2 pr-9 border border-white/20 focus:outline-none focus:ring-2 focus:ring-[#D4A94A] cursor-pointer"
            >
              <option value="">— Choose your ship —</option>
              {CRUISE_SHIPS.map((s) => (
                <option key={s.id} value={s.id}>{s.label}</option>
              ))}
            </select>
            {shipId && (
              <button
                type="button"
                onClick={() => { setShipId(""); setHideNotFitting(false); }}
                data-testid="cruise-ship-clear"
                className="inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-widest text-white/70 hover:text-white bg-white/10 border border-white/20 rounded-full px-3 py-1.5"
              >
                <XIcon className="w-3 h-3" /> Clear
              </button>
            )}
          </div>

          {activeShip?.arrive && (
            <div className="mt-3 flex items-center gap-3 flex-wrap text-[12px]">
              <span className="rounded-full bg-white/10 border border-white/20 px-3 py-1">
                Arrive <span className="font-bold text-[#D4A94A]">{activeShip.arrive}</span>
                <span className="mx-2 text-white/40">→</span>
                All-aboard <span className="font-bold text-[#D4A94A]">{activeShip.depart}</span>
              </span>
              <span className="rounded-full bg-[#059669]/20 border border-[#059669]/40 text-[#6EE7B7] px-3 py-1 font-bold">
                {fittingCount} of {totalCount} tours fit
              </span>
              <span className="text-white/60 text-[11px]">
                Usable window: <span className="text-white font-bold">{budgetHours}h</span> (after 90-min boarding buffer)
              </span>
            </div>
          )}

          {activeShip?.arrive && (
            <label className="mt-3 inline-flex items-center gap-2 text-[12px] text-white/80 cursor-pointer select-none" data-testid="cruise-ship-hide-toggle">
              <input
                type="checkbox"
                checked={hideNotFitting}
                onChange={(e) => setHideNotFitting(e.target.checked)}
                className="accent-[#D4A94A]"
              />
              Hide tours that don't fit
            </label>
          )}
        </div>
      </div>

      {/* Best-fit recommendation — the longest tour that still fits inside
          the selected ship's port window. Only surfaces when a ship is
          picked AND we found a viable pick. */}
      {activeShip?.arrive && bestFitTour && (
        <div
          className="mt-4 rounded-xl bg-[#D4A94A]/12 border border-[#D4A94A]/40 p-4 flex items-center gap-4 flex-wrap"
          data-testid="cruise-ship-best-fit"
        >
          <div className="w-14 h-14 rounded-lg overflow-hidden flex-shrink-0 ring-2 ring-[#D4A94A]">
            <img src={cdn(bestFitTour.image_url, { w: 112 })} alt={bestFitTour.name} loading="lazy" className="w-full h-full object-cover" />
          </div>
          <div className="flex-1 min-w-[200px]">
            <div className="text-[10px] tracking-[0.3em] uppercase text-[#D4A94A] font-black">
              ⭐ Best fit for your port window
            </div>
            <div className="serif text-white text-base sm:text-lg leading-tight mt-1">{bestFitTour.name}</div>
            <div className="text-[11px] text-white/70 mt-1">
              <Clock className="w-3 h-3 inline mr-1" />{bestFitTour.duration}
              <span className="mx-2 text-white/40">·</span>
              from <span className="font-bold text-[#D4A94A]">${bestFitTour.price}</span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onPickBestFit?.(bestFitTour)}
            data-testid="cruise-ship-best-fit-book"
            className="rounded-full bg-[#D4A94A] text-[#0B192C] font-black text-xs px-4 py-2.5 hover:bg-[#E5BC5A] active:scale-95 inline-flex items-center gap-1.5"
          >
            Book this <ArrowRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}
    </div>
  );
}
