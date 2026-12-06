import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Settings, Upload, FolderOpen, Calendar, Trash2, Plus } from "lucide-react";
import { api } from "../../lib/api";
import { F, Toggle } from "./shared";
import ImagePickerModal from "./ImagePickerModal";
import GoogleReviewKey from "./GoogleReviewKey";

// Central site-wide configuration — brand logo, social links, Zelle details,
// contact phone, and notification (email/SMS) toggles.
export default function SiteConfigPanel() {  const [cfg, setCfg] = useState({ facebook_url: "", zelle_email: "", zelle_phone: "", phone: "", logo_url: "" });
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [pickingLogo, setPickingLogo] = useState(false);

  useEffect(() => { api.get("/site-config").then((r) => setCfg((c) => ({ ...c, ...r.data }))); /* eslint-disable-next-line */ }, []);

  const save = async () => {
    setSaving(true);
    try {
      await api.put("/admin/site-config", cfg);
      toast.success("Saved");
    } catch { toast.error("Save failed"); }
    finally { setSaving(false); }
  };

  const uploadLogo = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", file);
      // Land in the shared photo library so the logo is reusable elsewhere.
      const { data } = await api.post("/admin/images", fd, { headers: { "Content-Type": "multipart/form-data" } });
      const url = data.url;
      setCfg((c) => ({ ...c, logo_url: url }));
      await api.put("/admin/site-config", { logo_url: url });
      toast.success("Logo uploaded + saved");
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Upload failed");
    } finally { setUploading(false); }
  };

  const pickLogoFromLibrary = async (url) => {
    setCfg((c) => ({ ...c, logo_url: url }));
    setPickingLogo(false);
    try {
      await api.put("/admin/site-config", { logo_url: url });
      toast.success("Logo linked from library");
    } catch { toast.error("Save failed — click Save to retry"); }
  };

  const logoPreview = cfg.logo_url ? (cfg.logo_url.startsWith("http") ? cfg.logo_url : `${process.env.REACT_APP_BACKEND_URL}${cfg.logo_url}`) : "";

  return (
    <div className="bg-white rounded-xl border border-[#E2E8F0] p-6 max-w-xl">
      <div className="flex items-center gap-2 mb-4"><Settings className="w-4 h-4 text-[#0B3B5C]" /><h3 className="font-semibold text-[#0B3B5C]">Site content</h3></div>

      <div className="mb-6">
        <label className="block text-xs uppercase tracking-widest text-[#64748B] mb-2">Brand logo</label>
        <div className="flex items-center gap-4">
          <div className="w-24 h-24 rounded-xl border border-dashed border-[#E2E8F0] bg-[#F8FAFC] flex items-center justify-center overflow-hidden" data-testid="logo-preview">
            {logoPreview ? (
              <img src={logoPreview} alt="Logo" className="max-w-full max-h-full object-contain" />
            ) : (
              <span className="text-xs text-[#94a3b8]">No logo</span>
            )}
          </div>
          <div className="flex-1">
            <div className="flex flex-wrap gap-2">
              <label className={`inline-flex items-center gap-1.5 rounded-md bg-[#0B3B5C] text-white px-4 py-2 text-sm cursor-pointer hover:bg-[#0a2f4a] ${uploading ? "opacity-60" : ""}`}>
                <Upload className="w-3.5 h-3.5" /> {uploading ? "Uploading…" : "Upload new"}
                <input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" onChange={uploadLogo} className="hidden" data-testid="logo-upload-input" disabled={uploading} />
              </label>
              <button
                type="button"
                onClick={() => setPickingLogo(true)}
                data-testid="logo-pick-btn"
                className="inline-flex items-center gap-1.5 rounded-md border border-[#0B3B5C] text-[#0B3B5C] hover:bg-[#0B3B5C] hover:text-white px-4 py-2 text-sm transition-colors"
              >
                <FolderOpen className="w-3.5 h-3.5" /> Pick from library
              </button>
            </div>
            <div className="text-xs text-[#94a3b8] mt-2">PNG, JPG, WEBP or SVG · ≤ 8MB. Uploads land in your shared photo library.</div>
            {cfg.logo_url && (
              <button
                type="button"
                onClick={() => { setCfg((c) => ({ ...c, logo_url: "" })); toast.info("Cleared — click Save to apply"); }}
                className="mt-2 text-xs text-red-500 hover:underline"
                data-testid="logo-clear-btn"
              >
                Remove logo
              </button>
            )}
          </div>
        </div>
      </div>

      {pickingLogo && (
        <ImagePickerModal
          onClose={() => setPickingLogo(false)}
          onPick={pickLogoFromLibrary}
        />
      )}

      <div className="space-y-3">
        <F l="Facebook page URL" v={cfg.facebook_url || ""} on={(v) => setCfg({ ...cfg, facebook_url: v })} testid="site-fb" />
        <F l="Messenger URL (auto-derived from Facebook — override if page slug differs)" v={cfg.messenger_url || ""} on={(v) => setCfg({ ...cfg, messenger_url: v })} testid="site-messenger" />
        <F l="Google reviews URL (goo.gl/maps/... or Google Maps link)" v={cfg.google_reviews_url || ""} on={(v) => setCfg({ ...cfg, google_reviews_url: v })} testid="site-google-reviews" />
        <F l="Zelle email" v={cfg.zelle_email || ""} on={(v) => setCfg({ ...cfg, zelle_email: v })} testid="site-zelle-email" />
        <F l="Zelle phone" v={cfg.zelle_phone || ""} on={(v) => setCfg({ ...cfg, zelle_phone: v })} testid="site-zelle-phone" />
        <F l="Contact phone" v={cfg.phone || ""} on={(v) => setCfg({ ...cfg, phone: v })} testid="site-phone" />

        {/* ─── Search-engine verification (SEO) ───
            Paste each console's meta-tag content here to prove you own the
            domain. Injected into <head> on every page for search engines
            to pick up on the next crawl. Blank = tag omitted. */}
        <div className="pt-4 mt-4 border-t border-[#E2E8F0]">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-1">Search engine verification</div>
          <div className="text-[11px] text-[#94a3b8] mb-3 leading-relaxed">
            Paste the <code className="bg-[#F1F5F9] px-1 py-0.5 rounded">content=""</code> value from each webmaster console (Google, Bing, Yandex, Pinterest, Facebook, Norton). We inject them as <code className="bg-[#F1F5F9] px-1 py-0.5 rounded">&lt;meta&gt;</code> tags so each search engine can verify domain ownership.
          </div>
          <div className="space-y-3">
            <F l="Google Search Console verification code" v={cfg.google_verification || ""} on={(v) => setCfg({ ...cfg, google_verification: v })} testid="seo-google-verification" />
            <F l="Bing Webmaster verification code (msvalidate.01)" v={cfg.bing_verification || ""} on={(v) => setCfg({ ...cfg, bing_verification: v })} testid="seo-bing-verification" />
            <F l="Yandex Webmaster verification code" v={cfg.yandex_verification || ""} on={(v) => setCfg({ ...cfg, yandex_verification: v })} testid="seo-yandex-verification" />
            <F l="Pinterest domain verification code" v={cfg.pinterest_verification || ""} on={(v) => setCfg({ ...cfg, pinterest_verification: v })} testid="seo-pinterest-verification" />
            <F l="Facebook domain verification code" v={cfg.facebook_verification || ""} on={(v) => setCfg({ ...cfg, facebook_verification: v })} testid="seo-facebook-verification" />
            <F l="Norton Safe Web verification code" v={cfg.norton_verification || ""} on={(v) => setCfg({ ...cfg, norton_verification: v })} testid="seo-norton-verification" />
          </div>

          <div className="mt-4 rounded-xl bg-[#F0FDF4] border border-[#BBF7D0] p-3">
            <div className="text-[11px] font-semibold text-[#166534] uppercase tracking-widest mb-1">Instant re-crawl · Bing / Yandex / Seznam</div>
            <div className="text-xs text-[#166534]/80 leading-relaxed mb-2">
              Push your sitemap to Bing + Yandex + Seznam right now (IndexNow). Handy after a big price update, new tour, or car addition.
            </div>
            <button
              type="button"
              data-testid="indexnow-ping-btn"
              onClick={async () => {
                try {
                  const r = await api.post("/admin/seo/indexnow-ping", {});
                  if (r.data?.ok) toast.success(`Pushed to Bing + Yandex + Seznam (${r.data.count} URLs).`);
                  else toast.error("Ping failed. Try again in a minute.");
                } catch { toast.error("Ping failed."); }
              }}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#0B3B5C] text-white text-xs font-bold px-4 py-2 hover:bg-[#122C4B]"
            >
              Ping Bing + Yandex now
            </button>
          </div>

          {/* ─── Google Search Console manual submission ───
              Google deprecated the sitemap-ping endpoint in June 2023 — the ONLY
              way to force a re-crawl now is manual submission in GSC. The deep
              link below opens the Sitemaps panel pre-filtered to the user's
              property if they're logged in, otherwise prompts for login. */}
          <div className="mt-3 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] p-3" data-testid="gsc-submit-card">
            <div className="text-[11px] font-semibold text-[#1E40AF] uppercase tracking-widest mb-1">Google Search Console · manual re-submit</div>
            <div className="text-xs text-[#1E40AF]/80 leading-relaxed mb-2">
              Google removed the auto-ping endpoint in June 2023. To push the <strong>19 fresh URLs</strong> (including Dolphin Swim + 6 new FAQ entries) into Google's crawl queue this week, open Search Console and resubmit the sitemap in 3 clicks:
            </div>
            <ol className="list-decimal list-inside text-[11px] text-[#1E40AF]/90 space-y-1 mb-3">
              <li>Pick your property (<span className="mono">roxtaxi.com</span>) in the top-left dropdown</li>
              <li>Sidebar → <strong>Sitemaps</strong> → paste <span className="mono bg-white px-1 rounded">sitemap.xml</span> → <strong>Submit</strong></li>
              <li>Repeat for <span className="mono bg-white px-1 rounded">api/sitemap.xml</span> (the dynamic 41-URL feed)</li>
            </ol>
            <div className="flex flex-wrap gap-2">
              <a
                href="https://search.google.com/search-console/sitemaps"
                target="_blank"
                rel="noopener noreferrer"
                data-testid="gsc-open-sitemaps"
                className="inline-flex items-center gap-1.5 rounded-full bg-[#1E40AF] text-white text-xs font-bold px-4 py-2 hover:bg-[#1E3A8A]"
              >
                Open Search Console → Sitemaps ↗
              </a>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText("https://roxtaxi.com/sitemap.xml");
                  toast.success("Sitemap URL copied — paste into GSC");
                }}
                data-testid="gsc-copy-sitemap-url"
                className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#1E40AF] text-[#1E40AF] text-xs font-bold px-4 py-2 hover:bg-[#1E40AF] hover:text-white"
              >
                Copy sitemap URL
              </button>
              <a
                href="https://search.google.com/search-console/inspect?resource_id=sc-domain%3Aroxtaxi.com&utm_source=rox-admin"
                target="_blank"
                rel="noopener noreferrer"
                data-testid="gsc-url-inspection"
                className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#1E40AF] text-[#1E40AF] text-xs font-bold px-4 py-2 hover:bg-[#1E40AF] hover:text-white"
              >
                URL Inspection ↗
              </a>
            </div>
            <div className="mt-2 text-[10.5px] text-[#64748B] leading-relaxed">
              <strong>Tip:</strong> after you submit, use <em>URL Inspection</em> → paste <span className="mono">/tours?book=dolphin-swim-blue-lagoon</span> → <em>Request Indexing</em>. Google will fast-track that single URL within 24-48h.
            </div>
          </div>
        </div>

        {/* ─── Google Places API (real-review auto-sync) ───
            Both fields must be set for the 6-hourly cron to pull real
            reviews. Leave blank to keep the sync dormant (manual paste
            in the Reviews tab still works). */}
        <div className="pt-4 mt-4 border-t border-[#E2E8F0]">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-1">Google Places auto-sync</div>
          <div className="text-[11px] text-[#94a3b8] mb-3 leading-relaxed">
            Paste both values below and a cron pulls your latest 5 Google Business reviews every 6 hours — you never have to paste manually again. Get the key from <a href="https://console.cloud.google.com/apis/credentials" target="_blank" rel="noreferrer" className="underline">Google Cloud Console</a> (enable "Places API (New)") and your Place ID from <a href="https://developers.google.com/maps/documentation/places/web-service/place-id" target="_blank" rel="noreferrer" className="underline">the finder tool</a>.
          </div>
          <div className="space-y-3">
            <GoogleReviewKey cfg={cfg} setCfg={setCfg} />
            <F l="Google Place ID (starts with ChIJ…)" v={cfg.google_place_id || ""} on={(v) => setCfg({ ...cfg, google_place_id: v })} testid="google-place-id" />
          </div>
          <ReviewLinkCheck cfg={cfg} setCfg={setCfg} />
        </div>

        {/* ─── Online booking discount ─── */}
        <div className="pt-4 mt-4 border-t border-[#E2E8F0]" data-testid="online-discount-settings">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-1">Online booking discount</div>
          <div className="text-[11px] text-[#94a3b8] mb-3 leading-relaxed">
            Money off taxi + tour bookings made on the website. Never stacks with other discounts — guests get whichever saves more. Click Save after changing.
          </div>
          <div className="space-y-3">
            <Toggle
              label="Give guests money off when they book online"
              hint="When OFF, the discount and the green badge on the Taxi and Tours pages disappear."
              checked={cfg.online_discount_enabled !== false}
              onChange={(v) => setCfg({ ...cfg, online_discount_enabled: v })}
              testid="online-discount-toggle"
            />
            <div className="grid sm:grid-cols-2 gap-3">
              <F l="Discount (% of the trip)" type="number" v={cfg.online_discount_pct ?? 5} on={(v) => setCfg({ ...cfg, online_discount_pct: v === "" ? null : Math.max(0, Math.min(50, Number(v))) })} testid="online-discount-amount" />
              <F l="Minimum booking ($)" type="number" v={cfg.online_discount_min_usd ?? 40} on={(v) => setCfg({ ...cfg, online_discount_min_usd: v === "" ? null : Math.max(0, Number(v)) })} testid="online-discount-min" />
            </div>
          </div>
        </div>

        <div className="pt-4 mt-4 border-t border-[#E2E8F0]" data-testid="fee-rate-settings">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-1">Processing fee & VAT</div>
          <div className="text-[11px] text-[#94a3b8] mb-3 leading-relaxed">
            Taxi rides and city tours get the processing fee (no VAT). Every other tour, rental and service gets VAT. Applies to new bookings and quotes only. Click Save after changing.
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <F l="Processing fee % (taxi + city tours)" type="number" v={cfg.processing_fee_pct ?? 5} on={(v) => setCfg({ ...cfg, processing_fee_pct: v === "" ? null : Math.min(30, Math.max(0, Number(v))) })} testid="processing-fee-pct" />
            <F l="VAT % (all other services)" type="number" v={cfg.vat_pct ?? 10} on={(v) => setCfg({ ...cfg, vat_pct: v === "" ? null : Math.min(30, Math.max(0, Number(v))) })} testid="vat-pct" />
          </div>
        </div>

        {/* ─── Warm-lead discount nudge (returning-visitor promo) ───
            Shown inside the chat panel when a visitor's session count is 3+.
            Toggle off to hide the promo card entirely; empty code = hidden too. */}
        <div className="pt-4 mt-4 border-t border-[#E2E8F0]">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-1">Warm-lead discount nudge</div>
          <div className="text-[11px] text-[#94a3b8] mb-3 leading-relaxed">
            When a returning visitor opens the chat (3rd+ session), show a promo card with a one-click copy-to-clipboard code. Perfect for nudging warm leads over the booking finish line.
          </div>
          <div className="space-y-3">
            <Toggle
              label="Enable warm-lead promo card in chat"
              hint="When OFF, the card is hidden and no impressions are tracked — even if the code below is filled in."
              checked={cfg.warm_lead_promo_enabled === true}
              onChange={(v) => setCfg({ ...cfg, warm_lead_promo_enabled: v })}
              testid="warm-lead-promo-toggle"
            />
            <F l="Promo code (uppercase; e.g. WELCOME10)" v={cfg.warm_lead_promo_code || ""} on={(v) => setCfg({ ...cfg, warm_lead_promo_code: (v || "").toUpperCase().slice(0, 32) })} testid="warm-lead-promo-code" />
            <F l="Discount % (0-100; used in the promo copy)" v={cfg.warm_lead_promo_discount_pct ?? ""} on={(v) => {
              const n = parseInt(String(v || "").replace(/[^\d]/g, ""), 10);
              setCfg({ ...cfg, warm_lead_promo_discount_pct: Number.isFinite(n) ? Math.max(0, Math.min(100, n)) : null });
            }} testid="warm-lead-promo-discount" type="number" />
            <F l="Short description (optional — appears under the code)" v={cfg.warm_lead_promo_description || ""} on={(v) => setCfg({ ...cfg, warm_lead_promo_description: v })} testid="warm-lead-promo-description" />
          </div>
        </div>

        {/* ─── Backup driver roster ────────────────────────────────
            When a driver check-in lands >2km from the booked pickup,
            the Admin dashboard's "🚨 Reassign to backup" button reads
            this roster and lets the owner pick who to text on the spot.
            First row is the default when the picker is skipped. */}
        <div className="pt-4 mt-4 border-t border-[#E2E8F0]">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-1">Backup driver roster</div>
          <div className="text-[11px] text-[#94a3b8] mb-3 leading-relaxed">
            Fleet of standby drivers the "Reassign" button can text. Add as many as you like — when a mismatch alert fires you'll pick one on the spot. The first entry is used as the default fallback.
          </div>
          <BackupDriverRoster
            drivers={Array.isArray(cfg.backup_drivers) ? cfg.backup_drivers : []}
            onChange={(list) => setCfg({ ...cfg, backup_drivers: list })}
          />
        </div>

        <div className="pt-4 mt-4 border-t border-[#E2E8F0]">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-2">Holiday decorations</div>
          <p className="text-xs text-[#64748B] mb-2">A festive Happy Holidays hero at the top of the home page. Auto shows it Nov 25 – Jan 6.</p>
          <div className="flex gap-2" data-testid="holiday-mode-group">
            {[["auto", "Auto (Nov 25 – Jan 6)"], ["on", "Always on"], ["off", "Off"]].map(([v, l]) => (
              <button key={v} type="button" onClick={() => setCfg({ ...cfg, holiday_mode: v })} data-testid={`holiday-mode-${v}`}
                className={`px-3 py-1.5 rounded-md text-sm border transition-colors ${(cfg.holiday_mode || "auto") === v ? "bg-[#0B3B5C] text-white border-[#0B3B5C]" : "border-[#E2E8F0] text-[#0B3B5C] hover:bg-[#F8FAFC]"}`}>{l}</button>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-2 mt-3">
            <label className="text-xs text-[#64748B]">Holiday promo code
              <input value={cfg.holiday_promo_code || ""} onChange={(e) => setCfg({ ...cfg, holiday_promo_code: e.target.value.toUpperCase().replace(/\s/g, "") })}
                placeholder="e.g. HOLIDAY10" maxLength={24} data-testid="holiday-promo-code-input"
                className="mt-1 w-full border border-[#E2E8F0] rounded-md px-2 py-1.5 text-sm mono text-[#0B3B5C]" />
            </label>
            <label className="text-xs text-[#64748B]">Discount %
              <input type="number" min={0} max={50} value={cfg.holiday_promo_pct ?? ""} onChange={(e) => setCfg({ ...cfg, holiday_promo_pct: e.target.value === "" ? 0 : Number(e.target.value) })}
                data-testid="holiday-promo-pct-input" className="mt-1 w-full border border-[#E2E8F0] rounded-md px-2 py-1.5 text-sm text-[#0B3B5C]" />
            </label>
          </div>
          <p className="text-[11px] text-[#94a3b8] mt-1">The code shows in the home page Happy Holidays hero and works at checkout only while decorations are showing. Leave blank or 0% to hide it. Click Save below to apply.</p>
        </div>

        <div className="pt-4 mt-4 border-t border-[#E2E8F0]">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-3">Notification preferences</div>
          <div className="space-y-2">
            <Toggle
              label="Send booking confirmation emails"
              hint="Delivered via SendGrid or SMTP (Namecheap Private Email) on paid bookings."
              checked={cfg.notify_email_enabled !== false}
              onChange={(v) => setCfg({ ...cfg, notify_email_enabled: v })}
              testid="notify-email-toggle"
            />
            <Toggle
              label="Send booking confirmation SMS"
              hint="Delivered via Twilio to the customer's phone number on paid bookings."
              checked={cfg.notify_sms_enabled !== false}
              onChange={(v) => setCfg({ ...cfg, notify_sms_enabled: v })}
              testid="notify-sms-toggle"
            />
          </div>
        </div>

        <div className="pt-4 mt-4 border-t border-[#E2E8F0]">
          <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold mb-3">Taxi add-on (tours)</div>
          <div className="space-y-2">
            <Toggle
              label="Enable optional taxi add-on at checkout"
              hint="Master switch. When OFF, no tour offers the round-trip taxi upsell — even if enabled per-tour. When ON, each tour's own toggle controls whether the add-on appears."
              checked={cfg.taxi_addon_master_enabled !== false}
              onChange={(v) => setCfg({ ...cfg, taxi_addon_master_enabled: v })}
              testid="taxi-addon-master-toggle"
            />
          </div>
        </div>

        <BlackoutReasonPresets cfg={cfg} setCfg={setCfg} />

        <button onClick={save} disabled={saving} data-testid="site-save" className="mt-2 rounded-md bg-[#0B3B5C] text-white px-4 py-2 text-sm">Save</button>
      </div>

      <BlackoutDatesSection />
    </div>
  );
}


// Admin-editable list of common blackout reasons. Surfaces as a
// `<datalist>` on the rental Edit-modal inline reason input so staff can
// pick "Hurricane" from the dropdown instead of retyping. Falls back to a
// sensible default list if empty. Save happens via the parent form's Save
// button — same as every other field on this panel.
function BlackoutReasonPresets({ cfg, setCfg }) {
  const defaults = ["Hurricane", "Maintenance", "Insurance renewal", "Sold", "Detailing", "Rented offline"];
  const list = Array.isArray(cfg.blackout_reason_presets) ? cfg.blackout_reason_presets : defaults;
  const [draft, setDraft] = useState("");
  const add = () => {
    const v = draft.trim();
    if (!v) return;
    if (list.some((x) => x.toLowerCase() === v.toLowerCase())) { toast.error("Already in the list"); return; }
    setCfg({ ...cfg, blackout_reason_presets: [...list, v] });
    setDraft("");
  };
  const remove = (v) => setCfg({ ...cfg, blackout_reason_presets: list.filter((x) => x !== v) });
  const reset = () => setCfg({ ...cfg, blackout_reason_presets: defaults });
  return (
    <div className="pt-4 mt-4 border-t border-[#E2E8F0]" data-testid="blackout-reason-presets">
      <div className="flex items-center justify-between mb-2">
        <div className="text-xs uppercase tracking-widest text-[#64748B] font-semibold">Blackout reason presets</div>
        <button type="button" onClick={reset} className="text-[10px] text-[#94a3b8] hover:text-[#0B3B5C] underline decoration-dotted" data-testid="reset-presets-btn">Reset to defaults</button>
      </div>
      <div className="text-[11px] text-[#94a3b8] mb-3 leading-relaxed">
        Surfaces as autocomplete suggestions on the rental Edit-modal reason input. Staff can still type anything.
      </div>
      <div className="flex flex-wrap gap-1.5 mb-3" data-testid="preset-chip-list">
        {list.length === 0 ? (
          <span className="text-xs text-[#94a3b8]">No presets — click "Reset to defaults" or add your own below.</span>
        ) : list.map((p) => (
          <span key={p} className="inline-flex items-center gap-1 rounded-full bg-[#0B3B5C]/8 text-[#0B3B5C] text-xs font-semibold px-2.5 py-1" data-testid={`preset-chip-${p}`}>
            {p}
            <button type="button" onClick={() => remove(p)} className="ml-0.5 opacity-60 hover:opacity-100" data-testid={`preset-remove-${p}`} title={`Remove "${p}"`}>×</button>
          </span>
        ))}
      </div>
      <div className="flex gap-2">
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(); } }}
          placeholder="e.g., Insurance renewal"
          data-testid="preset-add-input"
          className="flex-1 rounded-md border border-[#E2E8F0] px-3 py-1.5 text-sm focus:border-[#D4A94A] focus:outline-none"
        />
        <button type="button" onClick={add} data-testid="preset-add-btn" className="inline-flex items-center gap-1 rounded-md bg-[#0B3B5C] text-white px-3 py-1.5 text-xs font-semibold hover:bg-[#132a4a]">
          <Plus className="w-3 h-3" /> Add
        </button>
      </div>
    </div>
  );
}

