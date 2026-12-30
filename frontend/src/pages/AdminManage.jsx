import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { isAdminAuthed } from "../lib/api";
import CatalogPanel from "./admin/CatalogPanel";
import ImagesPanel from "./admin/ImagesPanel";
import MessagesPanel from "./admin/MessagesPanel";
import SiteConfigPanel from "./admin/SiteConfigPanel";
import HomeSlidesPanel from "./admin/HomeSlidesPanel";
import PaymentsPanel from "./admin/PaymentsPanel";
import ContentPanel from "./admin/ContentPanel";
import GalleryPanel from "./admin/GalleryPanel";
import PromotionsPanel from "./admin/PromotionsPanel";
import TokensPanel from "./admin/TokensPanel";
import BrokenImagesPanel from "./admin/BrokenImagesPanel";
import LicensesPanel from "./admin/LicensesPanel";
import VisitorsPanel from "./admin/VisitorsPanel";
import ReviewsPanel from "./admin/ReviewsPanel";
import DriverSpotlightsPanel from "./admin/DriverSpotlightsPanel";
import OwnerSmsPanel from "./admin/OwnerSmsPanel";
import PaymentDigestCard from "./admin/PaymentDigestCard";
import DayOfRemindersCard from "./admin/DayOfRemindersCard";
import SmsInboxPanel from "./admin/SmsInboxPanel";
import NassauMapPanel from "./admin/NassauMapPanel";

const TABS = [
  { key: "home_slides", label: "Home Slides" },
  { key: "tours", label: "Tours" },
  { key: "taxi_services", label: "Taxi Services" },
  { key: "nassau_map", label: "Rates, Map & Policy" },
  { key: "rentals", label: "Rentals" },
  { key: "licenses", label: "Licenses" },
  { key: "visitors", label: "Visitors" },
  { key: "promotions", label: "Promotions" },
  { key: "reviews", label: "Reviews" },
  { key: "drivers", label: "Driver Spotlights" },
  { key: "images", label: "Images" },
  { key: "image_health", label: "Image Health" },
  { key: "gallery", label: "Guest Photos" },
  { key: "messages", label: "Messages" },
  { key: "payments", label: "Payments" },
  { key: "content", label: "Content" },
  { key: "site", label: "Site Config" },
  { key: "guest_texts", label: "Guest Texts" },
  { key: "owner_sms", label: "Owner SMS" },
  { key: "tokens", label: "Tokens" },
];

// Thin routing shell for the /admin/manage screen. Each tab renders a
// self-contained panel from ./admin/* so this file stays under 100 lines.
export default function AdminManage() {
  const [params, setParams] = useSearchParams();
  const initialTab = params.get("tab") && TABS.some((t) => t.key === params.get("tab")) ? params.get("tab") : "tours";
  const [tab, setTab] = useState(initialTab);
  const nav = useNavigate();

  useEffect(() => {
    if (!isAdminAuthed()) nav(`/admin/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
  }, [nav]);

  useEffect(() => {
    // Keep the URL query param in sync so refresh / share preserves the tab
    if (params.get("tab") !== tab) {
      setParams({ tab }, { replace: true });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  return (
    <div className="min-h-screen bg-[#F1F5F9]" data-testid="admin-manage">
      <header className="bg-white border-b border-[#E2E8F0] sticky top-0 z-[80]">
        <div className="max-w-7xl mx-auto px-6 lg:px-10 h-16 flex items-center justify-between">
          <div className="flex items-center gap-6">
            <div className="flex items-center gap-3">
              <img src="/logo-gold.webp" alt="Rox" width={32} height={32} className="w-9 h-9 object-contain" data-testid="admin-manage-logo" />
              <span className="font-semibold text-[#0B3B5C]">Manage catalog</span>
            </div>
            <nav className="hidden sm:flex items-center gap-1 text-sm">
              <button onClick={() => nav("/admin")} className="px-3 py-1.5 rounded-md hover:bg-[#F1F5F9] text-[#64748B]" data-testid="admin-nav-bookings">Bookings</button>
              <button onClick={() => nav("/admin/quotes")} className="px-3 py-1.5 rounded-md hover:bg-[#F1F5F9] text-[#64748B]" data-testid="admin-nav-quotes">Quotes</button>
              <button onClick={() => nav("/admin/manage")} className="px-3 py-1.5 rounded-md bg-[#0B3B5C] text-white" data-testid="admin-nav-manage">Manage catalog</button>
            </nav>
          </div>
          <button onClick={() => nav("/admin")} className="text-sm text-[#64748B] hover:text-[#0B3B5C]" data-testid="admin-manage-back">← Dashboard</button>
        </div>
      </header>

      <div className="max-w-7xl mx-auto px-6 lg:px-10 py-8">
        <div className="flex flex-wrap gap-2 mb-6">
          {TABS.map((t) => (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              data-testid={`admin-tab-${t.key}`}
              className={`px-4 py-2 rounded-md text-sm ${tab === t.key ? "bg-[#0B3B5C] text-white" : "bg-white border border-[#E2E8F0] hover:border-[#0B3B5C]"}`}
            >
              {t.label}
            </button>
          ))}
        </div>
        {tab === "site" ? <SiteConfigPanel />
          : tab === "nassau_map" ? <NassauMapPanel />
          : tab === "guest_texts" ? <SmsInboxPanel />
          : tab === "owner_sms" ? <><DayOfRemindersCard /><PaymentDigestCard /><OwnerSmsPanel /></>
          : tab === "tokens" ? <TokensPanel />
          : tab === "images" ? <ImagesPanel />
          : tab === "image_health" ? <BrokenImagesPanel />
          : tab === "gallery" ? <GalleryPanel />
          : tab === "licenses" ? <LicensesPanel />
          : tab === "visitors" ? <VisitorsPanel />
          : tab === "promotions" ? <PromotionsPanel />
          : tab === "reviews" ? <ReviewsPanel />
          : tab === "drivers" ? <DriverSpotlightsPanel />
          : tab === "messages" ? <MessagesPanel />
          : tab === "home_slides" ? <HomeSlidesPanel />
          : tab === "payments" ? <PaymentsPanel />
          : tab === "content" ? <ContentPanel />
          : <CatalogPanel kind={tab} />}
      </div>
    </div>
  );
}
