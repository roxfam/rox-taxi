import { Ship, IdCard, Plus, Trash2 } from "lucide-react";
import { DateTimePicker } from "./DateTimePicker";
import { money } from "../lib/api";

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
      <DateTimePicker value={date} onChange={(d) => onChange(d ? `${d}T${time || slots[0]}` : "")} includeTime={false} testid="booking-date" placeholder="Select your date" />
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
        <input value={g.id_number || ""} onChange={(e) => set("id_number", e.target.value)} placeholder="Bahamian ID / passport / NIB number"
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
      <div className="text-[11px] text-[#64748B]">Add every swimmer's name (ages {item.min_age || 6}+, same price for kids and adults).</div>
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
