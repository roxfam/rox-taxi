import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Briefcase, CalendarDays, Loader2, MapPin, Plus, Route, Trash2, Users } from "lucide-react";
import { toast } from "sonner";
import { api } from "../lib/api";
import { LocationSelect } from "./Taxi";

const money = (v) => `$${Number(v || 0).toFixed(2)}`;
const blank = () => ({ date: "", time: "10:00", pickup: "", dropoff: "", stops: [], passengers: 2, extra_luggage: 0, notes: "" });

function RideCard({ ride, i, quote, places, onChange, onRemove }) {
  const set = (k, v) => onChange({ ...ride, [k]: v });
  return (
    <div className="rounded-2xl border border-[#E2E8F0] bg-white p-5 space-y-3" data-testid={`plan-ride-${i}`}>
      <div className="flex items-center justify-between">
        <div className="serif text-lg text-[#0B3B5C]">Ride {i + 1}</div>
        <div className="flex items-center gap-3">
          <span className={`mono text-sm font-bold ${quote?.ok === false ? "text-[#DC2626]" : "text-[#0B3B5C]"}`} data-testid={`plan-ride-fare-${i}`}>
            {quote?.ok === false ? quote.error : quote ? money(quote.fare) : "—"}
          </span>
          <button type="button" onClick={onRemove} className="text-[#94a3b8] hover:text-[#DC2626]" data-testid={`plan-ride-remove-${i}`}><Trash2 className="w-4 h-4" /></button>
        </div>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <label className="text-xs text-[#64748B]"><CalendarDays className="inline w-3.5 h-3.5 mr-1" />Date
          <input type="date" value={ride.date} onChange={(e) => set("date", e.target.value)} className="mt-1 w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm" data-testid={`plan-ride-date-${i}`} /></label>
        <label className="text-xs text-[#64748B]">Pickup time
          <input type="time" value={ride.time} onChange={(e) => set("time", e.target.value)} className="mt-1 w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm" data-testid={`plan-ride-time-${i}`} /></label>
        <label className="text-xs text-[#64748B]"><Users className="inline w-3.5 h-3.5 mr-1" />Guests
          <input type="number" min={1} max={20} value={ride.passengers} onChange={(e) => set("passengers", Math.max(1, Math.min(20, parseInt(e.target.value || "1"))))} className="mt-1 w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm mono" data-testid={`plan-ride-pax-${i}`} /></label>
        <label className="text-xs text-[#64748B]"><Briefcase className="inline w-3.5 h-3.5 mr-1" />Extra bags
          <input type="number" min={0} max={10} value={ride.extra_luggage || 0} onChange={(e) => set("extra_luggage", Math.max(0, Math.min(10, parseInt(e.target.value || "0"))))} className="mt-1 w-full rounded-xl border border-[#E2E8F0] px-3 py-2 text-sm mono" data-testid={`plan-ride-bags-${i}`} /></label>
      </div>
      <p className="text-[11px] text-[#94a3b8]" data-testid={`plan-ride-bags-note-${i}`}>1 checked bag + 1 carry-on per ride free · extra bags $3 each{quote?.luggage_fee > 0 ? ` (+${money(quote.luggage_fee)} included)` : ""}</p>
      <div className="grid sm:grid-cols-2 gap-3">
        <LocationSelect label="Pickup" icon={<MapPin className="w-4 h-4 text-[#0B3B5C]" />} value={ride.pickup} onChange={(v) => set("pickup", v)} options={places} placeholder="Where we collect you…" testid={`plan-ride-pickup-${i}`} />
        <LocationSelect label="Drop-off" icon={<MapPin className="w-4 h-4 text-[#E86A3C]" />} value={ride.dropoff} onChange={(v) => set("dropoff", v)} options={places} placeholder="Where we take you…" testid={`plan-ride-dropoff-${i}`} />
      </div>
      {ride.stops.map((s, k) => (
        <div key={k} className="flex items-end gap-2">
          <div className="flex-1"><LocationSelect label={`Stop ${k + 1}`} value={s} onChange={(v) => set("stops", ride.stops.map((x, j) => (j === k ? v : x)))} options={places} placeholder="Stop on the way…" testid={`plan-ride-${i}-stop-${k}`} /></div>
          <button type="button" onClick={() => set("stops", ride.stops.filter((_, j) => j !== k))} className="mb-2 text-[#94a3b8] hover:text-[#DC2626]" data-testid={`plan-ride-${i}-stop-remove-${k}`}><Trash2 className="w-4 h-4" /></button>
        </div>
      ))}
      {ride.stops.length < 5 && (
        <button type="button" onClick={() => set("stops", [...ride.stops, ""])} className="text-xs font-semibold text-[#0B3B5C] rounded-full border border-dashed border-[#D4A94A] px-3 py-1.5" data-testid={`plan-ride-add-stop-${i}`}>+ Add a stop</button>
      )}
    </div>
  );
}

