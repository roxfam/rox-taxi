import { Snowflake } from "lucide-react";

export const holidayDocsOn = (d = new Date()) => d.getMonth() === 11 || (d.getMonth() === 0 && d.getDate() <= 15);

const BULBS = ["#C8102E", "#D4A94A", "#1F7A4D", "#2B6CB0"];

// Festive greeting strip for quotes & invoices (Dec 1 – Jan 15).
export function HolidayDocBanner({ className = "" }) {
  if (!holidayDocsOn()) return null;
  return (
    <div className={`relative overflow-hidden rounded-2xl bg-[#0B192C] text-white px-5 py-4 print:hidden ${className}`} data-testid="holiday-doc-banner">
      <div className="absolute inset-x-0 top-0 flex justify-between px-2">
        {Array.from({ length: 22 }).map((_, i) => (
          <span key={i} className="block w-1.5 h-2.5 rounded-b-full mt-0.5 animate-pulse" style={{ background: BULBS[i % 4], animationDelay: `${(i % 5) * 0.3}s` }} />
        ))}
      </div>
      <Snowflake className="absolute right-4 bottom-2 w-10 h-10 text-white/10" />
      <div className="flex items-center gap-3 mt-1">
        <span className="flex gap-0.5 items-center" aria-hidden>
          <span className="w-3 h-1.5 rounded-full bg-[#1F7A4D] -rotate-12" /><span className="w-2 h-2 rounded-full bg-[#C8102E]" /><span className="w-3 h-1.5 rounded-full bg-[#1F7A4D] rotate-12" />
        </span>
        <div>
          <div className="serif italic text-xl text-[#D4A94A] leading-tight">Happy Holidays</div>
          <div className="text-[10px] tracking-[0.25em] uppercase text-white/70">Season's greetings from all of us at Rox Taxi Service &amp; Tours</div>
        </div>
      </div>
    </div>
  );
}
