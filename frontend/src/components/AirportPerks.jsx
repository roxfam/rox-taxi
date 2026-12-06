import { Cookie, Wine } from "lucide-react";

export const isAirportArrival = (itemId, pickup, dropoff) => {
  const id = String(itemId || "").toLowerCase();
  const p = String(pickup || "").toLowerCase();
  const d = String(dropoff || "").toLowerCase();
  const badDrop = ["cruise", "airport", "lpia"].some((k) => d.includes(k));
  if (id.startsWith("airport-") && id !== "airport-cruiseport") return !badDrop;
  return (p.includes("airport") || p.includes("lpia")) && !!d && !badDrop;
};

export function AirportPerksBox({ checked, onChange }) {
  return (
    <div className="mt-3 rounded-xl border border-[#F1E3C2] bg-[#FBF7EF] p-3" data-testid="airport-perks-box">
      <div className="flex items-center gap-2 text-sm text-[#0B3B5C] font-semibold">
        <Cookie className="w-4 h-4 text-[#D4A94A]" /> Complimentary snacks &amp; bottled water included
      </div>
      <label className="mt-2 flex items-start gap-2 cursor-pointer text-sm text-[#0B3B5C]" data-testid="drinks-stop-label">
        <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} className="mt-1 accent-[#0B3B5C]" data-testid="drinks-stop-checkbox" />
        <span>
          <span className="inline-flex items-center gap-1 font-semibold"><Wine className="w-4 h-4 text-[#E86A3C]" /> Add a free 15-min drinks stop</span>
          <span className="block text-xs text-[#64748B]">Your driver stops at a liquor or grocery store on the way so you can buy drinks. Extra time after 15 min is $1 per minute.</span>
        </span>
      </label>
    </div>
  );
}

export function AirportPerksBadge({ className = "" }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full bg-[#FBF7EF] border border-[#F1E3C2] px-2 py-0.5 text-[10px] font-semibold text-[#8a6b1f] ${className}`} data-testid="airport-perks-badge">
      <Cookie className="w-3 h-3" /> Free snacks, water &amp; drinks stop
    </span>
  );
}
