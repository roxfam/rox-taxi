import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { MessageCircle, Check } from "lucide-react";
import { api } from "../../lib/api";

function ReminderRow({ r, day, onSent }) {
  const tap = async () => {
    window.open(r.wa_url, "_blank");
    try {
      const { data } = await api.post(`/admin/whatsapp-reminders/${r.id}/sent`, { leg: r.leg, day });
      onSent(r, data.sent_at);
    } catch {
      toast.error("Couldn't mark as sent");
    }
  };
  const key = `${r.id}-${r.leg}`;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 py-3 border-b border-[#E2E8F0] last:border-0" data-testid={`wa-reminder-row-${key}`}>
      <div className="min-w-0">
        <div className="text-sm font-semibold text-[#0B3B5C]">
          <span className="mono mr-2">{r.time}</span>{r.customer_name || "Guest"}
          {r.leg === "return" && <span className="ml-2 text-[10px] uppercase tracking-wider font-black text-[#D4A94A]">Return</span>}
        </div>
        <div className="text-xs text-[#64748B] truncate">{r.id} · {r.item_name}{r.pickup ? ` · from ${r.pickup}` : ""}</div>
      </div>
      {!r.phone ? (
        <span className="text-xs text-[#94a3b8]" data-testid={`wa-reminder-nophone-${key}`}>No phone on booking</span>
      ) : (
        <button type="button" onClick={tap} data-testid={`wa-reminder-send-${key}`}
          className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-bold transition-colors ${r.sent_at ? "bg-[#ECFDF5] text-[#059669] border border-[#059669]/30" : "bg-[#25D366] text-white hover:bg-[#1ebe5a]"}`}>
          {r.sent_at ? <><Check className="w-3.5 h-3.5" /> Sent · resend</> : <><MessageCircle className="w-3.5 h-3.5" /> WhatsApp reminder</>}
        </button>
      )}
    </div>
  );
}

export default function WhatsAppRemindersPanel() {
  const [which, setWhich] = useState("tomorrow");
  const [data, setData] = useState(null);
  const load = useCallback(() => {
    api.get("/admin/whatsapp-reminders", { params: { day: which } }).then((r) => setData(r.data)).catch(() => setData({ reminders: [] }));
  }, [which]);
  useEffect(() => { load(); }, [load]);
  const rows = data?.reminders || [];
  const left = rows.filter((r) => r.phone && !r.sent_at).length;
  const markSent = (r, at) => setData((d) => ({ ...d, reminders: d.reminders.map((x) => (x.id === r.id && x.leg === r.leg ? { ...x, sent_at: at } : x)) }));
  return (
    <div className="mt-6 rounded-2xl border border-[#25D366]/30 bg-white p-5" data-testid="wa-reminders-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[10px] tracking-[0.28em] uppercase text-[#059669] font-black">WhatsApp pickup reminders</div>
          <div className="serif text-lg text-[#0B3B5C]" data-testid="wa-reminders-summary">
            {rows.length ? `${rows.length} pickup(s) ${which} · ${left} still to remind` : `No pickups ${which}`}
          </div>
        </div>
        <div className="flex rounded-full bg-[#F1F5F9] p-1 text-xs font-semibold">
          {["today", "tomorrow"].map((d) => (
            <button key={d} type="button" onClick={() => setWhich(d)} data-testid={`wa-reminders-${d}`}
              className={`rounded-full px-3 py-1.5 capitalize ${which === d ? "bg-white shadow text-[#0B3B5C]" : "text-[#64748B]"}`}>{d}</button>
          ))}
        </div>
      </div>
      {rows.length > 0 && <div className="mt-3">{rows.map((r) => <ReminderRow key={`${r.id}-${r.leg}`} r={r} day={data.day} onSent={markSent} />)}</div>}
      <p className="mt-3 text-[11px] text-[#94a3b8]">Each button opens WhatsApp on your phone with the pickup time, route and tracking link written for you — just press send.</p>
    </div>
  );
}
