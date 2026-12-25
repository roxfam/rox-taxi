import { useState } from "react";
import { toast } from "sonner";
import { X, MapPin, Search } from "lucide-react";
import { api, money } from "../../lib/api";

const inp = "w-full px-3 py-2 border border-[#E2E8F0] rounded-lg text-sm focus:outline-none focus:border-[#0B3B5C]";
const errMsg = (e, d) => e?.response?.data?.detail || d;
// Pulls "lat,lng" out of a pasted Google Maps link or typed coordinates.
const coordsFrom = (s) => {
  const m = String(s || "").match(/(-?\d{1,2}\.\d{3,})\s*,\s*(-?\d{1,3}\.\d{3,})/);
  return m ? { lat: m[1], lng: m[2] } : null;
};
const SAMPLES = ["LPIA Airport", "Downtown Nassau", "Paradise Island / Atlantis"];

// Admin: save a guest's Airbnb as a named pickup/drop-off point; fares are then priced by distance automatically.
export default function SavePickupSpotDialog({ booking = {}, onClose }) {
  const first = (booking.customer_name || "Guest").split(" ")[0];
  const [f, setF] = useState({ name: booking.pickup_location ? `${booking.pickup_location} (Airbnb)` : `${first}'s Airbnb`, search: booking.pickup_location || "", lat: "", lng: "", aliases: "" });
  const [busy, setBusy] = useState(false);
  const [fares, setFares] = useState(null);
  const set = (k) => (e) => {
    const v = e.target.value;
    setF((x) => ({ ...x, [k]: v, ...(k === "search" ? coordsFrom(v) || {} : {}) }));
  };

  const lookup = async () => {
    const c = coordsFrom(f.search);
    if (c) { setF((x) => ({ ...x, ...c })); toast.success("Map pin taken from the link"); return; }
    try { const { data } = await api.post("/admin/nassau-places/lookup", { q: f.search || f.name }); setF((x) => ({ ...x, lat: String(data.lat), lng: String(data.lng) })); toast.success("Map pin found"); }
    catch (e) { toast.error(errMsg(e, "Not found — paste a Google Maps link instead")); }
  };

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const aliases = [booking.pickup_location, ...String(f.aliases).split(",")].map((a) => String(a || "").trim()).filter(Boolean);
      await api.post("/admin/nassau-places", { name: f.name.trim(), lat: Number(f.lat), lng: Number(f.lng), active: true, aliases });
      const rows = await Promise.all(SAMPLES.map((to) => api.post("/taxi/custom-quote", { from_location: f.name.trim(), to_location: to, passengers: 2 })
        .then(({ data }) => ({ to, km: data.km, fare: data.fare })).catch(() => ({ to, km: null, fare: null }))));
      setFares(rows);
      toast.success(`${f.name.trim()} saved as a pickup & drop-off spot`);
    } catch (err) {
      toast.error(errMsg(err, "Couldn't save the spot"));
    } finally {
      setBusy(false);
    }
  };

  const ready = f.name.trim().length > 2 && f.lat && f.lng;
  return (
    <div className="fixed inset-0 z-[90] bg-black/40 flex items-center justify-center p-4" onClick={onClose} data-testid="save-spot-dialog">
      <form onSubmit={save} onClick={(e) => e.stopPropagation()} className="bg-white rounded-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto p-6 space-y-3">
        <div className="flex items-start justify-between">
          <div>
            <div className="text-[10px] tracking-[0.25em] uppercase text-[#D4A94A] font-black">Saved pickup spot</div>
            <h3 className="font-[Georgia] text-xl text-[#0B3B5C] mt-1">Save this Airbnb for taxi pricing</h3>
            <p className="text-xs text-[#64748B] mt-1">Guests and admins can then pick it as a pickup or drop-off. Fares are worked out by distance ($ base + per km) to any place.</p>
          </div>
          <button type="button" onClick={onClose} className="text-[#64748B]" data-testid="save-spot-close"><X className="w-5 h-5" /></button>
        </div>
        {fares ? (
          <div className="rounded-xl border border-[#059669]/30 bg-[#ECFDF5] p-4 text-sm text-[#065F46] space-y-1" data-testid="save-spot-done">
            <div className="font-bold mb-1">{f.name} is live. Sample fares (2 guests):</div>
            {fares.map((r) => <div key={r.to} className="flex justify-between" data-testid={`save-spot-fare-${r.to.split(" ")[0].toLowerCase()}`}><span>→ {r.to}</span><span className="mono">{r.fare ? `${r.km} km · ${money(r.fare)}` : "—"}</span></div>)}
            <button type="button" onClick={onClose} className="mt-2 rounded-full bg-[#0B3B5C] text-white px-4 py-2 text-xs font-bold" data-testid="save-spot-finish">Done</button>
          </div>
        ) : (
          <>
            <label className="block text-xs text-[#64748B] font-semibold">Spot name guests will see
              <input required value={f.name} onChange={set("name")} className={`${inp} mt-1`} data-testid="save-spot-name" />
            </label>
            <label className="block text-xs text-[#64748B] font-semibold">Address or Google Maps link
              <div className="mt-1 flex gap-2">
                <input value={f.search} onChange={set("search")} placeholder="12 Harbour Dr, Paradise Island — or paste a maps link" className={inp} data-testid="save-spot-search" />
                <button type="button" onClick={lookup} className="shrink-0 inline-flex items-center gap-1 rounded-lg border border-[#0B3B5C] text-[#0B3B5C] px-3 text-xs font-bold" data-testid="save-spot-lookup"><Search className="w-3.5 h-3.5" /> Find pin</button>
              </div>
            </label>
            <div className="grid grid-cols-2 gap-3">
              <input value={f.lat} onChange={set("lat")} placeholder="Latitude 25.07" className={inp} data-testid="save-spot-lat" />
              <input value={f.lng} onChange={set("lng")} placeholder="Longitude -77.34" className={inp} data-testid="save-spot-lng" />
            </div>
            {f.lat && f.lng && <a href={`https://www.google.com/maps?q=${f.lat},${f.lng}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs underline text-[#0B3B5C]" data-testid="save-spot-map-link"><MapPin className="w-3.5 h-3.5" /> Check the pin on Google Maps</a>}
            <input value={f.aliases} onChange={set("aliases")} placeholder="Other names guests might type (comma separated)" className={inp} data-testid="save-spot-aliases" />
            <button type="submit" disabled={busy || !ready} className="w-full rounded-full bg-[#E86A3C] text-white py-2.5 text-sm font-bold disabled:opacity-50 hover:bg-[#d55a30] transition-colors" data-testid="save-spot-submit">{busy ? "Saving…" : "Save pickup spot"}</button>
          </>
        )}
      </form>
    </div>
  );
}
