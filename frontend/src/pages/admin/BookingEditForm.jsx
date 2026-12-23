import { useState } from "react";
import { toast } from "sonner";
import { Plus, Save, X } from "lucide-react";
import { api } from "../../lib/api";

const FIELDS = [
  { key: "item_name", label: "Service / invoice item" },
  { key: "customer_name", label: "Guest name" },
  { key: "customer_email", label: "Email", type: "email" },
  { key: "customer_phone", label: "Phone" },
  { key: "booking_date", label: "Date & time", type: "datetime-local" },
  { key: "pickup_location", label: "Pickup" },
  { key: "dropoff_location", label: "Drop-off" },
  { key: "passengers", label: "Passengers", type: "number" },
  { key: "total", label: "Total ($)", type: "number" },
  { key: "dropoff_time", label: "Tour drop-off time", type: "time" },
];

const toLocalInput = (iso) => (iso ? String(iso).replace("Z", "").slice(0, 16) : "");
const PAID = ["paid", "refunded", "partially_refunded", "authorized"];

function previewTotal(b, form) {
  const n = (k) => Number(b[k] || 0);
  const cur = n("total") || n("total_price");
  const sub = n("subtotal_before_tax") || Math.max(0, cur - n("processing_fee") - n("vat_amount") - n("tip_amount"));
  const rate = sub ? (n("processing_fee") + n("vat_amount")) / sub : 0;
  const paidB = PAID.includes(b.payment_status);
  let fare = 0;
  if (!paidB && form.round_trip && !b.round_trip) fare += Number(form.return_fare || 0);
  if (!paidB && !form.round_trip && b.round_trip) fare -= n("return_fare_added");
  const stopsChanged = !paidB && JSON.stringify((form.stops || []).filter((s) => s.trim())) !== JSON.stringify(b.stops || []);
  if (stopsChanged) fare += Number(form.stop_fare || 0);
  if (form.post_trip_wait_minutes !== "" && Number(form.post_trip_wait_minutes) !== Number(b.post_trip_wait_minutes || 0)) fare += (Number(form.post_trip_wait_minutes) - Number(b.post_trip_wait_minutes || 0));
  if (!fare) return null;
  const next = Math.max(0, Math.round((cur + fare * (1 + rate)) * 100) / 100);
  if (PAID.includes(b.payment_status)) return { cur, next, owed: Math.round((next - cur) * 100) / 100 };
  return { cur, next };
}

function TotalPreview({ booking, form }) {
  const p = previewTotal(booking, form);
  return p && (
    <div className="flex items-center justify-between rounded-md bg-[#0B3B5C] text-white px-3 py-2 text-sm" data-testid="booking-edit-total-preview">
      <span>{p.owed > 0 ? `Already paid — guest gets a pay link for $${p.owed.toFixed(2)}` : "New total after saving"}</span>
      <span className="mono"><span className="line-through opacity-60 mr-2">${p.cur.toFixed(2)}</span><b>${p.next.toFixed(2)}</b></span>
    </div>
  );
}

function StopsEdit({ booking, form, setForm, input }) {
  const [pricing, setPricing] = useState(false);
  const paid = PAID.includes(booking.payment_status);
  const setStop = (i, v) => setForm((f) => ({ ...f, stops: f.stops.map((s, k) => (k === i ? v : s)) }));
  const price = async () => {
    const route = (stops) => [form.pickup_location, ...stops, form.dropoff_location].map((p) => String(p || "").trim());
    const now = route(form.stops.filter((s) => s.trim()));
    if (now.some((p) => !p)) { toast.error("Fill in pickup, every stop and drop-off first"); return; }
    setPricing(true);
    try {
      const [a, b] = await Promise.all([route(booking.stops || []), now].map((points) => api.post("/taxi/multi-quote", { points, passengers: Number(form.passengers) || 1 })));
      if (!a.data.ok || !b.data.ok) { toast.error(a.data.error || b.data.error || "Couldn't price this route"); return; }
      setForm((f) => ({ ...f, stop_fare: Math.round((b.data.total - a.data.total) * 100) / 100 }));
    } catch { toast.error("Couldn't price this route"); } finally { setPricing(false); }
  };
  return (
    <div className="rounded-lg border border-[#E2E8F0] bg-white p-3 space-y-2" data-testid="booking-edit-stops">
      <div className="flex items-center justify-between">
        <span className="text-sm text-[#0B3B5C] font-semibold">Stops on the way</span>
        <button type="button" onClick={() => setForm((f) => ({ ...f, stops: [...f.stops, ""] }))} disabled={form.stops.length >= 10}
          className="text-xs font-semibold text-[#0B3B5C] inline-flex items-center gap-1 disabled:opacity-40" data-testid="booking-edit-add-stop"><Plus className="w-3.5 h-3.5" /> Add stop</button>
      </div>
      {form.stops.map((s, i) => (
        <div key={i} className="flex gap-2">
          <input value={s} onChange={(e) => setStop(i, e.target.value)} placeholder={`Stop ${i + 1}`} className={input} data-testid={`booking-edit-stop-${i}`} />
          <button type="button" onClick={() => setForm((f) => ({ ...f, stops: f.stops.filter((_, k) => k !== i) }))} className="px-2 text-[#B91C1C]" aria-label="Remove stop" data-testid={`booking-edit-remove-stop-${i}`}><X className="w-4 h-4" /></button>
        </div>
      ))}
      {JSON.stringify(form.stops.filter((x) => x.trim())) !== JSON.stringify(booking.stops || []) && (paid ? (
        <p className="text-xs text-[#B45309]" data-testid="booking-edit-stop-paid-note">This booking is already paid, so the price stays the same. Collect any extra fare separately or edit the total.</p>
      ) : (
        <div className="flex items-end gap-2">
          <label className="flex-1 text-xs text-[#64748B] font-semibold">Fare change for the stops ($) <span className="font-normal">added with its fee/VAT; negative takes money off</span>
            <input type="number" step="0.5" value={form.stop_fare} onChange={(e) => setForm((f) => ({ ...f, stop_fare: e.target.value }))} className={`${input} mt-1`} data-testid="booking-edit-stop-fare" />
          </label>
          <button type="button" onClick={price} disabled={pricing} className="rounded-full border border-[#0B3B5C] text-[#0B3B5C] px-3 py-2 text-xs font-bold disabled:opacity-50" data-testid="booking-edit-price-stops">{pricing ? "Pricing…" : "Calculate by distance"}</button>
        </div>
      ))}
    </div>
  );
}

