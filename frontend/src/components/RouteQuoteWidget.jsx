import { useEffect, useMemo, useState } from "react";
import { api, money } from "../lib/api";
import { splitPlaces, matchesPlace } from "../lib/placeGroups";
import PlaceSearch from "./PlaceSearch";
import { ArrowRight, ArrowLeftRight, Loader2, CheckCircle2, MapPin, Info, Send } from "lucide-react";
import { toast } from "sonner";
import { isQuoteMode } from "./QuoteModeBanner";
import { PinLocationButtons } from "./PinLocationButtons";

/**
 * Custom route quote — user picks From + To, we call /api/taxi/quote and
 * either show the matched flat fare or fall through to a "Request a quote"
 * form for routes we haven't priced.
 *
 * Props:
 *  - services: array of taxi services (used to find the matched item for booking)
 *  - onBook: (service) => void, opens the shared BookingModal on the parent
 */
export default function RouteQuoteWidget({ services, onBook }) {
  const [locations, setLocations] = useState([]);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [quote, setQuote] = useState(null); // {matched, service?, fallback?, message?}
  const [loading, setLoading] = useState(false);
  // First-paint nudge for the swap arrow — fades out after 3s so it never
  // becomes visual noise for returning users. Dismissed immediately once the
  // user actually picks a location (they've clearly engaged).
  const [showSwapHint, setShowSwapHint] = useState(true);
  const [stops, setStops] = useState([]);
  const [multi, setMulti] = useState(null);
  const hasStops = stops.length > 0;
  const labelOf = (tag) => locations.find((l) => l.tag === tag)?.label || tag;

  useEffect(() => {
    api.get("/taxi/locations").then((r) => setLocations(r.data || [])).catch(() => {});
  }, []);

  // 3-second fade-out timer for the swap-direction hint.
  useEffect(() => {
    if (!showSwapHint) return;
    const t = setTimeout(() => setShowSwapHint(false), 3000);
    return () => clearTimeout(t);
  }, [showSwapHint]);

  // Kill the hint the moment the user selects anything — they're engaged.
  useEffect(() => { if (from || to) setShowSwapHint(false); }, [from, to]);

  const canQuote = from && to && from !== to;

  const runQuote = async () => {
    if (!canQuote) return;
    setLoading(true); setQuote(null);
    try {
      const fromLoc = locations.find((l) => l.tag === from);
      const toLoc = locations.find((l) => l.tag === to);
      const fromLabel = fromLoc?.label || from;
      const toLabel = toLoc?.label || to;
      const { data } = await api.post("/taxi/quote", {
        from_location: fromLabel,
        to_location: toLabel,
      });
      if (!data.matched && data.reason !== "same_location") {
        const { data: dq } = await api.post("/taxi/custom-quote", { from_location: fromLabel, to_location: toLabel }).catch(() => ({ data: null }));
        if (dq?.ok && dq.service) data.distance = { ...dq, fromLabel, toLabel };
      }
      setQuote(data);
    } catch {
      toast.error("Couldn't fetch quote. Please try again.");
    } finally { setLoading(false); }
  };

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { if (canQuote && !hasStops) runQuote(); }, [from, to, hasStops]);

  const stopsKey = JSON.stringify([from, ...stops, to]);
  useEffect(() => {
    if (!hasStops) { setMulti(null); return undefined; }
    if (!from || !to || stops.some((s) => !s)) { setMulti({ ok: false, pending: true }); return undefined; }
    setMulti({ loading: true });
    const t = setTimeout(() => {
      api.post("/taxi/multi-quote", { points: [from, ...stops, to].map(labelOf), passengers: 2 })
        .then((r) => setMulti(r.data)).catch(() => setMulti({ ok: false, error: "Couldn't price this trip." }));
    }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stopsKey, hasStops, locations]);

  const bookMulti = () => {
    const legs = multi?.legs || [];
    const svc = services?.find((s) => legs.some((l) => l.service_id === s.id)) || services?.[0];
    if (!svc) return;
    onBook?.({ service: svc, pickup: labelOf(from), dropoff: labelOf(to), stops: stops.map(labelOf) });
  };

  const swap = () => { const a = from; setFrom(to); setTo(a); };

  const bookMatched = () => {
    const matchedId = quote?.service?.id;
    if (!matchedId) return;
    const svc = services?.find((s) => s.id === matchedId) || quote.service;
    const fromLabel = locations.find((l) => l.tag === (quote.direction === "reverse" ? quote.to_tag : quote.from_tag))?.label || "";
    const toLabel = locations.find((l) => l.tag === (quote.direction === "reverse" ? quote.from_tag : quote.to_tag))?.label || "";
    onBook?.({ service: svc, pickup: fromLabel, dropoff: toLabel });
  };

  const bookHourly = () => {
    if (!quote?.fallback) return;
    const svc = services?.find((s) => s.id === quote.fallback.id) || quote.fallback;
    const fromLabel = locations.find((l) => l.tag === from)?.label || "";
    const toLabel = locations.find((l) => l.tag === to)?.label || "";
    onBook?.({ service: svc, pickup: fromLabel, dropoff: toLabel });
  };

  return (
    <section
      className="max-w-7xl mx-auto px-6 lg:px-10 pt-20"
      data-testid="taxi-route-quote-section"
    >
      <div className="rounded-[28px] overflow-hidden border border-white/60 shadow-[0_25px_60px_rgba(11,25,44,0.10)] backdrop-blur-xl"
        style={{ background: "linear-gradient(145deg, rgba(255,255,255,0.98) 0%, rgba(251,247,239,0.92) 100%)" }}
      >
        <div className="h-1 w-full bg-gradient-to-r from-transparent via-[#D4A94A] to-transparent" />
        <div className="p-7 lg:p-10">
          <div className="flex items-center gap-3">
            <span className="w-8 h-[1px] bg-[#D4A94A]" />
            <span className="text-[10px] tracking-[0.35em] uppercase font-black text-[#D4A94A]">Fare check</span>
          </div>
          <h2 className="serif text-4xl sm:text-5xl text-[#0B3B5C] font-bold leading-[1.02] mt-3">
            Pick your <em className="italic text-[#D4A94A]">destination</em>.
          </h2>
          <p className="text-sm text-[#64748B] mt-2 max-w-xl leading-relaxed">
            Choose any two Nassau or Paradise Island locations and we'll show the fixed fare instantly. Route not listed? Send us a one-click custom quote request.
          </p>

          {/* From / Swap / To */}
          <div className="mt-8 grid grid-cols-1 md:grid-cols-[1fr_auto_1fr] gap-3 md:gap-4 items-end">
            <LocationSelect label="From" tag="from" value={from} onChange={setFrom} locations={locations} exclude={to} />
            <button
              type="button"
              onClick={swap}
              disabled={!from && !to}
              data-testid="quote-swap-btn"
              className="mx-auto md:mb-2 w-11 h-11 rounded-full border border-[#EFE7D5] bg-white hover:border-[#D4A94A] hover:bg-[#D4A94A]/10 text-[#0B3B5C] hover:text-[#D4A94A] flex items-center justify-center transition-all disabled:opacity-40"
              title="Swap direction"
              aria-label="Swap"
            >
              <ArrowLeftRight className="w-4 h-4" />
            </button>
            <LocationSelect label="To" tag="to" value={to} onChange={setTo} locations={locations} exclude={from} />
          </div>

          <RouteStops stops={stops} setStops={setStops} locations={locations} />

          {/* First-paint swap-arrow nudge — fades out after 3s. */}
          <div
            aria-hidden={!showSwapHint}
            data-testid="quote-swap-hint"
            className={`mt-2 flex items-center gap-2 text-[11px] tracking-widest uppercase text-[#94a3b8] transition-opacity duration-700 ${showSwapHint ? "opacity-100" : "opacity-0 pointer-events-none"}`}
          >
            <ArrowLeftRight className="w-3 h-3 text-[#D4A94A] animate-pulse" />
            <span className="font-semibold">Tip:</span>
            <span>Tap the arrows to swap direction for round-trip fares.</span>
          </div>

          {/* Result */}
          <div className="mt-6 min-h-[80px]" data-testid="quote-result">
            {hasStops && <MultiResult multi={multi} onBook={bookMulti} />}
            {!hasStops && loading && (
              <div className="flex items-center gap-2 text-sm text-[#64748B]" data-testid="quote-loading">
                <Loader2 className="w-4 h-4 animate-spin" /> Fetching your fare…
              </div>
            )}

            {!hasStops && !loading && !canQuote && (
              <div className="text-sm text-[#94a3b8]" data-testid="quote-empty">Pick two locations to see your fare.</div>
            )}

            {!hasStops && !loading && quote?.matched && (
              <div className="rounded-2xl border border-[#D4A94A]/40 bg-[#D4A94A]/8 p-5 flex flex-wrap items-center justify-between gap-4"
                style={{ backgroundColor: "rgba(212,169,74,0.08)" }} data-testid="quote-matched">
                <div className="flex items-start gap-3">
                  <span className="w-10 h-10 rounded-full bg-[#D4A94A] text-white flex items-center justify-center shrink-0">
                    <CheckCircle2 className="w-5 h-5" />
                  </span>
                  <div>
                    <div className="text-[10px] tracking-[0.28em] uppercase text-[#8a6b1f] font-black">Fixed fare</div>
                    <div className="serif text-xl text-[#0B3B5C] mt-1">{quote.service.name}</div>
                    <div className="text-xs text-[#64748B] mt-1">First 2 passengers · +$5 per extra passenger</div>
                  </div>
                </div>
                <div className="flex items-center gap-4">
                  <div className="text-right">
                    <div className="mono text-4xl font-black tracking-tight bg-clip-text text-transparent" style={{ backgroundImage: "linear-gradient(135deg,#E86A3C 0%,#F59E0B 55%,#D4A94A 100%)" }} data-testid="quote-price">{money(quote.service.price)}</div>
                    <div className="text-[10px] tracking-[0.22em] uppercase text-[#64748B] font-semibold mt-1">Flat rate</div>
                  </div>
                  <button
                    onClick={bookMatched}
                    data-testid="quote-book-btn"
                    className="btn-shine inline-flex items-center gap-2 rounded-full bg-[#E86A3C] hover:bg-[#d55a30] text-white px-6 py-3 text-sm font-semibold shadow-[0_10px_25px_rgba(232,106,60,0.35)]"
                  >
                    Book this route <ArrowRight className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}

            {!hasStops && !loading && quote && !quote.matched && quote.distance && (
              <div className="rounded-2xl border border-[#D4A94A]/40 p-5 flex flex-wrap items-center justify-between gap-4"
                style={{ backgroundColor: "rgba(212,169,74,0.08)" }} data-testid="quote-distance">
                <div>
                  <div className="text-[10px] tracking-[0.28em] uppercase text-[#8a6b1f] font-black">Distance fare</div>
                  <div className="serif text-xl text-[#0B3B5C] mt-1">{quote.distance.fromLabel} → {quote.distance.toLabel}</div>
                  <div className="text-xs text-[#64748B] mt-1">{quote.distance.km} km × ${quote.distance.per_km} + ${quote.distance.base} base · first 2 passengers · +$5 per extra passenger</div>
                </div>
                <div className="flex items-center gap-4">
                  <div className="mono text-4xl font-black text-[#E86A3C]" data-testid="quote-distance-price">{money(quote.distance.fare)}</div>
                  <button onClick={() => onBook?.({ service: quote.distance.service, pickup: quote.distance.fromLabel, dropoff: quote.distance.toLabel })}
                    data-testid="quote-distance-book-btn"
                    className="btn-shine inline-flex items-center gap-2 rounded-full bg-[#E86A3C] hover:bg-[#d55a30] text-white px-6 py-3 text-sm font-semibold">
                    Book this ride <ArrowRight className="w-4 h-4" />
                  </button>
                </div>
              </div>
            )}

            {!hasStops && !loading && quote && !quote.matched && !quote.distance && (
              <QuoteFallback
                quote={quote}
                locations={locations}
                fromTag={from}
                toTag={to}
                onHourly={bookHourly}
              />
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

function RouteStops({ stops, setStops, locations }) {
  return (
    <div className="mt-4 space-y-3" data-testid="quote-stops-editor">
      {stops.map((s, n) => (
        <div key={n} className="flex gap-2 items-end" data-testid={`quote-stop-row-${n}`}>
          <div className="flex-1">
            <LocationSelect label={`Stop ${n + 1}`} tag={`stop-${n}`} value={s} locations={locations}
              onChange={(v) => setStops(stops.map((x, k) => (k === n ? v : x)))} />
          </div>
          <button type="button" onClick={() => setStops(stops.filter((_, k) => k !== n))} aria-label={`Remove stop ${n + 1}`}
            className="mb-1 w-11 h-11 rounded-full border border-[#EFE7D5] bg-white text-[#DC2626] hover:bg-red-50 shrink-0" data-testid={`quote-stop-remove-${n}`}>×</button>
        </div>
      ))}
      {stops.length < 25 && (
        <button type="button" onClick={() => setStops([...stops, ""])} data-testid="quote-add-stop"
          className="inline-flex items-center gap-1.5 text-xs font-bold text-[#0B3B5C] rounded-full border border-dashed border-[#0B3B5C]/40 px-4 py-2 hover:bg-[#0B3B5C]/5 transition-colors">
          + Add a stop {stops.length === 0 && <span className="font-normal text-[#64748B]">(several destinations in one ride, each leg priced)</span>}
        </button>
      )}
    </div>
  );
}

function MultiResult({ multi, onBook }) {
  if (!multi || multi.loading) {
    return <div className="flex items-center gap-2 text-sm text-[#64748B]" data-testid="quote-multi-loading"><Loader2 className="w-4 h-4 animate-spin" /> Pricing each leg…</div>;
  }
  if (multi.pending) return <div className="text-sm text-[#94a3b8]" data-testid="quote-multi-pending">Pick the pickup, every stop and the drop-off to see the full trip price.</div>;
  if (!multi.ok) return <div className="text-sm text-[#DC2626]" data-testid="quote-multi-error">{multi.error}</div>;
  return (
    <div className="rounded-2xl border border-[#D4A94A]/40 p-5" style={{ backgroundColor: "rgba(212,169,74,0.08)" }} data-testid="quote-multi">
      <div className="text-[10px] tracking-[0.28em] uppercase text-[#8a6b1f] font-black">Multi-stop trip · {multi.legs.length} legs</div>
      <ul className="mt-3 divide-y divide-[#EFE7D5]">
        {multi.legs.map((l, i) => (
          <li key={i} className="flex justify-between gap-4 py-2 text-sm" data-testid={`quote-multi-leg-${i}`}>
            <span className="text-[#0B3B5C]"><b className="mono text-[#D4A94A] mr-2">{i + 1}</b>{l.from} → {l.to}{String(l.route || "").startsWith("Distance") && <span className="block text-[11px] text-[#64748B] ml-5">{l.route}</span>}</span>
            <span className="mono font-bold text-[#0B3B5C]">{money(l.fare)}</span>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="mono text-4xl font-black text-[#E86A3C]" data-testid="quote-multi-total">{money(multi.total)}</div>
          <div className="text-[11px] text-[#64748B]">Up to 2 passengers{multi.bridge_toll > 0 ? ` · +${money(multi.bridge_toll)} Paradise Island bridge toll pass added at booking` : ""} · extra guests, luggage and car seats added next</div>
        </div>
        <button onClick={onBook} data-testid="quote-multi-book-btn"
          className="btn-shine inline-flex items-center gap-2 rounded-full bg-[#E86A3C] hover:bg-[#d55a30] text-white px-6 py-3 text-sm font-semibold">
          {isQuoteMode() ? "Get a quote for this trip" : "Book this trip"} <ArrowRight className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}

function LocationSelect({ label, tag, value, onChange, locations, exclude }) {
  const pinned = value && !locations.some((l) => l.tag === value);
  const [q, setQ] = useState("");
  const shown = useMemo(() => locations.filter((l) => l.tag === value || matchesPlace(l.label, q, l.keywords)), [locations, q, value]);
  const { popular, hotels, rentals } = useMemo(() => splitPlaces(shown, (l) => l.label), [shown]);
  const matchCount = locations.filter((l) => matchesPlace(l.label, q, l.keywords)).length;
  const pickFirst = () => {
    const first = [...popular, ...hotels, ...rentals].find((l) => l.tag !== exclude && matchesPlace(l.label, q, l.keywords));
    if (first) { onChange(first.tag); setQ(""); }
  };
  const opt = (l) => <option key={l.tag} value={l.tag} disabled={l.tag === exclude}>{l.label}</option>;
  return (
    <div>
    <label className="block">
      <span className="text-[10px] tracking-[0.28em] uppercase text-[#64748B] font-black mb-2 flex items-center gap-1.5">
        <MapPin className="w-3.5 h-3.5 text-[#D4A94A]" /> {label}
      </span>
      <PlaceSearch value={q} onChange={setQ} onEnter={pickFirst} count={matchCount} testid={`quote-${tag}`} />
      <select
        value={value}
        onChange={(e) => { onChange(e.target.value); setQ(""); }}
        data-testid={`quote-${tag}-select`}
        className="w-full appearance-none rounded-2xl border border-[#EFE7D5] bg-white px-4 py-3.5 text-sm text-[#0B3B5C] font-semibold focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20 cursor-pointer"
      >
        <option value="" disabled>Select a location…</option>
        {pinned && <option value={value}>{value}</option>}
        {popular.length > 0 && <optgroup label="Popular places" data-testid={`quote-${tag}-group-popular`}>{popular.map(opt)}</optgroup>}
        {hotels.length > 0 && (
          <optgroup label="Hotels & Resorts" data-testid={`quote-${tag}-group-hotels`}>{hotels.map(opt)}</optgroup>
        )}
        {rentals.length > 0 && (
          <optgroup label="Airbnb & Rentals" data-testid={`quote-${tag}-group-rentals`}>{rentals.map(opt)}</optgroup>
        )}
      </select>
    </label>
    <PinLocationButtons testid={`quote-${tag}`} onPick={onChange} />
    </div>
  );
}

function QuoteFallback({ quote, locations, fromTag, toTag, onHourly }) {
  const [form, setForm] = useState({ customer_name: "", customer_email: "", customer_phone: "", passengers: 1, when: "", notes: "" });
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(null);
  const fromLabel = useMemo(() => locations.find((l) => l.tag === fromTag)?.label || "", [locations, fromTag]);
  const toLabel = useMemo(() => locations.find((l) => l.tag === toTag)?.label || "", [locations, toTag]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.customer_name || !form.customer_email || !form.customer_phone) {
      toast.error("Please fill in name, email and phone."); return;
    }
    setSending(true);
    try {
      const { data } = await api.post("/taxi/quote-request", {
        from_location: fromLabel, to_location: toLabel,
        customer_name: form.customer_name, customer_email: form.customer_email,
        customer_phone: form.customer_phone, passengers: Number(form.passengers) || 1,
        when: form.when || null, notes: form.notes || null,
      });
      setSent(data);
      toast.success("Quote request sent — we'll reply within the hour.");
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Could not send request.");
    } finally { setSending(false); }
  };

  if (sent) {
    return (
      <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-5" data-testid="quote-request-sent">
        <div className="flex items-start gap-3">
          <CheckCircle2 className="w-6 h-6 text-emerald-600 shrink-0 mt-0.5" />
          <div>
            <div className="serif text-xl text-[#0B3B5C]">Request received — <code className="mono text-emerald-700">{sent.id}</code></div>
            <p className="text-sm text-[#64748B] mt-1">We'll email/text a custom quote for <b>{fromLabel} → {toLabel}</b> within the hour. Check your inbox for confirmation.</p>
          </div>
        </div>
      </div>
    );
  }

  const reasonMsg = quote.reason === "same_location"
    ? "Pickup and dropoff look like the same spot — try different locations."
    : quote.reason === "no_fixed_rate"
    ? `No fixed fare for ${fromLabel} → ${toLabel} yet.`
    : quote.message || "This route isn't in our fare table yet.";

  return (
    <div className="rounded-2xl border border-[#E86A3C]/30 bg-[#E86A3C]/6 p-5" style={{ backgroundColor: "rgba(232,106,60,0.06)" }} data-testid="quote-unmatched">
      <div className="flex items-start gap-3">
        <span className="w-10 h-10 rounded-full bg-[#E86A3C]/15 text-[#E86A3C] flex items-center justify-center shrink-0">
          <Info className="w-5 h-5" />
        </span>
        <div className="flex-1">
          <div className="serif text-xl text-[#0B3B5C]">{reasonMsg}</div>
          <p className="text-sm text-[#64748B] mt-1">Request a custom quote — a driver will reply with a fair, transparent price within the hour.</p>

          {quote.fallback && (
            <div className="mt-3">
              <button
                onClick={onHourly}
                data-testid="quote-book-hourly-btn"
                className="inline-flex items-center gap-2 text-xs font-black uppercase tracking-wider text-[#0B3B5C] hover:text-[#D4A94A]"
              >
                Or book the hourly charter — {money(quote.fallback.price)}/hr <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>
      </div>

      <form onSubmit={submit} className="mt-5 grid sm:grid-cols-2 gap-3" data-testid="quote-request-form">
        <Field label="Full name *" val={form.customer_name} on={(e) => setForm({ ...form, customer_name: e.target.value })} testid="quote-name" />
        <Field label="Email *" type="email" val={form.customer_email} on={(e) => setForm({ ...form, customer_email: e.target.value })} testid="quote-email" />
        <Field label="Phone *" val={form.customer_phone} on={(e) => setForm({ ...form, customer_phone: e.target.value })} testid="quote-phone" />
        <Field label="Passengers" type="number" val={form.passengers} on={(e) => setForm({ ...form, passengers: e.target.value })} testid="quote-pax" />
        <Field label="When (optional)" type="datetime-local" val={form.when} on={(e) => setForm({ ...form, when: e.target.value })} testid="quote-when" />
        <div>
          <label className="block text-[10px] tracking-[0.22em] uppercase text-[#64748B] font-black mb-1.5">Notes</label>
          <input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} data-testid="quote-notes" placeholder="Flight #, luggage, etc." className="w-full rounded-xl border border-[#EFE7D5] bg-white px-3.5 py-2.5 text-sm focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20" />
        </div>
        <div className="sm:col-span-2 flex items-center justify-end pt-1">
          <button type="submit" disabled={sending} data-testid="quote-request-submit" className="inline-flex items-center gap-2 rounded-full bg-[#0B3B5C] hover:bg-[#0B192C] text-white px-6 py-3 text-sm font-semibold disabled:opacity-60 shadow-[0_10px_25px_rgba(11,59,92,0.25)]">
            <Send className="w-4 h-4" /> {sending ? "Sending…" : "Request custom quote"}
          </button>
        </div>
      </form>
    </div>
  );
}

function Field({ label, val, on, type = "text", testid }) {
  return (
    <div>
      <label className="block text-[10px] tracking-[0.22em] uppercase text-[#64748B] font-black mb-1.5">{label}</label>
      <input type={type} value={val} onChange={on} data-testid={testid} className="w-full rounded-xl border border-[#EFE7D5] bg-white px-3.5 py-2.5 text-sm focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20" />
    </div>
  );
}
