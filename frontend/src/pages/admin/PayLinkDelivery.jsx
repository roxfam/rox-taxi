import { useState } from "react";
import { Activity } from "lucide-react";
import { api } from "../../lib/api";

const TONE = { delivered: "text-[#059669]", sent: "text-[#059669]", failed: "text-[#C8102E]", pending: "text-[#B47F26]", unknown: "text-[#64748B]" };
const LABEL = { delivered: "Delivered", sent: "Accepted by mail server", failed: "Not delivered", pending: "Sent, waiting", unknown: "Unknown" };

function Line({ kind, to, s, testid }) {
  if (!s) return null;
  return (
    <div className={`${TONE[s.state]} text-[10px] leading-snug`} data-testid={testid}>
      <b>{kind}</b> {to}: {LABEL[s.state]}{s.detail ? ` (${s.detail})` : ""}
    </div>
  );
}

export default function PayLinkDelivery({ booking }) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  if (!booking.pay_text_last_sent_at && !booking.payment_email_last_sent_at) return null;

  const check = async () => {
    setBusy(true);
    try {
      setData((await api.get(`/admin/bookings/${booking.id}/pay-link-delivery`)).data);
    } catch (e) {
      setData({ error: e?.response?.data?.detail || "Couldn't check" });
    } finally {
      setBusy(false);
    }
  };

  const failed = data && [...(data.texts || []).flatMap((t) => [t.sms, t.whatsapp]), ...(data.emails || [])].some((s) => s?.state === "failed");
  const ok = data && [...(data.texts || []).flatMap((t) => [t.sms, t.whatsapp]), ...(data.emails || [])].some((s) => s?.state === "delivered");
  return (
    <div className="mt-1 max-w-[240px]" data-testid={`paylink-delivery-${booking.id}`}>
      <button type="button" onClick={check} disabled={busy}
        className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-1 rounded bg-[#0B3B5C]/10 text-[#0B3B5C] hover:bg-[#0B3B5C] hover:text-white disabled:opacity-60 transition-colors"
        data-testid={`paylink-delivery-check-${booking.id}`}>
        <Activity className="w-3 h-3" /> {busy ? "Checking…" : "Check delivery"}
      </button>
      {data?.error && <div className="text-[10px] text-[#C8102E]" data-testid={`paylink-delivery-error-${booking.id}`}>{data.error}</div>}
      {data && !data.error && (
        <div className="mt-1 space-y-0.5">
          {(data.texts || []).map((t, i) => (
            <div key={`t${i}`}>
              <Line kind="Text" to={t.to} s={t.sms} testid={`paylink-delivery-sms-${booking.id}-${i}`} />
              <Line kind="WhatsApp" to={t.to} s={t.whatsapp} testid={`paylink-delivery-wa-${booking.id}-${i}`} />
            </div>
          ))}
          {(data.emails || []).map((e, i) => <Line key={`e${i}`} kind="Email" to={e.to} s={e} testid={`paylink-delivery-email-${booking.id}-${i}`} />)}
          {failed && !ok && <div className="text-[10px] font-bold text-[#C8102E]" data-testid={`paylink-delivery-call-${booking.id}`}>Not reached, call the guest</div>}
        </div>
      )}
    </div>
  );
}