function RoundTripEdit({ booking, form, setForm, input }) {
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const adding = form.round_trip && !booking.round_trip;
  const paid = PAID.includes(booking.payment_status);
  const toggle = (e) => setForm((f) => ({ ...f, round_trip: e.target.checked,
    return_pickup_location: f.return_pickup_location || f.dropoff_location, return_dropoff_location: f.return_dropoff_location || f.pickup_location }));
  return (
    <div className="rounded-lg border border-[#D4A94A]/50 bg-white p-3 space-y-2" data-testid="booking-edit-round-trip">
      <label className="flex items-center gap-2 text-sm text-[#0B3B5C] font-semibold">
        <input type="checkbox" checked={form.round_trip} onChange={toggle} data-testid="booking-edit-round-trip-checkbox" /> Round trip
        {!form.round_trip && booking.round_trip && <span className="text-xs font-normal text-[#64748B]">(removing the return {paid ? "keeps the paid total" : "takes its fare off the total"})</span>}
      </label>
      {form.round_trip && (
        <div className="grid sm:grid-cols-2 gap-3">
          {[["return_date", "Return pickup date", "date"], ["return_time", "Return pickup time", "time"], ["return_pickup_location", "Return pickup from"], ["return_dropoff_location", "Return drop-off at"]].map(([k, l, t]) => (
            <label key={k} className="text-xs text-[#64748B] font-semibold">{l}
              <input type={t || "text"} value={form[k]} onChange={set(k)} className={`${input} mt-1`} data-testid={`booking-edit-${k.replace(/_/g, "-")}`} />
            </label>
          ))}
          {adding && !paid && (
            <label className="text-xs text-[#64748B] font-semibold">Return fare ($) <span className="font-normal">added to the total with its fee/VAT</span>
              <input type="number" step="0.5" min="0" value={form.return_fare} onChange={set("return_fare")} className={`${input} mt-1`} data-testid="booking-edit-return-fare" />
            </label>
          )}
          {adding && paid && <p className="sm:col-span-2 text-xs text-[#B45309]" data-testid="booking-edit-return-paid-note">This booking is already paid, so the price stays the same. Collect the return fare separately or edit the total.</p>}
        </div>
      )}
    </div>
  );
}

