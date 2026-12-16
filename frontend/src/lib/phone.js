import { parsePhoneNumberFromString } from "libphonenumber-js";

const tryParse = (text, region) => {
  const n = parsePhoneNumberFromString(text, region);
  return n && n.isValid() ? n : null;
};

// Mirror of backend phone_utils.normalize_phone: any country / format -> +E.164.
export function parsePhone(raw) {
  let s = String(raw || "").trim().replace(/\s*(?:ext\.?|x|#)\s*\d+\s*$/i, "");
  const d = s.replace(/\D/g, "");
  if (!d) return null;
  if (s.startsWith("+")) return tryParse(`+${s.replace(/\(0\)/g, "").replace(/\D/g, "")}`);
  if (d.startsWith("00")) return tryParse(`+${d.slice(2)}`);
  if (d.startsWith("011") && d.length > 11) return tryParse(`+${d.slice(3)}`);
  return tryParse(s, "BS") || tryParse(`+${d}`);
}

export function normalizePhone(raw) {
  const s = String(raw || "").trim();
  if (!s) return "";
  const n = parsePhone(s);
  if (n) return n.number;
  const d = s.replace(/\D/g, "");
  if (!d) return s;
  if (s.startsWith("+")) return `+${d}`;
  if (d.startsWith("00")) return `+${d.slice(2)}`;
  if (d.length === 7) return `+1242${d}`;
  if (d.length === 10) return `+1${d}`;
  return `+${d}`;
}

export function PhoneHint({ value, testid }) {
  if (!String(value || "").replace(/\D/g, "")) return null;
  const n = parsePhone(value);
  return n ? (
    <p className="text-[11px] text-[#059669] mt-1" data-testid={testid}>✓ Texts go to {n.formatInternational()}</p>
  ) : (
    <p className="text-[11px] text-[#D97706] mt-1" data-testid={testid}>Please add your country code, e.g. +44 7911 123456 or +1 242 555 0100, so we can text you.</p>
  );
}
