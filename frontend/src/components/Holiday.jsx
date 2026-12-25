import { useMemo, useRef } from "react";
import { Anchors, SantaReins } from "./SantaReins";
import { Link } from "react-router-dom";
import { ArrowRight, Gift, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { XMAS_THEMES, XmasCardArt } from "./XmasGiftArt";

export function isHolidayActive(cfg) {
  const mode = cfg?.holiday_mode || "auto";
  if (mode === "on") return true;
  if (mode === "off") return false;
  const d = new Date();
  const m = d.getMonth();
  return m === 11 || (m === 10 && d.getDate() >= 25) || (m === 0 && d.getDate() <= 6);
}

export const HOLIDAY_SLIDE = { id: "hero-holiday", holiday: true, image_url: "/holiday-hero.webp", title: "Happy Holidays." };

const CSS = `
@keyframes rox-santa-fly { 0% { transform: translate3d(-40vw,40px,0) rotate(-4deg) } 50% { transform: translate3d(55vw,-30px,0) rotate(-7deg) } 100% { transform: translate3d(130vw,10px,0) rotate(-3deg) } }
@keyframes rox-santa-bob { 0%,100% { margin-top: 0 } 50% { margin-top: 14px } }
@keyframes rox-santa-gallop { 0% { opacity:0 } 7% { opacity:1 } 25% { opacity:1 } 32% { opacity:0 } 100% { opacity:0 } }
@keyframes rox-santa-wave { 0%,100% { transform: rotate(-9deg) } 50% { transform: rotate(13deg) } }
@keyframes rox-santa-stride { 0%,100% { transform: translate(0,-3.5px) rotate(-1.2deg) } 25% { transform: translate(1px,-1px) rotate(-.3deg) } 50% { transform: translate(0,3px) rotate(1.3deg) } 75% { transform: translate(-1.5px,1px) rotate(.4deg) } }
@keyframes rox-sleigh-tug { 0%,100% { transform: translate(0,0) rotate(0) } 35% { transform: translate(3px,-1.5px) rotate(-.6deg) } 70% { transform: translate(-1px,1px) rotate(.3deg) } }
.rox-santa { position:absolute; top:12%; left:0; width:clamp(260px,42vw,640px); animation: rox-santa-fly 24s linear infinite; filter: drop-shadow(0 18px 24px rgba(0,0,0,.45)) brightness(.95); opacity:.95 }
.rox-santa .rox-santa-in { position:relative; animation: rox-santa-bob 2.6s ease-in-out infinite }
.rox-santa .rox-reins { position:absolute; inset:0; width:100%; height:100%; overflow:visible }
.rox-santa .rox-santa-run { position:relative; aspect-ratio: 1000/318 }
.rox-santa .rox-deer { position:absolute; inset:0 }
@keyframes rox-deer-float { 0%,100% { translate: 0 0 } 50% { translate: 0 var(--fy) } }
.rox-santa .rox-pair { position:absolute; inset:0; animation: rox-santa-stride var(--g) ease-in-out infinite var(--o), rox-deer-float var(--f) ease-in-out infinite var(--o) }
.rox-pair-1 { --o: -.33s; --g: 1.05s; --f: 3.4s; --fy: 5px; transform-origin: 45% 60% }
.rox-pair-2 { --o: -.14s; --g: 1s; --f: 2.9s; --fy: -4px; transform-origin: 66% 60% }
.rox-pair-3 { --o: -.52s; --g: 1.02s; --f: 3.1s; --fy: 5px; transform-origin: 88% 60% }
@keyframes rox-deer-nod { 0%,100% { transform: rotate(-4deg) } 30% { transform: rotate(-1deg) } 55% { transform: rotate(5deg) } 80% { transform: rotate(1deg) } }
.rox-santa .rox-pair img.rox-head { inset:auto; opacity:1; animation: rox-deer-nod var(--g) ease-in-out infinite var(--o) }
.rox-santa .rox-pair-1 img.rox-head { left:43.8%; top:24.53%; width:12.7%; height:32.08%; transform-origin: 48.8% 80.4% }
.rox-santa .rox-pair-2 img.rox-head { left:64.3%; top:16.67%; width:13.3%; height:33.96%; transform-origin: 54.1% 88% }
.rox-santa .rox-pair-3 img.rox-head { left:88.4%; top:4.72%; width:11.6%; height:47.17%; transform-origin: 39.7% 91.3% }
.rox-santa .rox-sleigh { position:absolute; inset:0; transform-origin: 30% 85%; animation: rox-sleigh-tug .9s ease-in-out infinite; animation-delay: -.42s }
.rox-santa img { position:absolute; inset:0; width:100%; height:100% }
.rox-santa .rox-pair img { opacity:0; animation: rox-santa-gallop var(--g) linear infinite; animation-delay: var(--o) }
.rox-santa .rox-pair img:nth-child(2) { animation-delay: calc(var(--o) - var(--g) * .75) } .rox-santa .rox-pair img:nth-child(3) { animation-delay: calc(var(--o) - var(--g) * .5) } .rox-santa .rox-pair img:nth-child(4) { animation-delay: calc(var(--o) - var(--g) * .25) }
.rox-santa .rox-sleigh .rox-hand { inset:auto; left:18%; top:0; width:6%; height:28.3%; transform-origin: 42% 88%; animation: rox-santa-wave 1.1s ease-in-out infinite }
.rox-santa::after { content:''; position:absolute; right:84%; top:70%; width:50%; height:6px; border-radius:9px; background: linear-gradient(90deg, transparent, rgba(245,225,164,.75)); filter: blur(3px) }
@media (prefers-reduced-motion: reduce) { .rox-santa, .rox-santa img, .rox-pair, .rox-sleigh { animation:none !important; } .rox-pair img:first-child, .rox-pair img.rox-head { opacity:1 } .rox-santa { left:50%; } }
@keyframes rox-hh-fall { 0% { transform: translate3d(0,-20px,0); opacity:0 } 10% { opacity:1 } 100% { transform: translate3d(var(--dx),720px,0); opacity:0 } }
@keyframes rox-hh-swing { 0%,100% { transform: rotate(-6deg) } 50% { transform: rotate(6deg) } }
@keyframes rox-hh-twinkle { 0%,100% { opacity: 1 } 50% { opacity: .3 } }
@keyframes rox-hh-hat { 0%,100% { transform: rotate(24deg) } 50% { transform: rotate(16deg) translateY(-1px) } }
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

function SantaHat() {
  return (
    <svg viewBox="0 0 80 64" aria-hidden data-testid="holiday-santa-hat"
      className="rox-hh-anim absolute pointer-events-none z-10 w-[0.78em] -top-[0.24em] -right-[0.14em]"
      style={{ transformOrigin: "30% 92%", animation: "rox-hh-hat 3.4s ease-in-out infinite", filter: "drop-shadow(0 6px 6px rgba(0,0,0,.45))" }}>
      <defs>
        <linearGradient id="hhRed" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#F87171" /><stop offset=".5" stopColor="#C81E1E" /><stop offset="1" stopColor="#6B1111" />
        </linearGradient>
        <radialGradient id="hhFur" cx=".4" cy=".35" r=".75">
          <stop offset="0" stopColor="#FFFFFF" /><stop offset=".7" stopColor="#F1F5F9" /><stop offset="1" stopColor="#CBD5E1" />
        </radialGradient>
        <filter id="hhFluff"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" result="n" /><feDisplacementMap in="SourceGraphic" in2="n" scale="2.5" /></filter>
      </defs>
      <path d="M10 50 C12 30 24 12 44 8 C56 6 66 12 70 22 C64 20 58 22 56 30 C54 38 56 44 60 50 Z" fill="url(#hhRed)" />
      <path d="M22 46 C26 30 36 18 50 14" stroke="#FCA5A5" strokeOpacity=".35" strokeWidth="3" fill="none" strokeLinecap="round" />
      <path d="M44 8 C56 6 66 12 70 22 C66 21 62 22 60 24 C58 16 52 10 44 8 Z" fill="#5B0E0E" opacity=".55" />
      <g filter="url(#hhFluff)">
        <rect x="4" y="46" width="62" height="14" rx="7" fill="url(#hhFur)" />
        <circle cx="70" cy="24" r="8" fill="url(#hhFur)" />
      </g>
    </svg>
  );
}

function FlyingSanta() {
  const runRef = useRef(null);
  return (
    <div className="rox-santa" data-testid="holiday-flying-santa"><div className="rox-santa-in"><div className="rox-santa-run" ref={runRef}>
      <div className="rox-deer">{[1, 2, 3].map((p) => (
        <div key={p} className={`rox-pair rox-pair-${p}`}>
          {[1, 2, 3, 4].map((n) => <img key={n} src={`/images/deer-body-${p}-${n}.webp`} alt="" />)}
          <img className="rox-head" src={`/images/deer-head-${p}.webp`} alt="" data-testid={`holiday-deer-head-${p}`} />
          <Anchors layer={p} />
        </div>
      ))}</div>
      <div className="rox-sleigh"><img src="/images/sleigh-base.webp" alt="" /><img className="rox-hand" src="/images/santa-hand.webp" alt="" data-testid="holiday-santa-hand" /><Anchors layer="sleigh" /></div>
      <SantaReins runRef={runRef} />
    </div></div></div>
  );
}

export function HolidayDecor() {
  return (
    <div className="absolute inset-0 overflow-hidden pointer-events-none" data-testid="holiday-decor">
      <style>{CSS}</style>
      <div className="absolute inset-0 bg-gradient-to-r from-[#0B192C]/85 via-[#0B192C]/45 to-transparent" />
      <Sparkle />
      <FlyingSanta />
      <Garland />
      <div className="hidden md:block">{ORNAMENTS.map((o) => <Ornament key={o.left} {...o} />)}</div>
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
        <Sparkles className="w-3.5 h-3.5" /> Season&apos;s greetings from Nassau
      </span>
      <h1 className="serif text-6xl sm:text-7xl lg:text-8xl leading-[0.9] tracking-tight" data-testid="holiday-hero-title">
        Happy{" "}
        <em className="italic text-[#F5E1A4]">Holiday<span className="relative inline-block">s<SantaHat /></span></em>
        <span className="block mt-3 text-4xl sm:text-5xl lg:text-6xl" data-testid="holiday-hero-newyear">&amp; a Happy <em className="italic text-[#F5E1A4]">New Year.</em></span>
      </h1>
      <p className="mt-8 max-w-xl text-lg text-white/85 leading-relaxed" data-testid="holiday-hero-subtitle">
        Happy holidays and a joyful New Year from all of us at Rox Taxi Service &amp; Tours. Celebrate the season under the palms with island rides, festive tours and Junkanoo nights across Nassau &amp; Paradise Island.
      </p>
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
        <Link to="/tours" data-testid="holiday-hero-tours-btn"
          className="btn-shine rounded-full bg-[#E86A3C] text-white px-7 py-4 text-sm font-semibold hover:bg-[#d55a30] active:scale-95 flex items-center gap-2">
          Book a holiday tour <ArrowRight className="w-4 h-4" />
        </Link>
        <Link to="/taxi" data-testid="holiday-hero-taxi-btn"
          className="rounded-full glass text-[#0B192C] px-7 py-4 text-sm font-semibold hover:bg-white active:scale-95">
          Book a Taxi
        </Link>
      </div>
      <Link to="/gift-cards?theme=xmas_santa" data-testid="holiday-hero-giftcards" className="mt-8 group flex items-center gap-4 max-w-xl">
        <div className="flex -space-x-6 shrink-0 py-2" style={{ perspective: 600 }}>
          {XMAS_THEMES.map((t, i) => (
            <div key={t.id} style={{ transform: `rotate(${(i - 1) * 8}deg)`, zIndex: 3 - i, transformStyle: "preserve-3d" }}>
              <div className="xmas-card-bounce relative overflow-hidden w-20 h-[52px] rounded-lg bg-gradient-to-br border border-white/40"
                style={{ animationDelay: `${i * 0.18}s` }} data-testid={`holiday-hero-giftcard-${t.id}`}>
                <div className={`absolute inset-0 bg-gradient-to-br ${t.grad}`} />
                <XmasCardArt motif={t.motif} />
                <span className="xmas-card-sheen pointer-events-none absolute inset-0" />
              </div>
            </div>
          ))}
        </div>
        <div className="text-sm min-w-0 flex-1">
          <div className="text-[10px] tracking-[0.25em] uppercase text-[#F5E1A4] font-bold flex flex-wrap items-center gap-2">New · Christmas gift cards <XmasCountdown /></div>
          <div className="text-white/90 group-hover:text-white">3 festive designs. Schedule it for Christmas morning. <span className="text-[#E86A3C] font-semibold whitespace-nowrap">Send one →</span></div>
        </div>
      </Link>
    </div>
  );
}


function XmasCountdown() {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const days = Math.round((new Date(now.getFullYear(), 11, 25) - today) / 86400000);
  if (days < 0 || days > 60) return null;
  return (
    <span className={`xmas-countdown inline-flex items-center gap-1 ${days > 7 ? "whitespace-nowrap rounded-full" : "rounded-lg leading-snug"} bg-[#C8102E] text-white px-2 py-0.5 tracking-normal normal-case text-[11px]`} data-testid="holiday-xmas-countdown">
      {days === 0 ? "It's Christmas Day!" : days <= 7 ? <>Order by Dec 24 for Christmas morning delivery</> : <><span className="mono font-black">{days}</span> day{days === 1 ? "" : "s"} until Christmas</>}
    </span>
  );
}

