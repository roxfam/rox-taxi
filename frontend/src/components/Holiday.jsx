import { useMemo } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowRight, Gift, Sparkles } from "lucide-react";
import { toast } from "sonner";

export function isHolidayActive(cfg) {
  const mode = cfg?.holiday_mode || "auto";
  if (mode === "on") return true;
  if (mode === "off") return false;
  const d = new Date();
  const m = d.getMonth();
  return m === 11 || (m === 0 && d.getDate() <= 6);
}

const CSS = `
@keyframes rox-hh-fall { 0% { transform: translate3d(0,-20px,0); opacity:0 } 10% { opacity:1 } 100% { transform: translate3d(var(--dx),720px,0); opacity:0 } }
@keyframes rox-hh-swing { 0%,100% { transform: rotate(-6deg) } 50% { transform: rotate(6deg) } }
@keyframes rox-hh-twinkle { 0%,100% { opacity: 1 } 50% { opacity: .3 } }
@media (prefers-reduced-motion: reduce) { .rox-hh-anim { animation: none !important } }
`;

const BULBS = ["#E11D48", "#D4A94A", "#16A34A", "#F5E1A4"];

function Garland() {
  return (
    <svg viewBox="0 0 1200 70" preserveAspectRatio="none" className="absolute top-0 left-0 w-full h-14 sm:h-16 pointer-events-none" aria-hidden>
      <path d="M0 6 Q150 60 300 10 T600 10 T900 10 T1200 6" stroke="#14532D" strokeWidth="9" fill="none" strokeLinecap="round" />
      <path d="M0 6 Q150 60 300 10 T600 10 T900 10 T1200 6" stroke="#166534" strokeWidth="3" strokeDasharray="2 7" fill="none" />
      {Array.from({ length: 24 }, (_, i) => {
        const x = 25 + i * 48;
        const seg = (x % 300) / 300;
        const y = 8 + Math.sin(seg * Math.PI) * 26;
        return <circle key={i} className="rox-hh-anim" cx={x} cy={y + 8} r="5" fill={BULBS[i % 4]}
          style={{ filter: `drop-shadow(0 0 6px ${BULBS[i % 4]})`, animation: `rox-hh-twinkle 1.8s ease-in-out ${(i % 4) * 0.45}s infinite` }} />;
      })}
    </svg>
  );
}

function Ornament({ left, len, color, size, delay }) {
  return (
    <div className="rox-hh-anim absolute top-0 pointer-events-none" aria-hidden
      style={{ left, transformOrigin: "top center", animation: `rox-hh-swing 4.5s ease-in-out ${delay}s infinite` }}>
      <div className="mx-auto w-px bg-[#D4A94A]/70" style={{ height: len }} />
      <div className="mx-auto w-2.5 h-2 rounded-sm bg-gradient-to-b from-[#F5E1A4] to-[#A88235]" />
      <div className="rounded-full -mt-0.5" style={{ width: size, height: size,
        background: `radial-gradient(circle at 32% 30%, rgba(255,255,255,.85), ${color} 38%, rgba(0,0,0,.55) 100%)`,
        boxShadow: `0 10px 24px rgba(0,0,0,.45), 0 0 18px ${color}55` }} />
    </div>
  );
}

function Sparkle() {
  const flakes = useMemo(() => Array.from({ length: 26 }, (_, i) => ({
    key: i, left: Math.random() * 100, size: 2 + Math.random() * 4, dur: 8 + Math.random() * 8,
    delay: -Math.random() * 14, dx: `${(Math.random() - 0.5) * 60}px`,
  })), []);
  return flakes.map((f) => (
    <span key={f.key} aria-hidden className="rox-hh-anim absolute top-0 rounded-full bg-white pointer-events-none"
      style={{ left: `${f.left}%`, width: f.size, height: f.size, "--dx": f.dx, boxShadow: "0 0 8px rgba(255,255,255,.9)",
        animation: `rox-hh-fall ${f.dur}s linear ${f.delay}s infinite` }} />
  ));
}

