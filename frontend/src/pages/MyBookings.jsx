import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { API, money, STATUS_STEPS, STATUS_INDEX, BACKEND_URL } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Ticket, MapPin, ArrowRight, LogOut, XCircle, Download, CreditCard, Clock, Shield, CalendarPlus, Gift, Copy, Sparkles, IdCard, Trash2, ShieldAlert, Monitor, Smartphone, Globe } from "lucide-react";
import { toast } from "sonner";
import ExtendRentalModal from "./ExtendRentalModal";
import WalletCard from "./WalletCard";
import TripWalletCard from "./TripWalletCard";
import PayWithWalletButton from "./PayWithWalletButton";
import { TripSummary, MyGiftCards, RecommendedForYou, bookAgainLink, ProfileCard } from "./AccountExtras";
import { DiscountBadge } from "../components/DiscountBadge";

function VerifyEmailNotice({ email }) {
  const [busy, setBusy] = useState(false);
  const resend = async () => {
    setBusy(true);
    try {
      const r = await fetch(`${API}/auth/resend-verification`, { method: "POST", credentials: "include" });
      if (!r.ok) throw new Error();
      toast.success(`Confirmation email sent to ${email}`);
    } catch { toast.error("Couldn't send the email. Please try again."); } finally { setBusy(false); }
  };
  return (
    <div className="max-w-xl mx-auto px-6 py-24 text-center" data-testid="verify-email-notice">
      <div className="w-16 h-16 rounded-full bg-[#D4A94A]/10 text-[#D4A94A] mx-auto flex items-center justify-center mb-6"><Shield className="w-7 h-7" /></div>
      <h1 className="serif text-4xl text-[#0B3B5C]">Confirm your email</h1>
      <p className="text-[#64748B] mt-3">We sent a link to <b>{email}</b>. Tap it to see your bookings, gift cards and saved details. This keeps your trips private.</p>
      <button type="button" onClick={resend} disabled={busy} data-testid="verify-email-resend-btn"
        className="mt-8 rounded-full bg-[#0B3B5C] hover:bg-[#0B192C] text-white px-6 py-3 text-sm font-semibold disabled:opacity-50">
        {busy ? "Sending…" : "Resend confirmation email"}
      </button>
    </div>
  );
}

