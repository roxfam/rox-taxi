import { Ship, IdCard, Plus, Trash2, Car } from "lucide-react";
import { useEffect, useState } from "react";
import { DateTimePicker } from "./DateTimePicker";
import { api, money } from "../lib/api";

export const DOCK = "Paradise Island Ferry Terminal (Blue Lagoon / Dolphin Encounters)";

export function useDockQuote(dock) {
  const [q, setQ] = useState(null);
  useEffect(() => {
    if (!dock.on || !dock.pickup) { setQ(null); return undefined; }
    const t = setTimeout(() => {
      Promise.all([
        api.post("/taxi/custom-quote", { from_location: dock.pickup, to_location: DOCK }),
        api.post("/taxi/bridge-toll", { points: [dock.pickup, DOCK] }).catch(() => ({ data: { toll: 0 } })),
      ]).then(([a, b]) => setQ({ ...a.data, toll: Number(b.data?.toll || 0) }))
        .catch(() => setQ({ ok: false, error: "Couldn't price this pickup." }));
    }, 400);
    return () => clearTimeout(t);
  }, [dock.on, dock.pickup]);
  const fee = q?.ok ? q.fare * (dock.round_trip ? 2 : 1) + q.toll : 0;
  return { q, fee };
}

export function DockTaxiBox({ dock, setDock, quote, fee }) {
  const [places, setPlaces] = useState([]);
  useEffect(() => {
    api.get("/taxi/locations").then((r) => setPlaces((r.data || []).map((l) => l.label).filter((l) => l !== DOCK))).catch(() => {});
  }, []);
  return (
    <div className="rounded-2xl border border-[#D4A94A]/40 bg-white p-4 space-y-3" data-testid="dock-taxi-box">
      <label className="flex items-start gap-3 cursor-pointer">
        <input type="checkbox" checked={dock.on} onChange={(e) => setDock({ ...dock, on: e.target.checked })} className="mt-1 accent-[#0B3B5C]" data-testid="dock-taxi-checkbox" />
        <span>
          <span className="flex items-center gap-1.5 font-semibold text-sm text-[#0B3B5C]"><Car className="w-4 h-4 text-[#D4A94A]" /> Add a Rox taxi to the ferry terminal</span>
          <span className="block text-[11px] text-[#64748B]">Your driver drops you at the Paradise Island Ferry Terminal 30 minutes before your boat. Priced by distance.</span>
        </span>
      </label>
      {dock.on && (
        <div className="space-y-2 pl-7">
          <input list="dock-taxi-places" value={dock.pickup} onChange={(e) => setDock({ ...dock, pickup: e.target.value })} placeholder="Hotel or pickup location"
            className="w-full rounded-lg border border-[#E2E8F0] px-3 py-2 text-sm" data-testid="dock-taxi-pickup" />
          <datalist id="dock-taxi-places">{places.map((p) => <option key={p} value={p} />)}</datalist>
          <div className="flex gap-2">
            {[[true, "There & back"], [false, "One way"]].map(([v, l]) => (
              <button key={l} type="button" onClick={() => setDock({ ...dock, round_trip: v })}
                className={`rounded-full border px-3 py-1.5 text-xs font-semibold ${dock.round_trip === v ? "bg-[#0B3B5C] text-white border-[#0B3B5C]" : "border-[#E2E8F0]"}`}
                data-testid={`dock-taxi-${v ? "round" : "oneway"}`}>{l}</button>
            ))}
          </div>
          {quote && (
            <div className={`text-xs ${quote.ok ? "text-[#0B3B5C]" : "text-[#DC2626]"}`} data-testid="dock-taxi-quote">
              {quote.ok ? <>{quote.km} km · {money(quote.fare)} each way{quote.toll ? ` + ${money(quote.toll)} bridge toll` : ""} → <b>{money(fee)}</b></> : quote.error}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

const label = (t) => {
  const [h, m] = t.split(":").map(Number);
  return `${((h + 11) % 12) + 1}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`;
};

export const residentTourTotal = (guests, item) =>
  guests.reduce((s, g) => s + Number(g.resident ? item.resident_price : item.price), 0);

export function BoatTimePicker({ value, onChange, slots }) {
  const date = (value || "").slice(0, 10);
  const time = (value || "").slice(11, 16);
  return (
    <div className="space-y-3" data-testid="boat-time-picker">
      <DateTimePicker value={date} onChange={(d) => onChange(d ? `${d}T${time}` : "")} includeTime={false} testid="booking-date" placeholder="Select your date" />
      <div>
        <div className="flex items-center gap-1.5 text-[11px] text-[#64748B] mb-2"><Ship className="w-3.5 h-3.5 text-[#D4A94A]" /> Boat departure from Paradise Island Ferry Terminal</div>
        <div className="grid grid-cols-4 gap-2">
          {slots.map((s) => (
            <button key={s} type="button" disabled={!date} onClick={() => onChange(`${date}T${s}`)}
              className={`rounded-xl border py-2 text-xs font-semibold transition-colors disabled:opacity-40 ${time === s && date ? "bg-[#0B3B5C] text-white border-[#0B3B5C]" : "border-[#E2E8F0] hover:border-[#0B3B5C]"}`}
              data-testid={`boat-slot-${s.replace(":", "")}`}>{label(s)}</button>
          ))}
        </div>
        <p className="text-[10.5px] text-[#64748B] mt-2">Arrive 30 minutes before your boat. Dolphin Encounters can change boat times for weather; your program time is confirmed at check-in.</p>
      </div>
    </div>
  );
}

function GuestRow({ g, i, item, onChange, onRemove, canRemove }) {
  const set = (k, v) => onChange(i, { ...g, [k]: v });
  return (
    <div className="rounded-xl bg-white border border-[#E2E8F0] p-3 space-y-2" data-testid={`dolphin-guest-${i}`}>
      <div className="flex gap-2">
        <input value={g.name} onChange={(e) => set("name", e.target.value)} placeholder={`Guest ${i + 1} full name`}
          className="flex-1 min-w-0 rounded-lg border border-[#E2E8F0] px-3 py-2 text-sm" data-testid={`dolphin-guest-name-${i}`} />
        {canRemove && <button type="button" onClick={() => onRemove(i)} className="p-2 text-[#94a3b8] hover:text-[#DC2626]" data-testid={`dolphin-guest-remove-${i}`}><Trash2 className="w-4 h-4" /></button>}
      </div>
      <div className="grid grid-cols-2 gap-2">
        {[[false, "Tourist", item.price], [true, "Bahamas resident", item.resident_price]].map(([r, l, p]) => (
          <button key={l} type="button" onClick={() => set("resident", r)}
            className={`rounded-lg border px-2 py-2 text-xs text-left transition-colors ${g.resident === r ? "border-[#0B3B5C] bg-[#0B3B5C]/5 font-semibold" : "border-[#E2E8F0]"}`}
            data-testid={`dolphin-guest-${r ? "resident" : "tourist"}-${i}`}>{l}<span className="block mono text-[#E86A3C]">{money(p)}</span></button>
        ))}
      </div>
      {g.resident && (
        <input value={g.id_number || ""} onChange={(e) => set("id_number", e.target.value)} placeholder="Bahamian ID or NIB number"
          className="w-full rounded-lg border border-[#E2E8F0] px-3 py-2 text-sm" data-testid={`dolphin-guest-id-${i}`} />
      )}
    </div>
  );
}

export function DolphinGuests({ guests, setGuests, item }) {
  const change = (i, g) => setGuests(guests.map((x, j) => (j === i ? g : x)));
  const remove = (i) => setGuests(guests.filter((_, j) => j !== i));
  const hasRes = guests.some((g) => g.resident);
  return (
    <div className="rounded-2xl border border-[#D4A94A]/30 bg-[#FBF7EF] p-4 space-y-3" data-testid="dolphin-guests">
      <div className="text-[11px] text-[#64748B]">{item.min_age === 0 ? "Add every guest's name, including children (same price for all ages)." : "Add every guest's name (same price for kids 4+ and adults; 3 & under free — no need to add them)."}</div>
      {guests.map((g, i) => <GuestRow key={i} g={g} i={i} item={item} onChange={change} onRemove={remove} canRemove={guests.length > 1} />)}
      {guests.length < 20 && (
        <button type="button" onClick={() => setGuests([...guests, { name: "", resident: false, id_number: "" }])}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#0B3B5C] hover:underline" data-testid="dolphin-guest-add"><Plus className="w-3.5 h-3.5" /> Add another guest</button>
      )}
      {hasRes && (
        <div className="flex gap-2 rounded-xl bg-[#0B3B5C]/5 border border-[#0B3B5C]/15 px-3 py-2 text-[11px] text-[#0B3B5C]" data-testid="dolphin-resident-notice">
          <IdCard className="w-4 h-4 shrink-0" /> Residents must show a valid Bahamian government-issued photo ID at check-in. Without it, Dolphin Encounters charges the tourist rate.
        </div>
      )}
      <div className="pt-2 border-t border-[#D4A94A]/25 flex justify-between text-sm">
        <span className="text-[#64748B]">{guests.length} guest{guests.length === 1 ? "" : "s"}</span>
        <span className="mono font-bold text-[#0B3B5C]" data-testid="dolphin-guests-subtotal">{money(residentTourTotal(guests, item))}</span>
      </div>
    </div>
  );
}
