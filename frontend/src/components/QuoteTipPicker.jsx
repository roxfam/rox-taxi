import { useState } from "react";
import { HeartHandshake } from "lucide-react";
import { money } from "../lib/api";

const SKIP = ["gratuity", "fee", "vat", "tax"];
const PCTS = [10, 15, 20];

export function tipBase(q) {
  return (q.lines || []).filter((l) => !SKIP.some((s) => String(l.label).toLowerCase().includes(s)))
    .reduce((a, l) => a + Number(l.amount || 0), 0);
}

export function tipValue(q, tip) {
  if (!tip) return null;
  if (tip.pct != null) return Math.round(tipBase(q) * tip.pct) / 100;
  return Math.round(Number(tip.amount || 0) * 100) / 100;
}

// Guest picks a driver gratuity (% or $) before turning the quote into an invoice.
export function QuoteTipPicker({ q, tip, onChange }) {
  const [custom, setCustom] = useState("");
  const btn = (active) => `rounded-full px-4 py-2 text-sm font-semibold border transition-colors ${active ? "bg-[#0B3B5C] text-white border-[#0B3B5C]" : "border-[#E2E8F0] text-[#0B3B5C] hover:border-[#D4A94A]"}`;
  const val = tipValue(q, tip);
  return (
    <div className="mt-5 rounded-2xl border border-[#EFE7D5] p-5 print:hidden" data-testid="quote-tip-picker">
      <div className="flex items-center gap-2 text-sm font-semibold text-[#0B3B5C]"><HeartHandshake className="w-4 h-4 text-[#D4A94A]" /> Add a gratuity for your driver <span className="text-xs font-normal text-[#64748B]">(optional)</span></div>
      <div className="flex flex-wrap gap-2 mt-3">
        <button type="button" className={btn(!tip)} onClick={() => { onChange(null); setCustom(""); }} data-testid="quote-tip-none">No tip</button>
        {PCTS.map((p) => (
          <button type="button" key={p} className={btn(tip?.pct === p)} onClick={() => { onChange({ pct: p }); setCustom(""); }} data-testid={`quote-tip-pct-${p}`}>{p}%</button>
        ))}
        <div className={`flex items-center rounded-full border px-3 ${tip?.amount != null || tip?.customPct ? "border-[#0B3B5C]" : "border-[#E2E8F0]"}`}>
          <input type="number" min={0} step="0.01" inputMode="decimal" value={custom} placeholder="Other amount"
            onChange={(e) => { setCustom(e.target.value); onChange(e.target.value === "" ? null : { amount: Math.max(0, Number(e.target.value)) }); }}
            className="w-28 py-2 text-sm bg-transparent focus:outline-none" data-testid="quote-tip-custom-amount" />
          <span className="text-sm text-[#64748B]">$</span>
        </div>
        <div className="flex items-center rounded-full border border-[#E2E8F0] px-3">
          <input type="number" min={0} max={100} step="1" inputMode="numeric" placeholder="Other %"
            onChange={(e) => { setCustom(""); onChange(e.target.value === "" ? null : { pct: Math.min(100, Math.max(0, Number(e.target.value))), customPct: true }); }}
            className="w-20 py-2 text-sm bg-transparent focus:outline-none" data-testid="quote-tip-custom-pct" />
          <span className="text-sm text-[#64748B]">%</span>
        </div>
      </div>
      {val > 0 && <div className="text-sm text-[#059669] font-semibold mt-3" data-testid="quote-tip-amount">Gratuity: {money(val)}</div>}
    </div>
  );
}
