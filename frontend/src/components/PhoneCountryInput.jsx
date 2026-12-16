import { useEffect, useMemo, useRef, useState } from "react";
import { getCountries, getCountryCallingCode, parsePhoneNumberFromString } from "libphonenumber-js";

const flag = (cc) => cc.replace(/./g, (ch) => String.fromCodePoint(127397 + ch.charCodeAt(0)));
const TOP = ["BS", "US", "CA", "GB", "DE", "FR", "IT", "ES", "NL", "CN", "JP", "KR", "JM", "MX", "BR", "IN", "AU"];

function useCountryList() {
  return useMemo(() => {
    const dn = typeof Intl !== "undefined" && Intl.DisplayNames ? new Intl.DisplayNames(["en"], { type: "region" }) : null;
    const name = (c) => (dn ? dn.of(c) : c);
    const all = getCountries().map((c) => ({ c, n: name(c), code: getCountryCallingCode(c) }));
    const top = TOP.map((c) => all.find((x) => x.c === c)).filter(Boolean);
    return [...top, ...all.filter((x) => !TOP.includes(x.c)).sort((a, b) => a.n.localeCompare(b.n))];
  }, []);
}

const initial = (value) => {
  const n = String(value || "").startsWith("+") ? parsePhoneNumberFromString(value) : null;
  return n?.country ? { country: n.country, local: n.formatNational() } : { country: "BS", local: value || "" };
};

// Flag + country dial-code picker next to the number; reports a full +E.164-style number upward.
export function PhoneCountryInput({ value, onChange, testid = "phone" }) {
  const list = useCountryList();
  const [st, setSt] = useState(() => initial(value));
  const last = useRef(value);
  useEffect(() => {
    if (value !== last.current) { last.current = value; setSt(initial(value)); }
  }, [value]);
  const emit = (next) => {
    setSt(next);
    const raw = next.local.trim();
    const out = !raw ? "" : (raw.startsWith("+") || raw.startsWith("00")) ? raw
      : (parsePhoneNumberFromString(raw, next.country)?.number || `+${getCountryCallingCode(next.country)} ${raw}`);
    last.current = out;
    onChange(out);
  };
  return (
    <div className="flex rounded-xl border border-[#E2E8F0] bg-white focus-within:border-[#0B3B5C] overflow-hidden" data-testid={`${testid}-group`}>
      <select value={st.country} onChange={(e) => emit({ ...st, country: e.target.value })} aria-label="Country"
        className="shrink-0 max-w-[7.5rem] bg-[#F8FAFC] border-r border-[#E2E8F0] px-2 text-sm outline-none" data-testid={`${testid}-country`}>
        {list.map((x) => <option key={x.c} value={x.c}>{flag(x.c)} {x.n} +{x.code}</option>)}
      </select>
      <input type="tel" inputMode="tel" autoComplete="tel" value={st.local} onChange={(e) => emit({ ...st, local: e.target.value })}
        placeholder="Mobile number" className="flex-1 min-w-0 px-3 py-3 text-sm outline-none" data-testid={testid} />
    </div>
  );
}
