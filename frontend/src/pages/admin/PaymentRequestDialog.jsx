import { useState } from "react";
import { toast } from "sonner";
import { X, Send, Search } from "lucide-react";
import { api, money } from "../../lib/api";
import { PhoneCountryInput } from "../../components/PhoneCountryInput";
import { parseEmails, BAD_EMAIL, parsePhones, BAD_PHONE } from "../../lib/extraEmails";

const inp = "w-full px-3 py-2 border border-[#E2E8F0] rounded-lg text-sm focus:outline-none focus:border-[#0B3B5C]";
const Field = ({ label, children }) => <label className="block text-xs text-[#64748B] font-semibold">{label}<div className="mt-1">{children}</div></label>;
const SendResult = ({ label, r, testid }) => {
  if (!r) return <div className="text-xs text-[#64748B]" data-testid={testid}>{label}: not sent (no address or not ticked)</div>;
  const bad = (r.failed || []).length;
  return (
    <div className={`text-xs ${r.sent ? "text-[#065F46]" : "text-[#B91C1C] font-semibold"}`} data-testid={testid}>
      {label}: {r.sent ? `handed off to ${r.to || "guest"}` : `failed${r.error ? ` \u2014 ${r.error}` : ""}`}
      {r.sent && bad > 0 && ` \u00b7 failed for ${r.failed.join(", ")}`}
      {r.sent && <span className="text-[#64748B]"> · check "Payment requests" for delivered / not delivered</span>}
    </div>
  );
};


