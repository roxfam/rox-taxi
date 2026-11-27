import { useMemo } from "react";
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
@keyframes rox-snow { 0% { transform: translate3d(0,-10vh,0); } 100% { transform: translate3d(var(--drift),110vh,0); } }
@keyframes rox-twinkle { 0%,100% { opacity: 1; } 50% { opacity: .35; } }
@keyframes rox-hat-sway { 0%,100% { transform: rotate(-22deg); } 50% { transform: rotate(-10deg) translateY(-1px); } }
@media (prefers-reduced-motion: reduce) { .rox-flake, .rox-bulb, .rox-hat { animation: none !important; } .rox-flake { display:none; } }
`;

export function HolidayBanner({ code, pct }) {
  return (
    <div className="relative overflow-hidden bg-[#7F1D1D] text-white text-center py-2 px-4 text-xs sm:text-sm font-semibold tracking-wide" data-testid="holiday-banner">
      <style>{CSS}</style>
      <span className="mr-2" aria-hidden>✶</span>
      Happy Holidays from all of us at Rox Taxi Service &amp; Tours — wishing you a merry, sun-filled season in the Bahamas!
      {code && Number(pct) > 0 && (
        <button type="button" data-testid="holiday-banner-code"
          onClick={() => { navigator.clipboard?.writeText(code).then(() => toast.success(`Code ${code} copied`)).catch(() => {}); }}
          className="ml-2 inline-flex items-center gap-1 rounded-full bg-white text-[#7F1D1D] px-2.5 py-0.5 font-black tracking-wider hover:bg-[#FDE68A] transition-colors">
          {Number(pct)}% off with code <span className="mono">{code}</span>
        </button>
      )}
      <span className="ml-2" aria-hidden>✶</span>
    </div>
  );
}

export function Snowfall() {
  const flakes = useMemo(() => Array.from({ length: 36 }, (_, i) => ({
    left: Math.random() * 100, size: 3 + Math.random() * 5, dur: 9 + Math.random() * 10,
    delay: -Math.random() * 18, drift: `${(Math.random() - 0.5) * 80}px`, op: 0.5 + Math.random() * 0.5, key: i,
  })), []);
  return (
    <div className="fixed inset-0 pointer-events-none z-[90] overflow-hidden" aria-hidden data-testid="holiday-snow">
      {flakes.map((f) => (
        <span key={f.key} className="rox-flake absolute top-0 rounded-full bg-white"
          style={{ left: `${f.left}%`, width: f.size, height: f.size, opacity: f.op, "--drift": f.drift,
            boxShadow: "0 0 6px rgba(148,163,184,.9)", animation: `rox-snow ${f.dur}s linear ${f.delay}s infinite` }} />
      ))}
    </div>
  );
}

const BULBS = ["#DC2626", "#16A34A", "#F59E0B", "#2563EB"];

export function HolidayLights() {
  return (
    <div className="absolute left-0 right-0 bottom-0 translate-y-1/2 h-5 pointer-events-none overflow-hidden" aria-hidden data-testid="holiday-lights">
      <div className="absolute top-1 left-0 right-0 border-t border-[#14532D]/60" />
      <div className="flex justify-between px-2">
        {Array.from({ length: 40 }, (_, i) => (
          <span key={i} className={`rox-bulb w-2 h-3 rounded-full mt-1 shrink-0 ${i > 16 ? "hidden md:block" : ""}`}
            style={{ background: BULBS[i % 4], boxShadow: `0 0 8px ${BULBS[i % 4]}`, animation: `rox-twinkle 1.6s ease-in-out ${(i % 4) * 0.4}s infinite` }} />
        ))}
      </div>
    </div>
  );
}

export function SantaHat() {
  return (
    <svg viewBox="0 0 80 64" className="rox-hat absolute -top-6 -left-4 w-14 lg:w-16 pointer-events-none z-10" aria-hidden data-testid="holiday-santa-hat"
      style={{ transformOrigin: "30% 85%", animation: "rox-hat-sway 3.2s ease-in-out infinite", filter: "drop-shadow(0 4px 4px rgba(0,0,0,.35))" }}>
      <defs>
        <linearGradient id="rhRed" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#EF4444" /><stop offset=".55" stopColor="#B91C1C" /><stop offset="1" stopColor="#7F1D1D" />
        </linearGradient>
        <radialGradient id="rhFur" cx=".4" cy=".35" r=".75">
          <stop offset="0" stopColor="#FFFFFF" /><stop offset=".7" stopColor="#F1F5F9" /><stop offset="1" stopColor="#CBD5E1" />
        </radialGradient>
        <filter id="rhFluff"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" result="n" /><feDisplacementMap in="SourceGraphic" in2="n" scale="2.5" /></filter>
      </defs>
      <path d="M10 50 C12 30 24 12 44 8 C56 6 66 12 70 22 C64 20 58 22 56 30 C54 38 56 44 60 50 Z" fill="url(#rhRed)" />
      <path d="M22 46 C26 30 36 18 50 14" stroke="#FCA5A5" strokeOpacity=".35" strokeWidth="3" fill="none" strokeLinecap="round" />
      <path d="M44 8 C56 6 66 12 70 22 C66 21 62 22 60 24 C58 16 52 10 44 8 Z" fill="#7F1D1D" opacity=".5" />
      <g filter="url(#rhFluff)">
        <rect x="4" y="46" width="62" height="14" rx="7" fill="url(#rhFur)" />
        <circle cx="70" cy="24" r="8" fill="url(#rhFur)" />
      </g>
    </svg>
  );
}
