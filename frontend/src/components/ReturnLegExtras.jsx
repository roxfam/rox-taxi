import { Briefcase, Minus, Plus, Users, X } from "lucide-react";

// Round-trip return leg: its own guest count + optional stops on the way back.
export default function ReturnLegExtras({ form, setForm, placeOptions, Select }) {
  const pax = Number(form.return_passengers || form.passengers || 1);
  const stops = form.return_stops || [];
  const setPax = (n) => setForm({ ...form, return_passengers: Math.max(1, Math.min(20, n)) });
  const bags = Number(form.return_luggage ?? form.extra_luggage ?? 0);
  const setBags = (n) => setForm({ ...form, return_luggage: Math.max(0, Math.min(10, n)) });
  const setStop = (i, v) => setForm({ ...form, return_stops: stops.map((s, k) => (k === i ? v : s)) });
  return (
    <div className="mt-3 space-y-3" data-testid="taxi-return-extras">
      <div className="flex flex-wrap items-center gap-3">
        <span className="inline-flex items-center gap-1.5 text-[10px] tracking-[0.28em] uppercase text-[#D4A94A] font-black">
          <Users className="w-3.5 h-3.5" /> Guests on the return
        </span>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => setPax(pax - 1)} className="w-8 h-8 rounded-full border border-[#E2E8F0] flex items-center justify-center hover:border-[#D4A94A]" data-testid="taxi-return-pax-minus"><Minus className="w-3.5 h-3.5" /></button>
          <span className="mono w-8 text-center text-sm font-bold text-[#0B3B5C]" data-testid="taxi-return-pax">{pax}</span>
          <button type="button" onClick={() => setPax(pax + 1)} className="w-8 h-8 rounded-full border border-[#E2E8F0] flex items-center justify-center hover:border-[#D4A94A]" data-testid="taxi-return-pax-plus"><Plus className="w-3.5 h-3.5" /></button>
        </div>
        <span className="text-[11px] text-[#64748B]">Priced for this many guests on the way back.</span>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <span className="inline-flex items-center gap-1.5 text-[10px] tracking-[0.28em] uppercase text-[#D4A94A] font-black">
          <Briefcase className="w-3.5 h-3.5" /> Extra bags on the return
        </span>
        <div className="flex items-center gap-2">
          <button type="button" onClick={() => setBags(bags - 1)} className="w-8 h-8 rounded-full border border-[#E2E8F0] flex items-center justify-center hover:border-[#D4A94A]" data-testid="taxi-return-bags-minus"><Minus className="w-3.5 h-3.5" /></button>
          <span className="mono w-8 text-center text-sm font-bold text-[#0B3B5C]" data-testid="taxi-return-bags">{bags}</span>
          <button type="button" onClick={() => setBags(bags + 1)} className="w-8 h-8 rounded-full border border-[#E2E8F0] flex items-center justify-center hover:border-[#D4A94A]" data-testid="taxi-return-bags-plus"><Plus className="w-3.5 h-3.5" /></button>
        </div>
        <span className="text-[11px] text-[#64748B]">$3 each beyond 1 checked bag + 1 carry-on.</span>
      </div>
      {stops.map((s, i) => (
        <div key={i} className="flex items-end gap-2" data-testid={`taxi-return-stop-${i}`}>
          <div className="flex-1">
            <Select label={`Return stop ${i + 1}`} value={s} onChange={(v) => setStop(i, v)} options={placeOptions} placeholder="Stop on the way back…" testid={`taxi-return-stop-select-${i}`} />
          </div>
          <button type="button" onClick={() => setForm({ ...form, return_stops: stops.filter((_, k) => k !== i) })}
            className="mb-1 w-9 h-9 rounded-full border border-[#E2E8F0] flex items-center justify-center hover:border-[#E86A3C] hover:text-[#E86A3C]" data-testid={`taxi-return-stop-remove-${i}`}><X className="w-4 h-4" /></button>
        </div>
      ))}
      {stops.length < 5 && (
        <button type="button" onClick={() => setForm({ ...form, return_stops: [...stops, ""] })}
          className="rounded-full border border-dashed border-[#D4A94A] px-4 py-2 text-xs font-semibold text-[#0B3B5C] hover:bg-[#D4A94A]/10" data-testid="taxi-return-add-stop">
          + Add a stop on the way back
        </button>
      )}
    </div>
  );
}
