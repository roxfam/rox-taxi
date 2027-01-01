import { useState } from "react";
import { toast } from "sonner";
import { CalendarClock, MessageCircle, X } from "lucide-react";
import { api } from "../../lib/api";

const datePart = (v) => String(v || "").slice(0, 10);
const timePart = (v) => (String(v || "").match(/T(\d{2}:\d{2})/) || [])[1] || "";
const nice = (d, t) => {
  const dt = new Date(`${d}T${t || "00:00"}`);
  if (Number.isNaN(dt.getTime())) return `${d} ${t}`.trim();
  return `${dt.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" })}${t ? ` at ${dt.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })}` : ""}`;
};

export const rescheduleWhatsApp = (b) => {
  const digits = String(b.customer_phone || "").replace(/\D/g, "");
  if (!digits) return "";
  const first = (b.customer_name || "there").split(" ")[0] || "there";
  const ret = b.round_trip && b.return_date
    ? `\nReturn pickup: ${nice(datePart(b.return_date), String(b.return_time || "").slice(0, 5))}${b.return_pickup_location ? ` from ${b.return_pickup_location}` : ""}`
    : "";
  const msg = `Hi ${first}, it's Rox Taxi! Your booking ${b.id} has been rescheduled.\n`
    + `Pickup: ${nice(datePart(b.booking_date), timePart(b.booking_date) || b.booking_time)}${b.pickup_location ? ` from ${b.pickup_location}` : ""}${ret}\n`
    + `View your booking: ${window.location.origin}/track?id=${b.id}\nPlease reply YES to confirm the new time.`;
  return `https://wa.me/${digits}?text=${encodeURIComponent(msg)}`;
};

function RescheduleDialog({ b, onClose, onDone }) {
  const [date, setDate] = useState(datePart(b.booking_date));
  const [time, setTime] = useState(timePart(b.booking_date) || b.booking_time || "09:00");
  const [rDate, setRDate] = useState(datePart(b.return_date));
  const [rTime, setRTime] = useState(String(b.return_time || "").slice(0, 5));
  const [notify, setNotify] = useState(true);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(null);
  const save = async () => {
    if (!date || !time) { toast.error("Pick the new pickup date and time"); return; }
    if (b.round_trip && rDate && `${rDate}T${rTime || "23:59"}` < `${date}T${time}`) { toast.error("Return pickup must be after the first pickup"); return; }
    setBusy(true);
    const body = { booking_date: `${date}T${time}`, notify_guest: notify };
    if (b.round_trip) {
      Object.assign(body, { round_trip: true, return_date: rDate || "", return_time: rTime || "",
        return_pickup_location: b.return_pickup_location || "", return_dropoff_location: b.return_dropoff_location || "" });
    }
    try {
      const { data } = await api.patch(`/admin/bookings/${b.id}/details`, body);
      if (!data.updated) { toast.info("Nothing changed"); onDone(data.booking); return; }
      toast.success(`Rescheduled ${b.id}${data.guest_notified ? " · guest emailed" : ""}`);
      setSaved(data.booking);
      setBusy(false);
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Could not reschedule");
      setBusy(false);
    }
  };
  const inp = "w-full px-3 py-2 border border-[#E2E8F0] rounded-lg text-sm";
  return (
    <div className="fixed inset-0 z-[90] bg-black/40 flex items-center justify-center p-4" onClick={() => (saved ? onDone(saved) : onClose())} data-testid="reschedule-admin-dialog">
      {saved ? <SavedPanel b={saved} onDone={() => onDone(saved)} /> : (
      <div className="bg-white rounded-2xl w-full max-w-md p-6 space-y-4" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between">
          <div>
            <div className="text-[10px] tracking-[0.25em] uppercase text-[#D4A94A] font-black">Reschedule booking</div>
            <h3 className="font-[Georgia] text-xl text-[#0B3B5C] mt-1">{b.id} · {b.customer_name || "Guest"}</h3>
            <p className="text-xs text-[#64748B] mt-1">{b.item_name}</p>
          </div>
          <button type="button" onClick={onClose} className="text-[#64748B]" data-testid="reschedule-admin-close"><X className="w-5 h-5" /></button>
        </div>
        <div>
          <div className="text-[11px] font-bold text-[#0B3B5C] mb-1">{b.round_trip ? "First pickup" : "Pickup"}</div>
          <div className="grid grid-cols-2 gap-2">
            <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className={inp} data-testid="reschedule-admin-date" />
            <input type="time" value={time} onChange={(e) => setTime(e.target.value)} className={inp} data-testid="reschedule-admin-time" />
          </div>
        </div>
        {b.round_trip && (
          <div>
            <div className="text-[11px] font-bold text-[#0B3B5C] mb-1">Return pickup</div>
            <div className="grid grid-cols-2 gap-2">
              <input type="date" value={rDate} min={date} onChange={(e) => setRDate(e.target.value)} className={inp} data-testid="reschedule-admin-return-date" />
              <input type="time" value={rTime} onChange={(e) => setRTime(e.target.value)} className={inp} data-testid="reschedule-admin-return-time" />
            </div>
          </div>
        )}
        <label className="flex items-center gap-2 text-xs text-[#0B3B5C]">
          <input type="checkbox" checked={notify} onChange={(e) => setNotify(e.target.checked)} data-testid="reschedule-admin-notify" /> Email the guest the new time
        </label>
        <p className="text-[11px] text-[#94a3b8]">Reminders and driver nudges reset to the new time. The price doesn't change.</p>
        <button type="button" onClick={save} disabled={busy} className="w-full rounded-full bg-[#0B3B5C] text-white py-3 text-sm font-bold disabled:opacity-60" data-testid="reschedule-admin-save">
          {busy ? "Saving…" : "Save new time"}
        </button>
      </div>
      )}
    </div>
  );
}