function BlackoutDatesSection() {
  const [dates, setDates] = useState([]);
  const [newDate, setNewDate] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/blackout-dates");
      setDates(data.blackout_dates || []);
    } finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);

  const persist = async (next) => {
    setSaving(true);
    try {
      const { data } = await api.post("/admin/blackout-dates", { dates: next });
      setDates(data.blackout_dates || []);
      toast.success("Blackout dates saved");
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Save failed");
    } finally { setSaving(false); }
  };

  const addDate = () => {
    if (!newDate) return;
    if (dates.includes(newDate)) { toast.info("Already in list"); return; }
    persist([...dates, newDate].sort());
    setNewDate("");
  };

  const removeDate = (d) => persist(dates.filter((x) => x !== d));

  return (
    <div className="max-w-3xl bg-white/95 backdrop-blur-md rounded-2xl border border-white/80 shadow-[0_20px_50px_rgba(11,25,44,0.10)] p-6 lg:p-8 mt-6" data-testid="admin-blackout-panel">
      <div className="flex items-center gap-2 mb-4">
        <Calendar className="w-4 h-4 text-[#D4A94A]" />
        <h2 className="serif text-xl text-[#0B3B5C] font-bold">Blackout dates</h2>
      </div>
      <p className="text-xs text-[#64748B] mb-5 leading-relaxed">
        Mark days you're offline — holidays, family events, sick days. Customers won't be able to book pickups on these dates.
        Saturday closures are handled separately (already blocked for pickup, allowed for drop-off).
      </p>

      <div className="flex items-end gap-3 mb-6">
        <label className="block flex-1 max-w-xs">
          <span className="text-[10px] tracking-[0.28em] uppercase text-[#64748B] font-black mb-1.5 block">Add a date</span>
          <input
            type="date"
            value={newDate}
            onChange={(e) => setNewDate(e.target.value)}
            data-testid="admin-blackout-date-input"
            min={new Date().toISOString().slice(0, 10)}
            className="w-full rounded-xl border border-[#EFE7D5] bg-white px-3.5 py-2.5 text-sm text-[#0B3B5C] focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20"
          />
        </label>
        <button
          type="button"
          onClick={addDate}
          disabled={!newDate || saving}
          data-testid="admin-blackout-add-btn"
          className="inline-flex items-center gap-1.5 rounded-full bg-[#D4A94A] hover:bg-[#c69938] text-white px-4 py-2.5 text-xs font-black uppercase tracking-widest disabled:opacity-50 shadow-[0_8px_20px_rgba(212,169,74,0.35)]"
        >
          <Plus className="w-3.5 h-3.5" /> Add
        </button>
      </div>

      {loading ? (
        <div className="text-sm text-[#94a3b8]">Loading…</div>
      ) : dates.length === 0 ? (
        <div className="rounded-xl border border-dashed border-[#E2E8F0] p-6 text-center text-sm text-[#94a3b8]" data-testid="admin-blackout-empty">
          No blackout dates set. All future days are open for booking.
        </div>
      ) : (
        <ul className="space-y-2" data-testid="admin-blackout-list">
          {dates.map((d) => (
            <li key={d} className="flex items-center justify-between gap-3 rounded-xl border border-[#EFE7D5] bg-white px-4 py-2.5" data-testid={`admin-blackout-item-${d}`}>
              <div>
                <div className="mono text-sm text-[#0B3B5C] font-semibold">{d}</div>
                <div className="text-[10px] text-[#94a3b8]">{new Date(d + "T12:00:00").toLocaleDateString(undefined, { weekday: "long", month: "short", day: "numeric", year: "numeric" })}</div>
              </div>
              <button
                type="button"
                onClick={() => removeDate(d)}
                disabled={saving}
                data-testid={`admin-blackout-remove-${d}`}
                className="inline-flex items-center gap-1 rounded-full border border-[#FECACA] bg-[#FEF2F2] hover:bg-[#B91C1C] hover:text-white text-[#B91C1C] text-xs font-semibold px-3 py-1.5 transition-colors disabled:opacity-50"
                title={`Remove ${d}`}
              >
                <Trash2 className="w-3 h-3" /> Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

// ─── Backup driver roster editor ──────────────────────────────────────
// Small inline table for adding / editing / deleting standby drivers.
// Kept as a sibling component so the main SiteConfigPanel stays readable.
function BackupDriverRoster({ drivers, onChange }) {
  const add = () => onChange([...(drivers || []), { name: "", phone: "" }]);
  const update = (idx, key, value) => {
    const next = drivers.slice();
    next[idx] = { ...next[idx], [key]: value };
    onChange(next);
  };
  const remove = (idx) => onChange(drivers.filter((_, i) => i !== idx));
  return (
    <div className="space-y-2" data-testid="backup-driver-roster">
      {(drivers || []).length === 0 && (
        <div className="text-[11px] text-[#94a3b8] italic px-3 py-2">No standby drivers yet — add your first below.</div>
      )}
      {(drivers || []).map((d, idx) => (
        <div key={idx} className="flex items-center gap-2" data-testid={`backup-driver-row-${idx}`}>
          <input
            type="text"
            placeholder="Name (e.g. Sam)"
            value={d.name || ""}
            onChange={(e) => update(idx, "name", e.target.value)}
            data-testid={`backup-driver-name-${idx}`}
            className="flex-1 rounded-xl border border-[#EFE7D5] px-3 py-2 text-sm text-[#0B3B5C] focus:border-[#D4A94A] focus:outline-none"
          />
          <input
            type="tel"
            placeholder="+1 242 555 1234"
            value={d.phone || ""}
            onChange={(e) => update(idx, "phone", e.target.value)}
            data-testid={`backup-driver-phone-${idx}`}
            className="flex-1 rounded-xl border border-[#EFE7D5] px-3 py-2 text-sm text-[#0B3B5C] focus:border-[#D4A94A] focus:outline-none mono"
          />
          <button
            type="button"
            onClick={() => remove(idx)}
            data-testid={`backup-driver-delete-${idx}`}
            className="p-2 rounded-lg text-[#E86A3C] hover:bg-[#FEF2E8]"
            aria-label="Remove driver"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      ))}
      <button
        type="button"
        onClick={add}
        data-testid="backup-driver-add"
        className="inline-flex items-center gap-1.5 rounded-full border-2 border-dashed border-[#D4A94A]/50 text-[#D4A94A] px-4 py-2 text-xs font-black uppercase tracking-widest hover:bg-[#FBF7EF]"
      >
        <Plus className="w-3.5 h-3.5" /> Add backup driver
      </button>
    </div>
  );
}

function ReviewLinkCheck({ cfg, setCfg }) {
  const link = (cfg.google_review_url || "").trim() || cfg.google_review_url_effective || "";
  return (
    <div className="mt-4 rounded-lg border border-[#E2E8F0] bg-[#FBF7EF] p-4" data-testid="review-link-check">
      <F l="Google review link guests receive" v={cfg.google_review_url || ""} on={(v) => setCfg({ ...cfg, google_review_url: v })} testid="google-review-url" />
      <div className="mt-2 text-[11px] text-[#64748B] break-all" data-testid="google-review-url-effective">
        In use now: <span className="font-mono text-[#0B3B5C]">{link || "—"}</span>
      </div>
      <a
        href={link}
        target="_blank"
        rel="noreferrer"
        data-testid="google-review-url-test"
        className="mt-3 inline-flex items-center rounded-full bg-[#4285F4] text-white text-xs font-bold px-4 py-2 hover:bg-[#3367D6] active:scale-95 transition-colors"
      >
        Test it ↗
      </a>
      <div className="mt-2 text-[10.5px] text-[#94a3b8]">Opens the page guests land on from review texts. Leave blank to use your Google listing automatically. Click Save after changing.</div>
    </div>
  );
}

