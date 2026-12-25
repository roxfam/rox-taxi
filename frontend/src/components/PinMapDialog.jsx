import { useState } from "react";
import { MapContainer, TileLayer, Marker, useMapEvents } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { X } from "lucide-react";

const NASSAU = [25.06, -77.38];
const pinIcon = L.divIcon({
  className: "",
  html: '<div style="width:28px;height:28px;border-radius:50% 50% 50% 0;background:#E86A3C;transform:rotate(-45deg);border:3px solid #fff;box-shadow:0 4px 10px rgba(0,0,0,.35)"></div>',
  iconSize: [28, 28],
  iconAnchor: [14, 28],
});

function ClickToPin({ onPin }) {
  useMapEvents({ click: (e) => onPin([e.latlng.lat, e.latlng.lng]) });
  return null;
}

// Full-screen map: guest taps (or drags the pin) to mark their Airbnb / exact pickup spot.
export default function PinMapDialog({ start, onClose, onPick }) {
  const [pos, setPos] = useState(start || null);
  return (
    <div className="fixed inset-0 z-[120] bg-black/50 flex items-end sm:items-center justify-center sm:p-4" onClick={onClose} data-testid="pin-map-dialog">
      <div onClick={(e) => e.stopPropagation()} className="bg-white w-full sm:max-w-2xl rounded-t-2xl sm:rounded-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-3 border-b border-[#E2E8F0]">
          <div>
            <div className="font-semibold text-[#0B3B5C] text-sm">Drop a pin on your spot</div>
            <div className="text-[11px] text-[#64748B]">Tap the map where we should meet you. Drag the pin to fine-tune.</div>
          </div>
          <button type="button" onClick={onClose} className="text-[#64748B]" data-testid="pin-map-close"><X className="w-5 h-5" /></button>
        </div>
        <div className="h-[60vh] sm:h-[420px]" data-testid="pin-map">
          <MapContainer center={pos || NASSAU} zoom={pos ? 16 : 12} className="h-full w-full" scrollWheelZoom>
            <TileLayer attribution="&copy; OpenStreetMap" url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
            <ClickToPin onPin={setPos} />
            {pos && <Marker position={pos} icon={pinIcon} draggable eventHandlers={{ dragend: (e) => { const p = e.target.getLatLng(); setPos([p.lat, p.lng]); } }} />}
          </MapContainer>
        </div>
        <div className="flex items-center justify-between gap-3 px-5 py-3">
          <span className="text-[11px] text-[#64748B] mono" data-testid="pin-map-coords">{pos ? `${pos[0].toFixed(5)}, ${pos[1].toFixed(5)}` : "No pin yet"}</span>
          <button type="button" disabled={!pos} onClick={() => onPick(pos)} className="rounded-full bg-[#E86A3C] text-white px-5 py-2 text-sm font-bold disabled:opacity-50 hover:bg-[#d55a30] transition-colors" data-testid="pin-map-use">Use this spot</button>
        </div>
      </div>
    </div>
  );
}
