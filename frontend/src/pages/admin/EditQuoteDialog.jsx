import { useEffect, useState } from "react";
import { toast } from "sonner";
import { X } from "lucide-react";
import { api, money } from "../../lib/api";
import { PhoneCountryInput } from "../../components/PhoneCountryInput";

const inp = "w-full px-3 py-2 border border-[#E2E8F0] rounded-lg text-sm";
const Field = ({ label, children }) => <label className="block text-xs text-[#64748B] font-semibold">{label}<div className="mt-1">{children}</div></label>;

const pick = (q) => ({
  customer_name: q.customer_name || "", customer_email: q.customer_email || "", customer_phone: q.customer_phone || "",
  booking_date: (q.booking_date || "").slice(0, 16), pickup_location: q.pickup_location || "", dropoff_location: q.dropoff_location || "",
  passengers: q.passengers || q.payload?.passengers || 1, notes: q.payload?.notes || "", dropoff_time: q.dropoff_time || "",
  item_name: q.item_name || "", trip_cost: q.trip_cost ?? q.payload?.trip_cost ?? "", per_person: !!(q.per_person ?? q.payload?.per_person),
  deposit_pct: q.deposit_pct ?? q.payload?.deposit_pct ?? "", no_vat: !!q.no_vat, processing_fee_on: q.processing_fee_on ?? q.payload?.processing_fee_on ?? ((q.lines || []).some((l) => /processing/i.test(l.label)) || null),
  tip_amount: q.payload?.tip_amount || "", admin_discount: q.payload?.admin_discount || "",
  round_trip: !!(q.round_trip ?? q.payload?.round_trip),
  return_date: String(q.return_date ?? q.payload?.return_date ?? "").slice(0, 10), return_time: q.return_time ?? q.payload?.return_time ?? "",
  return_pickup_location: q.return_pickup_location ?? q.payload?.return_pickup_location ?? "",
  return_dropoff_location: q.return_dropoff_location ?? q.payload?.return_dropoff_location ?? "",
});

const day = (d) => { const t = new Date(`${String(d).slice(0, 10)}T12:00`); return Number.isNaN(t.getTime()) ? String(d) : t.toLocaleDateString("en-US", { month: "short", day: "numeric" }); };

const hm = (t) => { const [h, m] = String(t || "").split(":").map(Number); return Number.isNaN(h) ? t : `${((h + 11) % 12) + 1}:${String(m || 0).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`; };

// Plain-language summary of what the admin changed, sent with a revised quote.
function describeChanges(o, f) {
  const out = [];
  if (f.round_trip && !o.round_trip) out.push(`Added your return trip${f.return_date ? ` on ${day(f.return_date)}` : ""}${f.return_time ? ` at ${hm(f.return_time)}` : ""}`);
  else if (!f.round_trip && o.round_trip) out.push("Removed the return trip");
  else if (f.round_trip && (f.return_date !== o.return_date || f.return_time !== o.return_time)) out.push(`Moved your return trip to ${day(f.return_date)}${f.return_time ? ` at ${hm(f.return_time)}` : ""}`);
  if (f.booking_date !== o.booking_date) out.push(`Changed your pickup to ${day(f.booking_date)} at ${hm(String(f.booking_date).slice(11, 16))}`);
  if (f.pickup_location !== o.pickup_location) out.push(`Pickup is now ${f.pickup_location}`);
  if (f.dropoff_location !== o.dropoff_location) out.push(`Drop-off is now ${f.dropoff_location}`);
  if (String(f.passengers) !== String(o.passengers)) out.push(`Updated to ${f.passengers} ${Number(f.passengers) === 1 ? "person" : "people"}`);
  if (Number(f.admin_discount || 0) > Number(o.admin_discount || 0)) out.push(`Added a $${Number(f.admin_discount)} discount`);
  else if (Number(f.admin_discount || 0) < Number(o.admin_discount || 0)) out.push(Number(f.admin_discount || 0) ? `Discount is now $${Number(f.admin_discount)}` : "Removed the discount");
  if (String(f.trip_cost) !== String(o.trip_cost)) out.push("Updated the trip price");
  if (Number(f.tip_amount || 0) !== Number(o.tip_amount || 0)) out.push(Number(f.tip_amount || 0) ? `Gratuity set to $${Number(f.tip_amount)}` : "Removed the gratuity");
  return out.join("; ");
}

