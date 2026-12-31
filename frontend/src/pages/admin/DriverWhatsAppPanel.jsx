import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Car, Check, MessageCircle } from "lucide-react";
import { api } from "../../lib/api";

function TripRow({ t, day, onSent }) {
  const key = `${t.id}-${t.leg}`;
  const tap = async () => {
    window.open(t.wa_url, "_blank");
    try {
      const { data } = await api.post(`/admin/whatsapp-driver-jobs/${t.id}/sent`, { leg: t.leg, day });
      onSent(t, data.sent_at);
    } catch {
      toast.error("Couldn't mark as sent");
    }
  };
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 py-2" data-testid={`driver-wa-trip-${key}`}>
      <div className="min-w-0 text-xs text-[#0B3B5C]">
        <span className="mono font-bold mr-2">{t.time}</span>#{t.id}
        {t.leg === "return" && <span className="ml-1.5 text-[10px] uppercase font-black text-[#D4A94A]">Return</span>}
        {t.accepted && <span className="ml-1.5 text-[10px] uppercase font-black text-[#059669]">Accepted</span>}
        <div className="text-[#64748B] truncate">{t.from} → {t.to} · {t.customer_name || "Guest"}</div>
      </div>
      <button type="button" onClick={tap} data-testid={`driver-wa-send-${key}`}
        className={`inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-[11px] font-bold ${t.sent_at ? "bg-[#ECFDF5] text-[#059669] border border-[#059669]/30" : "bg-[#25D366] text-white hover:bg-[#1ebe5a]"}`}>
        {t.sent_at ? <><Check className="w-3 h-3" /> Sent · resend</> : <><MessageCircle className="w-3 h-3" /> WhatsApp trip</>}
      </button>
    </div>
  );
}

export default function DriverWhatsAppPanel() {
  const [which, setWhich] = useState("today");
  const [data, setData] = useState(null);
  const load = useCallback(() => {
    api.get("/admin/whatsapp-driver-jobs", { params: { day: which } }).then((r) => setData(r.data)).catch(() => setData({ drivers: [] }));
  }, [which]);
  useEffect(() => { load(); }, [load]);
  const drivers = data?.drivers || [];
  const markSent = (t, at) => setData((d) => ({ ...d, drivers: d.drivers.map((dr) => ({ ...dr, trips: dr.trips.map((x) => (x.id === t.id && x.leg === t.leg ? { ...x, sent_at: at } : x)) })) }));
  return (
    <div className="mt-6 rounded-2xl border border-[#0369A1]/25 bg-white p-5" data-testid="driver-wa-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[10px] tracking-[0.28em] uppercase text-[#0369A1] font-black inline-flex items-center gap-1"><Car className="w-3.5 h-3.5" /> WhatsApp driver jobs</div>
          <div className="serif text-lg text-[#0B3B5C]" data-testid="driver-wa-summary">
            {drivers.length ? `${drivers.length} driver(s) · ${drivers.reduce((n, d) => n + d.trips.length, 0)} trip(s) ${which}` : `No assigned trips ${which}`}
          </div>
        </div>
        <div className="flex rounded-full bg-[#F1F5F9] p-1 text-xs font-semibold">
          {["today", "tomorrow"].map((d) => (
            <button key={d} type="button" onClick={() => setWhich(d)} data-testid={`driver-wa-${d}`}
              className={`rounded-full px-3 py-1.5 capitalize ${which === d ? "bg-white shadow text-[#0B3B5C]" : "text-[#64748B]"}`}>{d}</button>
          ))}
        </div>
      </div>
      {drivers.map((d) => (
        <div key={d.phone} className="mt-4 rounded-xl border border-[#E2E8F0] p-3" data-testid={`driver-wa-driver-${d.phone.replace(/\D/g, "")}`}>
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E2E8F0] pb-2">
            <div className="text-sm font-semibold text-[#0B3B5C]">{d.driver_name} <span className="text-xs text-[#64748B] font-normal">{d.phone}</span></div>
            <a href={d.all_wa_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-full border border-[#25D366] text-[#128C4A] px-3 py-1.5 text-[11px] font-bold hover:bg-[#ECFDF5]" data-testid={`driver-wa-all-${d.phone.replace(/\D/g, "")}`}>
              <MessageCircle className="w-3 h-3" /> WhatsApp all {d.trips.length} trip(s)
            </a>
          </div>
          {d.trips.map((t) => <TripRow key={`${t.id}-${t.leg}`} t={t} day={data.day} onSent={markSent} />)}
        </div>
      ))}
      <p className="mt-3 text-[11px] text-[#94a3b8]">Opens WhatsApp on your phone with the full trip sheet (guest, time, route, map, passengers, bags, notes, trip link) — never prices. Just press send.</p>
    </div>
  );
}
