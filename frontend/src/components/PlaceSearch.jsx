import { Search, X } from "lucide-react";

// Small "type to filter" box shown above a From/To place menu.
export default function PlaceSearch({ value, onChange, onEnter, count, testid }) {
  return (
    <div className="relative mb-2">
      <Search className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[#94a3b8]" />
      <input
        type="text"
        inputMode="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); onEnter(); } }}
        placeholder="Type to search places…"
        aria-label="Search places"
        className="w-full rounded-xl border border-[#E2E8F0] bg-[#FBF7EF] pl-8 pr-20 py-2 text-xs text-[#0B3B5C] focus:border-[#D4A94A] focus:outline-none focus:ring-2 focus:ring-[#D4A94A]/20"
        data-testid={`${testid}-search`}
      />
      {value && (
        <span className="absolute right-2 top-1/2 -translate-y-1/2 flex items-center gap-1 text-[10px] text-[#64748B]" data-testid={`${testid}-search-count`}>
          {count} found
          <button type="button" onClick={() => onChange("")} className="p-0.5 rounded hover:bg-[#EFE7D5]" aria-label="Clear search" data-testid={`${testid}-search-clear`}>
            <X className="w-3 h-3" />
          </button>
        </span>
      )}
    </div>
  );
}