export default function BookingEditForm({ booking, onSaved, onCancel }) {
  const [form, setForm] = useState({
    customer_name: booking.customer_name || "",
    customer_email: booking.customer_email || "",
    item_name: booking.item_name || "",
    dropoff_time: booking.dropoff_time || "",
    customer_phone: booking.customer_phone || "",
    booking_date: toLocalInput(booking.booking_date),
    pickup_location: booking.pickup_location || "",
    dropoff_location: booking.dropoff_location || "",
    passengers: booking.passengers ?? "",
    total: booking.total || booking.total_price || "",
    notes: booking.notes || "",
    notify_guest: true,
    round_trip: !!booking.round_trip,
    return_date: String(booking.return_date || "").slice(0, 10), return_time: booking.return_time || "",
    return_pickup_location: booking.return_pickup_location || "", return_dropoff_location: booking.return_dropoff_location || "",
    return_fare: Number(booking.subtotal_before_tax || booking.price || 0) || "",
    stops: [...(booking.stops || [])], stop_fare: "", post_trip_wait_minutes: booking.post_trip_wait_minutes ?? "",
  });
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const body = { ...form };
      body.passengers = body.passengers === "" ? null : Number(body.passengers);
      body.total = body.total === "" ? null : Number(body.total);
      const rtChanged = form.round_trip !== !!booking.round_trip;
      if (rtChanged && Number(body.total) === Number(booking.total || booking.total_price || 0)) body.total = null;
      if (body.post_trip_wait_minutes === "" || Number(body.post_trip_wait_minutes) === Number(booking.post_trip_wait_minutes || 0)) delete body.post_trip_wait_minutes; else body.post_trip_wait_minutes = Math.max(0, Math.round(Number(body.post_trip_wait_minutes)));
      if (body.post_trip_wait_minutes !== undefined && Number(body.total) === Number(booking.total || booking.total_price || 0)) body.total = null;
      if (booking.service_type !== "taxi") { ["round_trip", "return_date", "return_time", "return_pickup_location", "return_dropoff_location", "return_fare", "stops", "stop_fare"].forEach((k) => delete body[k]); }
      else { body.return_fare = Number(body.return_fare) || 0; body.stop_fare = Number(body.stop_fare) || 0; body.stops = body.stops.filter((s) => s.trim()); }
      const stopsChanged = booking.service_type === "taxi" && JSON.stringify(body.stops || []) !== JSON.stringify(booking.stops || []);
      if (stopsChanged && Number(body.total) === Number(booking.total || booking.total_price || 0)) body.total = null;
      const { data } = await api.patch(`/admin/bookings/${booking.id}/details`, body);
      toast.success(data.updated ? `Saved: ${data.changed.join(", ")}${data.guest_notified ? " · guest notified" : ""}${data.booking?.balance_due > 0 && data.booking?.payment_status === "paid" ? ` · balance owed $${Number(data.booking.balance_due).toFixed(2)} — tap “Request balance”` : ""}` : "No changes");
      onSaved?.(data.booking);
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Save failed");
    } finally {
      setBusy(false);
    }
  };

  const input = "w-full px-3 py-2 border border-[#E2E8F0] rounded-lg text-sm focus:outline-none focus:border-[#0B3B5C]";
  return (
    <form onSubmit={save} className="rounded-2xl border border-[#D4A94A]/50 bg-[#FFFBF2] p-4 space-y-3" data-testid="booking-edit-form">
      <div className="text-[10px] tracking-[0.25em] uppercase text-[#B47F26] font-black">Edit booking</div>
      <div className="grid sm:grid-cols-2 gap-3">
        {FIELDS.map((f) => (
          <label key={f.key} className="text-xs text-[#64748B] font-semibold">
            {f.label}
            <input
              type={f.type || "text"}
              value={form[f.key]}
              onChange={set(f.key)}
              step={f.key === "total" ? "0.01" : undefined}
              className={`${input} mt-1`}
              data-testid={`booking-edit-${f.key}`}
            />
          </label>
        ))}
      </div>
      {booking.service_type === "taxi" && <StopsEdit booking={booking} form={form} setForm={setForm} input={input} />}
      {booking.service_type === "taxi" && <RoundTripEdit booking={booking} form={form} setForm={setForm} input={input} />}
      <label className="block text-xs text-[#64748B] font-semibold" data-testid="booking-edit-wait-row">
        Waiting time after the trip (minutes) <span className="font-normal">billed at $1 per minute</span>
        <input type="number" min="0" max="600" step="1" value={form.post_trip_wait_minutes} onChange={set("post_trip_wait_minutes")} className={`${input} mt-1`} placeholder="0" data-testid="booking-edit-wait-minutes" />
      </label>
      <TotalPreview booking={booking} form={form} />
      <label className="block text-xs text-[#64748B] font-semibold">
        Notes
        <textarea value={form.notes} onChange={set("notes")} rows={2} className={`${input} mt-1`} data-testid="booking-edit-notes" />
      </label>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label className="inline-flex items-center gap-2 text-xs text-[#0B3B5C] font-semibold">
          <input
            type="checkbox"
            checked={form.notify_guest}
            onChange={(e) => setForm((f) => ({ ...f, notify_guest: e.target.checked }))}
            data-testid="booking-edit-notify-guest"
          />
          Text + email the guest if date, time, pickup, stops or return trip changes
        </label>
        <div className="flex gap-2">
        <button type="button" onClick={onCancel} className="inline-flex items-center gap-1 rounded-full border border-[#E2E8F0] px-4 py-2 text-xs font-bold text-[#64748B]" data-testid="booking-edit-cancel">
          <X className="w-3.5 h-3.5" /> Cancel
        </button>
        <button type="submit" disabled={busy} className="inline-flex items-center gap-1 rounded-full bg-[#0B3B5C] text-white px-4 py-2 text-xs font-black uppercase tracking-wider disabled:opacity-60" data-testid="booking-edit-save">
          <Save className="w-3.5 h-3.5" /> {busy ? "Saving…" : "Save changes"}
        </button>
        </div>
      </div>
    </form>
  );
}