export default function MyBookings() {
  const { user, loading, logout } = useAuth();
  const [bookings, setBookings] = useState([]);
  const [fetching, setFetching] = useState(true);
  const [cancelling, setCancelling] = useState(null);
  const [extending, setExtending] = useState(null);
  const [referral, setReferral] = useState(null);
  const [wallet, setWallet] = useState(null);
  const [walletBusy, setWalletBusy] = useState(false);
  const [signOutAllBusy, setSignOutAllBusy] = useState(false);
  const [sessions, setSessions] = useState([]);
  const [revoking, setRevoking] = useState(null);
  const [tab, setTab] = useState("upcoming");

  const loadSessions = async () => {
    try {
      const r = await fetch(`${API}/auth/sessions`, { credentials: "include" });
      if (r.ok) setSessions(await r.json());
    } catch { /* silent */ }
  };

  const revokeSession = async (id) => {
    if (!window.confirm("Sign this device out? It'll need to log back in to see your bookings.")) return;
    setRevoking(id);
    try {
      const r = await fetch(`${API}/auth/sessions/${id}/revoke`, { method: "POST", credentials: "include" });
      if (r.ok) { toast.success("Device signed out."); loadSessions(); }
      else toast.error("Couldn't sign that device out. Please try again.");
    } catch { toast.error("Couldn't sign that device out. Please try again."); }
    finally { setRevoking(null); }
  };

  const signOutEverywhere = async () => {
    if (!window.confirm(
      "Sign out of every device that's ever signed into your account?\n\nYou'll need to sign back in on this device after. Do it now if you've lost a phone or used a shared computer."
    )) return;
    setSignOutAllBusy(true);
    try {
      const r = await fetch(`${API}/auth/logout-everywhere`, { method: "POST", credentials: "include" });
      if (r.ok) {
        const d = await r.json();
        toast.success(`Signed out of ${d.sessions_killed} device${d.sessions_killed === 1 ? "" : "s"}.`);
        setTimeout(() => { window.location.href = "/login"; }, 900);
      } else {
        toast.error("Couldn't sign out. Please try again.");
      }
    } catch {
      toast.error("Couldn't sign out. Please try again.");
    } finally { setSignOutAllBusy(false); }
  };

  const loadBookings = async () => {
    setFetching(true);
    try {
      const r = await fetch(`${API}/my/bookings`, { credentials: "include" });
      if (r.ok) setBookings(await r.json());
    } finally { setFetching(false); }
  };

  const loadReferral = async () => {
    try {
      const r = await fetch(`${API}/referrals/summary`, { credentials: "include" });
      if (r.ok) setReferral(await r.json());
    } catch { /* silent */ }
  };

  const loadWallet = async () => {
    try {
      const r = await fetch(`${API}/my/license-wallet`, { credentials: "include" });
      if (r.ok) {
        const d = await r.json();
        setWallet(d.has_wallet ? d : null);
      }
    } catch { /* silent */ }
  };

  const clearWallet = async () => {
    if (!window.confirm("Remove your saved driver's license from Rox? You can always upload again on your next booking.")) return;
    setWalletBusy(true);
    try {
      const r = await fetch(`${API}/my/license-wallet`, { method: "DELETE", credentials: "include" });
      if (r.ok) { toast.success("Saved license removed."); setWallet(null); }
    } catch (e) { toast.error("Couldn't remove — please try again."); }
    finally { setWalletBusy(false); }
  };

  useEffect(() => {
    if (loading) return;
    if (!user) { setFetching(false); return; }
    const vq = new URLSearchParams(window.location.search).get("verified");
    if (vq) {
      if (vq === "1") toast.success("Email confirmed. Your bookings are now linked.");
      else toast.error("That confirmation link is invalid or already used.");
      window.history.replaceState({}, "", "/my-bookings");
    }
    if (user.email_verified === false) { setFetching(false); return; }
    loadBookings();
    loadReferral();
    loadWallet();
    loadSessions();
    // Post-checkout success toast
    const q = new URLSearchParams(window.location.search);
    if (q.get("extended")) {
      toast.success(`Rental ${q.get("extended")} extended — new return date applied.`);
      window.history.replaceState({}, "", "/my-bookings");
    } else if (q.get("extend_cancelled")) {
      toast("Extension cancelled — no charge made.");
      window.history.replaceState({}, "", "/my-bookings");
    } else if (q.get("wallet") === "added" && q.get("session_id")) {
      // Reconcile the Stripe setup session so the new card appears
      // instantly without waiting for a webhook round-trip.
      fetch(`${API}/my/wallet/reconcile/${q.get("session_id")}`, {
        method: "POST", credentials: "include",
      }).then((r) => r.ok ? r.json() : null)
        .then((d) => { if (d?.ok) toast.success(`${d.payment_method?.brand?.toUpperCase() || "Card"} •••• ${d.payment_method?.last4} saved to your wallet`); })
        .catch(() => {});
      window.history.replaceState({}, "", "/my-bookings");
    } else if (q.get("wallet") === "cancelled") {
      toast("Wallet setup cancelled — no card saved.");
      window.history.replaceState({}, "", "/my-bookings");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, loading]);

  const handleCancel = async (b) => {
    if (!window.confirm(`Ask to cancel booking ${b.id}? Cancel 24+ hours before pickup and the amount paid comes back as Rox credit (valid 12 months). Within 24 hours of pickup, and no-shows, are non-refundable.`)) return;
    setCancelling(b.id);
    try {
      const r = await fetch(`${API}/bookings/${b.id}/cancel`, { method: "POST", credentials: "include" });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Cancel failed");
      toast.success(data.message || "Cancelled.");
      await loadBookings();
    } catch (e) {
      toast.error(e.message);
    } finally { setCancelling(null); }
  };

  if (loading || fetching) {
    return <div className="min-h-[60vh] flex items-center justify-center text-[#64748B]">Loading…</div>;
  }

  if (!user) {
    return (
      <div className="max-w-2xl mx-auto px-6 py-24 text-center" data-testid="mybookings-signin">
        <div className="w-16 h-16 rounded-full bg-[#D4A94A]/10 text-[#D4A94A] mx-auto flex items-center justify-center mb-6">
          <Ticket className="w-7 h-7" />
        </div>
        <h1 className="serif text-4xl sm:text-5xl text-[#0B3B5C]">Sign in to see your rides.</h1>
        <p className="text-[#64748B] mt-3">Access every taxi, tour and rental you've booked with Rox — all in one place.</p>
        <div className="mt-8 flex flex-wrap gap-3 justify-center">
          <Link to="/login" data-testid="mybookings-signin-btn" className="inline-flex items-center gap-2 rounded-full bg-[#0B3B5C] hover:bg-[#0B192C] text-white px-6 py-3 text-sm font-semibold">
            Sign in
          </Link>
          <Link to="/signup" data-testid="mybookings-signup-btn" className="inline-flex items-center gap-2 rounded-full border border-[#E2E8F0] bg-white text-[#0B3B5C] px-6 py-3 text-sm font-semibold hover:border-[#D4A94A]">
            Create account
          </Link>
        </div>
      </div>
    );
  }

  if (user.email_verified === false) {
    return <VerifyEmailNotice email={user.email} />;
  }

  return (
    <div className="max-w-5xl mx-auto px-6 lg:px-10 py-16" data-testid="mybookings-page">
      <div className="flex items-center justify-between flex-wrap gap-4">
        <div className="flex items-center gap-4">
          {user.picture ? (
            <img src={user.picture} alt="" className="w-14 h-14 rounded-full border-2 border-white shadow-md object-cover" />
          ) : (
            <div className="w-14 h-14 rounded-full bg-[#D4A94A]/12 text-[#D4A94A] font-bold text-xl flex items-center justify-center border-2 border-white shadow-md">
              {(user.name || user.email || "?").trim().charAt(0).toUpperCase()}
            </div>
          )}
          <div>
            <div className="text-xs tracking-[0.3em] uppercase text-[#64748B]">Signed in</div>
            <div className="serif text-3xl text-[#0B3B5C]">Welcome back, {user.name?.split(" ")[0] || "friend"}.</div>
            <div className="text-sm text-[#64748B] mt-0.5">{user.email}</div>
            {user.last_login_at && (
              <div className="text-[11px] text-[#94a3b8] mt-1 flex items-center gap-1" data-testid="mybookings-last-login">
                <Clock className="w-3 h-3" /> Last sign-in {new Date(user.last_login_at).toLocaleString()} · via {user.last_login_method || user.provider || "email"}
              </div>
            )}
          </div>
        </div>
        <button onClick={() => logout()} className="inline-flex items-center gap-2 rounded-full border border-[#E2E8F0] px-4 py-2 text-sm hover:border-[#0B3B5C]" data-testid="mybookings-logout">
          <LogOut className="w-4 h-4" /> Sign out
        </button>
        <button
          onClick={signOutEverywhere}
          disabled={signOutAllBusy}
          className="inline-flex items-center gap-2 rounded-full border border-[#FCA5A5] text-[#B91C1C] hover:bg-[#FEF2F2] px-4 py-2 text-sm disabled:opacity-60"
          data-testid="mybookings-signout-everywhere"
          title="Kills every active session for your account across all devices"
        >
          <ShieldAlert className="w-4 h-4" />
          {signOutAllBusy ? "Signing out…" : "Sign me out everywhere"}
        </button>
      </div>

      <div className="mt-4 inline-flex items-center gap-2 text-[11px] text-[#64748B] bg-white/60 backdrop-blur rounded-full border border-white/70 px-3 py-1.5" data-testid="mybookings-idle-notice">
        <Shield className="w-3.5 h-3.5 text-[#D4A94A]" /> You'll be signed out automatically after 1 hour of inactivity.
      </div>

      {/* Signed-in devices — per-device revocation so users can knock out just
          the shared laptop / lost phone without wiping their current session. */}
      {sessions.length > 0 && (
        <div className="mt-6 rounded-2xl border border-[#E2E8F0] bg-white p-5" data-testid="signed-in-devices">
          <div className="flex items-center justify-between gap-3 mb-3">
            <div>
              <div className="text-xs uppercase tracking-[0.25em] text-[#64748B] font-bold">Signed-in devices</div>
              <div className="text-sm text-[#0B3B5C] mt-0.5">{sessions.length} active session{sessions.length === 1 ? "" : "s"}</div>
            </div>
            <button
              onClick={loadSessions}
              className="text-[11px] text-[#64748B] hover:text-[#D4A94A]"
              data-testid="signed-in-devices-refresh"
            >Refresh</button>
          </div>
          <div className="divide-y divide-[#F1F5F9]">
            {sessions.map((s) => {
              const Icon = /iOS|Android/.test(s.device) ? Smartphone : Monitor;
              const last = s.last_activity_at ? new Date(s.last_activity_at) : null;
              return (
                <div key={s.id} className="py-3 flex items-center gap-3 flex-wrap" data-testid={`device-row-${s.id}`}>
                  <div className="w-10 h-10 rounded-xl bg-[#D4A94A]/12 text-[#D4A94A] flex items-center justify-center shrink-0">
                    <Icon className="w-5 h-5" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-sm text-[#0B3B5C] font-semibold flex items-center gap-2 flex-wrap">
                      {s.device || "Unknown device"}
                      {s.current && (
                        <span className="inline-flex items-center gap-1 text-[9px] font-black uppercase tracking-widest rounded-full bg-[#059669] text-white px-2 py-0.5" data-testid={`device-current-${s.id}`}>
                          This device
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] text-[#64748B] mt-0.5 flex items-center gap-2 flex-wrap">
                      {s.location && <span className="inline-flex items-center gap-1"><Globe className="w-3 h-3" /> {s.location}</span>}
                      {last && <span>· Active {last.toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}</span>}
                      <span className="uppercase tracking-widest text-[9px] font-bold text-[#94a3b8]">{s.auth_method}</span>
                    </div>
                  </div>
                  {!s.current && (
                    <button
                      onClick={() => revokeSession(s.id)}
                      disabled={revoking === s.id}
                      className="inline-flex items-center gap-1.5 rounded-full border border-[#FCA5A5] text-[#B91C1C] hover:bg-[#FEF2F2] text-xs font-semibold px-3 py-1.5 disabled:opacity-60"
                      data-testid={`device-revoke-${s.id}`}
                    >
                      {revoking === s.id ? "Signing out…" : "Sign out"}
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Nudge banner — only when the guest is 1-2 conversions from a $25 unlock AND has already converted ≥ 1.
          A brand-new user with 0 conversions sees the education card only; this banner is for fence-sitters. */}
      {referral && referral.total_converted > 0 && referral.next_reward_at > 0 && referral.next_reward_at <= 2 && (
        <div
          className="mt-6 rounded-2xl bg-gradient-to-r from-[#D4A94A] to-[#A88235] text-white p-4 shadow-[0_10px_30px_rgba(212,169,74,0.30)] flex items-center gap-4 flex-wrap"
          data-testid="referral-nudge-banner"
        >
          <span className="w-9 h-9 rounded-full bg-white/20 flex items-center justify-center shrink-0">
            <Sparkles className="w-4 h-4" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="text-[10px] tracking-[0.3em] uppercase font-bold text-white/80">Almost there</div>
            <div className="text-base sm:text-lg font-semibold" data-testid="referral-nudge-text">
              Your <span className="mono">${referral.reward_per_unlock_usd}</span> credit unlocks in
              &nbsp;<span className="text-white bg-white/20 rounded-md px-2 py-0.5 mono">{referral.next_reward_at}</span>&nbsp;
              more referral{referral.next_reward_at > 1 ? "s" : ""} — send one last invite.
            </div>
          </div>
          <button
            onClick={() => { navigator.clipboard?.writeText(referral.referral_link).then(() => toast.success("Invite link copied — go send it!")); }}
            className="shrink-0 inline-flex items-center gap-1.5 rounded-full bg-white text-[#A88235] hover:bg-[#0B3B5C] hover:text-white text-xs font-bold px-4 py-2 transition-colors"
            data-testid="referral-nudge-copy-cta"
          >
            <Copy className="w-3.5 h-3.5" /> Copy invite link
          </button>
        </div>
      )}

      {/* Referral card — wrapper always renders for logged-in users so
          data-testid="referral-card" resolves immediately. Skeleton shows
          while /referrals/summary is loading; real content when ready. */}
      <div
        className="mt-8 rounded-2xl border border-[#EFE7D5] bg-gradient-to-br from-[#FBF7EF] to-white p-5 shadow-[0_10px_30px_rgba(212,169,74,0.08)]"
        data-testid="referral-card"
      >
        {!referral || !referral.code ? (
          <div className="flex items-center gap-3" data-testid="referral-card-skeleton">
            <span className="w-10 h-10 rounded-xl bg-[#D4A94A]/12 text-[#D4A94A] flex items-center justify-center">
              <Gift className="w-5 h-5" />
            </span>
            <div className="flex-1">
              <div className="h-3 w-32 bg-[#EFE7D5] rounded animate-pulse" />
              <div className="h-4 w-48 bg-[#EFE7D5]/70 rounded mt-2 animate-pulse" />
            </div>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between gap-4 flex-wrap">
              <div className="flex items-center gap-3 min-w-0">
                <span className="w-10 h-10 rounded-xl bg-[#D4A94A]/12 text-[#D4A94A] flex items-center justify-center">
                  <Gift className="w-5 h-5" />
                </span>
                <div className="min-w-0">
                  <div className="text-[11px] tracking-[0.25em] uppercase text-[#64748B] font-semibold">Your referral code</div>
                  <div className="flex items-center gap-2 mt-0.5">
                    <span data-testid="referral-code" className="mono font-bold text-lg text-[#0B3B5C]">{referral.code}</span>
                    <button
                      onClick={() => { navigator.clipboard?.writeText(referral.referral_link).then(() => toast.success("Link copied")); }}
                      className="inline-flex items-center gap-1 rounded-full border border-[#E2E8F0] hover:border-[#D4A94A] text-[11px] text-[#0B3B5C] px-2.5 py-1"
                      data-testid="referral-copy-link"
                      title="Copy your invite link"
                    >
                      <Copy className="w-3 h-3" /> Copy link
                    </button>
                  </div>
                  <div className="text-[11px] text-[#64748B] mt-1">
                    Refer <strong className="text-[#0B3B5C]">{referral.unlock_every}</strong> friends who complete their first paid trip →
                    unlock a <strong className="text-[#059669]">${referral.reward_per_unlock_usd}</strong> credit.
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-6 shrink-0">
                <Stat label="Invited" value={referral.total_referred} testid="referral-total-referred" />
                <Stat label="Rides completed" value={referral.total_converted} testid="referral-total-converted" />
                <Stat label="Credit balance" value={money(referral.credit_balance)} tone="ok" testid="referral-credit-balance" />
              </div>
            </div>
            {referral.total_converted > 0 && (
              <div className="mt-3 h-1.5 bg-[#EFE7D5] rounded-full overflow-hidden" data-testid="referral-progress">
                <div
                  className="h-full bg-gradient-to-r from-[#D4A94A] to-[#A88235]"
                  style={{ width: `${((referral.total_converted % referral.unlock_every) / referral.unlock_every) * 100 || 100}%` }}
                />
              </div>
            )}
          </>
        )}
      </div>

      <h2 className="serif text-3xl text-[#0B3B5C] mt-12">Your bookings</h2>
      <Link to="/account/trip-planner" className="mt-4 inline-flex items-center gap-2 rounded-full bg-[#0B3B5C] text-white px-5 py-2.5 text-sm font-semibold hover:bg-[#E86A3C] transition-colors" data-testid="my-bookings-trip-planner-link">
        Plan your whole trip: all pickups &amp; drop-offs, pay once →
      </Link>
      <TripSummary bookings={bookings} />
      <DiscountBadge />
      <ProfileCard />

      {/* ── Trip wallet · saved Stripe cards for one-tap re-booking ── */}
      <TripWalletCard />

      <MyGiftCards />
      <RecommendedForYou />

      {/* ── License Wallet ─────────────────────────────────── */}
      {wallet && (
        <WalletCard
          wallet={wallet}
          onClear={clearWallet}
          onRotated={loadWallet}
          busy={walletBusy}
        />
      )}
      {bookings.length === 0 ? (
        <div className="mt-6 rounded-2xl border border-dashed border-[#E2E8F0] p-10 text-center text-[#64748B]">
          You haven't made a booking yet. <Link to="/taxi" className="text-[#D4A94A] hover:underline">Book a taxi →</Link>
        </div>
      ) : (
        <>
        <div className="mt-10 inline-flex rounded-full bg-[#F1F5F9] p-1" data-testid="mybookings-tabs">
          {[["upcoming", "Upcoming"], ["past", "Past trips"]].map(([k, l]) => (
            <button key={k} onClick={() => setTab(k)} data-testid={`mybookings-tab-${k}`}
              className={`rounded-full px-5 py-2 text-sm font-semibold transition-colors ${tab === k ? "bg-[#0B3B5C] text-white" : "text-[#0B3B5C] hover:bg-white"}`}>{l}</button>
          ))}
        </div>
        <div className="mt-6 grid gap-4">
          {bookings.filter((b) => (isPastBooking(b) ? "past" : "upcoming") === tab).length === 0 && (
            <div className="rounded-2xl border border-dashed border-[#E2E8F0] p-8 text-center text-sm text-[#64748B]" data-testid="mybookings-tab-empty">
              {tab === "past" ? "No past trips yet." : "No upcoming trips."} <Link to="/tours" className="text-[#D4A94A] hover:underline">Plan your next one →</Link>
            </div>
          )}
          {bookings.filter((b) => (isPastBooking(b) ? "past" : "upcoming") === tab).map((b) => {
            const idx = STATUS_INDEX(b.status);
            const isCancelled = b.status === "cancelled";
            const isCompleted = b.status === "completed";
            const paid = b.payment_status === "paid";
            const canCancel = !isCancelled && !isCompleted;
            const showPay = !paid && !isCancelled;
            return (
              <div key={b.id} className="rounded-2xl border border-[#E2E8F0] bg-white p-6 hover:-translate-y-0.5 hover:shadow-[0_16px_40px_rgba(212,169,74,0.08)] transition-transform" data-testid={`mybookings-item-${b.id}`}>
                <div className="flex flex-wrap gap-6 items-center justify-between">
                  <div>
                    <div className="mono text-lg text-[#0B3B5C] font-semibold">{b.id}</div>
                    <div className="text-sm text-[#0B3B5C] mt-1">{b.item_name}</div>
                    <div className="text-xs text-[#64748B] mt-1 flex items-center gap-1"><MapPin className="w-3 h-3" /> {new Date(b.booking_date).toLocaleString()}</div>
                  </div>
                  <div className="flex-1 min-w-[220px]">
                    <div className="text-xs tracking-[0.2em] uppercase text-[#64748B]">Status</div>
                    <div className={`mt-1 text-sm font-semibold ${isCancelled ? "text-[#B91C1C]" : "text-[#0B3B5C]"}`}>
                      {isCancelled ? "Cancelled" : (STATUS_STEPS[Math.max(idx,0)]?.label || b.status.replace("_"," "))}
                    </div>
                    {!isCancelled && (
                      <div className="mt-2 h-1 rounded-full bg-[#F1F5F9] overflow-hidden">
                        <div className="h-full bg-[#D4A94A]" style={{ width: `${Math.max(idx,0)/(STATUS_STEPS.length-1)*100}%` }} />
                      </div>
                    )}
                    <div className="mt-2 text-[11px] text-[#64748B]">Payment: <span className={paid ? "text-emerald-600 font-semibold" : "text-[#E86A3C] font-semibold"}>{b.payment_status || "pending"}</span></div>
                  </div>
                  <div className="text-right">
                    <div className="mono text-lg text-[#E86A3C] font-semibold">{money(b.total)}</div>
                    {b.tip_amount > 0 && (
                      <div
                        className="text-[10px] uppercase tracking-widest font-black text-[#059669] mt-0.5"
                        data-testid={`mybookings-tip-${b.id}`}
                      >
                        incl. {money(b.tip_amount)} tip
                      </div>
                    )}
                    {!isCancelled && (
                      <Link to={`/track?id=${b.id}`} className="mt-1 inline-flex items-center gap-1 text-xs text-[#D4A94A] hover:underline">
                        Track <ArrowRight className="w-3 h-3" />
                      </Link>
                    )}
                  </div>
                </div>

                <div className="mt-4 pt-4 border-t border-[#F1F5F9] flex flex-wrap gap-2">
                  {showPay && (
                    <>
                      <PayWithWalletButton booking={b} onPaid={loadBookings} />
                      <Link to={`/pay/${b.id}`} data-testid={`mybookings-pay-${b.id}`} className="inline-flex items-center gap-1.5 rounded-full border border-[#E86A3C] bg-white text-[#E86A3C] hover:bg-[#E86A3C] hover:text-white text-xs font-semibold px-3.5 py-2">
                        <CreditCard className="w-3.5 h-3.5" /> New card
                      </Link>
                    </>
                  )}
                  <a href={`${BACKEND_URL}/api/bookings/${b.id}/receipt.pdf`} target="_blank" rel="noreferrer" data-testid={`mybookings-receipt-${b.id}`} className="inline-flex items-center gap-1.5 rounded-full border border-[#E2E8F0] bg-white hover:border-[#0B3B5C] text-[#0B3B5C] text-xs font-semibold px-3.5 py-2">
                    <Download className="w-3.5 h-3.5" /> Download receipt
                  </a>
                  <a href={`${BACKEND_URL}/api/bookings/${b.id}/full-receipt.pdf`} target="_blank" rel="noreferrer" data-testid={`mybookings-full-receipt-${b.id}`} className="inline-flex items-center gap-1.5 rounded-full border border-[#D4A94A] bg-[#FBF7EF] hover:border-[#0B3B5C] text-[#0B3B5C] text-xs font-semibold px-3.5 py-2">
                    <Download className="w-3.5 h-3.5" /> Full receipt
                  </a>
                  {canCancel && (
                    <button onClick={() => handleCancel(b)} disabled={cancelling === b.id} data-testid={`mybookings-cancel-${b.id}`} className="inline-flex items-center gap-1.5 rounded-full border border-[#FECACA] bg-[#FEF2F2] hover:border-[#B91C1C] text-[#B91C1C] text-xs font-semibold px-3.5 py-2 disabled:opacity-60">
                      <XCircle className="w-3.5 h-3.5" /> {cancelling === b.id ? "Cancelling…" : "Cancel"}
                    </button>
                  )}
                  {/* Extend rental — only for paid, active rentals */}
                  {b.service_type === "rental" && paid && !isCancelled && !isCompleted && (
                    <button
                      onClick={() => setExtending(b)}
                      data-testid={`mybookings-extend-${b.id}`}
                      className="inline-flex items-center gap-1.5 rounded-full border border-[#EFE7D5] bg-white hover:border-[#D4A94A] text-[#0B3B5C] text-xs font-semibold px-3.5 py-2"
                      title="Add more days — no new deposit needed"
                    >
                      <CalendarPlus className="w-3.5 h-3.5 text-[#D4A94A]" /> Extend rental
                    </button>
                  )}
                  {isPastBooking(b) && b.item_id && (
                    <Link to={bookAgainLink(b)} data-testid={`mybookings-book-again-${b.id}`} className="inline-flex items-center gap-1.5 rounded-full bg-[#0B3B5C] text-white hover:bg-[#0B192C] text-xs font-semibold px-3.5 py-2 transition-colors">
                      <CalendarPlus className="w-3.5 h-3.5" /> Book again
                    </Link>
                  )}
                  {isCancelled && b.cancellation && (
                    <span className="text-[11px] text-[#64748B]" data-testid={`mybookings-cancel-info-${b.id}`}>
                      Cancelled · fee {money(b.cancellation.fee)} · refund est {money(b.cancellation.refund_estimate)}
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
        </>
      )}
      {extending && (
        <ExtendRentalModal
          booking={extending}
          onClose={() => setExtending(null)}
          onSuccess={() => { setExtending(null); loadBookings(); }}
        />
      )}
    </div>
  );
}

function isPastBooking(b) {
  return ["completed", "cancelled", "no_show"].includes(b.status) || new Date(b.booking_date) < new Date(Date.now() - 6 * 3600 * 1000);
}

function Stat({ label, value, tone, testid }) {
  return (
    <div className="text-center" data-testid={testid}>
      <div className={`text-lg font-bold ${tone === "ok" ? "text-[#059669]" : "text-[#0B3B5C]"} mono`}>{value}</div>
      <div className="text-[10px] tracking-[0.15em] uppercase text-[#64748B]">{label}</div>
    </div>
  );
}
