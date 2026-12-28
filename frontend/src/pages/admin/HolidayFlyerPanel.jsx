import { useCallback, useEffect, useState } from "react";
import { Megaphone } from "lucide-react";
import { api } from "../../lib/api";
import BlastComposer from "./BlastComposer";
import BlastHistory from "./BlastHistory";
import BlastContacts from "./BlastContacts";

// Admin card: compose a seasonal/promo email + text blast (with optional flyer) to every guest who has booked.
export default function HolidayFlyerPanel() {
  const [s, setS] = useState(null);
  const load = useCallback(() => {
    api.get("/admin/blasts").then(({ data }) => setS(data)).catch(() => setS(null));
  }, []);
  useEffect(() => { load(); }, [load]);
  if (!s) return null;
  return (
    <section className="mt-6 rounded-2xl border border-[#E2E8F0] bg-white p-5" data-testid="holiday-flyer-panel">
      <h3 className="font-semibold text-[#0B3B5C] flex items-center gap-2"><Megaphone className="w-4 h-4" /> Guest email &amp; text blast</h3>
      <p className="text-sm text-[#64748B] mt-1">
        Send a seasonal greeting, promo or announcement once to each of your <b data-testid="blast-guest-count">{s.guests}</b> people — everyone who has booked plus the extra people you've saved below.
      </p>
      <BlastComposer flyers={s.flyers} guests={s.guests} onSent={() => setTimeout(load, 3000)} onFlyersChanged={load} />
      <BlastContacts count={s.contacts || 0} onChanged={load} />
      <BlastHistory blasts={s.blasts} onChange={load} />
    </section>
  );
}
