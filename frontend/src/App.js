import "@/App.css";
import { BrowserRouter, Routes, Route, useLocation, useParams, Navigate } from "react-router-dom";
import { Toaster } from "sonner";
import { lazy, Suspense, useEffect } from "react";

import Layout from "./components/Layout";
import { LOCALE_ROUTES } from "./lib/seoLocales";
import AppErrorBoundary from "./components/AppErrorBoundary";
// Home is the LCP page — keep it in the main bundle so first paint is fast.
import Home from "./pages/Home";
const BoardingPass = lazy(() => import("./pages/BoardingPass"));
const RateTrip = lazy(() => import("./pages/RateTrip"));
// Every other route is lazy-loaded — cuts the initial JS payload by ~60%
// on the main entry chunk and defers heavy admin/booking pages until the
// user actually navigates to them.
const Taxi = lazy(() => import("./pages/Taxi"));
const Tours = lazy(() => import("./pages/Tours"));
const CarRental = lazy(() => import("./pages/CarRental"));
const Track = lazy(() => import("./pages/Track"));
const DriverShare = lazy(() => import("./pages/DriverShare"));
const DriverJobs = lazy(() => import("./pages/DriverJobs"));
const DriverManifest = lazy(() => import("./pages/DriverManifest"));
const DriverHelp = lazy(() => import("./pages/DriverHelp"));
const DriverScan = lazy(() => import("./pages/DriverScan"));
const AttendantScan = lazy(() => import("./pages/AttendantScan"));
const Contact = lazy(() => import("./pages/Contact"));
const About = lazy(() => import("./pages/About"));
const RefundPolicy = lazy(() => import("./pages/RefundPolicy"));
const Groups = lazy(() => import("./pages/Groups"));
const LocalLanding = lazy(() => import("./pages/LocalLanding"));
const GroupsBook = lazy(() => import("./pages/GroupsBook"));
const ResumeCheckout = lazy(() => import("./pages/ResumeCheckout"));
const WeddingBuilder = lazy(() => import("./pages/WeddingBuilder"));
const Gallery = lazy(() => import("./pages/Gallery"));
const Wall = lazy(() => import("./pages/Wall"));
const Ardastra = lazy(() => import("./pages/attractions/Ardastra"));
const Atlantis = lazy(() => import("./pages/attractions/Atlantis"));
const BlueLagoon = lazy(() => import("./pages/attractions/BlueLagoon"));
const BahaMar = lazy(() => import("./pages/attractions/BahaMar"));
const ComingSoon = lazy(() => import("./pages/ComingSoon"));
const Pay = lazy(() => import("./pages/Pay"));
const PaymentSuccess = lazy(() => import("./pages/PaymentReturn").then((m) => ({ default: m.PaymentSuccess })));
const PaymentCancel = lazy(() => import("./pages/PaymentReturn").then((m) => ({ default: m.PaymentCancel })));
const CardHoldSuccess = lazy(() => import("./pages/CardHoldReturn").then((m) => ({ default: m.CardHoldSuccess })));
const CardHoldCancel = lazy(() => import("./pages/CardHoldReturn").then((m) => ({ default: m.CardHoldCancel })));
const AdminLogin = lazy(() => import("./pages/AdminLogin"));
const AdminDashboard = lazy(() => import("./pages/AdminDashboard"));
const AdminManage = lazy(() => import("./pages/AdminManage"));
const AdminGroups = lazy(() => import("./pages/AdminGroups"));
const AdminQuotes = lazy(() => import("./pages/AdminQuotes"));
const MyBookings = lazy(() => import("./pages/MyBookings"));
const TripPlanner = lazy(() => import("./pages/TripPlanner"));
const Login = lazy(() => import("./pages/Login"));
const Signup = lazy(() => import("./pages/Signup"));
const ResetPassword = lazy(() => import("./pages/ResetPassword"));
const AuthCallback = lazy(() => import("./pages/AuthCallback"));
const PrintReceipt = lazy(() => import("./pages/PrintReceipt"));
const GiftCards = lazy(() => import("./pages/GiftCards"));
const QuoteStart = lazy(() => import("./pages/QuoteStart"));
const QuoteView = lazy(() => import("./pages/QuoteView"));
const UploadLicense = lazy(() => import("./pages/UploadLicense"));
const TravelToNassau = lazy(() => import("./pages/TravelToNassau"));
const GuidesHub = lazy(() => import("./pages/GuidesHub"));
const GuidePage = lazy(() => import("./pages/GuidePage"));
const CruiseGroupsNassau = lazy(() => import("./pages/CruiseGroupsNassau"));
const DriverSpotlight = lazy(() => import("./pages/DriverSpotlight"));
const NassauWithReagan = lazy(() => import("./pages/NassauWithReagan"));
const ReferFriend = lazy(() => import("./pages/ReferFriend"));
const TipTopUp = lazy(() => import("./pages/TipTopUp"));
const CasinoWait = lazy(() => import("./pages/CasinoWait"));
const TipLookup = lazy(() => import("./pages/TipLookup"));
const MyBookingLookup = lazy(() => import("./pages/MyBookingLookup"));
const GuestChat = lazy(() => import("./pages/GuestChat"));
const CableBeachDay = lazy(() => import("./pages/CableBeachDay"));
const CruiseSchedule = lazy(() => import("./pages/CruiseSchedule"));
const GiftSchedule = lazy(() => import("./pages/GiftSchedule"));
import { AuthProvider } from "./lib/auth";

