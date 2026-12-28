import { useRef, useState } from "react";
import { toast } from "sonner";
import { FileUp, Loader2, Trash2, UserPlus, Users } from "lucide-react";
import { api } from "../../lib/api";

const input = "w-full rounded-lg border border-[#E2E8F0] px-3 py-2 text-sm";
const err = (e, d) => e?.response?.data?.detail?.[0]?.msg || e?.response?.data?.detail || d;
const added = (r) => `${r.added} added${r.skipped ? ` · ${r.skipped} skipped (duplicate or no email/phone)` : ""}`;

function ContactList({ onChanged }) {
  const [rows, setRows] = useState(null);
  const load = () => api.get("/admin/blasts/contacts").then(({ data }) => setRows(data.contacts)).catch(() => setRows([]));
  const remove = async (c) => {
    if (!window.confirm(`Remove ${c.name || c.email || c.phone} from your blast list?`)) return;
    await api.delete(`/admin/blasts/contacts/${c.id}`).catch(() => toast.error("Couldn't remove"));
    load();
    onChanged();
  };
  if (!rows) return <button type="button" onClick={load} className="text-xs font-semibold text-[#E86A3C] hover:underline" data-testid="blast-contacts-show-btn">Show saved people</button>;
  return (
    <div className="max-h-56 overflow-y-auto rounded-lg border border-[#E2E8F0] divide-y divide-[#F1F5F9]" data-testid="blast-contacts-list">
      {rows.length === 0 && <p className="p-3 text-xs text-[#64748B]">No extra people yet.</p>}
      {rows.map((c) => (
        <div key={c.id} className="flex items-center gap-3 px-3 py-2 text-xs" data-testid={`blast-contact-${c.id}`}>
          <span className="font-semibold text-[#0B3B5C] w-32 truncate">{c.name || "—"}</span>
          <span className="flex-1 min-w-0 truncate text-[#475569]">{[c.email, c.phone].filter(Boolean).join(" · ")}</span>
          <span className="text-[10px] uppercase text-[#94a3b8]">{c.source === "file" ? "file" : "added"}</span>
          <button type="button" onClick={() => remove(c)} className="p-1 rounded hover:bg-[#FEE2E2] text-[#B91C1C]" aria-label="Remove" data-testid={`blast-contact-remove-${c.id}`}><Trash2 className="w-3.5 h-3.5" /></button>
        </div>
      ))}
    </div>
  );
}

// Saved extra people (not booked online) who also receive every blast.
export default function BlastContacts({ count, onChanged }) {
  const [f, setF] = useState({ name: "", email: "", phone: "" });
  const [busy, setBusy] = useState(false);
  const [listKey, setListKey] = useState(0);
  const fileRef = useRef(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const done = (r) => { toast.success(added(r)); onChanged(); setListKey((k) => k + 1); };

  const addOne = async () => {
    if (!f.email.trim() && !f.phone.trim()) { toast.error("Add an email or a phone number"); return; }
    setBusy(true);
    try {
      const { data } = await api.post("/admin/blasts/contacts", { contacts: [f] });
      if (!data.added) toast.error("Already saved, or the email/phone isn't valid");
      else { done(data); setF({ name: "", email: "", phone: "" }); }
    } catch (e) { toast.error(err(e, "Couldn't add")); } finally { setBusy(false); }
  };

  const upload = async (file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    setBusy(true);
    try {
      const { data } = await api.post("/admin/blasts/contacts/upload", fd, { headers: { "Content-Type": "multipart/form-data" } });
      done(data);
    } catch (e) { toast.error(err(e, "Couldn't read that file")); } finally {
      setBusy(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  return (
    <div className="mt-5 rounded-xl bg-[#FBF7EF] border border-[#EFE7D5] p-4 space-y-3" data-testid="blast-contacts">
      <p className="text-sm font-semibold text-[#0B3B5C] flex items-center gap-2"><Users className="w-4 h-4" /> Extra people <span className="text-xs font-normal text-[#64748B]">(<b data-testid="blast-contacts-count">{count}</b> saved · they get every blast too)</span></p>
      <div className="grid grid-cols-1 sm:grid-cols-[1fr_1fr_1fr_auto] gap-2">
        <input className={input} placeholder="Name" value={f.name} onChange={set("name")} data-testid="blast-contact-name-input" />
        <input className={input} placeholder="Email" type="email" value={f.email} onChange={set("email")} data-testid="blast-contact-email-input" />
        <input className={input} placeholder="Phone (+1 242…)" type="tel" value={f.phone} onChange={set("phone")} data-testid="blast-contact-phone-input" />
        <button type="button" onClick={addOne} disabled={busy} className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-[#0B3B5C] text-white px-3 py-2 text-sm font-semibold disabled:opacity-50" data-testid="blast-contact-add-btn">
          <UserPlus className="w-4 h-4" />Add
        </button>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" onClick={() => fileRef.current?.click()} disabled={busy} className="inline-flex items-center gap-1.5 rounded-full border border-[#D4A94A] px-3 py-1.5 text-xs font-semibold text-[#8a6a1f] hover:bg-[#F5EBD3] disabled:opacity-50" data-testid="blast-contacts-upload-btn">
          {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileUp className="w-3.5 h-3.5" />}Upload contact list (CSV)
        </button>
        <input ref={fileRef} type="file" accept=".csv,text/csv,.txt" className="hidden" onChange={(e) => upload(e.target.files?.[0])} data-testid="blast-contacts-upload-input" />
        <span className="text-[11px] text-[#64748B]">Columns: Name, Email, Phone. From Excel or Google Sheets, save/download as CSV.</span>
      </div>
      <ContactList key={listKey} onChanged={onChanged} />
    </div>
  );
}
