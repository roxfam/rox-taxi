import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Plus, RefreshCw, Send } from "lucide-react";
import { api, money } from "../../lib/api";
import { promptExtraEmails, promptExtraPhones } from "../../lib/extraEmails";
import PaymentRequestDialog from "./PaymentRequestDialog";

const PAID = ["paid", "partially_refunded", "refunded"];
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "—");

function ResendButton({ r, onDone }) {
  const [busy, setBusy] = useState(false);
  const go = async () => {
    if (!window.confirm(`Resend the ${money(r.total)} pay link to ${r.customer_name}?`)) return;
    const extra = promptExtraEmails(r.customer_email, r.payment_extra_emails);
    if (extra === null) return;
    const xph = promptExtraPhones(r.customer_phone, r.payment_extra_phones);
    if (xph === null) return;
    setBusy(true);
    try {
      const { data } = await api.post(`/admin/payment-requests/${r.id}/resend`, { extra_emails: extra, extra_phones: xph });
      const ch = [data.email && data.email.sent !== false && "email", data.text?.sent && "text"].filter(Boolean).join(" + ");
      if (ch) toast.success(`Pay link resent by ${ch}`); else toast.error("Nothing was sent — check the email/phone");
      onDone();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Couldn't resend");
    } finally {
      setBusy(false);
    }
  };
  return (
    <button type="button" onClick={go} disabled={busy} className="inline-flex items-center gap-1 underline text-[#047857] font-semibold disabled:opacity-50" data-testid={`payreq-resend-${r.id}`}>
      <Send className="w-3 h-3" />{busy ? "Sending…" : "Resend"}
    </button>
  );
}

// Admin list of every custom payment request with paid/unpaid status and resend.
export default function PaymentRequestsPanel() {
  const [rows, setRows] = useState(null);
  const [filter, setFilter] = useState("all");
  const [open, setOpen] = useState(false);
  const load = useCallback(() => {
    api.get("/admin/payment-requests").then(({ data }) => setRows(data.requests || [])).catch(() => setRows([]));
  }, []);
  useEffect(() => { load(); }, [load]);
  const list = (rows || []).filter((r) => filter === "all" || (filter === "paid" ? PAID.includes(r.payment_status) : !PAID.includes(r.payment_status)));
  const unpaid = (rows || []).filter((r) => !PAID.includes(r.payment_status));
  const owed = unpaid.reduce((s, r) => s + Number(r.total || 0), 0);

  return (
    <section className="mt-8 bg-white rounded-xl border border-[#E2E8F0] overflow-hidden" data-testid="payment-requests-panel">
      <div className="p-4 border-b border-[#E2E8F0] flex flex-wrap items-center gap-3">
        <div className="mr-auto">
          <h2 className="font-semibold text-[#0B3B5C]">Payment requests</h2>
          <p className="text-xs text-[#64748B]" data-testid="payreq-summary">{unpaid.length} unpaid · {money(owed)} outstanding · {(rows || []).length} total</p>
        </div>
        <select value={filter} onChange={(e) => setFilter(e.target.value)} className="text-xs border border-[#E2E8F0] rounded-md px-2 py-1.5" data-testid="payreq-filter">
          <option value="all">All</option><option value="unpaid">Unpaid</option><option value="paid">Paid</option>
        </select>
        <button type="button" onClick={load} className="text-xs px-2 py-1.5 rounded-md border border-[#E2E8F0] inline-flex items-center gap-1" data-testid="payreq-refresh"><RefreshCw className="w-3 h-3" /> Refresh</button>
        <button type="button" onClick={() => setOpen(true)} className="text-xs px-3 py-1.5 rounded-md bg-[#0B3B5C] text-white font-semibold inline-flex items-center gap-1 hover:bg-[#0B192C] transition-colors" data-testid="payreq-new"><Plus className="w-3 h-3" /> New request</button>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-[#F8FAFC] text-[11px] uppercase tracking-wider text-[#64748B]">
            <tr><th className="text-left p-3">Request</th><th className="text-left p-3">Guest</th><th className="text-left p-3">For</th><th className="text-right p-3">Amount</th><th className="text-left p-3">Status</th><th className="text-left p-3">Actions</th></tr>
          </thead>
          <tbody>
            {rows === null && <tr><td colSpan={6} className="p-4 text-xs text-[#64748B]">Loading…</td></tr>}
            {rows && list.length === 0 && <tr><td colSpan={6} className="p-4 text-xs text-[#64748B]" data-testid="payreq-empty">No payment requests yet.</td></tr>}
            {list.map((r) => {
              const paid = PAID.includes(r.payment_status);
              return (
                <tr key={r.id} className="border-t border-[#E2E8F0]" data-testid={`payreq-row-${r.id}`}>
                  <td className="p-3"><div className="mono font-semibold text-[#0B3B5C]">{r.id}</div><div className="text-[11px] text-[#64748B]">Sent {day(r.created_at)}{r.request_resend_count ? ` · resent ${r.request_resend_count}×` : ""}</div>{!paid && <div className={`text-[11px] font-semibold ${r.pay_link_opened_at ? "text-[#059669]" : "text-[#DC2626]"}`} data-testid={`payment-request-opened-${r.id}`}>{r.pay_link_opened_at ? `Opened ${r.pay_link_open_count || 1}× · last ${day(r.pay_link_opened_at)}` : "Not opened yet"}</div>}</td>
                  <td className="p-3"><div className="font-medium">{r.customer_name}</div><div className="text-[11px] text-[#64748B]">{[r.customer_email, r.customer_phone].filter(Boolean).join(" · ")}</div>{r.payment_extra_emails?.length > 0 && <div className="text-[11px] text-[#0369A1]" data-testid={`payreq-extra-${r.id}`}>+ {r.payment_extra_emails.join(", ")}</div>}{r.payment_extra_phones?.length > 0 && <div className="text-[11px] text-[#047857]" data-testid={`payreq-extra-phones-${r.id}`}>+ {r.payment_extra_phones.join(", ")}</div>}</td>
                  <td className="p-3"><div>{r.notes || r.item_name}</div><div className="text-[11px] text-[#64748B]">{r.parent_booking_id ? `Booking ${r.parent_booking_id}` : "Phone / walk-in guest"}</div></td>
                  <td className="p-3 text-right mono font-semibold">{money(r.total)}</td>
                  <td className="p-3">
                    <span className={`inline-flex text-[11px] font-black uppercase px-2 py-0.5 rounded ${paid ? "bg-[#059669]/15 text-[#047857]" : "bg-[#DC2626]/15 text-[#B91C1C]"}`} data-testid={`payreq-status-${r.id}`}>{paid ? "Paid" : "Unpaid"}</span>
                    {paid && r.paid_at && <div className="text-[11px] text-[#64748B] mt-0.5">{day(r.paid_at)}{r.payment_method ? ` · ${r.payment_method}` : ""}</div>}
                  </td>
                  <td className="p-3 text-xs space-x-3 whitespace-nowrap">
                    {!paid && <ResendButton r={r} onDone={load} />}
                    <a href={`/pay/${r.id}`} target="_blank" rel="noreferrer" className="underline text-[#0B3B5C]" data-testid={`payreq-open-${r.id}`}>Open link</a>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {open && <PaymentRequestDialog onClose={() => { setOpen(false); load(); }} onSent={load} />}
    </section>
  );
}