function quotePreview(q, f) {
  const was = !!(q.round_trip ?? q.payload?.round_trip);
  if (was === f.round_trip) return null;
  const lines = q.lines || [];
  const isTax = (l) => /fee|vat/i.test(l.label);
  const fareSum = lines.filter((l) => !isTax(l) && l.amount > 0).reduce((s, l) => s + l.amount, 0);
  const rate = fareSum ? lines.filter(isTax).reduce((s, l) => s + l.amount, 0) / fareSum : 0;
  const pax = Number(f.passengers) || 1;
  const fareLine = lines.find((l) => /^(trip cost|fare \/ service)/i.test(l.label));
  const leg = q.kind === "manual" && f.trip_cost !== "" ? Number(f.trip_cost) * (f.per_person ? pax : 1) : Number(fareLine?.amount || 0) / (was && q.kind !== "manual" ? 2 : 1);
  if (!(leg > 0)) return null;
  const next = Math.max(0, Number(q.total || 0) + (f.round_trip ? 1 : -1) * leg * (1 + rate));
  return { cur: Number(q.total || 0), next: Math.round(next * 100) / 100 };
}

function ReturnTrip({ f, setF, set, q }) {
  const p = q ? quotePreview(q, f) : null;
  const toggle = (e) => setF({ ...f, round_trip: e.target.checked,
    return_pickup_location: f.return_pickup_location || f.dropoff_location, return_dropoff_location: f.return_dropoff_location || f.pickup_location });
  return (
    <div className="rounded-lg border border-[#D4A94A]/50 bg-[#FBF7EF] p-3 space-y-2" data-testid="edit-quote-round-trip">
      <label className="flex items-center gap-2 text-sm text-[#0B3B5C] font-semibold">
        <input type="checkbox" checked={f.round_trip} onChange={toggle} data-testid="edit-quote-round-trip-checkbox" />
        Round trip <span className="text-xs font-normal text-[#64748B]">(the return fare is added when you save)</span>
      </label>
      {f.round_trip && (
        <div className="grid sm:grid-cols-2 gap-3">
          <Field label="Return pickup date"><input type="date" value={f.return_date} onChange={set("return_date")} className={inp} data-testid="edit-quote-return-date" /></Field>
          <Field label="Return pickup time"><input type="time" value={f.return_time} onChange={set("return_time")} className={inp} data-testid="edit-quote-return-time" /></Field>
          <Field label="Return pickup from"><input value={f.return_pickup_location} onChange={set("return_pickup_location")} className={inp} data-testid="edit-quote-return-pickup" /></Field>
          <Field label="Return drop-off at"><input value={f.return_dropoff_location} onChange={set("return_dropoff_location")} className={inp} data-testid="edit-quote-return-dropoff" /></Field>
        </div>
      )}
      {p && (
        <div className="flex items-center justify-between rounded-md bg-[#0B3B5C] text-white px-3 py-2 text-sm" data-testid="edit-quote-total-preview">
          <span>New total after saving (about)</span>
          <span className="mono"><span className="line-through opacity-60 mr-2">${p.cur.toFixed(2)}</span><b>${p.next.toFixed(2)}</b></span>
        </div>
      )}
    </div>
  );
}

