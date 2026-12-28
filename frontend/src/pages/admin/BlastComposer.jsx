import { useState } from "react";
import { toast } from "sonner";
import { Send } from "lucide-react";
import { api } from "../../lib/api";
import { PRESETS } from "./blastPresets";
import FlyerPicker from "./FlyerPicker";

const input = "w-full rounded-lg border border-[#E2E8F0] px-3 py-2 text-sm";

export default function BlastComposer({ flyers, guests, onSent, onFlyersChanged }) {
  const [f, setF] = useState({ ...PRESETS[0], email: true, text: true, auto: true });
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const pick = (p) => setF({ ...f, ...p });

  const send = async () => {
    if (!f.name.trim() || !f.subject.trim() || !f.message.trim()) { toast.error("Add a name, subject and message"); return; }
    if (!f.email && !f.text) { toast.error("Pick email, text or both"); return; }
    const ch = [f.email && "email", f.text && "text"].filter(Boolean).join(" + ");
    if (!window.confirm(`Send "${f.subject}" by ${ch} to ${guests} people (booked guests + saved extras)? Each person gets it once.`)) return;
    setBusy(true);
    try {
      const { name, subject, message, email, text, auto } = f;
      await api.post("/admin/blasts", { name, subject, message, email, text, auto, flyer: f.flyer || null });
      toast.success("Blast is sending to your guests now");
      onSent();
    } catch (e) {
      toast.error(e?.response?.data?.detail?.[0]?.msg || e?.response?.data?.detail || "Couldn't send");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-4 space-y-4" data-testid="blast-composer">
      <div className="flex flex-wrap gap-2">
        {PRESETS.map((p) => (
          <button key={p.id} type="button" onClick={() => pick(p)} className="rounded-full border border-[#E2E8F0] px-3 py-1 text-xs font-semibold hover:bg-[#F1F5F9]" data-testid={`blast-preset-${p.id}`}>{p.label}</button>
        ))}
      </div>
      <div className="grid sm:grid-cols-2 gap-3">
        <input className={input} placeholder="Blast name (for your records)" value={f.name} onChange={set("name")} data-testid="blast-name-input" />
        <input className={input} placeholder="Email subject" value={f.subject} onChange={set("subject")} data-testid="blast-subject-input" />
      </div>
      <textarea className={`${input} min-h-[120px]`} value={f.message} onChange={set("message")} data-testid="blast-message-input" />
      <p className="text-xs text-[#64748B] -mt-2">Tip: {"{first}"} becomes each guest's first name. Texts use the same message plus a link to the flyer.</p>
      <FlyerPicker flyers={flyers} value={f.flyer} onChange={(v) => setF((p) => ({ ...p, flyer: v }))} onChanged={onFlyersChanged} />
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <label className="inline-flex items-center gap-2"><input type="checkbox" checked={f.email} onChange={set("email")} data-testid="blast-email-checkbox" />Email</label>
        <label className="inline-flex items-center gap-2"><input type="checkbox" checked={f.text} onChange={set("text")} data-testid="blast-text-checkbox" />Text</label>
        <label className="inline-flex items-center gap-2"><input type="checkbox" checked={f.auto} onChange={set("auto")} data-testid="blast-auto-checkbox" />Also send to new guests as they book</label>
        <button type="button" onClick={send} disabled={busy} className="ml-auto inline-flex items-center gap-2 rounded-full bg-[#E86A3C] text-white px-4 py-2 font-semibold disabled:opacity-50" data-testid="holiday-flyer-send-btn">
          <Send className="w-4 h-4" />{busy ? "Starting…" : `Send to ${guests} people`}
        </button>
      </div>
    </div>
  );
}
