import { useEffect, useState } from "react";
import { Search, Loader2, Wallet } from "lucide-react";
import { api, money } from "../lib/api";

const STATUS = {
  active: ["Active", "bg-[#ECFDF5] text-[#047857]"],
  pending: ["Awaiting payment", "bg-[#FFFBEB] text-[#B45309]"],
};

function Result({ r }) {
  const expired = r.expired;
  const [label, cls] = expired ? ["Expired", "bg-[#FEF2F2] text-[#B91C1C]"] : STATUS[r.status] || [r.status, "bg-[#F1F5F9] text-[#475569]"];
  const exp = r.expires_at ? new Date(r.expires_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" }) : "Never expires";
  return (
    <div className="mt-4 rounded-2xl bg-white border border-[#E2E8F0] p-5" data-testid="gift-balance-result">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[10px] tracking-[0.28em] uppercase font-black text-[#64748B]">Remaining balance</div>
          <div className="serif text-4xl text-[#0B3B5C] mt-1" data-testid="gift-balance-amount">{money(r.balance || 0)}</div>
          <div className="text-xs text-[#64748B] mt-1">of {money(r.amount || 0)} original value{r.recipient_name ? ` · for ${r.recipient_name}` : ""}</div>
        </div>
        <span className={`rounded-full px-3 py-1 text-xs font-bold ${cls}`} data-testid="gift-balance-status">{label}</span>
      </div>
      <div className="mt-3 text-xs text-[#475569]">Valid until: <b>{exp}</b></div>
      {r.used?.length > 0 && (
        <div className="mt-4 border-t border-[#E2E8F0] pt-3" data-testid="gift-balance-history">
          <div className="text-[10px] tracking-[0.28em] uppercase font-black text-[#64748B] mb-2">Recent use</div>
          {r.used.map((u, i) => (
            <div key={i} className="flex justify-between text-xs py-1 text-[#0B3B5C]">
              <span>{u.at} · {u.amount < 0 ? "Restored" : "Used on a booking"}</span>
              <span className="mono">{u.amount < 0 ? "+" : "−"}{money(Math.abs(u.amount))}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// Public "check my gift card balance" box — holder enters their code.
export function GiftBalanceCheck() {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    const c = new URLSearchParams(window.location.search).get("code");
    if (c) {
      setCode(c);
      lookup(c);
      setTimeout(() => document.getElementById("balance")?.scrollIntoView({ behavior: "smooth" }), 400);
    }
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const check = (e) => { e.preventDefault(); lookup(code); };
  const lookup = async (raw) => {
    const c = raw.trim().toUpperCase();
    if (c.length < 4) { setErr("Please enter the code from your gift card email."); return; }
    setBusy(true); setErr(""); setRes(null);
    try {
      const { data } = await api.get(`/gift-cards/${encodeURIComponent(c)}`);
      setRes(data);
    } catch (ex) {
      setErr(ex?.response?.status === 404 ? "We couldn't find that code. Check the spelling and try again." : "Couldn't check right now. Please try again.");
    } finally { setBusy(false); }
  };
  return (
    <section className="rounded-3xl bg-[#FBF7EF] border border-[#D4A94A]/30 p-6 sm:p-8" id="balance" data-testid="gift-balance-check">
      <div className="flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#D4A94A] font-bold"><Wallet className="w-4 h-4" /> Gift card balance</div>
      <h2 className="serif text-2xl sm:text-3xl text-[#0B3B5C] mt-2">Check how much is left on your card</h2>
      <form onSubmit={check} className="mt-4 flex flex-col sm:flex-row gap-3">
        <input value={code} onChange={(e) => setCode(e.target.value)} placeholder="Enter your gift code, e.g. XMAS-7K2Q" autoComplete="off"
          className="flex-1 rounded-full border border-[#E2E8F0] bg-white px-5 py-3 text-sm uppercase tracking-wider outline-none focus:border-[#0B3B5C]" data-testid="gift-balance-input" />
        <button type="submit" disabled={busy} className="inline-flex items-center justify-center gap-2 rounded-full bg-[#0B3B5C] text-white px-6 py-3 text-sm font-semibold hover:bg-[#0B192C] disabled:opacity-60 transition-colors" data-testid="gift-balance-submit">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />} Check balance
        </button>
      </form>
      {err && <p className="mt-3 text-sm text-[#B91C1C]" data-testid="gift-balance-error">{err}</p>}
      {res && <Result r={res} />}
    </section>
  );
}