import { useVisitorBeacon } from "./hooks/useVisitorBeacon";
import SummerBanner from "./components/SummerBanner";
import FacebookPixel from "./components/FacebookPixel";
import SeoVerification from "./components/SeoVerification";

function RouteSkeleton() {
  // Minimal skeleton shown while a lazy chunk is resolving. Deliberately
  // brand-neutral so it feels like part of the page rather than a spinner.
  return (
    <div style={{ minHeight: "60vh", display: "flex", alignItems: "center", justifyContent: "center", color: "#94a3b8", fontFamily: "Georgia,serif" }} data-testid="route-skeleton">
      <span style={{ letterSpacing: "0.32em", textTransform: "uppercase", fontSize: "11px" }}>Loading…</span>
    </div>
  );
}

function ScrollToTop() {
  const { pathname, hash } = useLocation();
  useEffect(() => { if (!hash) window.scrollTo(0, 0); }, [pathname, hash]);
  return null;
}

// Block right-click save and drag-out on every image.
function ImageGuard() {
  useEffect(() => {
    const block = (e) => {
      const t = e.target;
      if (t?.tagName !== "IMG") return;
      // QR codes / boarding passes must stay saveable for the guest's wallet.
      if (t.classList.contains("allow-save") || (t.getAttribute("src") || "").includes("qr.png")) return;
      e.preventDefault();
    };
    document.addEventListener("contextmenu", block);
    document.addEventListener("dragstart", block);
    return () => { document.removeEventListener("contextmenu", block); document.removeEventListener("dragstart", block); };
  }, []);
  return null;
}

function CustomerShell({ children }) {
  return <Layout><SummerBanner />{children}</Layout>;
}

