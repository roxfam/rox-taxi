import { useState } from "react";
import { toast } from "sonner";
import { MessageSquare } from "lucide-react";
import { api } from "../../lib/api";
import { BAD_PHONE, parsePhones } from "../../lib/extraEmails";

function TextPayLinkDialog({ booking, onClose, onDone }) {
  const guest = booking.customer_phone;
  const [toGuest, setToGuest] = useState(Boolean(guest));
  const [extra, setExtra] = useState((booking.payment_extra_phones || []).join(", "));
  const [busy, setBusy] = useState(false);
  const [links, setLinks] = useState(null);
  const [smsNote, setSmsNote] = useState("");

  const submit = async () => {
    const list = parsePhones(extra);
    if (BAD_PHONE(list)) { toast.error(`"${BAD_PHONE(list)}" isn't a valid phone number`); return; }
    if (!(toGuest && guest) && !list.length) { toast.error("Add a number to text"); return; }
    setBusy(true);
    try {
      const { data } = await api.post(`/admin/bookings/${booking.id}/text-pay-link`, { extra_phones: list.slice(0, 5), include_guest: toGuest });
      if (data.mode === "whatsapp") { setLinks(data.whatsapp || []); return; }
      if (data.sent) toast.success(`Pay link texted to ${data.to}`);
      else toast.error(`Text failed: ${data.error || "unknown"} — send it by WhatsApp below`);
      setSmsNote(data.sent ? `Text sent to ${data.to}. Also send it on WhatsApp:` : "Text didn't go out — send it on WhatsApp instead:");
      setLinks(data.whatsapp || []);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Send failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[220] bg-[#0B192C]/80 backdrop-blur-sm flex items-end sm:items-center justify-center p-4" data-testid="text-paylink-dialog">
      <div className="w-full max-w-md bg-white rounded-3xl shadow-2xl overflow-hidden">
        <div className="p-6 border-b border-[#E2E8F0] bg-gradient-to-r from-[#059669]/5 to-transparent">
          <div className="text-xs tracking-[0.3em] uppercase text-[#059669] font-black inline-flex items-center gap-1">
            <MessageSquare className="w-3.5 h-3.5" /> Text + WhatsApp pay link
          </div>
          <h2 className="serif text-xl text-[#0B3B5C] mt-1">Send to <strong>{toGuest && guest ? guest : "the numbers below"}</strong></h2>
          <p className="text-xs text-[#64748B] mt-1.5">Texts a tap-to-pay link for booking {booking.id}, then gives you a one-tap WhatsApp with the same message.</p>
        </div>
        {links ? (
          <div className="p-6 space-y-3" data-testid="text-paylink-whatsapp-links">
            <p className="text-sm text-[#0B3B5C]" data-testid="text-paylink-sms-note">{smsNote || "Tap each button, then press send in WhatsApp:"}</p>
            {links.map((w, i) => (
              <a key={w.to} href={w.url} target="_blank" rel="noreferrer" className="block text-center rounded-full bg-[#25D366] text-white px-4 py-3 text-sm font-bold" data-testid={`text-paylink-whatsapp-${i}`}>WhatsApp {w.to}</a>
            ))}
            <div className="flex justify-end pt-2"><button onClick={onDone} className="rounded-full border border-[#E2E8F0] px-4 py-2 text-sm" data-testid="text-paylink-done">Done</button></div>
          </div>
        ) : (
        <div className="p-6 space-y-4">
          {guest && (
            <label className="flex items-center gap-2 text-sm text-[#0B3B5C]">
              <input type="checkbox" checked={toGuest} onChange={(e) => setToGuest(e.target.checked)} data-testid="text-paylink-include-guest" />
              Send to the guest ({guest})
            </label>
          )}
          <div>
            <label className="block text-[10px] uppercase tracking-[0.25em] text-[#64748B] font-black mb-2">{toGuest && guest ? "Also send to (optional)" : "Send to these numbers"}</label>
            <input value={extra} onChange={(e) => setExtra(e.target.value)} placeholder="e.g. +1 242 555 1234, +1 305 555 9876"
              className="w-full rounded-xl border border-[#E2E8F0] py-2 px-3 text-sm" data-testid="text-paylink-extra" />
            <div className="text-[10px] text-[#94a3b8] mt-1">Up to 5, separated by commas. Saved on this booking for future resends.</div>
          </div>
          <div className="flex items-center justify-end gap-2 pt-2">
            <button onClick={onClose} className="rounded-full border border-[#E2E8F0] px-4 py-2 text-sm" data-testid="text-paylink-cancel">Cancel</button>
            <button onClick={submit} disabled={busy} className="rounded-full bg-[#059669] text-white px-4 py-2 text-sm font-semibold hover:bg-[#047857] disabled:opacity-60" data-testid="text-paylink-send">
              {busy ? "Sending…" : "Text + WhatsApp pay link"}
            </button>
          </div>
        </div>
        )}
      </div>
    </div>
  );
}

export default function TextPayLinkButton({ booking, onSent }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        title="Text the pay link and WhatsApp it from your phone"
        className="mt-1 inline-flex items-center gap-1 whitespace-nowrap text-[10px] font-semibold px-2 py-1 rounded bg-[#059669]/10 text-[#059669] hover:bg-[#059669] hover:text-white transition-colors"
        data-testid={`admin-text-paylink-btn-${booking.id}`}
      >
        <MessageSquare className="w-3 h-3" />
        Text / WhatsApp pay link
      </button>
      {open && <TextPayLinkDialog booking={booking} onClose={() => setOpen(false)} onDone={() => { setOpen(false); onSent?.(); }} />}
    </>
  );
}
