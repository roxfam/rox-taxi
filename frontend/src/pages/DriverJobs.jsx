import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CalendarClock, CheckCircle2, ChevronDown, ChevronUp, Loader2, Navigation, Phone, RefreshCw, Undo2, Users } from "lucide-react";
import { toast } from "sonner";
import { api } from "../lib/api";

const NASSAU = "America/Nassau";
const dayKey = (iso) => new Date(iso).toLocaleDateString("en-CA", { timeZone: NASSAU });
const timeOf = (iso) => new Date(iso).toLocaleTimeString("en-US", { timeZone: NASSAU, hour: "numeric", minute: "2-digit" });

function AcceptButton({ t, auth, onAccepted }) {
  const [busy, setBusy] = useState(false);
  if (t.accepted_at) {
    return (
      <p className="mt-3 w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#059669]/15 text-[#34D399] text-xs font-bold py-2.5" data-testid={`driver-job-accepted-${t.id}-${t.leg}`}>
        <CheckCircle2 className="w-4 h-4" />Accepted
      </p>
    );
  }
  const accept = async () => {
    setBusy(true);
    try {
      await api.post("/driver-jobs/accept", { ...auth, booking_id: t.id });
      toast.success("Trip accepted — dispatch has been told");
      onAccepted();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Couldn't accept, try again");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button type="button" onClick={accept} disabled={busy} className="mt-3 w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#E86A3C] hover:bg-[#d65d31] text-white text-sm font-bold py-3 disabled:opacity-60" data-testid={`driver-job-accept-${t.id}-${t.leg}`}>
      {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}Accept trip
    </button>
  );
}

function TripCard({ t, auth, onAccepted }) {
  const [open, setOpen] = useState(false);
  const tel = (t.customer_phone || "").replace(/[^+\d]/g, "");
  const btn = "flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl font-bold text-xs py-2.5";
  return (
    <div className="rounded-2xl bg-white/5 border border-white/10 p-4" data-testid={`driver-job-${t.id}-${t.leg}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-2xl font-bold text-[#D4A94A]" data-testid={`driver-job-time-${t.id}-${t.leg}`}>{timeOf(t.at)}</p>
          <p className="text-sm font-semibold text-white mt-0.5 truncate">{t.item_name || "Trip"} <span className="text-white/40 font-normal">#{t.id}</span></p>
        </div>
        {t.leg === "return" && (
          <span className="shrink-0 inline-flex items-center gap-1 rounded-full bg-[#E86A3C]/20 text-[#F59E7A] text-[10px] font-black tracking-wider uppercase px-2 py-1"><Undo2 className="w-3 h-3" />Return</span>
        )}
      </div>
      <p className="mt-2 text-sm text-white">{t.from}</p>
      {t.to && <p className="text-xs text-white/50">→ {t.to}</p>}
      <p className="mt-2 text-xs text-white/70 flex items-center gap-1.5"><Users className="w-3.5 h-3.5" />{t.customer_name || "Guest"} · {t.passengers} pax{t.flight_number ? ` · Flight ${t.flight_number}` : ""}</p>
      <div className="mt-3 flex gap-2">
        {t.map && <a href={t.map} target="_blank" rel="noreferrer" className={`${btn} bg-[#D4A94A] text-[#0B192C]`} data-testid={`driver-job-map-${t.id}-${t.leg}`}><Navigation className="w-3.5 h-3.5" />Map</a>}
        {tel && <a href={`tel:${tel}`} className={`${btn} bg-[#059669] text-white`} data-testid={`driver-job-call-${t.id}-${t.leg}`}><Phone className="w-3.5 h-3.5" />Call</a>}
        <a href={t.trip_link} className={`${btn} bg-white/10 text-white`} data-testid={`driver-job-open-${t.id}-${t.leg}`}>Open trip</a>
      </div>
      <AcceptButton t={t} auth={auth} onAccepted={onAccepted} />
      <button type="button" onClick={() => setOpen(!open)} className="mt-3 w-full inline-flex items-center justify-center gap-1 text-[11px] text-white/60 hover:text-white" data-testid={`driver-job-details-toggle-${t.id}-${t.leg}`}>
        {open ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}{open ? "Hide details" : "All details"}
      </button>
      {open && (
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs" data-testid={`driver-job-details-${t.id}-${t.leg}`}>
          {t.details.map(([k, v]) => (
            <div key={k} className="contents"><dt className="text-white/50 whitespace-nowrap">{k}</dt><dd className="text-white break-words">{v}</dd></div>
          ))}
        </dl>
      )}
    </div>
  );
}

function DaySection({ title, trips, testid, auth, onAccepted }) {
  return (
    <section className="mt-6" data-testid={testid}>
      <h2 className="text-[11px] tracking-[0.25em] uppercase font-black text-white/50">{title} · {trips.length} trip{trips.length === 1 ? "" : "s"}</h2>
      <div className="mt-3 space-y-3">
        {trips.length ? trips.map((t) => <TripCard key={`${t.id}-${t.leg}`} t={t} auth={auth} onAccepted={onAccepted} />) : <p className="text-sm text-white/40">No trips assigned.</p>}
      </div>
    </section>
  );
}

export default function DriverJobs() {
  const [sp] = useSearchParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api.get("/driver-jobs", { params: { p: sp.get("p") || "", k: sp.get("k") || "" } })
      .then(({ data: d }) => { setData(d); setError(""); })
      .catch((e) => setError(e?.response?.data?.detail || "Couldn't load your trips"));
  }, [sp]);
  useEffect(() => {
    load();
    const id = setInterval(load, 60000);
    return () => clearInterval(id);
  }, [load]);

  const auth = { p: sp.get("p") || "", k: sp.get("k") || "" };
  const today = data?.today;
  const todays = (data?.trips || []).filter((t) => dayKey(t.at) === today);
  const later = (data?.trips || []).filter((t) => dayKey(t.at) !== today);
  return (
    <div className="min-h-screen bg-[#0B192C] text-white p-4 pb-16 flex justify-center" data-testid="driver-jobs-page">
      <div className="w-full max-w-md">
        <div className="flex items-center justify-between">
          <p className="text-[11px] tracking-[0.3em] uppercase font-black text-[#D4A94A] flex items-center gap-2"><CalendarClock className="w-4 h-4" />Rox driver · my trips</p>
          <button type="button" onClick={load} className="p-2 rounded-full hover:bg-white/10" aria-label="Refresh" data-testid="driver-jobs-refresh"><RefreshCw className="w-4 h-4" /></button>
        </div>
        {error ? (
          <p className="mt-8 text-[#E86A3C] text-sm" data-testid="driver-jobs-error">{/invalid|expired/i.test(error) ? "This link is invalid. Please ask dispatch for your trip-list link." : error}</p>
        ) : !data ? (
          <p className="mt-8 text-white/50 text-sm">Loading your trips…</p>
        ) : (
          <>
            <h1 className="mt-4 text-3xl font-bold" data-testid="driver-jobs-title">Hi{data.driver_name ? ` ${data.driver_name}` : ""}</h1>
            <p className="text-sm text-white/60 mt-1">Your assigned pickups for today and tomorrow. Updates every minute.</p>
            <DaySection title="Today" trips={todays} testid="driver-jobs-today" auth={auth} onAccepted={load} />
            <DaySection title="Tomorrow" trips={later} testid="driver-jobs-tomorrow" auth={auth} onAccepted={load} />
          </>
        )}
      </div>
    </div>
  );
}
