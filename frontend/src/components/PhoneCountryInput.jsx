import { useEffect, useMemo, useRef, useState } from "react";
import { AsYouType, getCountries, getCountryCallingCode, parsePhoneNumberFromString } from "libphonenumber-js";

const flag = (cc) => cc.replace(/./g, (ch) => String.fromCodePoint(127397 + ch.charCodeAt(0)));
const TOP = ["BS", "US", "CA", "GB", "DE", "FR", "IT", "ES", "NL", "CN", "JP", "KR", "JM", "MX", "BR", "IN", "AU"];
const digits = (s) => String(s || "").replace(/\D/g, "");
// "+44 7911…" is valid for GB, GG, JE and IM; prefer the familiar country.
const best = (n, fallback) => {
  if (!n) return fallback;
  const hit = TOP.find((c) => getCountryCallingCode(c) === n.countryCallingCode
    && parsePhoneNumberFromString(n.nationalNumber, c)?.country === c);
  return hit || n.country || fallback;
};

function useCountryList() {
  return useMemo(() => {
    const dn = typeof Intl !== "undefined" && Intl.DisplayNames ? new Intl.DisplayNames(["en"], { type: "region" }) : null;
    const name = (c) => (dn ? dn.of(c) : c);
    const all = getCountries().map((c) => ({ c, n: name(c), code: getCountryCallingCode(c) }));
    const top = TOP.map((c) => all.find((x) => x.c === c)).filter(Boolean);
    return [...top, ...all.filter((x) => !TOP.includes(x.c)).sort((a, b) => a.n.localeCompare(b.n))];
  }, []);
}

const initial = (value, fallback) => {
  const v = String(value || "");
  const n = v.startsWith("+") ? parsePhoneNumberFromString(v) : null;
  return n?.country ? { country: best(n), local: n.formatNational() } : { country: fallback, local: v };
};

// Typed text -> nicely spaced number for the chosen country; "+44…" / "0044…" auto-switches the flag.
const shape = (raw, country) => {
  const intl = raw.trim().replace(/^00/, "+");
  if (intl.startsWith("+")) {
    const f = new AsYouType();
    const shown = f.input(`+${digits(intl)}`);
    return { country: best(f.getNumber(), f.getCountry() || country), local: shown };
  }
  return { country, local: new AsYouType(country).input(raw) };
};

const e164 = ({ local, country }) => {
  const raw = local.trim();
  if (!digits(raw)) return "";
  const n = raw.startsWith("+") ? parsePhoneNumberFromString(`+${digits(raw)}`) : parsePhoneNumberFromString(raw, country);
  return n?.number || (raw.startsWith("+") ? `+${digits(raw)}` : `+${getCountryCallingCode(country)}${digits(raw)}`);
};

// Flag + dial-code picker; formats as the guest types and reports a +E.164 number upward.
export function PhoneCountryInput({ value, onChange, testid = "phone", defaultCountry = "BS", placeholder = "Mobile number", className = "" }) {
  const list = useCountryList();
  const [st, setSt] = useState(() => initial(value, defaultCountry));
  const last = useRef(value);
  useEffect(() => {
    if (value !== last.current) { last.current = value; setSt(initial(value, defaultCountry)); }
  }, [value, defaultCountry]);
  const emit = (next) => {
    setSt(next);
    const out = e164(next);
    last.current = out;
    onChange(out);
  };
  const type = (e) => {
    let raw = e.target.value;
    // Backspace over a space/bracket would be re-added by the formatter, so drop the digit before it instead.
    if (raw.length < st.local.length && digits(raw) === digits(st.local)) raw = digits(raw).slice(0, -1);
    emit(shape(raw, st.country));
  };
  const tidy = () => {
    const n = st.local.trim().startsWith("+") ? parsePhoneNumberFromString(`+${digits(st.local)}`) : parsePhoneNumberFromString(st.local, st.country);
    if (n?.isValid() && n.country) setSt({ country: best(n), local: n.formatNational() });
  };
  return (
    <div className={`flex rounded-xl border border-[#E2E8F0] bg-white focus-within:border-[#0B3B5C] overflow-hidden ${className}`} data-testid={`${testid}-group`}>
      <select value={st.country} onChange={(e) => emit(shape(st.local, e.target.value))} aria-label="Country"
        className="shrink-0 max-w-[7.5rem] bg-[#F8FAFC] border-r border-[#E2E8F0] px-2 text-sm outline-none" data-testid={`${testid}-country`}>
        {list.map((x) => <option key={x.c} value={x.c}>{flag(x.c)} {x.n} +{x.code}</option>)}
      </select>
      <input type="tel" inputMode="tel" autoComplete="tel" value={st.local} onChange={type} onBlur={tidy}
        placeholder={placeholder} className="flex-1 min-w-0 px-3 py-2.5 text-sm outline-none bg-transparent" data-testid={testid} />
    </div>
  );
}
