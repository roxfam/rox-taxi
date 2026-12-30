import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Gift, Sparkles, Volume2, VolumeX } from "lucide-react";
import { toast } from "sonner";
import { nySound, onSoundChange, setSound } from "../lib/nySound";
import NewYearSky, { nassauMidnightMs } from "./NewYearSky";
import { NY_THEMES, XmasCardArt } from "./XmasGiftArt";

export function isHolidayActive(cfg) {
  const mode = cfg?.holiday_mode || "auto";
  if (mode === "on") return true;
  if (mode === "off") return false;
  const d = new Date();
  const m = d.getMonth();
  return m === 11 || (m === 10 && d.getDate() >= 25) || (m === 0 && d.getDate() <= 6);
}

export const HOLIDAY_SLIDE = {
  id: "hero-holiday", holiday: true, image_url: "/newyear-hero.webp?v=2", title: "Happy New Year.",
  // Stay on stage from 15 min before Nassau midnight until 2 min after.
  hold: () => { const r = nassauMidnightMs() - Date.now(); return r < 15 * 60000 && r > -2 * 60000; },
  get duration() { return this.hold() ? 20 * 60000 : 50000; },
};

const newYear = () => { const d = new Date(); return d.getMonth() === 0 ? d.getFullYear() : d.getFullYear() + 1; };

const CSS = `
@keyframes rox-ny-flash { 0%,100% { opacity: .15 } 8% { opacity: .55 } 18% { opacity: .25 } 52% { opacity: .1 } 60% { opacity: .45 } 72% { opacity: .2 } }
@keyframes rox-ny-ember { 0% { transform: translate3d(0,0,0); opacity: 0 } 15% { opacity: .9 } 100% { transform: translate3d(var(--dx),260px,0); opacity: 0 } }
@keyframes rox-ny-glow { 0%,100% { text-shadow: 0 0 18px rgba(245,225,164,.25) } 50% { text-shadow: 0 0 30px rgba(245,225,164,.55) } }
.rox-ny-title { animation: rox-ny-glow 3.2s ease-in-out infinite }
@media (prefers-reduced-motion: reduce) { .rox-ny-anim, .rox-ny-title { animation: none !important } }
`;

