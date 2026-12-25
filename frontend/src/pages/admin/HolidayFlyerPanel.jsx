import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Gift, Send } from "lucide-react";
import { api } from "../../lib/api";

// Admin card: email + text the holiday flyer once to every guest who has booked.
export default function HolidayFlyerPanel() {
  const [s, setS] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    api.get("/admin/holiday-flyer").then(({ data }) => setS(data)).catch(() => setS(null));
  }, []);
  useEffect(() => { load(); }, [load]);
  if (!s) return null;

  const sendAll = async () => {
    if (!window.confirm(`Email + text the holiday flyer to ${s.pending} guest(s) who haven't received it yet? New guests will also get it automatically.`)) return;
    setBusy(true);
    try {
      await api.post("/admin/holiday-flyer/send", { auto: true });
      toast.success("Sending the holiday flyer to your guests now");
      setTimeout(load, 4000);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Couldn't start sending");
    } finally {
      setBusy(false);
    }
  };
  const toggleAuto = async () => {
    const { data } = await api.post("/admin/holiday-flyer/auto", { auto: !s.auto });
    toast.success(data.auto ? "Auto-send on for new guests" : "Auto-send paused");
    load();
  };

  return (
    <section className="mt-6 rounded-2xl border border-[#E2E8F0] bg-white p-5 flex flex-col sm:flex-row gap-5" data-testid="holiday-flyer-panel">
      <img src={s.flyer_path} alt="Holiday flyer" className="w-full sm:w-40 rounded-xl object-cover" data-testid="holiday-flyer-preview" />
      <div className="flex-1">
        <h3 className="font-semibold text-[#0B3B5C] flex items-center gap-2"><Gift className="w-4 h-4" /> Holiday flyer to guests</h3>
        <p className="text-sm text-[#64748B] mt-1">Emails and texts the holiday flyer with a thank-you note, once per guest who has booked.</p>
        <div className="flex gap-5 mt-3 text-sm">
          <span data-testid="holiday-flyer-guests"><b>{s.guests}</b> guests</span>
          <span data-testid="holiday-flyer-sent"><b>{s.sent}</b> sent</span>
          <span data-testid="holiday-flyer-pending"><b>{s.pending}</b> waiting</span>
        </div>
        <div className="flex flex-wrap items-center gap-3 mt-4">
          <button type="button" onClick={sendAll} disabled={busy || s.pending === 0} className="inline-flex items-center gap-2 rounded-full bg-[#E86A3C] text-white px-4 py-2 text-sm font-semibold disabled:opacity-50" data-testid="holiday-flyer-send-btn">
            <Send className="w-4 h-4" />{busy ? "Starting…" : `Send to ${s.pending} guest(s)`}
          </button>
          <label className="inline-flex items-center gap-2 text-sm cursor-pointer" data-testid="holiday-flyer-auto-toggle">
            <input type="checkbox" checked={s.auto} onChange={toggleAuto} data-testid="holiday-flyer-auto-checkbox" />
            Auto-send to new guests as they book
          </label>
        </div>
      </div>
    </section>
  );
}
