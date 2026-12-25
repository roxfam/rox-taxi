import { toast } from "sonner";
import { api } from "../../lib/api";

const day = (iso) => new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" });

export default function BlastHistory({ blasts, onChange }) {
  if (!blasts.length) return null;
  const toggle = async (b) => {
    await api.post(`/admin/blasts/${b.id}/auto`, { auto: !b.auto });
    toast.success(!b.auto ? "Auto-send on for new guests" : "Auto-send paused");
    onChange();
  };
  const sendPending = async (b) => {
    if (!window.confirm(`Send "${b.subject}" to the ${b.pending} guest(s) who haven't had it yet?`)) return;
    await api.post(`/admin/blasts/${b.id}/send`);
    toast.success("Sending to remaining guests");
    setTimeout(onChange, 3000);
  };
  return (
    <div className="mt-6 border-t border-[#E2E8F0] pt-4" data-testid="blast-history">
      <p className="text-xs font-semibold text-[#0B3B5C] mb-2">Past blasts</p>
      <div className="divide-y divide-[#F1F5F9] text-sm">
        {blasts.map((b) => (
          <div key={b.id} className="py-2 flex flex-wrap items-center gap-3" data-testid={`blast-row-${b.id}`}>
            <span className="font-semibold">{b.name}</span>
            <span className="text-[#64748B]">{day(b.created_at)} · {[b.email && "email", b.text && "text"].filter(Boolean).join(" + ")}{b.flyer ? ` · ${b.flyer} flyer` : ""}</span>
            <span data-testid={`blast-sent-${b.id}`}><b>{b.sent}</b> sent · <b>{b.pending}</b> waiting</span>
            <label className="ml-auto inline-flex items-center gap-1 text-xs">
              <input type="checkbox" checked={!!b.auto} onChange={() => toggle(b)} data-testid={`blast-auto-${b.id}`} />Auto-send to new guests
            </label>
            {b.pending > 0 && <button type="button" onClick={() => sendPending(b)} className="text-xs underline text-[#047857] font-semibold" data-testid={`blast-send-pending-${b.id}`}>Send to waiting</button>}
          </div>
        ))}
      </div>
    </div>
  );
}