export function HolidayDecor() {
  return (
    <div className="absolute inset-0 overflow-hidden pointer-events-none" data-testid="holiday-decor">
      <style>{CSS}</style>
      <div className="rox-ny-anim absolute inset-0 mix-blend-screen" aria-hidden data-testid="holiday-firework-glow"
        style={{ background: "radial-gradient(ellipse 45% 40% at 72% 22%, rgba(255,210,140,.55), transparent 70%)", animation: "rox-ny-flash 5.5s ease-in-out infinite" }} />
      <NewYearSky />
      <div className="absolute inset-0 bg-gradient-to-r from-[#0B192C]/75 via-[#0B192C]/25 to-transparent" />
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
  const target = new Date(nassauMidnightMs());
  const ms = target - now;
  if (ms <= 0) {
    return <span className="text-sm text-[#F5E1A4] font-semibold" data-testid="holiday-ny-countdown">Cheers to {newYear()}!</span>;
  }
  if (ms > 7 * 86400000) return null;
  const parts = [[Math.floor(ms / 86400000), "days"], [Math.floor(ms / 3600000) % 24, "hrs"], [Math.floor(ms / 60000) % 60, "min"], [Math.floor(ms / 1000) % 60, "sec"]];
  return (
    <div className="mt-6 sm:mt-6 flex items-end gap-2 sm:gap-3" data-testid="holiday-ny-countdown">
      {parts.map(([v, l]) => (
        <div key={l} className="text-center rounded-xl border border-[#D4A94A]/40 bg-white/10 backdrop-blur-md px-2 sm:px-3 py-1.5 sm:py-2 min-w-[52px] sm:min-w-[62px]">
          <div className="mono text-xl sm:text-2xl font-black text-white tabular-nums">{String(v).padStart(2, "0")}</div>
          <div className="text-[10px] uppercase tracking-[0.2em] text-[#F5E1A4]">{l}</div>
        </div>
      ))}
      <span className="text-xs text-white/70 pb-2">until {newYear()}</span>
    </div>
  );
}

function SoundToggle() {
  const [on, setOn] = useState(nySound.on);
  useEffect(() => onSoundChange(setOn), []);
  const Icon = on ? Volume2 : VolumeX;
  return (
    <button type="button" onClick={() => setSound(!on)} aria-pressed={on} data-testid="holiday-sound-toggle"
      className="inline-flex items-center gap-1.5 rounded-full border border-white/30 bg-white/10 backdrop-blur-md px-3 py-1.5 text-[10px] tracking-[0.2em] uppercase text-white/90 hover:bg-white/20 transition-colors">
      <Icon className="w-3.5 h-3.5" /> {on ? "Sound on" : "Sound off"}
    </button>
  );
}

export function HolidayHeroContent({ code, pct }) {
  const copy = () => {
    navigator.clipboard?.writeText(code).then(() => toast.success(`Code ${code} copied`)).catch(() => toast(`Your code: ${code}`));
  };
  return (
    <div className="text-white" data-testid="holiday-hero">
      <div className="flex flex-wrap items-center gap-3 mb-4 sm:mb-6">
        <span className="inline-flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#F5E1A4]" data-testid="holiday-hero-eyebrow">
          <Sparkles className="w-3.5 h-3.5" /> Cheers from Nassau
        </span>
        <SoundToggle />
      </div>
      <h1 className="serif text-5xl sm:text-7xl leading-[0.9] tracking-tight" data-testid="holiday-hero-title">
        Happy New Year<br /><em className="rox-ny-title italic text-[#F5E1A4]">{newYear()}.</em>
      </h1>
      <p className="mt-5 sm:mt-6 max-w-xl text-base sm:text-lg text-white/85 leading-relaxed" data-testid="holiday-hero-subtitle">
        Thank you for riding with Rox Taxi Service &amp; Tours this year.<span className="hidden sm:inline"> Ring in {newYear()} under the palms, with safe rides to the fireworks, Junkanoo on New Year&apos;s morning and island tours across Nassau &amp; Paradise Island.</span>
      </p>
      <NewYearCountdown />
      {code && Number(pct) > 0 && (
        <button type="button" onClick={copy} data-testid="holiday-hero-code"
          className="mt-6 sm:mt-6 group inline-flex flex-wrap items-center gap-2 sm:gap-3 rounded-2xl border border-[#D4A94A]/50 bg-white/10 backdrop-blur-md px-4 sm:px-5 py-3 hover:bg-white/15 transition-colors">
          <Gift className="w-5 h-5 text-[#F5E1A4]" />
          <span className="text-sm text-white/90"><b className="text-[#F5E1A4]">{Number(pct)}% for members</b> · {Math.min(5, Number(pct))}% for guests with code</span>
          <span className="mono font-black tracking-widest rounded-lg bg-[#D4A94A] text-[#0B192C] px-3 py-1 text-sm">{code}</span>
          <span className="text-[11px] text-white/60 group-hover:text-white/90">Tap to copy</span>
        </button>
      )}
      <div className="mt-6 sm:mt-6 flex gap-3 sm:gap-4">
        <Link to="/taxi" data-testid="holiday-hero-taxi-btn"
          className="btn-shine rounded-full bg-[#E86A3C] text-white px-5 sm:px-7 py-3.5 sm:py-4 text-sm font-semibold hover:bg-[#d55a30] active:scale-95 flex items-center gap-2 whitespace-nowrap">
          Book your ride <ArrowRight className="w-4 h-4" />
        </Link>
        <Link to="/tours" data-testid="holiday-hero-tours-btn"
          className="rounded-full glass text-[#0B192C] px-5 sm:px-7 py-3.5 sm:py-4 text-sm font-semibold hover:bg-white active:scale-95 whitespace-nowrap">
          Island tours
        </Link>
      </div>
      <NewYearGiftLineup />
    </div>
  );
}

function NewYearGiftLineup() {
  return (
    <div className="mt-6 sm:mt-6 max-w-md" data-testid="holiday-ny-giftcards">
      <div className="text-[10px] tracking-[0.25em] uppercase text-[#F5E1A4] font-bold">New · New Year gift cards</div>
      <div className="mt-3 grid grid-cols-3 gap-3">
        {NY_THEMES.map((t, i) => (
          <Link key={t.id} to={`/gift-cards?theme=${t.id}`} data-testid={`holiday-ny-giftcard-${t.id}`}
            className="group block transition-transform duration-300 hover:-translate-y-1" style={{ transitionDelay: `${i * 40}ms` }}>
            <div className={`relative overflow-hidden aspect-[16/10] rounded-xl bg-gradient-to-br ${t.grad} border border-white/30 shadow-[0_12px_30px_rgba(0,0,0,0.35)]`}>
              <XmasCardArt motif={t.motif} />
              <span className="absolute left-2 bottom-1.5 text-[9px] font-black tracking-widest text-white/90">ROX GIFT</span>
            </div>
            <div className="mt-1.5 text-[11px] text-white/85 group-hover:text-white leading-tight">{t.label}</div>
          </Link>
        ))}
      </div>
    </div>
  );
}
