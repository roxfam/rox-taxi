import { useState } from "react";
import { CreditCard, Copy, Loader2, Lock, Landmark, Check } from "lucide-react";
import { toast } from "sonner";
import { money } from "../lib/api";
import { PayPalPayButtons } from "./PayPalPayButtons";
import { PaymentBrandRow } from "./PaymentBrands";

const PayPalMark = () => <span className="font-black italic text-[13px] sm:text-[15px] leading-none"><span className="text-[#003087]">Pay</span><span className="text-[#009cde]">Pal</span></span>;

const copy = async (v, label) => {
  try { await navigator.clipboard.writeText(v); toast.success(label); } catch { toast.error("Copy failed"); }
};

function MethodTab({ id, active, onPick, icon, title, note }) {
  const on = active === id;
  return (
    <button type="button" onClick={() => onPick(id)} role="radio" aria-checked={on} data-testid={`pay-method-${id}`}
      className={`relative flex flex-col items-start gap-2 rounded-2xl border-2 p-3 sm:p-4 text-left transition-[border-color,box-shadow,background-color] ${on ? "border-[#0B3B5C] bg-[#0B3B5C]/[0.03] shadow-[0_8px_24px_rgba(11,59,92,0.10)]" : "border-[#E2E8F0] hover:border-[#94A3B8] bg-white"}`}>
      <span className={`absolute top-2.5 right-2.5 sm:top-3 sm:right-3 w-4 h-4 sm:w-5 sm:h-5 rounded-full border-2 flex items-center justify-center ${on ? "border-[#0B3B5C] bg-[#0B3B5C]" : "border-[#CBD5E1]"}`}>
        {on && <Check className="w-3 h-3 text-white" />}
      </span>
      <span className="h-6 pr-5 flex items-center text-[#0B3B5C]">{icon}</span>
      <span className="font-semibold text-sm text-[#0B3B5C]">{title}</span>
      <span className="text-[11px] text-[#64748B] leading-tight">{note}</span>
    </button>
  );
}

function ZelleRow({ label, value, testid, onCopy }) {
  return (
    <li className="flex items-center justify-between gap-3 px-4 py-3">
      <span className="text-xs text-[#64748B]">{label}</span>
      {onCopy ? (
        <button type="button" onClick={onCopy} className="mono text-sm text-[#0B3B5C] font-semibold inline-flex items-center gap-1.5 whitespace-nowrap hover:text-[#E86A3C]" data-testid={testid}>
          {value || "—"} <Copy className="w-3.5 h-3.5" />
        </button>
      ) : <span className="mono text-sm text-[#E86A3C] font-black" data-testid={testid}>{value}</span>}
    </li>
  );
}

export function PayMethods({ booking, cfg, dueNow, total, payingWith, onStripe, onPaypalPaid }) {
  const hasZelle = !!(cfg.zelle_email || cfg.zelle_phone);
  const [method, setMethod] = useState("card");
  return (
    <div data-testid="pay-method-section">
      <div role="radiogroup" aria-label="Payment method" className={`grid gap-3 ${hasZelle ? "grid-cols-3" : "grid-cols-2"}`}>
        <MethodTab id="card" active={method} onPick={setMethod} icon={<CreditCard className="w-6 h-6" />} title="Card" note="Visa, Mastercard, Amex, Apple Pay, Google Pay" />
        <MethodTab id="paypal" active={method} onPick={setMethod} icon={<PayPalMark />} title="PayPal" note="Pay with your PayPal balance or card" />
        {hasZelle && <MethodTab id="zelle" active={method} onPick={setMethod} icon={<Landmark className="w-6 h-6" />} title="Zelle" note="US bank transfer, no fees" />}
      </div>

      <div className="mt-5 rounded-2xl border border-[#E2E8F0] bg-[#FAFBFC] p-5" data-testid={`pay-panel-${method}`}>
        {method === "card" && (
          <>
            <div className="flex items-center justify-between gap-3 flex-wrap">
              <span className="text-sm text-[#334155]">Secure card checkout by Stripe</span>
              <PaymentBrandRow />
            </div>
            <button onClick={onStripe} disabled={!!payingWith} data-testid="pay-stripe-btn"
              className="btn-shine mt-4 w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#0B3B5C] hover:bg-[#0f4a73] text-white py-4 text-base font-semibold transition-colors disabled:opacity-60">
              {payingWith === "stripe" ? <Loader2 className="w-5 h-5 animate-spin" /> : <Lock className="w-4 h-4" />}
              Pay {money(dueNow)} securely
            </button>
            <p className="mt-3 text-[11px] text-center text-[#64748B]">You'll be taken to Stripe's secure page and brought back here once it's done.</p>
          </>
        )}
        {method === "paypal" && (
          <div data-testid="pay-paypal-btn">
            <p className="text-sm text-[#334155] mb-3">A PayPal window opens to confirm <span className="mono font-bold text-[#0B3B5C]">{money(dueNow)}</span>.</p>
            <PayPalPayButtons key={total} bookingId={booking.id} title={`Pay ${money(dueNow)} with PayPal`} onPaid={onPaypalPaid} />
          </div>
        )}
        {method === "zelle" && hasZelle && (
          <div data-testid="pay-zelle-block">
            <p className="text-sm text-[#334155]">Send the exact amount from your banking app and add your booking code as the memo. We confirm your booking as soon as the transfer arrives.</p>
            <ul className="mt-4 rounded-xl border border-[#E2E8F0] bg-white divide-y divide-[#E2E8F0]">
              {cfg.zelle_email && <ZelleRow label="Send to (email)" value={cfg.zelle_email} testid="pay-zelle-email" onCopy={() => copy(cfg.zelle_email, "Zelle email copied")} />}
              {cfg.zelle_phone && <ZelleRow label="Send to (phone)" value={cfg.zelle_phone} testid="pay-zelle-phone" onCopy={() => copy(cfg.zelle_phone, "Zelle phone copied")} />}
              <ZelleRow label="Amount" value={money(dueNow)} testid="pay-zelle-amount" />
              <ZelleRow label="Memo" value={booking.id} testid="pay-zelle-memo" onCopy={() => copy(booking.id, "Memo copied")} />
            </ul>
          </div>
        )}
      </div>
    </div>
  );
}
