import { useEffect, useState, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, money, BACKEND_URL, isAdminAuthed, adminLogout, clearAdminAuth } from "../lib/api";
import ResendPayLinkButton from "./admin/ResendPayLinkButton";
import TextPayLinkButton from "./admin/TextPayLinkButton";
import RescheduleButton from "./admin/RescheduleButton";
import PayLinkDelivery from "./admin/PayLinkDelivery";
import RefundHistory from "./admin/RefundHistory";
import BookingRowActions from "./admin/BookingRowActions";
import BookingCalendar from "./admin/BookingCalendar";
import GiftCardReportCard from "./admin/GiftCardReportCard";
import RecentlyDeletedPanel from "./admin/RecentlyDeletedPanel";
import NewBookingDialog from "./admin/NewBookingDialog";
import PaymentRequestDialog from "./admin/PaymentRequestDialog";
import { LogOut, RefreshCw, DollarSign, ClipboardList, PlayCircle, Timer, ShieldCheck, ShieldAlert, ShieldOff, Lock, Info, X, Mail, MessageSquare, RotateCw, Zap, Download, Activity, Images, Bell, BellOff, Route, Users, Chrome, Camera, TrendingUp, Car, FileText } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Line, LineChart, Cell } from "recharts";
import SignupCountriesCard from "./admin/SignupCountriesCard";
import WarmLeadCard from "./admin/WarmLeadCard";
import PickupAuditCard from "./admin/PickupAuditCard";
import AttachRateCard from "./admin/AttachRateCard";
import ReviewsInboxCard from "./admin/ReviewsInboxCard";
import ReferralLeaderboardCard from "./admin/ReferralLeaderboardCard";
import WeeklyReportCard from "./admin/WeeklyReportCard";
import MonthlyReportCard from "./admin/MonthlyReportCard";
import CruiseShipsCard from "./admin/CruiseShipsCard";
import BundlesCard from "./admin/BundlesCard";
import ReturnReminderCard from "./admin/ReturnReminderCard";
import QuickbookSettingsCard from "./admin/QuickbookSettingsCard";
import IncidentalModal from "./admin/IncidentalModal";
import ZelleProofCard from "./admin/ZelleProofCard";
import FlightEventsPanel from "./admin/FlightEventsPanel";
import PaymentRecoveryCard from "./admin/PaymentRecoveryCard";
import BookingDetailModal from "./admin/BookingDetailModal";
import AdminSessionsCard from "./admin/AdminSessionsCard";
import StripeLiveCheckCard from "./admin/StripeLiveCheckCard";
import WeekendSurchargeCard from "./admin/WeekendSurchargeCard";
import GroupPricingCard from "./admin/GroupPricingCard";
import AdminBalanceDuePanel from "./admin/AdminBalanceDuePanel";
import AdminChatSearchCard from "./admin/AdminChatSearchCard";
import CableBeachPackageCard from "./admin/CableBeachPackageCard";
import CableBeachCarouselCard from "./admin/CableBeachCarouselCard";
import AdminArrivalsCard from "./admin/AdminArrivalsCard";
import TeamSmsCard from "./admin/TeamSmsCard";
import ManualRefundButton from "./admin/ManualRefundButton";
import WhatsAppRemindersPanel from "./admin/WhatsAppRemindersPanel";
import DriverWhatsAppPanel from "./admin/DriverWhatsAppPanel";

const STATUSES = ["pending_payment", "confirmed", "driver_assigned", "en_route", "arrived", "completed", "cancelled"];

const DEPOSIT_META = {
  held:      { label: "Held",      Icon: Lock,        tone: "text-[#D4A94A]",  bg: "bg-[#D4A94A]/12"  },
  released:  { label: "Released",  Icon: ShieldCheck, tone: "text-[#059669]",  bg: "bg-[#059669]/12"  },
  forfeited: { label: "Forfeited", Icon: ShieldOff,   tone: "text-[#DC2626]",  bg: "bg-[#DC2626]/12"  },
};