export default function TripPlanner() {
  const [params] = useSearchParams();
  const [rides, setRides] = useState(null);
  const [places, setPlaces] = useState([]);
  const [quote, setQuote] = useState(null);
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [authErr, setAuthErr] = useState(false);
  const [paid, setPaid] = useState(null);

  useEffect(() => {
    api.get("/trip-plans/mine").then((r) => setRides(r.data.rides?.length ? r.data.rides : [blank()])).catch((e) => { if (e?.response?.status === 401) setAuthErr(true); });
    api.get("/taxi/locations").then((r) => setPlaces((r.data || []).map((l) => l.label))).catch(() => {});
    api.get("/auth/me").then((r) => setPhone(r.data?.phone || "")).catch(() => {});
  }, []);

  useEffect(() => {
    if (params.get("cancelled") === "1") { toast.info("Checkout cancelled — your trip plan is still saved here"); }
    const sid = params.get("plan_session");
    if (!sid) return;
    api.get(`/trip-plans/checkout/${encodeURIComponent(sid)}`).then((r) => {
      if (r.data.status === "paid") { setPaid(r.data); toast.success("Your whole trip is booked and paid"); }
    }).catch(() => {});
  }, [params]);

  const key = useMemo(() => JSON.stringify(rides || []), [rides]);
  useEffect(() => {
    if (!rides?.length) return undefined;
    const t = setTimeout(() => {
      if (rides.some((r) => !r.pickup || !r.dropoff)) { setQuote(null); return; }
      api.post("/trip-plans/quote", { rides }).then((r) => setQuote(r.data)).catch(() => {});
    }, 500);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const printItinerary = async (planId) => {
    try {
      if (!planId) { await api.put("/trip-plans/mine", { rides }); }
      const { data } = await api.get("/trip-plans/itinerary.pdf", { params: planId ? { plan_id: planId } : {}, responseType: "blob" });
      const url = URL.createObjectURL(new Blob([data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = "rox-trip-itinerary.pdf";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (e) {
      toast.error("Couldn't create your itinerary. Add at least one ride and try again.");
    }
  };
  const addToCalendar = async (planId) => {
    try {
      if (!planId) { await api.put("/trip-plans/mine", { rides }); }
      const { data } = await api.get("/trip-plans/calendar.ics", { params: planId ? { plan_id: planId } : {}, responseType: "blob" });
      const file = new File([data], "rox-trip.ics", { type: "text/calendar" });
      if (navigator.canShare?.({ files: [file] })) {
        await navigator.share({ files: [file], title: "Rox trip rides" }).catch(() => {});
        return;
      }
      const url = URL.createObjectURL(file);
      const a = document.createElement("a");
      a.href = url;
      a.download = "rox-trip.ics";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
      toast.success("Open the downloaded file to add every ride to your calendar");
    } catch (e) {
      toast.error("Add a date to at least one ride first.");
    }
  };
  const save = async () => {
    try {
      await api.put("/trip-plans/mine", { rides });
      toast.success("Trip plan saved to your account");
    } catch (e) {
      toast.error(e?.response?.status === 401 ? "Please sign in again to save your plan" : "Couldn't save your plan. Please try again.");
    }
  };
  const checkout = async () => {
    if (rides.some((r) => !r.date || !r.time || !r.pickup || !r.dropoff)) { toast.error("Fill in date, time, pickup and drop-off for every ride"); return; }
    if (phone.replace(/\D/g, "").length < 7) { toast.error("Add a mobile number so your driver can reach you"); return; }
    setBusy(true);
    try {
      await api.put("/trip-plans/mine", { rides });
      const { data } = await api.post("/trip-plans/mine/checkout", { origin_url: window.location.origin, phone });
      window.location.href = data.checkout_url;
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Couldn't start checkout");
      setBusy(false);
    }
  };

  if (authErr) {
    return (
      <div className="max-w-xl mx-auto px-6 py-24 text-center" data-testid="trip-planner-login">
        <h1 className="serif text-4xl text-[#0B3B5C]">Plan your whole trip</h1>
        <p className="mt-4 text-[#64748B]">Sign in to plan every pickup and drop-off of your stay, then pay once.</p>
        <Link to="/login?next=/account/trip-planner" className="mt-8 inline-block rounded-full bg-[#E86A3C] text-white px-7 py-3 text-sm font-semibold" data-testid="trip-planner-login-btn">Sign in to start</Link>
      </div>
    );
  }
  if (!rides) return <div className="py-24 text-center text-[#64748B]"><Loader2 className="w-5 h-5 animate-spin inline" /></div>;

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-16" data-testid="trip-planner">
      <span className="inline-flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#D4A94A] font-bold"><Route className="w-4 h-4" /> Trip planner</span>
      <h1 className="serif text-4xl sm:text-5xl text-[#0B3B5C] mt-3">Plan every ride of your stay</h1>
      <p className="mt-4 text-[#64748B] max-w-xl">Add each pickup and drop-off with the date, time and number of guests. Prices update as you go, and you pay for the whole trip in one checkout.</p>
      {paid && (
        <div className="mt-8 rounded-2xl border border-emerald-200 bg-emerald-50 p-5 text-emerald-800 text-sm" data-testid="trip-planner-paid">
          All {paid.booking_ids.length} rides are booked and paid ({money(paid.total)}). See them in <Link to="/my-bookings" className="underline font-semibold">My bookings</Link>.
          <button type="button" onClick={() => printItinerary(paid.plan_id)} className="ml-2 underline font-semibold" data-testid="trip-planner-paid-itinerary">Download your itinerary</button>
          <button type="button" onClick={() => addToCalendar(paid.plan_id)} className="ml-2 underline font-semibold" data-testid="trip-planner-paid-calendar">Add rides to calendar</button>
        </div>
      )}
      <div className="mt-10 space-y-4">
        {rides.map((r, i) => (
          <RideCard key={i} i={i} ride={r} quote={quote?.rides?.[i]} places={places}
            onChange={(v) => setRides(rides.map((x, k) => (k === i ? v : x)))}
            onRemove={() => setRides(rides.length > 1 ? rides.filter((_, k) => k !== i) : [blank()])} />
        ))}
      </div>
      {rides.length < 20 && (
        <button type="button" onClick={() => setRides([...rides, { ...blank(), pickup: rides[rides.length - 1]?.dropoff || "" }])}
          className="mt-4 inline-flex items-center gap-2 rounded-full border border-[#0B3B5C] text-[#0B3B5C] px-5 py-2.5 text-sm font-semibold hover:bg-[#0B3B5C] hover:text-white transition-colors" data-testid="trip-planner-add-ride">
          <Plus className="w-4 h-4" /> Add another ride
        </button>
      )}
      <div className="mt-10 rounded-2xl bg-[#0B3B5C] text-white p-6 flex flex-col sm:flex-row sm:items-center gap-4 justify-between" data-testid="trip-planner-summary">
        <div>
          <div className="text-[10px] tracking-[0.3em] uppercase text-[#D4A94A] font-bold">{rides.length} ride{rides.length === 1 ? "" : "s"} · fares before fees</div>
          <div className="serif text-3xl mt-1" data-testid="trip-planner-total">{quote ? money(quote.total) : "—"}</div>
          <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Mobile number for your driver" className="mt-3 w-64 max-w-full rounded-xl bg-white/10 border border-white/20 px-3 py-2 text-sm placeholder:text-white/50" data-testid="trip-planner-phone" />
        </div>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={() => printItinerary()} className="rounded-full border border-white/40 px-5 py-3 text-sm font-semibold hover:bg-white/10" data-testid="trip-planner-itinerary">Print itinerary</button>
          <button type="button" onClick={() => addToCalendar()} className="rounded-full border border-white/40 px-5 py-3 text-sm font-semibold hover:bg-white/10 inline-flex items-center gap-1.5" data-testid="trip-planner-calendar"><CalendarDays className="w-4 h-4" /> Add to calendar</button>
          <button type="button" onClick={save} className="rounded-full border border-white/40 px-5 py-3 text-sm font-semibold hover:bg-white/10" data-testid="trip-planner-save">Save plan</button>
          <button type="button" onClick={checkout} disabled={busy} className="rounded-full bg-[#E86A3C] px-6 py-3 text-sm font-semibold hover:bg-[#d55a30] disabled:opacity-60" data-testid="trip-planner-checkout">
            {busy ? "Opening checkout…" : "Book & pay for all rides"}
          </button>
        </div>
      </div>
      <p className="mt-3 text-[11px] text-[#94a3b8]">Taxes, card processing and any discounts are added per ride at checkout, the same as single bookings.</p>
    </div>
  );
}
