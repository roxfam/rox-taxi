import { lazy, Suspense, useState } from "react";
import { toast } from "sonner";
import { LocateFixed, MapPinned } from "lucide-react";

const PinMapDialog = lazy(() => import("./PinMapDialog"));

// "Lat, lng" pinned spot -> readable label the backend can price by distance.
async function labelFor([lat, lng]) {
  const c = `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  try {
    const r = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&zoom=17&lat=${lat}&lon=${lng}`);
    const d = await r.json();
    const a = d.address || {};
    const near = [a.road, a.neighbourhood || a.suburb || a.village || a.town].filter(Boolean).join(", ");
    return `Pinned spot${near ? ` near ${near}` : ""} (${c})`;
  } catch {
    return `Pinned spot (${c})`;
  }
}
const inNassau = ([lat, lng]) => lat >= 24.9 && lat <= 25.15 && lng >= -77.6 && lng <= -77.2;

// Two small buttons under a pickup/drop-off field: share GPS location or drop a map pin.
export function PinLocationButtons({ onPick, testid }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const use = async (pos) => {
    if (!inNassau(pos)) { setBusy(false); toast.error("That spot is outside New Providence. Pick a spot in Nassau or Paradise Island."); return; }
    setBusy(true);
    onPick(await labelFor(pos));
    setBusy(false);
    setOpen(false);
    toast.success("Location set — your fare is now worked out by distance");
  };
  const locate = () => {
    if (!navigator.geolocation) { toast.error("Your browser can't share location. Drop a pin instead."); return; }
    setBusy(true);
    navigator.geolocation.getCurrentPosition(
      (p) => use([p.coords.latitude, p.coords.longitude]),
      () => { setBusy(false); toast.error("Couldn't get your location. Allow location access or drop a pin."); },
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };
  const btn = "inline-flex items-center gap-1 text-[11px] font-semibold text-[#0B3B5C] hover:text-[#E86A3C] transition-colors disabled:opacity-50";
  return (
    <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1" data-testid={`${testid}-pin-tools`}>
      <button type="button" onClick={locate} disabled={busy} className={btn} data-testid={`${testid}-use-location`}><LocateFixed className="w-3.5 h-3.5" /> {busy ? "Finding you…" : "Use my location"}</button>
      <button type="button" onClick={() => setOpen(true)} disabled={busy} className={btn} data-testid={`${testid}-drop-pin`}><MapPinned className="w-3.5 h-3.5" /> Drop a pin on the map</button>
      {open && (
        <Suspense fallback={null}>
          <PinMapDialog onClose={() => setOpen(false)} onPick={use} />
        </Suspense>
      )}
    </div>
  );
}
