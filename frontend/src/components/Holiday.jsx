import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Gift, Sparkles } from "lucide-react";
import { toast } from "sonner";

export function isHolidayActive(cfg) {
  const mode = cfg?.holiday_mode || "auto";
  if (mode === "on") return true;
  if (mode === "off") return false;
  const d = new Date();
  const m = d.getMonth();
  return m === 11 || (m === 10 && d.getDate() >= 25) || (m === 0 && d.getDate() <= 6);
}

export const HOLIDAY_SLIDE = { id: "hero-holiday", holiday: true, image_url: "/newyear-hero.webp?v=2", title: "Happy New Year." };

const newYear = () => { const d = new Date(); return d.getMonth() === 0 ? d.getFullYear() : d.getFullYear() + 1; };

const CSS = `
@keyframes rox-ny-flash { 0%,100% { opacity: .15 } 8% { opacity: .55 } 18% { opacity: .25 } 52% { opacity: .1 } 60% { opacity: .45 } 72% { opacity: .2 } }
@keyframes rox-ny-ember { 0% { transform: translate3d(0,0,0); opacity: 0 } 15% { opacity: .9 } 100% { transform: translate3d(var(--dx),260px,0); opacity: 0 } }
@keyframes rox-ny-glow { 0%,100% { text-shadow: 0 0 18px rgba(245,225,164,.25) } 50% { text-shadow: 0 0 30px rgba(245,225,164,.55) } }
.rox-ny-title { animation: rox-ny-glow 3.2s ease-in-out infinite }
@media (prefers-reduced-motion: reduce) { .rox-ny-anim, .rox-ny-title { animation: none !important } }
`;

function Embers() {
  const bits = useMemo(() => Array.from({ length: 18 }, (_, i) => ({
    key: i, left: 55 + Math.random() * 35, top: 8 + Math.random() * 25, s: 1.5 + Math.random() * 2, dur: 3 + Math.random() * 3,
    delay: -Math.random() * 6, dx: `${(Math.random() - 0.5) * 50}px`,
  })), []);
  return bits.map((b) => (
    <span key={b.key} aria-hidden className="rox-ny-anim absolute rounded-full pointer-events-none"
      style={{ left: `${b.left}%`, top: `${b.top}%`, width: b.s, height: b.s, background: "#FFE7A8", "--dx": b.dx,
        boxShadow: "0 0 6px 1px rgba(255,214,130,.85)", animation: `rox-ny-ember ${b.dur}s ease-in ${b.delay}s infinite` }} />
  ));
}

export function HolidayDecor() {
  return (
    <div className="absolute inset-0 overflow-hidden pointer-events-none" data-testid="holiday-decor">
      <style>{CSS}</style>
      <div className="rox-ny-anim absolute inset-0 mix-blend-screen" aria-hidden data-testid="holiday-firework-glow"
        style={{ background: "radial-gradient(ellipse 45% 40% at 72% 22%, rgba(255,210,140,.55), transparent 70%)", animation: "rox-ny-flash 5.5s ease-in-out infinite" }} />
      <Embers />
      <div className="absolute inset-0 bg-gradient-to-r from-[#0B192C]/80 via-[#0B192C]/35 to-transparent" />
      <div className="absolute inset-x-0 bottom-0 h-1/3 bg-gradient-to-t from-[#0B192C]/60 to-transparent" />
    </div>
  );
}

function NewYearCountdown() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  const target = new Date(newYear(), 0, 1);
  const ms = target - now;
  if (ms <= 0) {
    return <span className="text-sm text-[#F5E1A4] font-semibold" data-testid="holiday-ny-countdown">Cheers to {newYear()}!</span>;
  }
  if (ms > 7 * 86400000) return null;
  const parts = [[Math.floor(ms / 86400000), "days"], [Math.floor(ms / 3600000) % 24, "hrs"], [Math.floor(ms / 60000) % 60, "min"], [Math.floor(ms / 1000) % 60, "sec"]];
  return (
    <div className="mt-8 flex items-end gap-3" data-testid="holiday-ny-countdown">
      {parts.map(([v, l]) => (
        <div key={l} className="text-center rounded-xl border border-[#D4A94A]/40 bg-white/10 backdrop-blur-md px-3 py-2 min-w-[62px]">
          <div className="mono text-2xl font-black text-white tabular-nums">{String(v).padStart(2, "0")}</div>
          <div className="text-[10px] uppercase tracking-[0.2em] text-[#F5E1A4]">{l}</div>
        </div>
      ))}
      <span className="text-xs text-white/70 pb-2">until {newYear()}</span>
    </div>
  );
}

export function HolidayHeroContent({ code, pct }) {
  const copy = () => {
    navigator.clipboard?.writeText(code).then(() => toast.success(`Code ${code} copied`)).catch(() => toast(`Your code: ${code}`));
  };
  return (
    <div className="text-white" data-testid="holiday-hero">
      <span className="inline-flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#F5E1A4] mb-6" data-testid="holiday-hero-eyebrow">
        <Sparkles className="w-3.5 h-3.5" /> Cheers from Nassau
      </span>
      <h1 className="serif text-6xl sm:text-7xl lg:text-8xl leading-[0.9] tracking-tight" data-testid="holiday-hero-title">
        Happy New Year<br /><em className="rox-ny-title italic text-[#F5E1A4]">{newYear()}.</em>
      </h1>
      <p className="mt-8 max-w-xl text-lg text-white/85 leading-relaxed" data-testid="holiday-hero-subtitle">
        Thank you for riding with Rox Taxi Service &amp; Tours this year. Ring in {newYear()} under the palms, with safe rides to the fireworks, Junkanoo on New Year&apos;s morning and island tours across Nassau &amp; Paradise Island.
      </p>
      <NewYearCountdown />
      {code && Number(pct) > 0 && (
        <button type="button" onClick={copy} data-testid="holiday-hero-code"
          className="mt-8 group inline-flex flex-wrap items-center gap-3 rounded-2xl border border-[#D4A94A]/50 bg-white/10 backdrop-blur-md px-5 py-3 hover:bg-white/15 transition-colors">
          <Gift className="w-5 h-5 text-[#F5E1A4]" />
          <span className="text-sm text-white/90"><b className="text-[#F5E1A4]">{Number(pct)}% for members</b> · {Math.min(5, Number(pct))}% for guests with code</span>
          <span className="mono font-black tracking-widest rounded-lg bg-[#D4A94A] text-[#0B192C] px-3 py-1 text-sm">{code}</span>
          <span className="text-[11px] text-white/60 group-hover:text-white/90">Tap to copy</span>
        </button>
      )}
      <div className="mt-8 flex flex-wrap gap-4">
        <Link to="/taxi" data-testid="holiday-hero-taxi-btn"
          className="btn-shine rounded-full bg-[#E86A3C] text-white px-7 py-4 text-sm font-semibold hover:bg-[#d55a30] active:scale-95 flex items-center gap-2">
          Book your New Year&apos;s ride <ArrowRight className="w-4 h-4" />
        </Link>
        <Link to="/tours" data-testid="holiday-hero-tours-btn"
          className="rounded-full glass text-[#0B192C] px-7 py-4 text-sm font-semibold hover:bg-white active:scale-95">
          Island tours
        </Link>
      </div>
    </div>
  );
}