function SavedPanel({ b, onDone }) {
  const wa = rescheduleWhatsApp(b);
  return (
    <div className="bg-white rounded-2xl w-full max-w-md p-6 space-y-4" onClick={(e) => e.stopPropagation()} data-testid="reschedule-admin-saved">
      <div className="text-[10px] tracking-[0.25em] uppercase text-[#059669] font-black">Rescheduled</div>
      <h3 className="font-[Georgia] text-xl text-[#0B3B5C]">{b.id} · new pickup {nice(datePart(b.booking_date), timePart(b.booking_date))}</h3>
      {b.round_trip && b.return_date && <p className="text-sm text-[#64748B]">Return: {nice(datePart(b.return_date), String(b.return_time || "").slice(0, 5))}</p>}
      {wa ? (
        <a href={wa} target="_blank" rel="noreferrer" onClick={() => setTimeout(onDone, 300)} className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#25D366] text-white py-3 text-sm font-bold hover:bg-[#1ebe5a]" data-testid="reschedule-admin-whatsapp">
          <MessageCircle className="w-4 h-4" /> WhatsApp {b.customer_name ? b.customer_name.split(" ")[0] : "the guest"} the new time
        </a>
      ) : (
        <p className="text-xs text-[#94a3b8]" data-testid="reschedule-admin-nophone">No phone on this booking — add one with Edit booking to WhatsApp the guest.</p>
      )}
      <button type="button" onClick={onDone} className="w-full rounded-full border border-[#E2E8F0] py-2.5 text-sm text-[#0B3B5C]" data-testid="reschedule-admin-done">Done</button>
    </div>
  );
}

export default function RescheduleButton({ booking, onDone, size = "sm" }) {
  const [open, setOpen] = useState(false);
  if (["cancelled", "completed", "no_show", "refunded"].includes(booking.status)) return null;
  const cls = size === "lg"
    ? "inline-flex items-center gap-1.5 rounded-full border border-[#0B3B5C] text-[#0B3B5C] bg-white px-4 py-2 text-xs font-black uppercase tracking-wider hover:bg-[#0B3B5C] hover:text-white active:scale-95"
    : "mt-1 inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-1 rounded border border-[#0B3B5C]/30 text-[#0B3B5C] hover:bg-[#0B3B5C] hover:text-white";
  return (
    <>
      <button type="button" onClick={(e) => { e.stopPropagation(); setOpen(true); }} className={cls} data-testid={`reschedule-btn-${booking.id}${size === "lg" ? "-detail" : ""}`}>
        <CalendarClock className={size === "lg" ? "w-3.5 h-3.5" : "w-3 h-3"} /> Reschedule
      </button>
      {open && <RescheduleDialog b={booking} onClose={() => setOpen(false)} onDone={(fresh) => { setOpen(false); onDone?.(fresh); }} />}
    </>
  );
}
