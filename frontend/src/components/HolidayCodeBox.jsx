import { useState } from "react";
import { Snowflake, Loader2, X } from "lucide-react";
import { toast } from "sonner";
import { api, money } from "../lib/api";

// Festive promo-code entry at checkout; validates against /holiday-promo/check.
export function HolidayCodeBox({ applied, amount, onChange }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const apply = async () => {
    const c = code.trim().toUpperCase();
    if (!c) return;
    setBusy(true);
    try {
      const { data } = await api.get("/holiday-promo/check", { params: { code: c } });
      if (!data.valid) { toast.error("That holiday code isn't valid right now"); return; }
      toast.success(`Holiday code applied: ${data.pct}% off`, data.guest ? { description: "Guest rate. Sign in or create a free account for the full member discount." } : undefined);
      onChange({ code: data.code, pct: data.pct, guest: data.guest });
      setCode("");
    } catch { toast.error("Code could not be checked"); } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-[#7F1D1D]/25 bg-[#FEF2F2] p-3 text-[#7F1D1D]" data-testid="holiday-code-box">
      <div className="inline-flex items-center gap-1.5 text-[10px] tracking-[0.22em] uppercase font-bold mb-2"><Snowflake className="w-3.5 h-3.5" /> Holiday promo code</div>
      {applied ? (
        <div className="flex items-center justify-between text-sm" data-testid="holiday-code-applied">
          <span className="mono font-semibold">{applied.code} · {applied.pct}% off{applied.guest ? " (guest rate)" : ""}{amount > 0 ? ` (−${money(amount)})` : ""}</span>
          <button type="button" onClick={() => onChange(null)} aria-label="Remove code" data-testid="holiday-code-remove" className="opacity-70 hover:opacity-100"><X className="w-4 h-4" /></button>
        </div>
      ) : (
        <div className="flex gap-2">
          <input value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); apply(); } }}
            placeholder="Enter code" data-testid="holiday-code-input"
            className="mono flex-1 min-w-0 rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm tracking-wider focus:outline-none focus:ring-2 focus:ring-[#7F1D1D]/30" />
          <button type="button" onClick={apply} disabled={busy || !code.trim()} data-testid="holiday-code-apply-btn"
            className="rounded-lg bg-[#7F1D1D] text-white px-4 py-2 text-xs font-bold hover:bg-[#991B1B] transition-colors disabled:opacity-50 inline-flex items-center gap-1">
            {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />} Apply
          </button>
        </div>
      )}
    </div>
  );
}