export default function AdminDashboard() {
  const nav = useNavigate();
  // Short-circuit the entire render when we're not authed. Prevents child
  // cards from mounting + firing their own API calls (and the resulting
  // "Failed to load…" toast storm) before the useEffect redirect kicks in.
  const authed = isAdminAuthed();
  const [stats, setStats] = useState({ total: 0, paid: 0, pending: 0, active: 0, revenue: 0, deposits_held: 0, deposits_held_amount: 0 });
  const [bookings, setBookings] = useState([]);
  const [filter, setFilter] = useState("all");
  const [loading, setLoading] = useState(false);
  const [focusedId, setFocusedId] = useState("");
  const [depositModal, setDepositModal] = useState(null); // { booking, action: 'released'|'forfeited' }
  const [incidentalBooking, setIncidentalBooking] = useState(null); // booking row for card-hold / zelle modal
  const [flightBooking, setFlightBooking] = useState(null); // booking row for flight events timeline
  const [detailBooking, setDetailBooking] = useState(null); // booking row for full-detail modal
  const [detailEdit, setDetailEdit] = useState(false);
  const [newBookingOpen, setNewBookingOpen] = useState(false);
  const [payReqOpen, setPayReqOpen] = useState(false);
  const [repeatFrom, setRepeatFrom] = useState(null);
  const [search, setSearch] = useState("");
  const [pendingPhotos, setPendingPhotos] = useState(0);
  const [authMethods, setAuthMethods] = useState(null);
  const [nudgeStats, setNudgeStats] = useState(null);
  const [addonStats, setAddonStats] = useState(null);
  const [reasonStats, setReasonStats] = useState(null);
  const [reasonYear, setReasonYear] = useState(new Date().getFullYear());

  // Refetch only the blackout-reason card when the year picker changes —
  // avoids a full dashboard reload when an admin scrubs through years.
  useEffect(() => {
    if (!authed) return;
    api.get(`/admin/analytics/blackout-reasons?year=${reasonYear}`)
      .then((r) => setReasonStats(r.data))
      .catch(() => {});
  }, [reasonYear, authed]);

  const load = async () => {
    setLoading(true);
    try {
      const [s, b, g, a, n, ax, rs] = await Promise.all([
        api.get("/admin/stats"),
        api.get("/admin/bookings"),
        api.get("/admin/gallery/pending").catch(() => ({ data: [] })),
        api.get("/admin/auth/methods-summary").catch(() => ({ data: null })),
        api.get("/admin/photo-nudge-stats").catch(() => ({ data: null })),
        api.get("/admin/analytics/taxi-addon").catch(() => ({ data: null })),
        api.get(`/admin/analytics/blackout-reasons?year=${reasonYear}`).catch(() => ({ data: null })),
      ]);
      setStats(s.data);
      setBookings(b.data);
      setPendingPhotos(Array.isArray(g.data) ? g.data.length : 0);
      setAuthMethods(a.data);
      setNudgeStats(n.data);
      setAddonStats(ax.data);
      setReasonStats(rs.data);
    } catch (e) {
      if (e?.response?.status === 401) {
        clearAdminAuth();
        nav("/admin/login");
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!authed) { nav(`/admin/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`); return; }
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Magic-link focus — when the owner taps the "Reassign" link in a
  // driver-GPS-mismatch alert SMS, we land here with `?focus=BOOKING_ID`.
  // Once bookings have finished loading, scroll the matching row into view
  // and flash an amber highlight ring so it's obvious which one to act on.
  useEffect(() => {
    if (loading || !bookings.length) return;
    const params = new URLSearchParams(window.location.search);
    const focusId = (params.get("focus") || "").toUpperCase();
    if (!focusId) return;
    setFocusedId(focusId);
    if (params.get("open") === "1") {
      const hit = bookings.find((b) => String(b.id).toUpperCase() === focusId);
      if (hit) { setDetailBooking(hit); }
      params.delete("open");
      window.history.replaceState(null, "", `${window.location.pathname}?${params.toString()}`);
    }
    const el = document.querySelector(`[data-testid="admin-row-${focusId}"]`);
    if (!el) return;
    el.scrollIntoView({ behavior: "smooth", block: "center" });
    el.style.transition = "background-color 400ms ease, box-shadow 400ms ease";
    el.style.backgroundColor = "#FEF9E7";
    el.style.boxShadow = "inset 0 0 0 2px #D4A94A";
    const t = setTimeout(() => {
      el.style.backgroundColor = "";
      el.style.boxShadow = "";
    }, 3600);
    return () => clearTimeout(t);
  }, [loading, bookings]);

  const reassignBackup = async (id) => {
    // Pull the live roster so the owner can pick who to text on the spot.
    // Falls through to the legacy single-driver flow if the roster is empty.
    let picked = null;
    try {
      const { data } = await api.get("/site-config");
      const roster = Array.isArray(data?.backup_drivers) ? data.backup_drivers.filter((d) => d.phone) : [];
      if (roster.length === 0) {
        if (!window.confirm(`Text the standby backup driver a fresh dispatch for ${id}?`)) return;
      } else if (roster.length === 1) {
        if (!window.confirm(`Text ${roster[0].name || "backup driver"} (${roster[0].phone}) a fresh dispatch for ${id}?`)) return;
        picked = roster[0];
      } else {
        const labels = roster.map((d, i) => `${i + 1}. ${d.name || "(no name)"} — ${d.phone}`).join("\n");
        const raw = window.prompt(`Pick backup driver for ${id}:\n${labels}\n\nEnter number 1-${roster.length}:`, "1");
        if (raw == null) return;
        const idx = parseInt(raw, 10) - 1;
        if (Number.isNaN(idx) || idx < 0 || idx >= roster.length) {
          toast.error("Invalid pick");
          return;
        }
        picked = roster[idx];
      }
    } catch {
      if (!window.confirm(`Text the backup driver a fresh dispatch for ${id}?`)) return;
    }
    try {
      const body = picked ? { driver_name: picked.name || "", driver_phone: picked.phone } : {};
      const { data } = await api.post(`/admin/bookings/${id}/reassign-backup`, body);
      toast.success(`Dispatched to ${data.backup_name || "backup driver"} for ${id}`);
      load();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Reassignment failed");
    }
  };

  const changeStatus = async (id, status) => {
    try {
      await api.patch(`/admin/bookings/${id}/status`, { status });
      toast.success(`Updated ${id} → ${status}`);
      load();
    } catch (e) {
      toast.error("Failed to update");
    }
  };

  const logout = async () => {
    await adminLogout();
    nav("/admin/login");
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const qDigits = q.replace(/\D/g, "");
    const pool = !q ? bookings : bookings.filter((b) =>
      [b.id, b.customer_name, b.customer_email].some((v) => String(v || "").toLowerCase().includes(q))
      || (qDigits.length >= 3 && String(b.customer_phone || "").replace(/\D/g, "").includes(qDigits)));
    return applyFilter(pool);
  }, [bookings, filter, search]); // eslint-disable-line react-hooks/exhaustive-deps

  function applyFilter(bookings) {
    if (filter === "all") return bookings;
    if (filter === "upcoming" || filter === "past") {
      const now = Date.now();
      const ts = (b) => new Date(b.booking_date).getTime();
      const live = (b) => !["cancelled", "completed", "no_show"].includes(b.status);
      if (filter === "upcoming") {
        return bookings.filter((b) => ts(b) >= now && live(b)).sort((a, c) => ts(a) - ts(c));
      }
      return bookings.filter((b) => !(ts(b) >= now && live(b))).sort((a, c) => (ts(c) || 0) - (ts(a) || 0));
    }
    if (filter === "deposits_held") return bookings.filter((b) => (b.deposit_amount || 0) > 0 && b.deposit_status === "held");
    if (filter === "deposits") return bookings.filter((b) => (b.deposit_amount || 0) > 0);
    return bookings.filter((b) => b.status === filter);
  }


  if (!authed) return null;

  return (
    <div className="min-h-screen bg-[#F1F5F9]" data-testid="admin-dashboard">
      <header className="bg-white border-b border-[#E2E8F0] sticky top-0 z-40">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 h-16 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-3">
              <img src="/logo-gold.webp" alt="Rox" width={32} height={32} className="w-9 h-9 object-contain" data-testid="admin-console-logo" />
              <span className="font-semibold text-[#0B3B5C]">Admin Console</span>
            </div>
            <nav className="hidden sm:flex items-center gap-1 text-sm">
              <button onClick={() => nav("/admin")} className="px-3 py-1.5 rounded-md bg-[#0B3B5C] text-white" data-testid="admin-nav-bookings">Bookings</button>
              <button onClick={() => nav("/admin/quotes")} className="px-3 py-1.5 rounded-md hover:bg-[#F1F5F9] text-[#64748B]" data-testid="admin-nav-quotes">Quotes</button>
              <button onClick={() => nav("/admin/manage")} className="px-3 py-1.5 rounded-md hover:bg-[#F1F5F9] text-[#64748B]" data-testid="admin-nav-manage">Manage catalog</button>
              <button onClick={() => nav("/admin/groups")} className="px-3 py-1.5 rounded-md hover:bg-[#F1F5F9] text-[#64748B]" data-testid="admin-nav-groups">Group inquiries</button>
              <button
                onClick={() => nav("/admin/manage?tab=gallery")}
                className={`relative px-3 py-1.5 rounded-md text-sm inline-flex items-center gap-1.5 transition-colors ${pendingPhotos > 0 ? "bg-[#D4A94A]/12 text-[#0B3B5C] hover:bg-[#D4A94A]/20 font-semibold" : "hover:bg-[#F1F5F9] text-[#64748B]"}`}
                data-testid="admin-nav-gallery"
                title={pendingPhotos > 0 ? `${pendingPhotos} photo${pendingPhotos > 1 ? "s" : ""} awaiting review` : "Guest photo submissions"}
              >
                <Images className="w-4 h-4" />
                Guest Photos
                {pendingPhotos > 0 && (
                  <span className="ml-1 inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full bg-[#E86A3C] text-white text-[10px] font-bold" data-testid="admin-nav-gallery-badge">
                    {pendingPhotos}
                  </span>
                )}
              </button>
              <button
                onClick={() => nav("/driver/manifest")}
                className="px-3 py-1.5 rounded-md hover:bg-[#F1F5F9] text-[#64748B] inline-flex items-center gap-1.5"
                data-testid="admin-nav-manifest"
                title="Today's driver manifest"
              >
                <Route className="w-4 h-4" /> Manifest
              </button>
            </nav>
          </div>
          <div className="flex items-center gap-2">
            <DeliverabilityBadge />
            <PushToggle />
            <button
              onClick={downloadNotificationsCsv}
              className="text-sm flex items-center gap-2 rounded-md px-3 py-1.5 hover:bg-[#F1F5F9] text-[#0B3B5C]"
              data-testid="admin-export-notifications-csv"
              title="Export the last 30 days of notification delivery status as CSV"
            >
              <Download className="w-4 h-4" /> Export CSV
            </button>
            <button onClick={load} className="p-2 rounded-md hover:bg-[#F1F5F9]" data-testid="admin-refresh"><RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} /></button>
            <button onClick={logout} className="text-sm flex items-center gap-2 rounded-md px-3 py-1.5 hover:bg-[#F1F5F9]" data-testid="admin-logout"><LogOut className="w-4 h-4" /> Sign out</button>
          </div>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-6 lg:px-10 py-10">
        <MessagingHealthBanner />
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4" data-testid="admin-stats">
          <Stat icon={<ClipboardList />} label="Total bookings" value={stats.total} tint="#0B3B5C" />
          <Stat icon={<DollarSign />} label="Paid revenue" value={money(stats.revenue)} tint="#D4A94A" />
          <Stat icon={<Timer />} label="Pending / Confirmed" value={stats.pending} tint="#E86A3C" />
          <Stat icon={<PlayCircle />} label="En route" value={stats.active} tint="#059669" />
        </div>

        <WhatsAppRemindersPanel />
        <DriverWhatsAppPanel />

        {/* Deposits panel */}
        <div className="mt-6 rounded-2xl border border-[#D4A94A]/25 bg-gradient-to-r from-[#D4A94A]/8 to-transparent p-5 flex flex-wrap items-center justify-between gap-4" data-testid="admin-deposits-panel">
          <div className="flex items-center gap-4">
            <div className="w-12 h-12 rounded-xl bg-[#D4A94A]/15 flex items-center justify-center text-[#D4A94A]">
              <Lock className="w-5 h-5" />
            </div>
            <div>
              <div className="text-xs uppercase tracking-widest text-[#64748B]">Rental deposits held</div>
              <div className="serif text-2xl text-[#0B3B5C] mt-0.5">
                {money(stats.deposits_held_amount || 0)} <span className="text-sm font-normal text-[#64748B] ml-2">across {stats.deposits_held || 0} rentals</span>
              </div>
              <div className="text-[11px] text-[#64748B] mt-1">
                {stats.deposits_released || 0} released · {stats.deposits_forfeited || 0} forfeited
              </div>
            </div>
          </div>
          <button
            onClick={() => setFilter("deposits_held")}
            className="rounded-full bg-[#0B3B5C] text-white px-5 py-2.5 text-sm font-semibold hover:bg-[#132a4a] active:scale-95"
            data-testid="admin-view-deposits-btn"
          >
            View deposits →
          </button>
        </div>

        {/* Login-method analytics — how customers actually sign in. Helps
            decide whether to keep the Google tab first or promote email. */}
        <AuthMethodsCard data={authMethods} />

        {/* Weekly sales & transactions rollup — same numbers as the
            Monday-morning owner email, on-demand from the dashboard. */}
        <WeeklyReportCard />
        <MonthlyReportCard />
        <CruiseShipsCard />
        <BundlesCard />
        <ReturnReminderCard />
        <QuickbookSettingsCard />

        {/* Pending Zelle proof uploads — guests who sent a Zelle screenshot
            and are waiting for admin to Approve → mark paid or Reject.
            Auto-hides when there are no pending proofs. */}
        <ZelleProofCard />

        {/* Stripe live-mode diagnostic — flags "my live site says sandbox"
            immediately with the current STRIPE_API_KEY prefix + last-session
            prefix and action-specific suggestions. */}
        <StripeLiveCheckCard />

        {/* Payment Recovery / Dunning — bookings whose Stripe payment never
            actually settled on the owner's account (test sandbox leftovers).
            One-click email + SMS to each with a fresh pay link. */}
        <PaymentRecoveryCard />

        {/* Admin "Signed-in devices" — every live admin cookie session with
            per-row Revoke + Trust. Auto-hides when only the current session
            exists AND no trusted devices are configured. */}
        <AdminSessionsCard />

        {/* Sunday-pickup weekend surcharge admin control — flows live to
            the next reschedule-quote without a backend restart. */}
        <WeekendSurchargeCard />

        {/* Group-booking pricing admin control (min pax, discount %,
            deposit %, lead hours) — surfaces on /groups/book immediately. */}
        <GroupPricingCard />

        {/* Live arrivals board — today's Cable Beach check-ins from the
            attendant QR scan flow. Auto-hides on quiet mornings. */}
        <AdminArrivalsCard />

        {/* Cable Beach day · pricing, menu + live/paused toggle. */}
        <CableBeachPackageCard />
        <CableBeachCarouselCard />
        <TeamSmsCard />

        {/* Balance-due panel — every booking with outstanding balance,
            countdown badge, and one-click admin resend (SMS + Email). */}
        <AdminBalanceDuePanel />

        {/* Chat search — grep across every group thread's message body
            to jump to a specific "Baha Mar back entrance" moment. */}
        <AdminChatSearchCard onOpenBooking={(bid) => { window.location.hash = `#booking-${bid}`; }} />

        {/* Reviews Inbox — every un-replied 5★ Google review with an
            AI-drafted thank-you ready to fire. Auto-hides when the
            inbox is empty so it doesn't dominate the dashboard. */}
        <ReviewsInboxCard />

        {/* Refer-a-friend leaderboard — which sharer names have driven
            the most `/refer` conversions this month. Auto-hides when
            there are no conversions to show. */}
        <ReferralLeaderboardCard />

        {/* Post-trip photo-nudge funnel — proves the email nudge is driving
            submissions to fill the "Recent group tours" strip on
            /cruise-groups-nassau with real customer photos. */}
        <PhotoNudgeCard data={nudgeStats} onRecompute={(fresh) => setNudgeStats((prev) => prev ? { ...prev, ...fresh } : fresh)} />

        {/* Taxi add-on attach rate — is the upsell landing? */}
        <TaxiAddonCard data={addonStats} />

        {/* Popular add-ons attach-rate — 30-day breakdown per add-on × route.
            Winners (≥25% attach + ≥4 picks) auto-earn a gold ribbon on
            the public /taxi chip strip via the recommended-decorator. */}
        <AttachRateCard />

        {/* Fleet blackout costs — days blocked by reason for the year */}
        <BlackoutReasonCard data={reasonStats} year={reasonYear} onYearChange={setReasonYear} />

        {/* Fraud-watch: signups plotted by country. Fires alerts the first
            time a brand-new country appears; this card lets the owner see
            the full pattern before an alert even fires. */}
        <SignupCountriesCard />

        {/* Warm-lead engagement — 30-day comparison of chat opens by 3rd+
            visit visitors vs first-timers. Confirms the amber-glow nudge
            is actually converting the intent it's designed to capture. */}
        <WarmLeadCard />

        {/* Driver check-in GPS audit — every QR scan-and-confirm stamps
            a lat/lng on the booking. This card compares those to the
            booked pickup anchor and red-flags check-ins that landed
            >500m away from where the trip was supposed to start. */}
        <PickupAuditCard />

        <GiftCardReportCard />

        <BookingCalendar bookings={bookings} onOpen={setDetailBooking} onMoved={load} />

        <div className="mt-8 bg-white rounded-xl border border-[#E2E8F0] overflow-hidden">
          <div className="p-4 border-b border-[#E2E8F0] flex flex-wrap gap-2 items-center">
            <button onClick={() => { setRepeatFrom(null); setNewBookingOpen(true); }} className="text-xs px-3 py-1.5 rounded-md bg-[#E86A3C] text-white font-semibold inline-flex items-center gap-1 hover:bg-[#d65a2c] transition-colors" data-testid="admin-new-booking-btn">+ Add booking</button>
            <button onClick={() => setPayReqOpen(true)} className="text-xs px-3 py-1.5 rounded-md bg-[#0B3B5C] text-white font-semibold inline-flex items-center gap-1 hover:bg-[#0B192C] transition-colors" data-testid="admin-request-payment-btn">$ Request payment</button>
            {payReqOpen && <PaymentRequestDialog onClose={() => setPayReqOpen(false)} onSent={load} />}
            <ManualRefundButton onDone={load} />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search name, phone, email or booking #"
              className="text-xs px-3 py-1.5 rounded-md border border-[#E2E8F0] w-64 max-w-full focus:outline-none focus:border-[#0B3B5C]"
              data-testid="admin-booking-search"
            />
            {search && <span className="text-xs text-[#64748B]" data-testid="admin-booking-search-count">{filtered.length} match{filtered.length === 1 ? "" : "es"}</span>}
            <span className="w-px h-5 bg-[#E2E8F0] mx-1" />
            <button onClick={() => setFilter("all")} className={`text-xs px-3 py-1.5 rounded-md ${filter === "all" ? "bg-[#0B3B5C] text-white" : "hover:bg-[#F1F5F9]"}`} data-testid="filter-all">All</button>
            <button onClick={() => setFilter("upcoming")} className={`text-xs px-3 py-1.5 rounded-md ${filter === "upcoming" ? "bg-[#059669] text-white" : "hover:bg-[#F1F5F9] text-[#059669]"}`} data-testid="filter-upcoming">Upcoming</button>
            <button onClick={() => setFilter("past")} className={`text-xs px-3 py-1.5 rounded-md ${filter === "past" ? "bg-[#64748B] text-white" : "hover:bg-[#F1F5F9] text-[#64748B]"}`} data-testid="filter-past">Past</button>
            <span className="w-px h-5 bg-[#E2E8F0] mx-1" />
            <button onClick={() => setFilter("deposits_held")} className={`text-xs px-3 py-1.5 rounded-md flex items-center gap-1.5 ${filter === "deposits_held" ? "bg-[#D4A94A] text-white" : "hover:bg-[#F1F5F9] text-[#D4A94A]"}`} data-testid="filter-deposits-held">
              <Lock className="w-3 h-3" /> Deposits held
            </button>
            <button onClick={() => setFilter("deposits")} className={`text-xs px-3 py-1.5 rounded-md flex items-center gap-1.5 ${filter === "deposits" ? "bg-[#0B3B5C] text-white" : "hover:bg-[#F1F5F9]"}`} data-testid="filter-deposits-all">
              All deposits
            </button>
            <span className="w-px h-5 bg-[#E2E8F0] mx-1" />
            {STATUSES.map((s) => (
              <button key={s} onClick={() => setFilter(s)} className={`text-xs px-3 py-1.5 rounded-md ${filter === s ? "bg-[#0B3B5C] text-white" : "hover:bg-[#F1F5F9]"}`} data-testid={`filter-${s}`}>
                {s.replace("_", " ")}
              </button>
            ))}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-[#F8FAFC] text-left text-[11px] uppercase tracking-widest text-[#64748B]">
                <tr>
                  <th className="px-4 py-3">Code</th>
                  <th className="px-4 py-3">Guest</th>
                  <th className="px-4 py-3">Service</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Total</th>
                  <th className="px-4 py-3">Deposit</th>
                  <th className="px-4 py-3">Pay</th>
                  <th className="px-4 py-3">Notify</th>
                  <th className="px-4 py-3">Proof</th>
                  <th className="px-4 py-3">Status</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((b) => {
                  const hasDeposit = (b.deposit_amount || 0) > 0;
                  const dstatus = b.deposit_status || "held";
                  const meta = DEPOSIT_META[dstatus] || DEPOSIT_META.held;
                  return (
                    <tr key={b.id} className="border-t border-[#E2E8F0] hover:bg-[#F8FAFC] align-top" data-testid={`admin-row-${b.id}`}>
                      <td className="px-4 py-3 mono text-[#0B3B5C] font-semibold">
                        <button
                          onClick={() => setDetailBooking(b)}
                          className="hover:text-[#D4A94A] hover:underline transition inline-flex items-center gap-1"
                          data-testid={`admin-booking-open-${b.id}`}
                          title="Open full booking detail · invoice · reopen"
                        >
                          {b.id}
                        </button>
                        {focusedId === b.id && !b.reassigned_to_backup_at && (
                          <button
                            type="button"
                            onClick={() => reassignBackup(b.id)}
                            data-testid={`admin-reassign-backup-${b.id}`}
                            className="mt-2 block w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-gradient-to-r from-[#E86A3C] to-[#d55a30] text-white px-3 py-2 text-[11px] font-black uppercase tracking-widest shadow hover:from-[#d55a30] hover:to-[#c04d24] transition"
                            title="Text the backup driver a fresh dispatch SMS with this booking's guest details"
                          >
                            🚨 Reassign to backup
                          </button>
                        )}
                        {b.reassigned_to_backup_at && (
                          <div className="mt-1 text-[9px] uppercase tracking-widest text-emerald-600 font-black" data-testid={`admin-reassigned-badge-${b.id}`}>
                            ✓ Backup dispatched
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <div className="text-[#0B3B5C] font-medium">{b.customer_name}</div>
                        <div className="text-xs text-[#64748B]">{b.customer_email}</div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="text-[#0B3B5C]">{b.item_name}</div>
                        <div className="text-xs text-[#64748B]">{b.service_type}</div>
                        {b.flight_number && (
                          <button
                            onClick={() => setFlightBooking(b)}
                            className="mt-1 inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded bg-[#0B3B5C]/5 text-[#0B3B5C] hover:bg-[#0B3B5C] hover:text-white"
                            data-testid={`admin-flight-events-btn-${b.id}`}
                            title="Flight events timeline + latest AviationStack snapshot"
                          >
                            ✈ {b.flight_number}
                            {Array.isArray(b.flight_events) && b.flight_events.length > 0 && (
                              <span className="ml-0.5 inline-flex items-center justify-center min-w-[14px] h-[14px] rounded-full bg-[#D4A94A] text-[9px] text-[#0B192C] font-black px-1">
                                {b.flight_events.length}
                              </span>
                            )}
                          </button>
                        )}
                      </td>
                      <td className="px-4 py-3 text-[#64748B]">{new Date(b.booking_date).toLocaleString()}</td>
                      <td className="px-4 py-3 mono text-[#E86A3C] font-semibold">
                        {money(b.total || b.total_price)}
                        {b.guest_confirmed_at && (
                          <span className="block mt-1 text-[10px] font-sans font-bold text-[#059669]" data-testid={`admin-guest-confirmed-${b.id}`} title={`Guest replied YES ${new Date(b.guest_confirmed_at).toLocaleString()}`}>
                            ✓ Guest confirmed
                          </span>
                        )}
                        {b.dispute && (
                          <span className={`block mt-1 text-[10px] font-sans font-bold ${b.dispute.status === "won" ? "text-[#059669]" : "text-[#DC2626]"}`} data-testid={`admin-dispute-${b.id}`} title={`Reason: ${b.dispute.reason} · respond by ${b.dispute.evidence_due}`}>
                            ⚠ Dispute · {b.dispute.status === "won" ? "won" : b.dispute.status === "lost" ? "lost" : `due ${b.dispute.evidence_due}`}
                          </span>
                        )}
                        <div><RescheduleButton booking={b} onDone={load} /></div>
                      </td>
                      <td className="px-4 py-3">
                        {hasDeposit ? (
                          <div data-testid={`admin-deposit-cell-${b.id}`}>
                            <span className={`inline-flex items-center gap-1.5 text-[11px] px-2 py-1 rounded ${meta.bg} ${meta.tone}`} data-testid={`admin-deposit-badge-${b.id}`}>
                              <meta.Icon className="w-3 h-3" />
                              {meta.label} · <span className="mono font-semibold">{money(b.deposit_amount)}</span>
                            </span>
                            {dstatus === "held" && (
                              <div className="mt-2 flex gap-1 flex-wrap">
                                <button
                                  onClick={() => setDepositModal({ booking: b, action: "released" })}
                                  className="text-[10px] font-semibold px-2 py-1 rounded bg-[#059669] text-white hover:bg-[#047857] active:scale-95 flex items-center gap-1"
                                  data-testid={`admin-release-deposit-${b.id}`}
                                >
                                  <ShieldCheck className="w-3 h-3" /> Release
                                </button>
                                <button
                                  onClick={() => setDepositModal({ booking: b, action: "forfeited" })}
                                  className="text-[10px] font-semibold px-2 py-1 rounded bg-[#DC2626] text-white hover:bg-[#B91C1C] active:scale-95 flex items-center gap-1"
                                  data-testid={`admin-forfeit-deposit-${b.id}`}
                                >
                                  <ShieldOff className="w-3 h-3" /> Forfeit
                                </button>
                              </div>
                            )}
                            {dstatus !== "held" && (b.deposit_reason || b.deposit_updated_at) && (
                              <div className="mt-1 text-[10px] text-[#64748B] max-w-[220px]">
                                {b.deposit_updated_at && <div>{new Date(b.deposit_updated_at).toLocaleDateString()}</div>}
                                {b.deposit_refund_provider && (
                                  <div className={b.deposit_refund_status === "succeeded" ? "text-[#059669] font-semibold" : "text-[#DC2626]"} data-testid={`admin-deposit-refund-${b.id}`}>
                                    Refund via {b.deposit_refund_provider}: {b.deposit_refund_status}
                                    {b.deposit_refund_id && <span className="block mono text-[9px] text-[#94a3b8]">{b.deposit_refund_id}</span>}
                                  </div>
                                )}
                                {b.deposit_reason && <div className="italic truncate" title={b.deposit_reason}>"{b.deposit_reason}"</div>}
                              </div>
                            )}
                          </div>
                        ) : (
                          <span className="text-[10px] text-[#94a3b8]">—</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <span className={`text-xs px-2 py-1 rounded ${b.payment_status === "paid" ? "bg-[#D4A94A]/10 text-[#D4A94A]" : ["refunded", "partially_refunded"].includes(b.payment_status) ? "bg-[#7C3AED]/10 text-[#6D28D9]" : "bg-[#E86A3C]/10 text-[#E86A3C]"}`}>{b.payment_method} · {b.payment_status}</span>
                        {!["paid", "refunded", "partially_refunded"].includes(b.payment_status) && !["cancelled", "completed"].includes(b.status) && (
                          <div className="flex flex-wrap gap-1"><ResendPayLinkButton booking={b} onSent={load} /><TextPayLinkButton booking={b} onSent={load} /></div>
                        )}
                        <PayLinkDelivery booking={b} />
                      </td>
                      <td className="px-4 py-3">
                        <NotifyCell booking={b} onRefresh={load} />
                        <button
                          onClick={() => setIncidentalBooking(b)}
                          className="mt-1 inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-1 rounded bg-[#0B3B5C]/8 text-[#0B3B5C] hover:bg-[#0B3B5C] hover:text-white"
                          data-testid={`admin-incidental-btn-${b.id}`}
                          title="Hold card on file (Stripe), send Zelle request, or charge saved card"
                        >
                          <ShieldCheck className="w-3 h-3" />
                          {b.card_hold?.payment_method_id ? `Card ••${b.card_hold.card_last4}` : "Hold card / Zelle"}
                        </button>
                      </td>
                      <td className="px-4 py-3">
                        <select
                          value={b.status}
                          onChange={(e) => changeStatus(b.id, e.target.value)}
                          className="rounded-md border border-[#E2E8F0] px-2 py-1.5 text-xs bg-white"
                          data-testid={`admin-status-select-${b.id}`}
                        >
                          {STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
                        </select>
                        <BookingRowActions
                          booking={b}
                          onEdit={(bk) => { setDetailEdit(true); setDetailBooking(bk); }}
                          onRepeat={(bk) => { setRepeatFrom(bk); setNewBookingOpen(true); }}
                          onChanged={load}
                        />
                        <RefundHistory booking={b} />
                      </td>
                    </tr>
                  );
                })}
                {filtered.length === 0 && (
                  <tr><td colSpan={10} className="text-center py-12 text-[#64748B]">No bookings for this filter yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
        <RecentlyDeletedPanel refreshKey={bookings.length} onRestored={load} />
        {newBookingOpen && (
          <NewBookingDialog initial={repeatFrom} onClose={() => { setNewBookingOpen(false); setRepeatFrom(null); }} onCreated={() => { setNewBookingOpen(false); setRepeatFrom(null); load(); }} />
        )}
      </div>

      {depositModal && (
        <DepositActionModal
          booking={depositModal.booking}
          action={depositModal.action}
          onClose={() => setDepositModal(null)}
          onDone={() => { setDepositModal(null); load(); }}
        />
      )}

      {incidentalBooking && (
        <IncidentalModal
          booking={incidentalBooking}
          onClose={() => setIncidentalBooking(null)}
          onDone={() => { load(); }}
        />
      )}

      {flightBooking && (
        <FlightEventsPanel
          booking={flightBooking}
          onClose={() => setFlightBooking(null)}
        />
      )}

      {detailBooking && (
        <BookingDetailModal
          booking={detailBooking}
          initialEdit={detailEdit}
          onClose={() => { setDetailBooking(null); setDetailEdit(false); }}
          onChanged={() => load()}
          onOpenIncidental={(b) => setIncidentalBooking(b)}
        />
      )}
    </div>
  );
}

function HandoffPhotosCell({ booking }) {
  // Compact thumbnail strip + lightbox for the driver-uploaded handoff
  // photos. Surfaces exactly where an admin needs it for no-show disputes
  // and rental damage claims — the booking row itself.
  const photos = booking.handoff_photos || [];
  const [preview, setPreview] = useState(null);
  const resolveUrl = (u) => (u && u.startsWith("http") ? u : `${BACKEND_URL}${u}`);
  if (photos.length === 0) {
    return (
      <span className="text-[10px] text-[#94a3b8]" data-testid={`handoff-none-${booking.id}`}>
        —
      </span>
    );
  }
  return (
    <>
      <div className="flex items-center gap-1 flex-wrap" data-testid={`handoff-cell-${booking.id}`}>
        {photos.slice(0, 3).map((p, i) => (
          <button
            key={p.url}
            type="button"
            onClick={() => setPreview(p)}
            data-testid={`handoff-thumb-${booking.id}-${i}`}
            className="w-10 h-10 rounded-md overflow-hidden ring-1 ring-[#E2E8F0] hover:ring-[#D4A94A] transition-all active:scale-95"
            title={`Handoff photo — ${new Date(p.uploaded_at).toLocaleString()}`}
          >
            <img src={resolveUrl(p.url)} alt="Handoff proof" className="w-full h-full object-cover" loading="lazy" />
          </button>
        ))}
        {photos.length > 3 && (
          <button
            type="button"
            onClick={() => setPreview(photos[3])}
            data-testid={`handoff-more-${booking.id}`}
            className="w-10 h-10 rounded-md bg-[#F1F5F9] text-[10px] font-bold text-[#0B3B5C] hover:bg-[#E2E8F0] active:scale-95"
          >
            +{photos.length - 3}
          </button>
        )}
      </div>
      {preview && (
        <div
          className="fixed inset-0 z-[110] bg-black/85 backdrop-blur flex items-center justify-center p-4"
          onClick={() => setPreview(null)}
          data-testid={`handoff-preview-${booking.id}`}
        >
          <div className="max-w-2xl w-full" onClick={(e) => e.stopPropagation()}>
            <img src={resolveUrl(preview.url)} alt="Handoff proof" className="w-full rounded-2xl" />
            <div className="mt-3 flex items-center justify-between gap-2 flex-wrap">
              <div className="text-white/70 text-xs">
                <span className="text-white font-semibold">Booking {booking.id}</span>
                <span className="mx-2 text-white/40">·</span>
                {new Date(preview.uploaded_at).toLocaleString()}
                {preview.size_bytes && <span className="ml-2 text-white/40">{Math.round(preview.size_bytes / 1024)} KB</span>}
              </div>
              <div className="flex gap-2">
                {photos.length > 1 && (
                  <div className="flex gap-1">
                    {photos.map((p) => (
                      <button
                        key={p.url}
                        type="button"
                        onClick={() => setPreview(p)}
                        className={`w-2 h-2 rounded-full ${p.url === preview.url ? "bg-[#D4A94A]" : "bg-white/40 hover:bg-white/60"}`}
                        aria-label="Switch photo"
                      />
                    ))}
                  </div>
                )}
                <a
                  href={resolveUrl(preview.url)}
                  download
                  className="rounded-full bg-white/10 border border-white/20 text-white text-xs font-bold px-3 py-2 hover:bg-white/20"
                  data-testid={`handoff-download-${booking.id}`}
                >
                  Download
                </a>
                <button
                  type="button"
                  onClick={async () => {
                    if (!window.confirm("Delete this handoff photo? This cannot be undone.")) return;
                    try {
                      await api.delete(`/driver/${booking.id}/handoff-photo`, { params: { url: preview.url } });
                      // Optimistic remove from local view; a page refresh
                      // will pull the fresh booking with the photo gone.
                      booking.handoff_photos = (booking.handoff_photos || []).filter((p) => p.url !== preview.url);
                      toast.success("Photo deleted");
                      setPreview(null);
                    } catch (e) {
                      toast.error(e?.response?.data?.detail || "Delete failed");
                    }
                  }}
                  data-testid={`handoff-delete-${booking.id}`}
                  className="rounded-full bg-[#DC2626] text-white text-xs font-bold px-3 py-2 hover:bg-[#B91C1C]"
                >
                  Delete
                </button>
                <button
                  type="button"
                  onClick={() => setPreview(null)}
                  className="rounded-full bg-white text-[#0B192C] text-xs font-bold px-3 py-2"
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </>
  );
}


function NotifyCell({ booking, onRefresh }) {
  const [resending, setResending] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const status = booking.notification_status || null;
  const ack = booking.acknowledgment_status || null;
  const notifiedAt = booking.notified_at || booking.acknowledged_at;
  const paid = booking.payment_status === "paid";
  // If confirmation hasn't fired yet, fall back to the acknowledgment report
  // so admins can still see the pre-payment "we got it" email delivery.
  const emailMeta = status?.email || ack?.email;
  const smsMeta = status?.sms || ack?.sms;
  const hasAnyError = (emailMeta?.enabled && !emailMeta?.sent) || (smsMeta?.enabled && !smsMeta?.sent);

  const badge = (channel, meta) => {
    const Icon = channel === "email" ? Mail : MessageSquare;
    const label = channel === "email" ? "Email" : "SMS";
    if (!meta) {
      return (
        <span
          className="inline-flex items-center gap-1 text-[10px] px-2 py-1 rounded bg-[#F1F5F9] text-[#94a3b8]"
          title={`${label} — not sent yet`}
          data-testid={`notify-${channel}-${booking.id}`}
        >
          <Icon className="w-3 h-3" /> {label} —
        </span>
      );
    }
    if (!meta.enabled) {
      return (
        <span
          className="inline-flex items-center gap-1 text-[10px] px-2 py-1 rounded bg-[#F1F5F9] text-[#94a3b8]"
          title={`${label} disabled by admin`}
          data-testid={`notify-${channel}-${booking.id}`}
        >
          <Icon className="w-3 h-3" /> {label} off
        </span>
      );
    }
    if (meta.sent) {
      return (
        <span
          className="inline-flex items-center gap-1 text-[10px] px-2 py-1 rounded bg-[#059669]/10 text-[#059669] font-semibold"
          title={`${label} sent via ${meta.provider}`}
          data-testid={`notify-${channel}-${booking.id}`}
        >
          <Icon className="w-3 h-3" /> {label} ✓
        </span>
      );
    }
    return (
      <span
        className="inline-flex items-center gap-1 text-[10px] px-2 py-1 rounded bg-[#DC2626]/10 text-[#DC2626] font-semibold"
        title={`${label} failed: ${meta.error || "unknown error"}`}
        data-testid={`notify-${channel}-${booking.id}`}
      >
        <Icon className="w-3 h-3" /> {label} ✗
      </span>
    );
  };

  const resendInvoice = async () => {
    setResending(true);
    try {
      const { data } = await api.post(`/admin/bookings/${booking.id}/resend-invoice`);
      const rep = data?.report || {};
      if (rep.email?.sent) toast.success(`Invoice emailed via ${rep.email.provider}`);
      else toast.error(rep.email?.error || "Email send failed");
      if (rep.sms?.sent) toast.success(`Invoice SMS sent via ${rep.sms.provider}`);
      onRefresh();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Resend failed");
    } finally {
      setResending(false);
    }
  };

  const resend = async (force = false) => {
    setResending(true);
    try {
      const { data } = await api.post(`/admin/bookings/${booking.id}/resend-notification`, force ? { force: true } : {});
      const rep = data?.notification_status || {};
      const emailR = rep.email || {};
      const smsR = rep.sms || {};
      const label = force ? "Force-sent" : "Sent";

      // Per-channel toasts so the admin can see which channel worked and which
      // failed, with the provider + error inline for quick debugging.
      const channels = [
        { key: "email", label: "Email", meta: emailR },
        { key: "sms",   label: "SMS",   meta: smsR },
      ];

      let anyDelivered = false;
      channels.forEach(({ key, label: cLabel, meta }) => {
        if (!meta.enabled) {
          // In non-force mode, respect toggle state — quiet skip, but tell the user.
          if (!force) toast.info(`${cLabel} skipped — disabled in Site Config`, { id: `notify-${key}-${booking.id}` });
          return;
        }
        if (meta.sent) {
          anyDelivered = true;
          toast.success(`${cLabel} ${label.toLowerCase()} via ${meta.provider}`, { id: `notify-${key}-${booking.id}` });
        } else {
          toast.error(`${cLabel} failed${meta.error ? ` — ${meta.error}` : ""}`, { id: `notify-${key}-${booking.id}`, duration: 6000 });
        }
      });

      if (!anyDelivered && channels.every((c) => !c.meta.enabled)) {
        toast.warning("Both channels are disabled — turn them on in Site Config or use Force.", { duration: 5000 });
      }
      onRefresh();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Re-send failed");
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="flex flex-col gap-1" data-testid={`notify-cell-${booking.id}`}>
      <div className="flex gap-1 flex-wrap">
        {badge("email", emailMeta)}
        {badge("sms", smsMeta)}
        {(emailMeta || smsMeta) && (
          <button
            onClick={() => setExpanded((v) => !v)}
            className="text-[9px] px-1.5 py-1 rounded bg-[#F1F5F9] text-[#64748B] hover:bg-[#0B3B5C] hover:text-white font-semibold"
            data-testid={`notify-details-toggle-${booking.id}`}
            title="Show provider & error details"
          >
            {expanded ? "Hide" : "Details"}
          </button>
        )}
        {paid && (
          <button
            onClick={resendInvoice}
            disabled={resending}
            className="text-[9px] px-1.5 py-1 rounded bg-[#D4A94A]/15 text-[#0B3B5C] hover:bg-[#D4A94A] hover:text-white font-bold inline-flex items-center gap-1 disabled:opacity-50"
            data-testid={`resend-invoice-${booking.id}`}
            title="Email the branded PDF invoice to the guest"
          >
            <FileText className="w-3 h-3" /> Invoice
          </button>
        )}
      </div>
      {expanded && (
        <div
          className="mt-1 bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2 text-[10px] text-[#0B3B5C] space-y-1"
          data-testid={`notify-details-${booking.id}`}
        >
          {emailMeta && (
            <div>
              <span className="font-bold">Email:</span>{" "}
              <span className="text-[#64748B]">provider={emailMeta.provider || "—"}</span>
              {emailMeta.error && (
                <div className="mt-0.5 text-[#DC2626] break-all">
                  err: {String(emailMeta.error).slice(0, 200)}
                </div>
              )}
            </div>
          )}
          {smsMeta && (
            <div>
              <span className="font-bold">SMS:</span>{" "}
              <span className="text-[#64748B]">provider={smsMeta.provider || "—"}</span>
              {smsMeta.error && (
                <div className="mt-0.5 text-[#DC2626] break-all">
                  err: {String(smsMeta.error).slice(0, 200)}
                </div>
              )}
            </div>
          )}
          {hasAnyError && (
            <div className="pt-1 border-t border-[#E2E8F0] text-[#DC2626] font-semibold">
              ⚠ Check Twilio region / SendGrid keys in Site Config → Tokens.
            </div>
          )}
        </div>
      )}
      {notifiedAt && (
        <div className="text-[9px] text-[#94a3b8]" data-testid={`notify-time-${booking.id}`}>
          {new Date(notifiedAt).toLocaleString()}
        </div>
      )}
      {paid && (
        <div className="flex gap-2 mt-1">
          <button
            onClick={() => resend(false)}
            disabled={resending}
            className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#0B3B5C] hover:text-[#D4A94A] disabled:opacity-60"
            data-testid={`notify-resend-${booking.id}`}
            title="Re-send using current notification preferences"
          >
            <RotateCw className={`w-3 h-3 ${resending ? "animate-spin" : ""}`} /> {resending ? "…" : "Re-send"}
          </button>
          <button
            onClick={() => resend(true)}
            disabled={resending}
            className="inline-flex items-center gap-1 text-[10px] font-semibold text-[#D4A94A] hover:text-[#0B3B5C] disabled:opacity-60"
            data-testid={`notify-force-resend-${booking.id}`}
            title="Force-send email + SMS, bypassing admin notification toggles"
          >
            <Zap className={`w-3 h-3 ${resending ? "animate-pulse" : ""}`} /> Force
          </button>
        </div>
      )}
    </div>
  );
}

async function downloadNotificationsCsv() {
  toast.info("Exporting last 30 days…");
  try {
    // Cookie-based auth: `credentials: 'include'` ships the httpOnly
    // admin_session automatically — no Bearer header needed.
    const res = await fetch(`${BACKEND_URL}/api/admin/notifications/report.csv?days=30`, {
      credentials: "include",
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const cd = res.headers.get("Content-Disposition") || "";
    const nameMatch = cd.match(/filename="([^"]+)"/);
    const filename = nameMatch ? nameMatch[1] : `rox-notifications-${Date.now()}.csv`;
    const a = document.createElement("a");
    a.href = url; a.download = filename;
    document.body.appendChild(a); a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    toast.success("Downloaded — check your Downloads folder");
  } catch (e) {
    toast.error(`Export failed: ${e.message || e}`);
  }
}

function PushToggle() {
  // Web Push (VAPID) subscribe button — one-tap opt-in for phone-native
  // notifications on new bookings + guest photo submissions.
  const [supported] = useState(() => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window);
  const [status, setStatus] = useState("checking"); // 'checking' | 'off' | 'on' | 'denied' | 'unsupported'
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!supported) { setStatus("unsupported"); return; }
    if (Notification.permission === "denied") { setStatus("denied"); return; }
    navigator.serviceWorker.getRegistration("/sw.js").then(async (reg) => {
      if (!reg) return setStatus("off");
      const sub = await reg.pushManager.getSubscription();
      setStatus(sub ? "on" : "off");
    }).catch(() => setStatus("off"));
  }, [supported]);

  const urlBase64ToUint8Array = (base64String) => {
    const pad = "=".repeat((4 - (base64String.length % 4)) % 4);
    const b64 = (base64String + pad).replace(/-/g, "+").replace(/_/g, "/");
    const raw = window.atob(b64);
    const arr = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) arr[i] = raw.charCodeAt(i);
    return arr;
  };

  const enable = async () => {
    setBusy(true);
    try {
      const reg = await navigator.serviceWorker.register("/sw.js");
      await navigator.serviceWorker.ready;
      const perm = await Notification.requestPermission();
      if (perm !== "granted") { setStatus(perm === "denied" ? "denied" : "off"); toast.error("Notifications not granted"); return; }
      const { data } = await api.get("/admin/push/vapid-public-key");
      const sub = (await reg.pushManager.getSubscription()) || await reg.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(data.public_key),
      });
      await api.post("/admin/push/subscribe", { ...sub.toJSON(), user_agent: navigator.userAgent });
      setStatus("on");
      const { data: t } = await api.post("/admin/push/test");
      toast.success(t?.sent ? "Push on — a test notification is on its way" : "Push enabled");
    } catch (e) {
      toast.error(e?.response?.data?.detail || e.message || "Enable failed");
    } finally { setBusy(false); }
  };

  const disable = async () => {
    setBusy(true);
    try {
      const reg = await navigator.serviceWorker.getRegistration("/sw.js");
      const sub = reg && (await reg.pushManager.getSubscription());
      if (sub) {
        await api.post("/admin/push/unsubscribe", { endpoint: sub.endpoint });
        await sub.unsubscribe();
      }
      setStatus("off");
      toast.success("Push notifications disabled");
    } catch (e) {
      toast.error(e?.message || "Disable failed");
    } finally { setBusy(false); }
  };

  const sendTest = async () => {
    try {
      const { data } = await api.post("/admin/push/test");
      toast.success(`Test sent to ${data?.sent ?? 0} device${(data?.sent ?? 0) === 1 ? "" : "s"}`);
    } catch { toast.error("Test send failed"); }
  };

  if (status === "unsupported") {
    const ios = /iphone|ipad|ipod/i.test(navigator.userAgent);
    if (!ios) return null;
    return (
      <button type="button" onClick={() => toast("On iPhone: tap Share → Add to Home Screen, open Rox from the new icon, then tap Enable push.", { duration: 9000 })}
        className="inline-flex items-center gap-1.5 text-[11px] px-2.5 py-1 rounded-full bg-[#0B3B5C]/10 text-[#0B3B5C] font-semibold" data-testid="push-toggle-ios-hint">
        <Bell className="w-3 h-3" /> Push: add to Home Screen
      </button>
    );
  }
  if (status === "denied") {
    return (
      <button type="button" onClick={() => toast("Notifications are blocked for this site. Click the lock/settings icon next to the web address → Notifications → Allow, then reload the page.", { duration: 10000 })}
        className="inline-flex items-center gap-1.5 text-[11px] px-2.5 py-1 rounded-full bg-[#DC2626]/10 text-[#DC2626] font-semibold" title="Enable notifications in your browser site settings" data-testid="push-toggle-denied">
        <BellOff className="w-3 h-3" /> Push blocked · fix
      </button>
    );
  }
  if (status === "on") {
    return (
      <div className="inline-flex items-center gap-1" data-testid="push-toggle-on">
        <button onClick={sendTest} className="text-[11px] rounded-full bg-[#059669]/10 text-[#059669] font-semibold px-2.5 py-1 hover:bg-[#059669]/20 inline-flex items-center gap-1.5" title="Send a test push" data-testid="push-test-btn">
          <Bell className="w-3 h-3" /> Push on
        </button>
        <button onClick={disable} disabled={busy} className="text-[10px] text-[#94a3b8] hover:text-[#DC2626]" title="Disable push" data-testid="push-disable-btn">off</button>
      </div>
    );
  }
  return (
    <button
      onClick={enable}
      disabled={busy || status === "checking"}
      className="inline-flex items-center gap-1.5 text-[11px] rounded-full bg-[#0B3B5C]/10 text-[#0B3B5C] font-semibold px-3 py-1 hover:bg-[#0B3B5C] hover:text-white transition-colors disabled:opacity-60"
      data-testid="push-enable-btn"
      title="Enable push notifications on this device"
    >
      <Bell className="w-3 h-3" /> {busy ? "…" : "Enable push"}
    </button>
  );
}



function MessagingHealthBanner() {
  const [h, setH] = useState(null);
  useEffect(() => {
    api.get("/admin/messaging-health").then((r) => setH(r.data)).catch(() => setH(null));
  }, []);
  const backup = h?.email_backup;
  const backupBroken = backup?.configured && !backup.ok;
  if (!h || (h.sms?.ok && h.email?.ok && !backupBroken)) return null;
  const emailCovered = !h.email?.ok && backup?.ok;
  return (
    <div className="mb-6 rounded-2xl border border-[#DC2626]/30 bg-[#FEF2F2] p-4 text-sm text-[#7F1D1D] space-y-1" data-testid="messaging-health-banner">
      <div className="font-bold">{!h.sms?.ok || (!h.email?.ok && !emailCovered) ? "Guests may not be receiving your messages" : "Message delivery needs attention"}</div>
      {!h.sms?.ok && <div data-testid="messaging-health-sms">Texts: {h.sms?.error}</div>}
      {!h.email?.ok && <div data-testid="messaging-health-email">Email: {h.email?.error}{emailCovered ? " — the SendGrid backup is sending guest emails instead." : ""}</div>}
      {backupBroken && <div data-testid="messaging-health-backup">Backup email: {backup.error}</div>}
      <div className="text-xs text-[#991B1B]/80">Until this is fixed, use “Send by WhatsApp from my phone” or “Copy link” after creating a payment request.</div>
    </div>
  );
}

function DeliverabilityBadge() {
  const [stats, setStats] = useState(null);
  useEffect(() => {
    api.get("/admin/notifications/summary?days=30")
      .then((r) => setStats(r.data))
      .catch(() => setStats(null));
  }, []);
  if (!stats) return null;
  const emailRate = stats.email_sent + stats.email_failed ? stats.email_success_rate : null;
  const smsRate = stats.sms_sent + stats.sms_failed ? stats.sms_success_rate : null;
  const worst = Math.min(emailRate ?? 100, smsRate ?? 100);
  const tint = worst >= 95 ? "text-[#059669] bg-[#059669]/10" : worst >= 80 ? "text-[#D4A94A] bg-[#D4A94A]/10" : "text-[#E86A3C] bg-[#E86A3C]/10";
  return (
    <div
      className={`hidden md:inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-semibold ${tint}`}
      title={`Last 30 days: ${stats.email_sent}/${stats.email_sent + stats.email_failed} email · ${stats.sms_sent}/${stats.sms_sent + stats.sms_failed} SMS`}
      data-testid="deliverability-badge"
    >
      <Activity className="w-3 h-3" />
      <span>{emailRate ?? "—"}{emailRate != null && "%"} email · {smsRate ?? "—"}{smsRate != null && "%"} SMS</span>
    </div>
  );
}


function DepositActionModal({ booking, action, onClose, onDone }) {
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [autoRefund, setAutoRefund] = useState(true);
  const isRelease = action === "released";
  const meta = DEPOSIT_META[action] || DEPOSIT_META.held;
  const canAutoRefund = booking.payment_status === "paid" && (
    booking.paypal_capture_id || ["stripe", "card"].includes((booking.payment_method || "").toLowerCase())
  );

  const submit = async () => {
    if (!isRelease && !reason.trim()) {
      toast.error("A reason is required when forfeiting a deposit.");
      return;
    }
    setSaving(true);
    try {
      const { data } = await api.patch(`/admin/bookings/${booking.id}/deposit`, {
        status: action,
        reason: reason.trim() || null,
        auto_refund: isRelease ? autoRefund : false,
      });
      if (isRelease && autoRefund) {
        const info = data?.refund_info || {};
        if (info.refunded) {
          toast.success(`Deposit released — $${booking.deposit_amount} refunded via ${info.provider} (${info.refund_id || info.status})`);
        } else if (info.error) {
          toast.warning(`Deposit marked released — but auto-refund failed: ${info.error}. Refund manually.`);
        } else {
          toast.success(`Deposit released — $${booking.deposit_amount} recorded (manual refund needed for ${booking.payment_method}).`);
        }
      } else {
        toast.success(isRelease ? `Deposit released — refund $${booking.deposit_amount} to ${booking.customer_name}` : `Deposit forfeited — $${booking.deposit_amount} retained`);
      }
      onDone();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Failed to update deposit");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-[100] p-4" data-testid="deposit-modal">
      <div className="bg-white rounded-2xl w-full max-w-md p-6 shadow-2xl">
        <div className="flex items-start justify-between mb-2">
          <div className="flex items-center gap-3">
            <span className={`w-10 h-10 rounded-xl ${meta.bg} ${meta.tone} flex items-center justify-center`}>
              <meta.Icon className="w-5 h-5" />
            </span>
            <div>
              <div className="serif text-xl text-[#0B3B5C]">{isRelease ? "Release deposit" : "Forfeit deposit"}</div>
              <div className="text-xs text-[#64748B]">Booking <span className="mono">{booking.id}</span> · {booking.item_name}</div>
            </div>
          </div>
          <button onClick={onClose} className="text-[#94a3b8] hover:text-[#0B3B5C]" data-testid="deposit-modal-close"><X className="w-5 h-5" /></button>
        </div>

        <div className="rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] p-3 mt-4 flex items-start gap-2">
          <Info className="w-4 h-4 text-[#0B3B5C] mt-0.5 shrink-0" />
          <div className="text-xs text-[#64748B] leading-relaxed">
            {isRelease ? (
              <>Mark the <span className="mono font-semibold text-[#059669]">${booking.deposit_amount}</span> deposit as refunded to <strong>{booking.customer_name}</strong>. {canAutoRefund ? "Auto-refund will attempt to move the money back to their original payment method." : "This is a manual payment method — record only; issue the refund by hand."}</>
            ) : (
              <>Retain the <span className="mono font-semibold text-[#DC2626]">${booking.deposit_amount}</span> deposit for <strong>{booking.customer_name}</strong> due to damage, late return, or an unpaid balance. A reason is required and stored on the booking.</>
            )}
          </div>
        </div>

        {isRelease && (
          <label className={`mt-4 flex items-start gap-3 rounded-xl border p-3 cursor-pointer transition-colors ${autoRefund ? "border-[#059669]/40 bg-[#059669]/6" : "border-[#E2E8F0] bg-white hover:bg-[#F8FAFC]"} ${!canAutoRefund ? "opacity-60 cursor-not-allowed" : ""}`} data-testid="auto-refund-toggle">
            <input
              type="checkbox"
              checked={autoRefund && canAutoRefund}
              disabled={!canAutoRefund}
              onChange={(e) => setAutoRefund(e.target.checked)}
              className="mt-1 accent-[#059669]"
              data-testid="auto-refund-checkbox"
            />
            <span className="flex-1">
              <span className="block text-sm font-semibold text-[#0B3B5C]">Auto-refund ${booking.deposit_amount} to customer</span>
              <span className="block text-[11px] text-[#64748B] mt-0.5">
                {canAutoRefund
                  ? booking.paypal_capture_id
                    ? "Refund will be issued via PayPal REST API using the original capture."
                    : "Refund will be issued via Stripe using the original payment intent."
                  : `Not available for ${booking.payment_method} — refund manually.`}
              </span>
            </span>
          </label>
        )}

        <label className="block mt-4">
          <span className="text-xs uppercase tracking-widest text-[#64748B] font-semibold">
            Reason {isRelease ? <span className="text-[#94a3b8] normal-case tracking-normal">(optional)</span> : <span className="text-[#DC2626] normal-case tracking-normal">(required)</span>}
          </span>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={3}
            placeholder={isRelease ? "e.g. Returned on time, no damage" : "e.g. Damaged bumper — repair estimate $95"}
            className="mt-1.5 w-full rounded-lg border border-[#E2E8F0] px-3 py-2 text-sm focus:outline-none focus:border-[#D4A94A]"
            data-testid="deposit-reason-input"
          />
        </label>

        <div className="mt-6 flex justify-end gap-2">
          <button onClick={onClose} className="rounded-full border border-[#E2E8F0] px-5 py-2 text-sm hover:border-[#0B3B5C]" data-testid="deposit-cancel-btn">Cancel</button>
          <button
            onClick={submit}
            disabled={saving}
            className={`btn-shine rounded-full px-5 py-2 text-sm font-semibold text-white active:scale-95 disabled:opacity-60 ${isRelease ? "bg-[#059669] hover:bg-[#047857]" : "bg-[#DC2626] hover:bg-[#B91C1C]"}`}
            data-testid="deposit-confirm-btn"
          >
            {saving ? "Processing..." : isRelease ? (autoRefund && canAutoRefund ? "Release & Refund $" + booking.deposit_amount : "Release $" + booking.deposit_amount) : "Forfeit $" + booking.deposit_amount}
          </button>
        </div>
      </div>
    </div>
  );
}

function Stat({ icon, label, value, tint }) {
  return (
    <div className="bg-white rounded-xl border border-[#E2E8F0] p-5 flex gap-4 items-center">
      <div className="w-11 h-11 rounded-md flex items-center justify-center" style={{ background: `${tint}15`, color: tint }}>
        {icon}
      </div>
      <div>
        <div className="text-xs uppercase tracking-widest text-[#64748B]">{label}</div>
        <div className="serif text-2xl text-[#0B3B5C] mt-0.5">{value}</div>
      </div>
    </div>
  );
}

/**
 * AuthMethodsCard — lifetime signup breakdown by provider (Google vs email)
 * plus a 30-day active-login split. Helps the owner decide which auth method
 * actually converts and drives return logins — e.g. "60% of my last-30-day
 * logins came via Google, so keep that tab first."
 */
function AuthMethodsCard({ data }) {
  if (!data) return null;
  const {
    total_users,
    google_users,
    email_users,
    google_only = 0,
    email_only = 0,
    both_users = 0,
    sessions_30d,
    new_signups_30d,
  } = data;
  // Three mutually-exclusive buckets so segments sum to exactly 100%
  const pct = (n) => (total_users > 0 ? Math.round((n / total_users) * 100) : 0);
  const googleOnlyPct = pct(google_only);
  const emailOnlyPct  = pct(email_only);
  const bothPct       = pct(both_users);
  const sessGoogle = sessions_30d?.google || 0;
  const sessEmail = sessions_30d?.email || 0;
  const sessTotal = sessions_30d?.total || 0;
  const sessGooglePct = sessTotal > 0 ? Math.round((sessGoogle / sessTotal) * 100) : 0;
  const sessEmailPct = sessTotal > 0 ? Math.round((sessEmail / sessTotal) * 100) : 0;

  return (
    <div
      className="mt-6 rounded-2xl border border-[#E2E8F0] bg-white p-5"
      data-testid="admin-auth-methods-card"
    >
      <div className="flex items-center justify-between gap-4 mb-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#0B3B5C]/8 flex items-center justify-center text-[#0B3B5C]">
            <Users className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs uppercase tracking-widest text-[#64748B]">Customer sign-ins</div>
            <div className="serif text-xl text-[#0B3B5C] mt-0.5">
              {total_users} {total_users === 1 ? "user" : "users"}
              <span className="text-xs font-normal text-[#64748B] ml-2">
                · {new_signups_30d} new in the last 30 days
              </span>
            </div>
          </div>
        </div>
        <div className="hidden sm:flex text-right text-[11px] text-[#64748B] leading-tight">
          <div>
            Can log in with Google: <span className="font-semibold text-[#0B3B5C]">{google_users}</span>
            <br />
            Can log in with Email: <span className="font-semibold text-[#0B3B5C]">{email_users}</span>
          </div>
        </div>
      </div>

      {/* Lifetime split — 3-segment bar (Google-only / Both / Email-only) */}
      <div className="mb-4">
        <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-bold mb-2">
          Lifetime signup method
        </div>
        <div
          className="flex h-3 rounded-full overflow-hidden bg-[#F1F5F9]"
          data-testid="admin-auth-methods-lifetime-bar"
        >
          {googleOnlyPct > 0 && (
            <div className="bg-gradient-to-r from-[#4285F4] to-[#3B78E7]" style={{ width: `${googleOnlyPct}%` }} title={`Google only: ${google_only}`} />
          )}
          {bothPct > 0 && (
            <div className="bg-gradient-to-r from-[#7c3aed] to-[#5b21b6]" style={{ width: `${bothPct}%` }} title={`Both methods linked: ${both_users}`} />
          )}
          {emailOnlyPct > 0 && (
            <div className="bg-gradient-to-r from-[#D4A94A] to-[#B8912F]" style={{ width: `${emailOnlyPct}%` }} title={`Email only: ${email_only}`} />
          )}
        </div>
        <div className="flex flex-wrap gap-x-6 gap-y-2 mt-3 text-sm">
          <LegendChip testId="admin-auth-lifetime-google"   Icon={Chrome} color="#4285F4" label="Google only" value={google_only} pct={googleOnlyPct} />
          {both_users > 0 && (
            <LegendChip testId="admin-auth-lifetime-both"   Icon={Users}  color="#7c3aed" label="Both linked" value={both_users}   pct={bothPct} />
          )}
          <LegendChip testId="admin-auth-lifetime-email"    Icon={Mail}   color="#D4A94A" label="Email only"  value={email_only}  pct={emailOnlyPct} />
        </div>
      </div>

      {/* Last-30-day active logins — the more useful signal week-to-week */}
      <div className="pt-4 border-t border-[#E2E8F0]">
        <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-bold mb-2">
          Active logins · Last 30 days
        </div>
        {sessTotal === 0 ? (
          <div className="text-sm text-[#64748B]">
            No customer logins recorded in the last 30 days. Fresh sign-ins will appear here as they happen.
          </div>
        ) : (
          <>
            <div className="flex h-3 rounded-full overflow-hidden bg-[#F1F5F9]" data-testid="admin-auth-methods-30d-bar">
              {sessGooglePct > 0 && (
                <div className="bg-gradient-to-r from-[#4285F4] to-[#3B78E7]" style={{ width: `${sessGooglePct}%` }} />
              )}
              {sessEmailPct > 0 && (
                <div className="bg-gradient-to-r from-[#D4A94A] to-[#B8912F]" style={{ width: `${sessEmailPct}%` }} />
              )}
            </div>
            <div className="flex flex-wrap gap-x-6 gap-y-2 mt-3 text-sm">
              <LegendChip testId="admin-auth-30d-google" Icon={Chrome} color="#4285F4" label="Google" value={sessGoogle} pct={sessGooglePct} />
              <LegendChip testId="admin-auth-30d-email"  Icon={Mail}   color="#D4A94A" label="Email"  value={sessEmail}  pct={sessEmailPct} />
              <span className="text-[11px] text-[#94a3b8] ml-auto self-center">
                {sessTotal} total logins
              </span>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

function LegendChip({ testId, Icon, color, label, value, pct }) {
  return (
    <span className="inline-flex items-center gap-2" data-testid={testId}>
      <span className="inline-flex items-center justify-center w-5 h-5 rounded" style={{ background: `${color}18`, color }}>
        <Icon className="w-3 h-3" />
      </span>
      <span className="text-[#0B3B5C] font-semibold">{label}</span>
      <span className="text-[#64748B]">
        {value} <span className="text-[11px] text-[#94a3b8]">· {pct}%</span>
      </span>
    </span>
  );
}

/**
 * PhotoNudgeCard — proves the post-trip "share your photos" email nudge is
 * driving real submissions. Shows lifetime + last-30-day funnel:
 * nudges sent → attributed submissions → conversion %.
 */
function PhotoNudgeCard({ data, onRecompute }) {
  const [recomputing, setRecomputing] = useState(false);
  const [flash, setFlash] = useState(false);
  if (!data) return null;
  const life = data.lifetime || {};
  const r = data.last_30d || {};
  const lifeConv = Number(life.conversion_pct || 0);
  const recentConv = Number(r.conversion_pct || 0);

  const recompute = async () => {
    if (recomputing) return;
    setRecomputing(true);
    try {
      const { data: fresh } = await api.get("/admin/photo-nudge-stats/ab-significance");
      if (fresh && typeof onRecompute === "function") {
        onRecompute({ ab_test: fresh.ab_test, ab_significance: fresh.ab_significance });
      }
      setFlash(true);
      setTimeout(() => setFlash(false), 900);
    } catch {
      // Silent — the panel keeps whatever it had.
    } finally {
      setRecomputing(false);
    }
  };
  return (
    <div className="mt-6 rounded-2xl border border-[#E2E8F0] bg-white p-5" data-testid="admin-photo-nudge-card">
      <div className="flex items-center justify-between gap-4 mb-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#D4A94A]/12 flex items-center justify-center text-[#D4A94A]">
            <Camera className="w-5 h-5" />
          </div>
          <div>
            <div className="text-xs uppercase tracking-widest text-[#64748B]">Photo-share nudge funnel</div>
            <div className="serif text-xl text-[#0B3B5C] mt-0.5">
              {r.attributed_submissions || 0} submissions from nudges
              <span className="text-xs font-normal text-[#64748B] ml-2">· last 30 days</span>
            </div>
          </div>
        </div>
        <div className="hidden sm:block text-right text-[11px] text-[#64748B] leading-tight">
          <div>Lifetime nudges: <span className="font-semibold text-[#0B3B5C]">{life.nudges_sent || 0}</span></div>
          <div>Lifetime conversion: <span className="font-semibold text-[#0B3B5C]">{lifeConv}%</span></div>
        </div>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <NudgeStat testId="nudge-30d-sent"      label="Nudges sent"          value={r.nudges_sent || 0}           tone="#0B3B5C" />
        <NudgeStat testId="nudge-30d-attributed" label="Attributed subs"      value={r.attributed_submissions || 0} tone="#059669" />
        <NudgeStat testId="nudge-30d-total"     label="Total gallery subs"   value={r.total_submissions || 0}     tone="#D4A94A" />
        <NudgeStat testId="nudge-30d-conv"      label="Conversion"           value={`${recentConv}%`}             tone="#E86A3C" Icon={TrendingUp} />
      </div>

      {/* A/B variant breakdown — 24h send vs 3-day send. Tapping any card
          triggers a fresh /admin/photo-nudge-stats/ab-significance recompute
          so the "Ship the winner" hint below updates inline without a
          full page reload. */}
      {Array.isArray(data.ab_test) && data.ab_test.length > 0 && (
        <div className="mt-4 pt-4 border-t border-[#E2E8F0]" data-testid="nudge-ab-block">
          <div className="flex items-center justify-between mb-3">
            <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-bold">
              A/B send-window test · last 30 days
            </div>
            <button
              type="button"
              onClick={recompute}
              disabled={recomputing}
              data-testid="nudge-ab-recompute"
              className="text-[10px] uppercase tracking-widest inline-flex items-center gap-1 rounded-full px-2 py-1 border border-[#E2E8F0] text-[#0B3B5C] hover:bg-[#F1F5F9] active:scale-95 disabled:opacity-60"
              title="Recompute variant conversion + significance from the latest data"
            >
              <RotateCw className={`w-3 h-3 ${recomputing ? "animate-spin" : ""}`} />
              {recomputing ? "Recomputing…" : "Recompute"}
            </button>
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            {data.ab_test.map((v) => {
              const isWinning = data.ab_test.length === 2
                && v.conversion_pct === Math.max(...data.ab_test.map((x) => x.conversion_pct))
                && v.conversion_pct > 0
                && data.ab_test[0].conversion_pct !== data.ab_test[1].conversion_pct;
              return (
                <button
                  key={v.variant}
                  type="button"
                  onClick={recompute}
                  disabled={recomputing}
                  data-testid={`nudge-ab-variant-${v.variant}`}
                  className={`text-left rounded-xl border p-3 transition-all cursor-pointer hover:shadow-sm active:scale-[.99] ${isWinning ? "border-[#059669] bg-[#059669]/6 hover:bg-[#059669]/10" : "border-[#E2E8F0] bg-[#FAF9F6] hover:border-[#D4A94A]"} ${flash ? "ring-2 ring-[#D4A94A]" : ""}`}
                  title="Tap to recompute significance from the latest data"
                >
                  <div className="flex items-center justify-between">
                    <div className="text-xs font-bold text-[#0B3B5C]">
                      Variant {v.variant}
                      <span className="ml-1 text-[10px] font-normal text-[#64748B]">· {v.label}</span>
                    </div>
                    {isWinning && (
                      <span className="text-[9px] font-black uppercase tracking-widest rounded-full bg-[#059669] text-white px-2 py-0.5" data-testid={`nudge-ab-winner-${v.variant}`}>
                        Winning
                      </span>
                    )}
                  </div>
                  <div className="mt-2 flex items-baseline gap-3">
                    <span className="mono text-2xl font-black text-[#0B3B5C]">{v.conversion_pct}%</span>
                    <span className="text-[11px] text-[#64748B]">
                      {v.attributed_submissions} / {v.nudges_sent} nudges
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          {/* Statistical-significance hint — tells the owner exactly when it's
              safe to call a winner instead of "keep waiting" ambiguity. */}
          {data.ab_significance && (
            <div
              data-testid="nudge-ab-significance"
              className={`mt-3 rounded-xl px-3 py-2.5 text-xs leading-snug flex items-start gap-2 ${
                data.ab_significance.is_significant
                  ? "bg-[#059669]/10 border border-[#059669]/30 text-[#065f46]"
                  : "bg-[#F1F5F9] border border-[#E2E8F0] text-[#64748B]"
              }`}
            >
              {data.ab_significance.is_significant
                ? <ShieldCheck className="w-4 h-4 mt-[1px] text-[#059669] shrink-0" />
                : <Info className="w-4 h-4 mt-[1px] text-[#94a3b8] shrink-0" />}
              <div>
                <div className={data.ab_significance.is_significant ? "font-bold" : "font-semibold text-[#0B3B5C]"}>
                  {data.ab_significance.is_significant ? "Declare a winner" : "Not yet significant"}
                </div>
                <div className="mt-0.5">{data.ab_significance.message}</div>
              </div>
            </div>
          )}
        </div>
      )}

      <div className="mt-4 text-[11px] text-[#64748B] leading-relaxed">
        Attribution: a gallery submission counts as "from a nudge" when the submitter's email matches a booking that received a photo-nudge email in the previous 7 days.
      </div>
    </div>
  );
}

function NudgeStat({ testId, label, value, tone, Icon }) {
  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-[#FAF9F6] p-3" data-testid={testId}>
      <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-bold flex items-center gap-1">
        {Icon && <Icon className="w-3 h-3" />} {label}
      </div>
      <div className="mono text-2xl mt-1 font-black" style={{ color: tone }}>{value}</div>
    </div>
  );
}


// Taxi add-on attach rate + revenue chart. Reads from
// GET /admin/analytics/taxi-addon (last 30d). Renders a compact card with:
//  · Attach-rate + revenue KPIs
//  · 30-day sparkline (add-on revenue per day)
//  · Top 5 tours ranked by add-on revenue
function TaxiAddonCard({ data }) {
  if (!data) return null;
  const attach = Number(data.attach_rate || 0);
  const totalTours = Number(data.total_tour_bookings || 0);
  const addonBookings = Number(data.addon_bookings || 0);
  const revenue = Number(data.addon_revenue || 0);
  const daily = Array.isArray(data.daily) ? data.daily : [];
  const byTour = Array.isArray(data.by_tour) ? data.by_tour : [];
  const empty = totalTours === 0;
  return (
    <div
      className="mt-6 rounded-2xl border border-[#D4A94A]/25 bg-white p-5 lg:p-6"
      data-testid="admin-taxi-addon-card"
    >
      <div className="flex items-center gap-3 mb-4">
        <div className="w-10 h-10 rounded-xl bg-[#D4A94A]/15 flex items-center justify-center text-[#D4A94A]">
          <Car className="w-5 h-5" />
        </div>
        <div className="flex-1">
          <div className="serif text-lg text-[#0B3B5C] leading-tight">Taxi add-on performance</div>
          <div className="text-[11px] text-[#64748B] mt-0.5">
            Attach rate + revenue for the optional round-trip taxi upsell · last {data.window_days || 30} days · confirmed tour bookings
          </div>
        </div>
      </div>

      {empty ? (
        <div
          className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] px-4 py-6 text-center text-sm text-[#64748B]"
          data-testid="admin-taxi-addon-empty"
        >
          No paid tour bookings yet in this window — the chart will populate as bookings come in.
        </div>
      ) : (
        <div className="grid lg:grid-cols-5 gap-5">
          <div className="lg:col-span-2 space-y-3">
            <AddonStat testId="addon-attach-rate" label="Attach rate" value={`${attach}%`} sub={`${addonBookings} of ${totalTours} tours`} tone="#D4A94A" />
            <AddonStat testId="addon-revenue" label="Add-on revenue" value={money(revenue)} sub={addonBookings > 0 ? `${money(revenue / addonBookings)} avg` : "—"} tone="#059669" />
          </div>
          <div className="lg:col-span-3">
            <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-semibold mb-2">Add-on revenue · daily</div>
            <div className="h-32" data-testid="admin-taxi-addon-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={daily} margin={{ top: 4, right: 4, left: -20, bottom: 0 }}>
                  <XAxis dataKey="date" tick={{ fontSize: 9, fill: "#94a3b8" }} tickFormatter={(d) => d.slice(5)} interval="preserveStartEnd" />
                  <YAxis tick={{ fontSize: 9, fill: "#94a3b8" }} width={40} />
                  <Tooltip
                    contentStyle={{ background: "#0B3B5C", border: "none", borderRadius: 8, color: "#fff", fontSize: 11 }}
                    labelStyle={{ color: "#D4A94A" }}
                    formatter={(v, k) => k === "revenue" ? [`$${Number(v).toFixed(2)}`, "Revenue"] : [v, k === "addons" ? "Add-ons" : "Tours"]}
                  />
                  <Bar dataKey="revenue" fill="#D4A94A" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {byTour.length > 0 && (
        <div className="mt-5 pt-4 border-t border-[#F1F5F9]" data-testid="admin-taxi-addon-by-tour">
          <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-semibold mb-2">Top tours by add-on revenue</div>
          <div className="space-y-1.5">
            {byTour.map((t) => (
              <div key={t.name} className="flex items-center gap-3 text-xs" data-testid={`admin-taxi-addon-tour-${t.name}`}>
                <div className="flex-1 min-w-0 truncate text-[#0B3B5C] font-semibold">{t.name}</div>
                <div className="w-16 text-right text-[#64748B] mono">{t.attach_rate}%</div>
                <div className="w-14 text-right text-[#94a3b8]">{t.addons}/{t.tours}</div>
                <div className="w-20 text-right mono font-semibold text-[#D4A94A]">{money(t.revenue)}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {data.ab && (
        <div className="mt-5 pt-4 border-t border-[#F1F5F9]" data-testid="admin-taxi-addon-ab">
          <div className="flex items-center justify-between mb-3">
            <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-semibold">A/B label test</div>
            {data.ab.winner ? (
              <span
                className="inline-flex items-center gap-1 rounded-full bg-[#059669] text-white text-[10px] font-black uppercase tracking-widest px-2.5 py-0.5"
                data-testid="admin-taxi-addon-ab-winner"
              >
                Winner · Variant {data.ab.winner}
              </span>
            ) : (
              <span
                className="text-[10px] text-[#94a3b8]"
                data-testid="admin-taxi-addon-ab-pending"
              >
                {data.ab.min_impressions_needed > 0
                  ? `Need ${data.ab.min_impressions_needed} more on the weaker arm before calling it`
                  : "Tied — keep watching"}
              </span>
            )}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <AbVariantTile v="A" row={data.ab.A} winner={data.ab.winner === "A"} testId="admin-taxi-addon-ab-a" />
            <AbVariantTile v="B" row={data.ab.B} winner={data.ab.winner === "B"} testId="admin-taxi-addon-ab-b" />
          </div>
        </div>
      )}
    </div>
  );
}

function AbVariantTile({ v, row, winner, testId }) {
  const tint = winner ? "#059669" : "#0B3B5C";
  return (
    <div
      className={`rounded-xl border p-3 ${winner ? "border-[#059669]/40 bg-[#059669]/5" : "border-[#F1F5F9] bg-white"}`}
      data-testid={testId}
    >
      <div className="flex items-center justify-between">
        <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-black">Variant {v}</div>
        {winner && <span className="text-[9px] font-black uppercase tracking-widest text-[#059669]">Leading</span>}
      </div>
      <div className="serif text-2xl mt-0.5" style={{ color: tint }} data-testid={`${testId}-rate`}>
        {(row?.attach_rate ?? 0).toFixed(1)}%
      </div>
      <div className="text-[11px] text-[#64748B] mt-0.5">
        <span data-testid={`${testId}-addons`}>{row?.addons ?? 0}</span> of <span data-testid={`${testId}-impressions`}>{row?.impressions ?? 0}</span> · <span className="mono font-semibold text-[#D4A94A]" data-testid={`${testId}-revenue`}>{money(row?.revenue ?? 0)}</span>
      </div>
    </div>
  );
}

function AddonStat({ testId, label, value, sub, tone }) {
  return (
    <div className="rounded-xl border border-[#F1F5F9] bg-[#FBF7EF]/40 p-3" data-testid={testId}>
      <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-semibold">{label}</div>
      <div className="serif text-2xl mt-0.5" style={{ color: tone }}>{value}</div>
      <div className="text-[11px] text-[#64748B] mt-0.5">{sub}</div>
    </div>
  );
}



// Fleet blackout cost by reason. Reads GET /admin/analytics/blackout-reasons
// (current year). Renders a compact card with:
//   · Totals: days blocked + vehicles affected + top reason
//   · Bar chart: days per reason (color-coded, single glance answer)
//   · Ranked table showing top vehicle per reason bucket
function BlackoutReasonCard({ data, year, onYearChange }) {
  if (!data) return null;
  const rows = Array.isArray(data.rows) ? data.rows : [];
  const empty = rows.length === 0;
  const totalDays = Number(data.total_days_blocked || 0);
  const totalRevLost = Number(data.total_revenue_lost || 0);
  const topReason = rows.find((r) => r.reason !== "(no reason)") || rows[0];
  const availableYears = Array.isArray(data.available_years) && data.available_years.length
    ? data.available_years
    : [year];
  const paletteFor = (label) => {
    if (label === "(no reason)") return "#94a3b8";
    const palette = ["#B91C1C", "#D4A94A", "#0B3B5C", "#E86A3C", "#059669", "#7c3aed", "#0891b2", "#c026d3"];
    return palette[Math.abs([...label].reduce((a, c) => a + c.charCodeAt(0), 0)) % palette.length];
  };

  // Build a matrix CSV so accountants can paste into Excel for insurance
  // claims + quarterly reviews. Columns: Reason, {year1} days, {year1} $,
  // {year2} days, {year2} $, …, Total days, Total $. Values are quoted +
  // commas escaped so a reason like "Sold, retired" doesn't break the row.
  const exportCsv = () => {
    const trendYears = rows[0]?.trend?.map((t) => t.year) ?? [];
    const esc = (v) => {
      const s = String(v ?? "");
      return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    const header = ["Reason", ...trendYears.flatMap((y) => [`${y} days`, `${y} $`]), "Total days", "Total $"];
    const csvRows = rows.map((r) => {
      const cells = [r.reason];
      let totalDays = 0;
      let totalRev = 0;
      (r.trend || []).forEach((t) => {
        cells.push(t.days, t.revenue_lost.toFixed(2));
        totalDays += t.days;
        totalRev += t.revenue_lost;
      });
      cells.push(totalDays, totalRev.toFixed(2));
      return cells.map(esc).join(",");
    });
    const totalsRow = ["TOTAL"];
    let grandDays = 0;
    let grandRev = 0;
    trendYears.forEach((y) => {
      let d = 0;
      let rv = 0;
      rows.forEach((r) => {
        const slot = (r.trend || []).find((t) => t.year === y);
        if (slot) { d += slot.days; rv += slot.revenue_lost; }
      });
      totalsRow.push(d, rv.toFixed(2));
      grandDays += d;
      grandRev += rv;
    });
    totalsRow.push(grandDays, grandRev.toFixed(2));
    const csv = [header, ...csvRows, totalsRow.map(esc)].map((row) => Array.isArray(row) ? row.map(esc).join(",") : row).join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `downtime-cost-by-reason_${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    toast.success(`Exported ${rows.length} reason${rows.length === 1 ? "" : "s"} × ${trendYears.length} year${trendYears.length === 1 ? "" : "s"}`);
  };

  return (
    <div
      className="mt-6 rounded-2xl border border-[#B91C1C]/15 bg-white p-5 lg:p-6"
      data-testid="admin-blackout-reason-card"
    >
      <div className="flex items-center gap-3 mb-4">
        <div className="w-10 h-10 rounded-xl bg-[#B91C1C]/10 flex items-center justify-center text-[#B91C1C]">
          <Camera className="w-5 h-5 rotate-45" />
        </div>
        <div className="flex-1">
          <div className="serif text-lg text-[#0B3B5C] leading-tight">Downtime cost by reason</div>
          <div className="text-[11px] text-[#64748B] mt-0.5">
            Revenue lost while each vehicle is off the road · {data.total_vehicles || 0} vehicle{(data.total_vehicles || 0) === 1 ? "" : "s"} · daily rate × blocked days
          </div>
        </div>
        <button
          type="button"
          onClick={exportCsv}
          disabled={empty}
          data-testid="admin-blackout-csv-export"
          className="inline-flex items-center gap-1 rounded-lg border border-[#0B3B5C] text-[#0B3B5C] hover:bg-[#0B3B5C] hover:text-white text-xs font-semibold px-3 py-1.5 transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
          title="Download reason × year × dollars matrix as CSV"
        >
          <Download className="w-3 h-3" /> CSV
        </button>
        <button
          type="button"
          onClick={async () => {
            if (empty) return;
            toast.success("Building branded PDF…");
            try {
              // Fetch with cookie auth, then open the PDF blob in a new
              // tab. Avoids leaking the admin JWT in the URL (the old
              // `?token=...` approach) and works with the httpOnly cookie.
              const res = await fetch(`${BACKEND_URL}/api/admin/analytics/blackout-reasons/pdf?year=${year}`, {
                credentials: "include",
              });
              if (!res.ok) throw new Error(`HTTP ${res.status}`);
              const blob = await res.blob();
              const url = URL.createObjectURL(blob);
              window.open(url, "_blank", "noopener");
              setTimeout(() => URL.revokeObjectURL(url), 60000);
            } catch (err) {
              toast.error(`PDF export failed: ${err.message || err}`);
            }
          }}
          disabled={empty}
          data-testid="admin-blackout-pdf-export"
          className={`inline-flex items-center gap-1 rounded-lg border border-[#B91C1C] text-[#B91C1C] hover:bg-[#B91C1C] hover:text-white text-xs font-semibold px-3 py-1.5 transition-colors ${empty ? "opacity-40 cursor-not-allowed" : ""}`}
          title="Print an insurance-ready branded PDF of this matrix"
        >
          <Download className="w-3 h-3" /> PDF
        </button>
        <select
          value={year}
          onChange={(e) => onYearChange && onYearChange(Number(e.target.value))}
          data-testid="admin-blackout-year-select"
          className="rounded-lg border border-[#E2E8F0] bg-white text-[#0B3B5C] font-semibold text-sm px-3 py-1.5 focus:border-[#D4A94A] focus:outline-none cursor-pointer hover:border-[#D4A94A] transition-colors"
          title="Flip through prior years"
        >
          {availableYears.map((y) => (
            <option key={y} value={y}>{y}</option>
          ))}
        </select>
      </div>

      {empty ? (
        <div
          className="rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] px-4 py-6 text-center text-sm text-[#64748B]"
          data-testid="admin-blackout-reason-empty"
        >
          No blackout dates on any rental for {data.year} yet — this chart populates as maintenance / hurricane / detail days are added.
        </div>
      ) : (
        <div className="grid lg:grid-cols-5 gap-5">
          <div className="lg:col-span-2 space-y-3">
            <div className="rounded-xl border border-[#F1F5F9] bg-[#FBF7EF]/40 p-3">
              <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-semibold">Revenue lost · {data.year}</div>
              <div className="flex items-baseline gap-2 flex-wrap mt-0.5">
                <div className="serif text-2xl text-[#B91C1C]" data-testid="admin-blackout-total-revenue">{money(totalRevLost)}</div>
                {data.yoy_delta_pct !== null && data.yoy_delta_pct !== undefined && (
                  (() => {
                    const delta = Number(data.yoy_delta_pct);
                    // Downtime dollars going DOWN is good news (green ↓);
                    // going UP is bad news (red ↑). Neutral = zero change.
                    const improving = delta < 0;
                    const flat = delta === 0;
                    const arrow = flat ? "→" : improving ? "↓" : "↑";
                    const tone = flat ? "text-[#94a3b8]" : improving ? "text-[#059669]" : "text-[#B91C1C]";
                    const bg = flat ? "bg-[#F1F5F9]" : improving ? "bg-[#D1FAE5]" : "bg-[#FEE2E2]";
                    return (
                      <span
                        className={`inline-flex items-center gap-1 rounded-full ${bg} ${tone} text-[10px] font-black uppercase tracking-widest px-2 py-0.5`}
                        data-testid="admin-blackout-yoy-delta"
                        title={`Previous year (${data.prev_year}): ${money(data.prev_year_revenue_lost || 0)} · ${data.prev_year_days_blocked || 0} days`}
                      >
                        {arrow} {Math.abs(delta).toFixed(1)}% vs {data.prev_year}
                      </span>
                    );
                  })()
                )}
              </div>
              <div className="text-[11px] text-[#64748B] mt-0.5">across {totalDays} blocked day{totalDays === 1 ? "" : "s"}</div>
            </div>
            {topReason && (
              <div className="rounded-xl border border-[#F1F5F9] bg-white p-3" data-testid="admin-blackout-top-reason">
                <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-semibold">Biggest bucket</div>
                <div className="serif text-lg mt-0.5 text-[#0B3B5C] truncate">{topReason.reason}</div>
                <div className="text-[11px] text-[#64748B] mt-0.5">
                  <span className="text-[#B91C1C] font-semibold mono">{money(topReason.revenue_lost)}</span> · {topReason.days} day{topReason.days === 1 ? "" : "s"} · {topReason.vehicles} vehicle{topReason.vehicles === 1 ? "" : "s"}
                </div>
              </div>
            )}
          </div>
          <div className="lg:col-span-3">
            <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-semibold mb-2">Revenue lost per reason</div>
            <div className="h-40" data-testid="admin-blackout-reason-chart">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={rows} margin={{ top: 4, right: 4, left: -10, bottom: 40 }}>
                  <XAxis dataKey="reason" tick={{ fontSize: 9, fill: "#94a3b8" }} interval={0} angle={-25} textAnchor="end" height={60} />
                  <YAxis tick={{ fontSize: 9, fill: "#94a3b8" }} width={55} tickFormatter={(v) => `$${v >= 1000 ? `${(v / 1000).toFixed(1)}k` : v}`} />
                  <Tooltip
                    contentStyle={{ background: "#0B3B5C", border: "none", borderRadius: 8, color: "#fff", fontSize: 11 }}
                    labelStyle={{ color: "#D4A94A" }}
                    formatter={(v) => [`$${Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`, "Revenue lost"]}
                  />
                  <Bar dataKey="revenue_lost" radius={[3, 3, 0, 0]}>
                    {rows.map((r) => (
                      <Cell key={r.reason} fill={paletteFor(r.reason)} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {rows.length > 0 && (
        <div className="mt-5 pt-4 border-t border-[#F1F5F9]" data-testid="admin-blackout-reason-table">
          <div className="text-[10px] uppercase tracking-widest text-[#94a3b8] font-semibold mb-2">Breakdown · ranked by dollars lost</div>
          <div className="space-y-1.5">
            {rows.map((r) => (
              <div key={r.reason} className="flex items-center gap-3 text-xs" data-testid={`admin-blackout-row-${r.reason}`}>
                <div className="w-2 h-2 rounded-full flex-shrink-0" style={{ background: paletteFor(r.reason) }} />
                <div className="flex-1 min-w-0 truncate text-[#0B3B5C] font-semibold">{r.reason}</div>
                <ReasonTrendSpark trend={r.trend} colour={paletteFor(r.reason)} testId={`admin-blackout-trend-${r.reason}`} />
                <div className="w-14 text-right text-[#64748B]">{r.days}d</div>
                <div className="w-14 text-right text-[#64748B]">{r.vehicles} veh</div>
                <div className="w-40 text-right text-[#94a3b8] truncate hidden sm:block" title={`${r.top_vehicle?.name || ""} · ${money(r.top_vehicle?.revenue_lost || 0)}`}>
                  {r.top_vehicle?.name} · <span className="mono">{money(r.top_vehicle?.revenue_lost || 0)}</span>
                </div>
                <div className="w-24 text-right mono font-bold text-[#B91C1C]">{money(r.revenue_lost || 0)}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}



// Compact inline sparkline for a single reason's day-count across every
// year in the fleet's blackout history. Uses the same brand colour as the
// row dot so admins can eyeball which buckets are creeping up. Hovering
// shows the year + days for each vertex.
function ReasonTrendSpark({ trend, colour, testId }) {
  if (!Array.isArray(trend) || trend.length < 2) {
    return <div className="w-24 h-6 flex-shrink-0 hidden md:block" data-testid={testId} />;
  }
  // Determine the direction so the tooltip title reads plainly.
  const first = trend[0].days;
  const last = trend[trend.length - 1].days;
  const dir = last > first ? "↑" : last < first ? "↓" : "→";
  const title = trend.map((t) => `${t.year}: ${t.days}d`).join(" · ") + `  (${dir})`;
  return (
    <div
      className="w-24 h-6 flex-shrink-0 hidden md:block"
      data-testid={testId}
      title={title}
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={trend} margin={{ top: 2, right: 2, left: 2, bottom: 2 }}>
          <Line
            type="monotone"
            dataKey="days"
            stroke={colour}
            strokeWidth={1.75}
            dot={{ r: 1.5, fill: colour, strokeWidth: 0 }}
            activeDot={{ r: 3 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

