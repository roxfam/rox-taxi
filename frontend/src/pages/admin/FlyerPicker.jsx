import { useRef, useState } from "react";
import { toast } from "sonner";
import { Check, ImagePlus, Loader2, X } from "lucide-react";
import { api } from "../../lib/api";

const err = (e, d) => e?.response?.data?.detail || d;

export default function FlyerPicker({ flyers, value, onChange, onChanged }) {
  const fileRef = useRef(null);
  const [busy, setBusy] = useState(false);

  const upload = async (file) => {
    if (!file) return;
    const label = window.prompt("Name this flyer (shown under the picture):", file.name.replace(/\.[^.]+$/, "").slice(0, 40));
    if (label === null) return;
    const fd = new FormData();
    fd.append("file", file);
    fd.append("label", label);
    setBusy(true);
    try {
      const { data } = await api.post("/admin/blasts/flyers", fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Flyer added");
      onChange(data.id);
      onChanged();
    } catch (e) {
      toast.error(err(e, "Couldn't upload that flyer"));
    } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const remove = async (fl) => {
    if (!window.confirm(`Remove the flyer "${fl.label}"?`)) return;
    try {
      await api.delete(`/admin/blasts/flyers/${fl.id}`);
      if (value === fl.id) onChange("");
      onChanged();
    } catch (e) {
      toast.error(err(e, "Couldn't remove it"));
    }
  };

  const opt = (id, label, path, fl) => {
    const on = (value || "") === id;
    return (
      <div key={id || "none"} className="relative shrink-0">
        <button type="button" onClick={() => onChange(id)} className={`relative block rounded-xl border-2 overflow-hidden w-24 h-24 ${on ? "border-[#E86A3C]" : "border-transparent"}`} data-testid={`flyer-option-${id || "none"}`} title={label}>
          {path ? <img src={path} alt={label} className="w-full h-full object-cover" /> : <span className="flex w-full h-full items-center justify-center bg-[#F1F5F9] text-xs text-[#64748B]">No flyer</span>}
          <span className="absolute bottom-0 inset-x-0 bg-black/55 text-white text-[10px] py-0.5 text-center truncate px-1">{label}</span>
          {on && <Check className="absolute top-1 right-1 w-4 h-4 text-white bg-[#E86A3C] rounded-full p-0.5" />}
        </button>
        {fl?.custom && (
          <button type="button" onClick={() => remove(fl)} className="absolute top-1 left-1 w-5 h-5 rounded-full bg-black/60 text-white flex items-center justify-center hover:bg-black/80" aria-label={`Remove ${label}`} data-testid={`flyer-remove-${id}`}>
            <X className="w-3 h-3" />
          </button>
        )}
      </div>
    );
  };

  return (
    <div data-testid="flyer-picker">
      <p className="text-xs font-semibold text-[#0B3B5C] mb-2">Flyer</p>
      <div className="flex gap-2 overflow-x-auto pb-1">
        <button type="button" onClick={() => fileRef.current?.click()} disabled={busy} className="shrink-0 w-24 h-24 rounded-xl border-2 border-dashed border-[#D4A94A] bg-[#FBF7EF] text-[#8a6a1f] flex flex-col items-center justify-center gap-1 text-[11px] font-semibold hover:bg-[#F5EBD3] disabled:opacity-60" data-testid="flyer-upload-btn">
          {busy ? <Loader2 className="w-5 h-5 animate-spin" /> : <ImagePlus className="w-5 h-5" />}
          {busy ? "Uploading…" : "Add my flyer"}
        </button>
        <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => upload(e.target.files?.[0])} data-testid="flyer-upload-input" />
        {opt("", "No flyer", null)}
        {flyers.map((fl) => opt(fl.id, fl.label, fl.path, fl))}
      </div>
    </div>
  );
}
