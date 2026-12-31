import { useEffect, useState } from "react";
import { useParams, useSearchParams, Link, useNavigate } from "react-router-dom";
import { api, money, isAdminAuthed } from "../lib/api";
import { CheckoutSteps, TrustBadges } from "../components/CheckoutSteps";
import { PayMethods } from "../components/PayMethods";
import { PaySummary } from "../components/PaySummary";
import { Loader2, Lock, XCircle, CheckCircle2 } from "lucide-react";
import { toast } from "sonner";
import { GiftCodeBox } from "../components/GiftCodeBox";
import { TipPicker } from "../components/TipPicker";
import { HolidayDocBanner } from "../components/HolidayDocBanner";
import { CompanyLetterhead } from "../components/CompanyLetterhead";

// Shareable "Complete Payment" page — one URL per booking that a customer
// (or the admin, via text/email) can bounce to at any time and finish
// payment via Stripe, PayPal, or Zelle. Any of the three routes below the
// booking is dependency-free from BookingFlow so we can also send this
// link to walk-ins who booked over the phone.
export default function Pay() {
  const { bookingId: paramId } = useParams();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const bookingId = (paramId || params.get("id") || "").toUpperCase();

  const [booking, setBooking] = useState(null);
  const [cfg, setCfg] = useState({});
  const [loading, setLoading] = useState(true);
  const [payingWith, setPayingWith] = useState(null); // "stripe" | "paypal" | "zelle"
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    if (!bookingId) { setLoading(false); return; }
    (async () => {
      try {
        const [b, c] = await Promise.all([
          api.get(`/bookings/${bookingId}`),
          api.get("/site-config"),
        ]);
        if (!alive) return;
        setBooking(b.data);
        setCfg(c.data || {});
        if (!isAdminAuthed() && b.data?.payment_status !== "paid") { api.post(`/bookings/${bookingId}/pay-opened`).catch(() => {}); }
      } catch (e) {
        if (alive) setError("Booking not found. Double-check your code.");
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => { alive = false; };
  }, [bookingId]);

  // Poll for status change after a payment redirect so the "Paid" state
  // lights up automatically without the customer having to refresh.
  useEffect(() => {
    if (!booking || booking.payment_status === "paid" || booking.status === "cancelled") return;
    const t = setInterval(async () => {
      try {
        const { data } = await api.get(`/bookings/${booking.id}`);
        setBooking(data);
      } catch { /* ignore */ }
    }, 10000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [booking?.id]);

  // ── Empty / lookup state ─────────────────────────────────────────────
  if (!bookingId) {
    return <PayLookup onLookup={(id) => nav(`/pay/${id}`)} />;
  }
  if (loading) {
    return (
      <div className="min-h-[70vh] flex items-center justify-center" data-testid="pay-loading">
        <Loader2 className="w-8 h-8 animate-spin text-[#0B3B5C]" />
      </div>
    );
  }
  if (error || !booking) {
    return (
      <div className="max-w-xl mx-auto px-6 py-24 text-center" data-testid="pay-error">
        <XCircle className="w-14 h-14 text-[#E86A3C] mx-auto" />
        <h1 className="serif text-4xl text-[#0B3B5C] mt-4">Booking not found</h1>
        <p className="mt-3 text-[#64748B]">{error || "We couldn't locate that booking."}</p>
        <Link to="/pay" className="mt-6 inline-block rounded-full bg-[#0B3B5C] text-white px-6 py-3 text-sm font-semibold" data-testid="pay-error-retry">Try another code</Link>
      </div>
    );
  }

  const paid = booking.payment_status === "paid";
  const cancelled = booking.status === "cancelled";
  const total = Number(booking.total ?? booking.total_price ?? 0);
  const balanceLater = booking.is_group_booking && !paid ? Number(booking.balance_due || 0) : 0;
  const dueNow = Math.round((total - balanceLater) * 100) / 100;

  const payStripe = async () => {
    setPayingWith("stripe");
    try {
      const { data } = await api.post("/payments/checkout", {
        booking_id: booking.id,
        origin_url: window.location.origin,
      });
      window.location.href = data.checkout_url;
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Could not start Stripe checkout");
      setPayingWith(null);
    }
  };

  const shareUrl = `${window.location.origin}/pay/${booking.id}`;
  const copyShare = async () => {
    try { await navigator.clipboard.writeText(shareUrl); toast.success("Payment link copied"); }
    catch { toast.error("Copy failed — long-press to copy manually"); }
  };
  const showTip = booking.item_id !== "cable-beach-day" && !booking.is_gift && !Number(booking.amount_paid || 0) && !Number(booking.deposit_paid || 0);
  const status = paid ? "paid" : cancelled ? "cancelled" : "pending";

  return (
    <div className="min-h-[80vh] bg-[#F7F5EF]" data-testid="pay-page">
      {/* Header */}
      <section className="bg-[#0B192C] text-white pt-12 pb-20 lg:pt-14 lg:pb-24">
        <div className="max-w-5xl mx-auto px-5 lg:px-10">
          <HolidayDocBanner className="mb-6 border border-white/10" />
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-5 pb-7 mb-7 border-b border-white/10" data-testid="pay-letterhead">
            <CompanyLetterhead testid="pay-company-block" />
            <div className="sm:text-right">
              <div className="text-[10px] tracking-[0.35em] uppercase font-bold text-[#D4A94A]">{paid ? "Receipt" : "Invoice"}</div>
              <div className="serif text-3xl mt-1" data-testid="pay-letterhead-number">{booking.invoice_number || booking.id}</div>
              <div className="text-xs text-white/60 mt-1">Booking ref {booking.id}{booking.created_at ? ` · Issued ${new Date(booking.created_at).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}` : ""}</div>
            </div>
          </div>
          <div className="flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#D4A94A]"><Lock className="w-3.5 h-3.5" /> Secure checkout</div>
          <h1 className="serif text-4xl sm:text-5xl mt-3 leading-[1]">
            {paid ? "Payment received." : cancelled ? "Booking cancelled." : <>Complete your <em className="italic text-[#F5E1A4]">payment.</em></>}
          </h1>
          <p className="mt-3 text-white/70 text-sm">
            Booking <code className="mono bg-white/10 px-2 py-0.5 rounded" data-testid="pay-booking-id">{booking.id}</code>
            {!paid && !cancelled && <> · Amount due <span className="mono font-bold text-white" data-testid="pay-due-now">{money(dueNow)}</span></>}
          </p>
          {!cancelled && <CheckoutSteps current={paid ? 2 : 1} />}
        </div>
      </section>

      <section className="max-w-5xl mx-auto px-5 lg:px-10 -mt-12 pb-20">
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_340px] gap-6 items-start">
          {/* ─── Payment options ─────────────────────────────────────── */}
          <div className="min-w-0 bg-white rounded-3xl border border-[#E2E8F0] shadow-[0_20px_60px_rgba(0,0,0,0.06)] p-5 sm:p-6 lg:p-8" data-testid="pay-methods">
            {paid ? (
              <PaidPanel booking={booking} />
            ) : cancelled ? (
              <CancelledPanel booking={booking} />
            ) : (
              <>
                <StepTitle n={1} title="Extras" sub="Optional. Your total updates instantly." />
                {showTip && <TipPicker booking={booking} onChange={(d) => setBooking((b) => ({ ...b, ...d }))} />}
                <div className="mt-3">
                  <GiftCodeBox
                    bookingId={booking.id}
                    applied={booking.gift_code ? { code: booking.gift_code, amount: booking.gift_credit } : null}
                    onApplied={(d) => setBooking(d.booking)}
                  />
                </div>

                <div className="mt-8"><StepTitle n={2} title="Payment method" sub="Card and PayPal confirm instantly, and your QR boarding pass is ready right away." /></div>
                <PayMethods booking={booking} cfg={cfg} dueNow={dueNow} total={total} payingWith={payingWith} onStripe={payStripe}
                  onPaypalPaid={() => nav(`/payment/success?provider=paypal&booking_id=${booking.id}`)} />

                <TrustBadges />
              </>
            )}
          </div>

          <div className="min-w-0 order-first lg:order-none">
            <PaySummary booking={booking} total={total} dueNow={dueNow} balanceLater={balanceLater} status={status} onCopyLink={copyShare} />
          </div>
        </div>
      </section>
    </div>
  );
}

function StepTitle({ n, title, sub }) {
  return (
    <div className="flex items-start gap-3">
      <span className="w-7 h-7 rounded-full bg-[#0B3B5C] text-white text-xs font-black flex items-center justify-center shrink-0 mt-0.5">{n}</span>
      <div>
        <h2 className="serif text-2xl text-[#0B3B5C] leading-tight">{title}</h2>
        <p className="text-xs text-[#64748B] mt-0.5">{sub}</p>
      </div>
    </div>
  );
}

function PaidPanel({ booking }) {
  return (
    <div className="text-center py-6" data-testid="pay-paid-panel">
      <div className="mx-auto w-20 h-20 rounded-full bg-[#D4A94A]/15 flex items-center justify-center">
        <CheckCircle2 className="w-10 h-10 text-[#D4A94A]" />
      </div>
      <h2 className="serif text-4xl text-[#0B3B5C] mt-6">Payment received</h2>
      <p className="mt-3 text-[#64748B]">Your booking <code className="mono text-[#0B3B5C]">{booking.id}</code> is confirmed. A receipt has been emailed to <span className="font-semibold text-[#0B3B5C]">{booking.customer_email}</span>.</p>
      <div className="mt-8 flex flex-wrap justify-center gap-3">
        <Link to={`/track?id=${booking.id}`} data-testid="pay-paid-track" className="rounded-full bg-[#0B3B5C] text-white px-6 py-3 text-sm font-semibold hover:bg-[#132a4a]">
          Track booking →
        </Link>
        <a
          href={`${process.env.REACT_APP_BACKEND_URL}/api/bookings/${booking.id}/receipt.pdf`}
          target="_blank" rel="noreferrer"
          data-testid="pay-paid-receipt"
          className="rounded-full bg-[#D4A94A] text-[#0B192C] px-6 py-3 text-sm font-semibold hover:bg-[#e0b856] shadow-[0_10px_25px_rgba(212,169,74,0.4)]"
        >
          Download receipt PDF
        </a>
        <a
          href={`${process.env.REACT_APP_BACKEND_URL}/api/bookings/${booking.id}/full-receipt.pdf`}
          target="_blank" rel="noreferrer"
          data-testid="pay-paid-full-receipt"
          className="rounded-full border border-[#D4A94A] text-[#0B3B5C] bg-white px-6 py-3 text-sm font-semibold hover:bg-[#FBF7EF]"
        >
          Print full receipt
        </a>
      </div>
    </div>
  );
}

function CancelledPanel({ booking }) {
  return (
    <div className="text-center py-6" data-testid="pay-cancelled-panel">
      <XCircle className="mx-auto w-14 h-14 text-red-500" />
      <h2 className="serif text-4xl text-[#0B3B5C] mt-4">Booking cancelled</h2>
      <p className="mt-3 text-[#64748B]">This booking has been cancelled and is no longer collecting payment.</p>
      {booking.cancellation && (
        <p className="mt-2 text-sm text-[#64748B]">Refund estimate: <span className="mono font-semibold">${(booking.cancellation.refund_estimate || 0).toFixed(2)}</span></p>
      )}
    </div>
  );
}

function PayLookup({ onLookup }) {
  const [code, setCode] = useState("");
  return (
    <div className="min-h-[70vh] flex items-center justify-center px-6" data-testid="pay-lookup">
      <div className="max-w-lg w-full text-center">
        <div className="text-xs tracking-[0.3em] uppercase text-[#D4A94A]">Complete Payment</div>
        <h1 className="serif text-5xl text-[#0B3B5C] mt-3 leading-[0.95]">Enter your <em className="italic">booking code</em></h1>
        <p className="mt-4 text-[#64748B]">Grab it from your confirmation email or SMS. Looks like <span className="mono">A1B2C3D4</span>.</p>
        <form
          onSubmit={(e) => { e.preventDefault(); if (code.trim()) onLookup(code.trim().toUpperCase()); }}
          className="mt-8 flex gap-3"
        >
          <input
            value={code}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            placeholder="A1B2C3D4"
            className="mono flex-1 rounded-full border border-[#E2E8F0] bg-white text-[#0B3B5C] px-6 py-4 text-sm tracking-widest focus:outline-none focus:ring-2 focus:ring-[#D4A94A]"
            data-testid="pay-lookup-input"
          />
          <button
            type="submit"
            data-testid="pay-lookup-submit"
            className="btn-shine rounded-full bg-[#E86A3C] text-white px-6 py-4 text-sm font-semibold hover:bg-[#d55a30]"
          >
            Continue →
          </button>
        </form>
      </div>
    </div>
  );
}
