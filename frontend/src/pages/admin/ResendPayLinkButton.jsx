import { useState } from "react";
import { Send } from "lucide-react";
import { SendPaymentEmailDialog } from "./BookingDetailModal";

export default function ResendPayLinkButton({ booking, onSent }) {
  const [open, setOpen] = useState(false);
  const last = booking.payment_email_last_sent_at;

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        title={last ? `Last sent ${new Date(last).toLocaleString()}` : "Email a one-tap payment link to the guest or another email"}
        className="mt-1 inline-flex items-center gap-1 whitespace-nowrap text-[10px] font-semibold px-2 py-1 rounded bg-[#E86A3C]/10 text-[#E86A3C] hover:bg-[#E86A3C] hover:text-white transition-colors"
        data-testid={`admin-resend-paylink-btn-${booking.id}`}
      >
        <Send className="w-3 h-3" />
        Email pay link
      </button>
      {open && <SendPaymentEmailDialog booking={booking} onClose={() => setOpen(false)} onDone={() => { setOpen(false); onSent?.(); }} />}
    </>
  );
}