const ORNAMENTS = [
  { left: "6%", len: 70, color: "#B91C1C", size: 42, delay: 0 },
  { left: "17%", len: 120, color: "#D4A94A", size: 30, delay: 0.8 },
  { left: "71%", len: 95, color: "#D4A94A", size: 46, delay: 0.4 },
  { left: "83%", len: 150, color: "#B91C1C", size: 34, delay: 1.2 },
  { left: "93%", len: 60, color: "#15803D", size: 28, delay: 0.6 },
];

export function HolidayHero({ code, pct }) {
  const copy = () => {
    navigator.clipboard?.writeText(code).then(() => toast.success(`Code ${code} copied`)).catch(() => toast(`Your code: ${code}`));
  };
  return (
    <section className="relative overflow-hidden bg-[#0B192C] text-white" data-testid="holiday-hero">
      <style>{CSS}</style>
      <img src="/holiday-hero.webp" alt="Palm trees and a Christmas tree glowing on a Nassau beach" className="absolute inset-0 w-full h-full object-cover" />
      <div className="absolute inset-0 bg-gradient-to-r from-[#0B192C] via-[#0B192C]/75 to-[#0B192C]/10" />
      <div className="absolute inset-0 bg-gradient-to-t from-[#0B192C] via-transparent to-transparent" />
      <Sparkle />
      <Garland />
      <div className="hidden md:block">{ORNAMENTS.map((o) => <Ornament key={o.left} {...o} />)}</div>
      <div className="relative max-w-7xl mx-auto px-6 lg:px-10 pt-28 pb-24 sm:pt-32 sm:pb-28">
        <motion.div initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.8 }} className="max-w-2xl">
          <span className="inline-flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#F5E1A4] mb-6" data-testid="holiday-hero-eyebrow">
            <Sparkles className="w-3.5 h-3.5" /> Season&apos;s greetings from Nassau
          </span>
          <h1 className="serif text-5xl sm:text-6xl lg:text-7xl leading-[0.95] tracking-tight" data-testid="holiday-hero-title">
            Happy <em className="italic bg-clip-text text-transparent" style={{ backgroundImage: "linear-gradient(135deg,#F5E1A4,#D4A94A 55%,#E86A3C)" }}>Holidays.</em>
          </h1>
          <p className="mt-6 text-base sm:text-lg text-white/85 leading-relaxed max-w-xl" data-testid="holiday-hero-subtitle">
            Merry Christmas from all of us at Rox Taxi Service &amp; Tours. Celebrate the season under the palms with island rides, festive tours and Junkanoo nights across Nassau &amp; Paradise Island.
          </p>
          {code && Number(pct) > 0 && (
            <button type="button" onClick={copy} data-testid="holiday-hero-code"
              className="mt-8 group inline-flex items-center gap-3 rounded-2xl border border-[#D4A94A]/50 bg-white/10 backdrop-blur-md px-5 py-3 hover:bg-white/15 transition-colors">
              <Gift className="w-5 h-5 text-[#F5E1A4]" />
              <span className="text-sm text-white/90"><b className="text-[#F5E1A4]">{Number(pct)}% off</b> with code</span>
              <span className="mono font-black tracking-widest rounded-lg bg-[#D4A94A] text-[#0B192C] px-3 py-1 text-sm">{code}</span>
              <span className="text-[11px] text-white/60 group-hover:text-white/90">Tap to copy</span>
            </button>
          )}
          <div className="mt-8 flex flex-wrap gap-4">
            <Link to="/tours" data-testid="holiday-hero-tours-btn"
              className="btn-shine rounded-full bg-[#E86A3C] text-white px-7 py-4 text-sm font-semibold hover:bg-[#d55a30] active:scale-95 flex items-center gap-2">
              Book a holiday tour <ArrowRight className="w-4 h-4" />
            </Link>
            <Link to="/taxi" data-testid="holiday-hero-taxi-btn"
              className="rounded-full glass text-[#0B192C] px-7 py-4 text-sm font-semibold hover:bg-white active:scale-95">
              Book a Taxi
            </Link>
          </div>
        </motion.div>
      </div>
    </section>
  );
}
