import { Check } from "lucide-react";

export default function FlyerPicker({ flyers, value, onChange }) {
  const opt = (id, label, path) => {
    const on = (value || "") === id;
    return (
      <button key={id || "none"} type="button" onClick={() => onChange(id)} className={`relative rounded-xl border-2 overflow-hidden w-24 h-24 shrink-0 ${on ? "border-[#E86A3C]" : "border-transparent"}`} data-testid={`flyer-option-${id || "none"}`} title={label}>
        {path ? <img src={path} alt={label} className="w-full h-full object-cover" /> : <span className="flex w-full h-full items-center justify-center bg-[#F1F5F9] text-xs text-[#64748B]">No flyer</span>}
        <span className="absolute bottom-0 inset-x-0 bg-black/55 text-white text-[10px] py-0.5 text-center">{label}</span>
        {on && <Check className="absolute top-1 right-1 w-4 h-4 text-white bg-[#E86A3C] rounded-full p-0.5" />}
      </button>
    );
  };
  return (
    <div data-testid="flyer-picker">
      <p className="text-xs font-semibold text-[#0B3B5C] mb-2">Flyer</p>
      <div className="flex gap-2 overflow-x-auto pb-1">
        {opt("", "No flyer", null)}
        {flyers.map((fl) => opt(fl.id, fl.label, fl.path))}
      </div>
    </div>
  );
}
