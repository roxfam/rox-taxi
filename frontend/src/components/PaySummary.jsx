import { Copy, MapPin, FileText } from "lucide-react";
import { Link } from "react-router-dom";
import { money } from "../lib/api";

function Line({ k, v, testid, tone = "" }) {
  return (
    <div className="flex items-center justify-between gap-3 text-sm" data-testid={testid}>
      <span className="text-[#64748B]">{k}</span>
      <span className={`mono font-semibold ${tone || "text-[#0B3B5C]"}`}>{v}</span>
    </div>
  );
}

export function PaySummary({ booking, total, dueNow, balanceLater, status, onCopyLink }) {
  const n = (k) => Number(booking[k] || 0);
  const vat = n("vat_amount"), fee = n("processing_fee"), tip = n("tip_amount");
  const discounts = n("promotion_discount") + n("online_discount") + n("admin_discount");
  const sub = Number(booking.subtotal_before_tax ?? (total - vat - fee - tip + n("gift_credit") + discounts));
  const adj = Math.round((total - (sub + vat + fee + tip - discounts - n("gift_credit"))) * 100) / 100;
  const date = booking.booking_date ? new Date(booking.booking_date).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—";
  const badge = { paid: "bg-emerald-50 text-emerald-700", cancelled: "bg-red-50 text-red-700" }[status] || "bg-amber-50 text-amber-800";
  return (
    <aside className="rounded-3xl border border-[#E2E8F0] bg-white p-6 lg:p-7 h-fit lg:sticky lg:top-28" data-testid="pay-summary">
      <div className="flex items-center justify-between">
        <span className="text-xs tracking-[0.28em] uppercase text-[#64748B]">Order summary</span>
        <span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${badge}`} data-testid="pay-status-badge">
          {status === "paid" ? "Paid" : status === "cancelled" ? "Cancelled" : "Awaiting payment"}
        </span>
      </div>
      <div className="mt-4 text-[#0B3B5C] font-semibold leading-snug">{booking.item_name}</div>
      <div className="mt-1 text-xs text-[#64748B]">{date} · {booking.passengers || 1} guest{Number(booking.passengers) === 1 ? "" : "s"}{booking.service_type === "rental" && booking.days ? ` · ${booking.days} days` : ""}</div>
      <div className="mt-1 text-xs text-[#64748B]">Booked for {booking.customer_name || "—"}</div>

      <div className="mt-5 space-y-2.5 border-t border-[#E2E8F0] pt-4">
        <Line k="Service" v={money(sub)} testid="pay-sum-subtotal" />
        {vat > 0 && <Line k={`VAT${booking.vat_pct ? ` (${Math.round(Number(booking.vat_pct) * 100)}%)` : ""}`} v={money(vat)} testid="pay-sum-vat" />}
        {fee > 0 && <Line k="Processing fee" v={money(fee)} testid="pay-sum-fee" />}
        {tip > 0 && <Line k="Driver tip" v={money(tip)} testid="pay-sum-tip" tone="text-emerald-700" />}
        {discounts > 0 && <Line k={booking.promotion_label || "Discount"} v={`−${money(discounts)}`} testid="pay-sum-discount" tone="text-emerald-700" />}
        {n("gift_credit") > 0 && <Line k="Gift card" v={`−${money(n("gift_credit"))}`} testid="pay-sum-gift" tone="text-emerald-700" />}
        {Math.abs(adj) >= 0.01 && <Line k={adj < 0 ? "Discount / adjustment" : "Other charges"} v={adj < 0 ? `−${money(-adj)}` : money(adj)} testid="pay-sum-adjust" tone={adj < 0 ? "text-emerald-700" : ""} />}
      </div>

      <div className="mt-4 border-t border-[#E2E8F0] pt-4 flex items-baseline justify-between">
        <span className="text-sm font-semibold text-[#0B3B5C]">Total (USD)</span>
        <span className="mono text-2xl text-[#0B3B5C] font-black tracking-tight" data-testid="pay-sum-total">{money(total)}</span>
      </div>
      {balanceLater > 0 && (
        <div className="mt-3 space-y-1 rounded-xl bg-[#FBF7EF] p-3 text-xs" data-testid="pay-deposit-split">
          <div className="flex justify-between text-[#0B3B5C] font-semibold"><span>Deposit due now</span><span className="mono" data-testid="pay-deposit-now">{money(dueNow)}</span></div>
          <div className="flex justify-between text-[#64748B]"><span>Balance before your trip</span><span className="mono" data-testid="pay-balance-later">{money(balanceLater)}</span></div>
        </div>
      )}

      <div className="mt-6 space-y-2.5 text-sm border-t border-[#E2E8F0] pt-4">
        {booking.invoice_number && (
          <a href={`${process.env.REACT_APP_BACKEND_URL}/api/bookings/${booking.id}/receipt.pdf`} className="flex items-center gap-2 text-[#0B3B5C] hover:text-[#E86A3C]" data-testid="pay-invoice-pdf">
            <FileText className="w-4 h-4" /> <span data-testid="pay-invoice-number">Invoice {booking.invoice_number}</span> · PDF
          </a>
        )}
        <Link to={`/track?id=${booking.id}`} className="flex items-center gap-2 text-[#0B3B5C] hover:text-[#E86A3C]" data-testid="pay-track-link"><MapPin className="w-4 h-4" /> Track this booking</Link>
        <button onClick={onCopyLink} className="flex items-center gap-2 text-[#0B3B5C] hover:text-[#E86A3C]" data-testid="pay-copy-share"><Copy className="w-4 h-4" /> Copy payment link</button>
      </div>
    </aside>
  );
}