// Admin: send a guest a pay link (card or Zelle) for any amount, with or without a booking number.
export default function PaymentRequestDialog({ initial = {}, onClose, onSent }) {
  const [f, setF] = useState({ amount: "", reason: "", booking_id: "", customer_name: "", customer_email: "", customer_phone: "", extra_emails: "", extra_phones: "", send_email: true, send_text: true, ...initial });
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(null);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }));

  const lookup = async () => {
    const id = f.booking_id.trim().toUpperCase();
    if (!id) return;
    try {
      const { data } = await api.get(`/admin/payment-requests/lookup/${id}`);
      const b = data;
      setF((x) => ({ ...x, booking_id: id, customer_name: b.customer_name || "", customer_email: b.customer_email || "", customer_phone: b.customer_phone || "",
        amount: x.amount || (b.balance_due > 0 ? String(b.balance_due) : "") }));
      toast.success(`Loaded ${b.customer_name || id}`);
    } catch {
      toast.error(`Booking ${id} not found`);
    }
  };

  const send = async (e) => {
    e.preventDefault();
    const extra = parseEmails(f.extra_emails);
    if (BAD_EMAIL(extra)) { toast.error(`"${BAD_EMAIL(extra)}" isn't a valid email`); return; }
    const xph = parsePhones(f.extra_phones);
    if (BAD_PHONE(xph)) { toast.error(`"${BAD_PHONE(xph)}" isn't a valid phone number`); return; }
    setBusy(true);
    try {
      const { data } = await api.post("/admin/payment-requests", { ...f, extra_emails: extra.slice(0, 5), extra_phones: xph.slice(0, 5), amount: Number(f.amount), booking_id: f.booking_id.trim() || null });
      const how = [data.email?.sent && "emailed", data.text?.sent && "texted"].filter(Boolean).join(" + ");
      const failed = [data.email && !data.email.sent && "email", data.text && !data.text.sent && data.text.mode !== "whatsapp" && "text"].filter(Boolean);
      if (failed.length) toast.error(`Request ${data.id} created, but the ${failed.join(" and ")} didn't go out — see below`);
      else toast.success(`Payment request ${data.id} for ${money(data.amount)} ${how || "created"}`);
      setDone(data);
      onSent?.(data);
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Couldn't send the request");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[90] bg-black/40 flex items-center justify-center p-4" onClick={onClose} data-testid="payment-request-dialog">
      <form onSubmit={send} onClick={(e) => e.stopPropagation()} className="bg-white rounded-2xl w-full max-w-lg max-h-[90vh] overflow-y-auto p-6 space-y-3">
        <div className="flex items-start justify-between">
          <div>
            <div className="text-[10px] tracking-[0.25em] uppercase text-[#D4A94A] font-black">Request payment</div>
            <h3 className="font-[Georgia] text-xl text-[#0B3B5C] mt-1">Send a pay link to a guest</h3>
            <p className="text-xs text-[#64748B] mt-1">For a balance owed, extras, or a guest who booked by phone. They can pay by card or Zelle.</p>
          </div>
          <button type="button" onClick={onClose} className="text-[#64748B]" data-testid="payment-request-close"><X className="w-5 h-5" /></button>
        </div>
        {done ? (
          <div className="rounded-xl border border-[#059669]/30 bg-[#ECFDF5] p-4 text-sm text-[#065F46] space-y-2" data-testid="payment-request-done">
            <div className="font-bold">Request {done.id} created for {money(done.amount)}</div>
            <SendResult label="Email" r={done.email} testid="payment-request-email-result" />
            {done.text?.mode === "whatsapp"
              ? <div className="text-xs text-[#065F46]" data-testid="payment-request-text-result">WhatsApp: message ready — tap a green button to send it from your phone</div>
              : <SendResult label="Text" r={done.text} testid="payment-request-text-result" />}
            <div className="text-xs break-all">Pay link: <a href={done.pay_url} target="_blank" rel="noreferrer" className="underline" data-testid="payment-request-link">{done.pay_url}</a></div>
            <div className="flex flex-wrap gap-2">
              {(done.text?.whatsapp || []).map((w, i) => (
                <a key={w.to} href={w.url} target="_blank" rel="noreferrer" className="rounded-full bg-[#25D366] text-white px-4 py-2 text-xs font-bold" data-testid={`payment-request-whatsapp-${i}`}>WhatsApp {w.to}</a>
              ))}
              {!done.text?.whatsapp?.length && <a href={`https://wa.me/${(f.customer_phone || "").replace(/\D/g, "")}?text=${encodeURIComponent(`Hi ${f.customer_name.split(" ")[0]}, it's Rox Taxi. Here is your secure pay link for ${money(done.amount)}: ${done.pay_url}`)}`} target="_blank" rel="noreferrer" className="rounded-full bg-[#25D366] text-white px-4 py-2 text-xs font-bold" data-testid="payment-request-whatsapp">Send by WhatsApp from my phone</a>}
              <button type="button" onClick={() => { navigator.clipboard?.writeText(done.pay_url); toast.success("Pay link copied"); }} className="rounded-full border border-[#0B3B5C] text-[#0B3B5C] px-4 py-2 text-xs font-bold" data-testid="payment-request-copy">Copy link</button>
            </div>
            <button type="button" onClick={onClose} className="rounded-full bg-[#0B3B5C] text-white px-4 py-2 text-xs font-bold" data-testid="payment-request-finish">Done</button>
          </div>
        ) : (
          <>
            <Field label="Booking number (optional)">
              <div className="flex gap-2">
                <input value={f.booking_id} onChange={set("booking_id")} placeholder="e.g. CB-6N6MRQ26 — leave blank for a phone guest" className={`${inp} uppercase`} data-testid="payment-request-booking-id" />
                <button type="button" onClick={lookup} className="shrink-0 inline-flex items-center gap-1 rounded-lg border border-[#0B3B5C] text-[#0B3B5C] px-3 text-xs font-bold" data-testid="payment-request-lookup"><Search className="w-3.5 h-3.5" /> Load</button>
              </div>
            </Field>
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Amount ($)"><input required type="number" min="0.5" step="0.01" value={f.amount} onChange={set("amount")} className={inp} data-testid="payment-request-amount" /></Field>
              <Field label="Guest name"><input required value={f.customer_name} onChange={set("customer_name")} className={inp} data-testid="payment-request-name" /></Field>
            </div>
            <Field label="What it's for"><input required minLength={3} value={f.reason} onChange={set("reason")} placeholder="Balance owed, extra stop, airport run booked by phone…" className={inp} data-testid="payment-request-reason" /></Field>
            <Field label="Email"><input type="email" value={f.customer_email} onChange={set("customer_email")} className={inp} data-testid="payment-request-email" /></Field>
            <Field label="Also email the pay link to (optional)"><input value={f.extra_emails} onChange={set("extra_emails")} placeholder="e.g. partner@example.com, office@hotel.com" className={inp} data-testid="payment-request-extra-emails" /></Field>
            <Field label="Mobile"><PhoneCountryInput value={f.customer_phone} onChange={(v) => setF((x) => ({ ...x, customer_phone: v }))} testid="payment-request-phone" className="!rounded-lg" /></Field>
            <Field label="Also text the pay link to (optional)"><input value={f.extra_phones} onChange={set("extra_phones")} placeholder="e.g. +1 242 555 1234, +1 305 555 9876" className={inp} data-testid="payment-request-extra-phones" /></Field>
            <div className="flex flex-wrap gap-4 text-xs font-semibold text-[#0B3B5C]">
              <label className="inline-flex items-center gap-2"><input type="checkbox" checked={f.send_email} onChange={set("send_email")} data-testid="payment-request-send-email" /> Email the pay link</label>
              <label className="inline-flex items-center gap-2"><input type="checkbox" checked={f.send_text} onChange={set("send_text")} data-testid="payment-request-send-text" /> Text + WhatsApp the pay link</label>
            </div>
            <button type="submit" disabled={busy} className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#E86A3C] text-white py-2.5 text-sm font-bold disabled:opacity-60 hover:bg-[#d55a30] transition-colors" data-testid="payment-request-submit">
              <Send className="w-4 h-4" /> {busy ? "Sending…" : `Send request${f.amount ? ` for ${money(Number(f.amount))}` : ""}`}
            </button>
          </>
        )}
      </form>
    </div>
  );
}
