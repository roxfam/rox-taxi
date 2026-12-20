import { UserPlus, ArrowUpRight } from "lucide-react";
import { money } from "../lib/api";

// Guest checkout nudge: shows the extra saving a free account would unlock on this booking.
export function MemberUpsell({ extra, memberAmt }) {
  if (!(extra >= 1)) return null;
  return (
    <div className="rounded-xl border border-[#D4A94A]/50 bg-gradient-to-br from-[#FEF9E7] to-white p-4 text-[#0B3B5C]" data-testid="member-upsell">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#0B3B5C] text-[#F5E1A4]"><UserPlus className="h-4 w-4" /></span>
        <div className="min-w-0">
          <div className="text-sm font-bold" data-testid="member-upsell-amount">Save {money(extra)} more with a free account</div>
          <p className="mt-0.5 text-xs text-[#475569]">
            Members get 10% off ({money(memberAmt)} on this booking) instead of the 5% guest rate. Sign up with the same email you use here, then come back and confirm.
          </p>
          <a href="/signup" target="_blank" rel="noopener noreferrer" data-testid="member-upsell-signup-link"
            className="mt-2 inline-flex items-center gap-1 rounded-full bg-[#0B3B5C] px-4 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#0B192C]">
            Create free account <ArrowUpRight className="h-3.5 w-3.5" />
          </a>
          <span className="mt-1 block text-[11px] text-[#64748B] sm:ml-2 sm:mt-0 sm:inline">Opens in a new tab, so this booking stays put</span>
        </div>
      </div>
    </div>
  );
}
