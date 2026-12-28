import { Navigation } from "lucide-react";

// Full job details for the driver (server sends no prices), plus one-tap map buttons.
export default function DriverTripDetails({ booking }) {
  const rows = booking.details || [];
  if (!rows.length) return null;
  const btn = "flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#D4A94A] text-[#0B192C] font-bold text-xs py-2.5 hover:bg-[#E5BC5A]";
  return (
    <div className="mt-3 rounded-2xl bg-white/5 border border-white/10 p-3" data-testid="driver-trip-details">
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1.5 text-xs">
        {rows.map(([k, v]) => (
          <div key={k} className="contents" data-testid={`driver-detail-${k.toLowerCase().replace(/[^a-z]+/g, "-")}`}>
            <dt className="text-white/50 whitespace-nowrap">{k}</dt>
            <dd className="text-white break-words">{v}</dd>
          </div>
        ))}
      </dl>
      {(booking.pickup_map || booking.return_map) && (
        <div className="mt-3 flex gap-2">
          {booking.pickup_map && (
            <a href={booking.pickup_map} target="_blank" rel="noreferrer" className={btn} data-testid="driver-pickup-map-btn">
              <Navigation className="w-3.5 h-3.5" />Pickup map
            </a>
          )}
          {booking.return_map && (
            <a href={booking.return_map} target="_blank" rel="noreferrer" className={btn} data-testid="driver-return-map-btn">
              <Navigation className="w-3.5 h-3.5" />Return pickup map
            </a>
          )}
        </div>
      )}
    </div>
  );
}