export default function EditQuoteDialog({ qid, onClose, onSaved }) {
  const [q, setQ] = useState(null);
  const [f, setF] = useState(null);
  const [orig, setOrig] = useState(null);
  const [note, setNote] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.get(`/admin/quotes/${qid}`).then(({ data }) => { setQ(data); setF(pick(data)); setOrig(pick(data)); }).catch(() => { toast.error("Quote not found"); onClose(); });
  }, [qid, onClose]);
  if (!q || !f) return null;
  const autoNote = orig ? describeChanges(orig, f) : "";
  const changeNote = note ?? autoNote;
  const manual = q.kind === "manual";
  const cb = q.kind === "cable_beach";
  const booked = q.status === "booked" && !!q.booking_id;
  const editable = (booked || ["open", "expired"].includes(q.status)) && ["manual", "booking", "cable_beach"].includes(q.kind);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  const save = async (resend = false) => {
    setBusy(true);
    try {
      const body = { ...f, passengers: Number(f.passengers) || 1, tip_amount: Number(f.tip_amount) || 0, admin_discount: Number(f.admin_discount) || 0,
        trip_cost: f.trip_cost === "" ? null : Number(f.trip_cost), deposit_pct: Number(f.deposit_pct) || 0 };
      const { data } = await api.put(`/admin/quotes/${qid}`, body);
      if (resend) {
        const { data: s } = await api.post(`/admin/quotes/${qid}/send-link`, { note: changeNote.trim() || null });
        const how = [s.email && "emailed", s.text && "texted"].filter(Boolean).join(" + ") || "saved (no email or phone to send to)";
        toast.success(`Revised quote ${qid} ${how} · ${money(data.total)}`);
      } else {
        const s = data.booking_sync;
        toast.success(`Quote ${qid} updated \u00b7 ${money(data.total)}${s?.updated ? ` \u00b7 booking ${s.booking_id} updated` : ""}${s?.balance_due > 0 ? ` \u00b7 balance owed ${money(s.balance_due)} (request it from the booking)` : ""}`);
      }
      onSaved();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Couldn't save the quote");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[80] bg-black/40 flex items-center justify-center p-4" onClick={onClose} data-testid="edit-quote-dialog">
      <div className="bg-white rounded-2xl w-full max-w-2xl max-h-[90vh] overflow-y-auto p-6 space-y-4" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between">
          <div>
            <div className="text-[10px] tracking-[0.25em] uppercase text-[#D4A94A] font-black">Quote {q.id} · {q.status}</div>
            <h3 className="font-[Georgia] text-xl text-[#0B3B5C] mt-1">{q.item_name}</h3>
          </div>
          <button type="button" onClick={onClose} className="text-[#64748B]" data-testid="edit-quote-close"><X className="w-5 h-5" /></button>
        </div>
        <div className="rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] p-3 text-xs space-y-1" data-testid="edit-quote-lines">
          {(q.lines || []).map((l) => <div key={l.label} className="flex justify-between"><span>{l.label}</span><span className="mono">{money(l.amount)}</span></div>)}
          <div className="flex justify-between font-bold text-[#0B3B5C] pt-1 border-t border-[#E2E8F0]"><span>Total</span><span className="mono" data-testid="edit-quote-total">{money(q.total)}</span></div>
        </div>
        {!editable ? (
          <p className="text-xs text-[#94a3b8]" data-testid="edit-quote-readonly">This quote is {q.status}{q.status === "booked" ? " — edit its invoice from the Invoices list below or in Bookings" : ""} and can only be viewed.</p>
        ) : (
          <>
            {booked && <p className="text-xs rounded-lg bg-[#FFFBF2] border border-[#D4A94A]/50 p-2.5 text-[#8A5A12]" data-testid="edit-quote-booked-note">This quote is booked as <b>{q.booking_id}</b>. Saving also updates that booking; if it's already paid and the price goes up, the difference shows as a balance owed you can request.</p>}
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Guest name"><input value={f.customer_name} onChange={set("customer_name")} className={inp} data-testid="edit-quote-name" /></Field>
              <Field label="Email"><input value={f.customer_email} onChange={set("customer_email")} className={inp} data-testid="edit-quote-email" /></Field>
              <Field label="Phone"><PhoneCountryInput value={f.customer_phone} onChange={(v) => setF((x) => ({ ...x, customer_phone: v }))} testid="edit-quote-phone" className="!rounded-lg" /></Field>
              {!cb && <Field label="Date & pickup time"><input type="datetime-local" value={f.booking_date} onChange={set("booking_date")} className={inp} data-testid="edit-quote-date" /></Field>}
              {!cb && <Field label="Pickup"><input value={f.pickup_location} onChange={set("pickup_location")} className={inp} data-testid="edit-quote-pickup" /></Field>}
              {!cb && <Field label="Drop-off"><input value={f.dropoff_location} onChange={set("dropoff_location")} className={inp} data-testid="edit-quote-dropoff" /></Field>}
              {!cb && <Field label="People"><input type="number" min="1" value={f.passengers} onChange={set("passengers")} className={inp} data-testid="edit-quote-pax" /></Field>}
              {q.service_type !== "rental" && <Field label="Drop-off time"><input type="time" value={f.dropoff_time} onChange={set("dropoff_time")} className={inp} data-testid="edit-quote-dropoff-time" /></Field>}
              {manual && <Field label="Trip name"><input value={f.item_name} onChange={set("item_name")} className={inp} data-testid="edit-quote-item" /></Field>}
              {manual && <Field label="Trip cost ($)"><input type="number" min="0" step="0.01" value={f.trip_cost} onChange={set("trip_cost")} className={inp} data-testid="edit-quote-cost" /></Field>}
              {manual && <Field label="Deposit %"><input type="number" min="0" max="90" value={f.deposit_pct} onChange={set("deposit_pct")} className={inp} data-testid="edit-quote-deposit" /></Field>}
              {!cb && <Field label="Gratuity ($)"><input type="number" min="0" step="0.01" value={f.tip_amount} onChange={set("tip_amount")} className={inp} data-testid="edit-quote-tip" /></Field>}
              {!cb && <Field label="Quote discount ($)"><input type="number" min="0" step="0.5" value={f.admin_discount} onChange={set("admin_discount")} className={inp} data-testid="edit-quote-discount" /></Field>}
            </div>
            {cb ? <p className="text-[11px] text-[#64748B]">Cable Beach quotes: only guest details can change here. Create a new quote to change the price.</p> : (
            <div className="flex flex-wrap gap-4 text-sm text-[#0B3B5C]">
              {manual && <label className="flex items-center gap-2"><input type="checkbox" checked={f.per_person} onChange={set("per_person")} data-testid="edit-quote-per-person" />Price per person</label>}
              <label className="flex items-center gap-2"><input type="checkbox" checked={f.no_vat} onChange={set("no_vat")} data-testid="edit-quote-no-vat" />No VAT</label>
              <label className="flex items-center gap-2"><input type="checkbox" checked={f.processing_fee_on ?? (q.lines || []).some((l) => /processing/i.test(l.label))} onChange={(e) => setF({ ...f, processing_fee_on: e.target.checked })} data-testid="edit-quote-processing" />Processing fee</label>
            </div>
            )}
            {q.service_type === "taxi" && !(q.stops || []).length && <ReturnTrip f={f} setF={setF} set={set} q={q} />}
            <Field label="Notes"><textarea value={f.notes} onChange={set("notes")} rows={2} className={inp} data-testid="edit-quote-notes" /></Field>
            <p className="text-[11px] text-[#64748B]">{booked ? "Saving updates the quote and its booking." : <>Saving re-prices the quote and gives it another 48 hours. The guest&apos;s quote link stays the same.</>}</p>
            <Field label="What changed (sent to the guest with “Save & resend”)">
              <input value={changeNote} onChange={(e) => setNote(e.target.value)} maxLength={240} placeholder="e.g. Added your return trip on Dec 19" className={inp} data-testid="edit-quote-change-note" />
            </Field>
            <div className="grid sm:grid-cols-2 gap-2">
              <button type="button" onClick={() => save(false)} disabled={busy} className="w-full rounded-full border border-[#0B3B5C] text-[#0B3B5C] py-2.5 text-sm font-bold disabled:opacity-60" data-testid="edit-quote-save">{busy ? "Saving…" : "Save quote"}</button>
              {!booked && <button type="button" onClick={() => save(true)} disabled={busy || !(f.customer_email || f.customer_phone)} className="w-full rounded-full bg-[#0B3B5C] text-white py-2.5 text-sm font-bold disabled:opacity-60" data-testid="edit-quote-save-resend">{busy ? "Sending…" : "Save & resend to guest"}</button>}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