function AppRouter() {
  const location = useLocation();
  useVisitorBeacon();
  // Handle OAuth callback: session_id in URL fragment
  if (location.hash?.includes("session_id=")) return <AuthCallback />;
  return (
    <>
      <FacebookPixel />
      <SeoVerification />
      <AppErrorBoundary key={location.pathname}>
      <Suspense fallback={<RouteSkeleton />}>
      <Routes>
      <Route path="/" element={<CustomerShell><Home /></CustomerShell>} />
      {LOCALE_ROUTES.map((r) => (
        <Route key={r.path} path={r.path} element={<CustomerShell><LocalLanding lk={r.lk} pk={r.pk} /></CustomerShell>} />
      ))}
      <Route path="/taxi" element={<CustomerShell><Taxi /></CustomerShell>} />
      <Route path="/tours" element={<CustomerShell><Tours /></CustomerShell>} />
      <Route path="/rentals" element={<CustomerShell><CarRental /></CustomerShell>} />
      <Route path="/track" element={<CustomerShell><Track /></CustomerShell>} />
      <Route path="/driver/jobs" element={<DriverJobs />} />
      <Route path="/driver/:booking_id" element={<DriverShare />} />
      <Route path="/driver/manifest" element={<DriverManifest />} />
      <Route path="/driver/help" element={<DriverHelp />} />
      <Route path="/driver/scan" element={<DriverScan />} />
      <Route path="/attendant/scan" element={<AttendantScan />} />
      <Route path="/contact" element={<CustomerShell><Contact /></CustomerShell>} />
      <Route path="/about" element={<CustomerShell><About /></CustomerShell>} />
      <Route path="/refund-policy" element={<CustomerShell><RefundPolicy /></CustomerShell>} />
      <Route path="/groups" element={<CustomerShell><Groups /></CustomerShell>} />
      <Route path="/groups/book" element={<CustomerShell><GroupsBook /></CustomerShell>} />
      <Route path="/resume-checkout" element={<CustomerShell><ResumeCheckout /></CustomerShell>} />
      <Route path="/wedding-builder" element={<CustomerShell><WeddingBuilder /></CustomerShell>} />
      <Route path="/gallery" element={<CustomerShell><Gallery /></CustomerShell>} />
      <Route path="/wall" element={<CustomerShell><Wall /></CustomerShell>} />
      <Route path="/travel-to-nassau" element={<CustomerShell><TravelToNassau /></CustomerShell>} />
      <Route path="/guides" element={<CustomerShell><GuidesHub /></CustomerShell>} />
      <Route path="/guides/:slug" element={<CustomerShell><GuidePage /></CustomerShell>} />
      <Route path="/cruise-groups-nassau" element={<CustomerShell><CruiseGroupsNassau /></CustomerShell>} />
      <Route path="/drivers/:slug" element={<CustomerShell><DriverSpotlight /></CustomerShell>} />
      <Route path="/nassau-with-reagan" element={<CustomerShell><NassauWithReagan /></CustomerShell>} />
      <Route path="/refer" element={<CustomerShell><ReferFriend /></CustomerShell>} />
      <Route path="/gift-cards" element={<CustomerShell><GiftCards /></CustomerShell>} />
      <Route path="/gift-balance" element={<Navigate to="/gift-cards#balance" replace />} />
      <Route path="/quote" element={<CustomerShell><QuoteStart /></CustomerShell>} />
      <Route path="/quote/:id" element={<CustomerShell><QuoteView /></CustomerShell>} />
      <Route path="/gift-cards/success" element={<CustomerShell><GiftCards /></CustomerShell>} />
      <Route path="/tip-topup" element={<CustomerShell><TipTopUp /></CustomerShell>} />
      <Route path="/gift-schedule" element={<CustomerShell><GiftSchedule /></CustomerShell>} />
      <Route path="/cruise-schedule" element={<CustomerShell><CruiseSchedule /></CustomerShell>} />
      <Route path="/casino-wait" element={<CustomerShell><CasinoWait /></CustomerShell>} />
      <Route path="/tip" element={<CustomerShell><TipLookup /></CustomerShell>} />
      <Route path="/my-booking" element={<CustomerShell><MyBookingLookup /></CustomerShell>} />
      <Route path="/find-booking" element={<CustomerShell><MyBookingLookup /></CustomerShell>} />
      <Route path="/tours/ardastra" element={<CustomerShell><Ardastra /></CustomerShell>} />
      <Route path="/tours/atlantis" element={<CustomerShell><Atlantis /></CustomerShell>} />
      <Route path="/tours/blue-lagoon" element={<CustomerShell><BlueLagoon /></CustomerShell>} />
      <Route path="/tours/baha-mar" element={<CustomerShell><BahaMar /></CustomerShell>} />
      <Route path="/tours/cable-beach-day" element={<CustomerShell><CableBeachDay /></CustomerShell>} />
      <Route path="/cities/:slug" element={<CustomerShell><ComingSoon /></CustomerShell>} />
      <Route path="/pay" element={<CustomerShell><Pay /></CustomerShell>} />
      <Route path="/pay/:bookingId" element={<CustomerShell><Pay /></CustomerShell>} />
      <Route path="/booking/:id/pass" element={<BoardingPass />} />
      <Route path="/booking/:id/chat" element={<CustomerShell><GuestChat /></CustomerShell>} />
      <Route path="/rate" element={<RateTrip />} />
      <Route path="/my-bookings" element={<CustomerShell><MyBookings /></CustomerShell>} />
      <Route path="/account/trip-planner" element={<CustomerShell><TripPlanner /></CustomerShell>} />
      <Route path="/login" element={<CustomerShell><Login /></CustomerShell>} />
      <Route path="/signup" element={<CustomerShell><Signup /></CustomerShell>} />
      <Route path="/reset-password" element={<CustomerShell><ResetPassword /></CustomerShell>} />
      <Route path="/payment/success" element={<CustomerShell><PaymentSuccess /></CustomerShell>} />
      <Route path="/payment/cancel" element={<CustomerShell><PaymentCancel /></CustomerShell>} />
      <Route path="/card-hold/success" element={<CustomerShell><CardHoldSuccess /></CustomerShell>} />
      <Route path="/card-hold/cancel" element={<CustomerShell><CardHoldCancel /></CustomerShell>} />
      <Route path="/upload-license/:bookingId" element={<UploadLicense />} />
      <Route path="/admin/login" element={<AdminLogin />} />
      <Route path="/admin" element={<AdminDashboard />} />
      <Route path="/admin/manage" element={<AdminManage />} />
      <Route path="/admin/groups" element={<AdminGroups />} />
      <Route path="/admin/quotes" element={<AdminQuotes />} />
      <Route path="/admin/bookings" element={<Navigate to="/admin" replace />} />
      <Route path="/admin/bookings/:id" element={<AdminBookingLink />} />
      <Route path="/my/bookings" element={<Navigate to="/my-bookings" replace />} />
      <Route path="/attendant/pass/:id" element={<AttendantPassLink />} />
      <Route path="/groups/checkout" element={<Navigate to="/groups/book" replace />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    </Suspense>
    </AppErrorBoundary>
    </>
  );
}

function AdminBookingLink() {
  const { id } = useParams();
  return <Navigate to={`/admin?focus=${encodeURIComponent(id || "")}&open=1`} replace />;
}

function AttendantPassLink() {
  const { id } = useParams();
  return <Navigate to={`/booking/${encodeURIComponent(id || "")}/pass`} replace />;
}

function App() {
  return (
    <div className="App">
      <BrowserRouter>
        <AuthProvider>
          <ScrollToTop />
          <ImageGuard />
          <Toaster position="top-right" richColors />
          <AppRouter />
        </AuthProvider>
      </BrowserRouter>
    </div>
  );
}

export default App;
