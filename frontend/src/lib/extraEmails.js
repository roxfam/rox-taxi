// Comma/space separated "also send to" emails <-> array.
export const parseEmails = (s) => String(s || "").split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean);

export const BAD_EMAIL = (list) => list.find((e) => !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(e));

// Phones: split on commas/semicolons/newlines only (numbers contain spaces).
export const parsePhones = (s) => String(s || "").split(/[,;\n]+/).map((x) => x.trim()).filter(Boolean);
export const BAD_PHONE = (list) => list.find((p) => p.replace(/\D/g, "").length < 7);

// Ask which extra numbers to text the pay link to; returns array, or null if cancelled.
export function promptExtraPhones(guestPhone, saved = []) {
  const v = window.prompt(
    `Text the pay link to ${guestPhone || "(no guest phone on file)"}.\n\nAlso text other numbers? (optional, separate with commas, up to 5, e.g. +1 242 555 1234)`,
    (saved || []).join(", "),
  );
  if (v === null) return null;
  const list = parsePhones(v);
  const bad = BAD_PHONE(list);
  if (bad) {
    window.alert(`"${bad}" isn't a valid phone number`);
    return null;
  }
  return list.slice(0, 5);
}

// Ask which extra emails to include when resending; returns array, or null if cancelled.
export function promptExtraEmails(guestEmail, saved = []) {
  const v = window.prompt(
    `Send the pay link to ${guestEmail || "(no guest email on file)"}.\n\nAlso send to other emails? (optional, separate with commas, up to 5)`,
    (saved || []).join(", "),
  );
  if (v === null) return null;
  const list = parseEmails(v);
  const bad = BAD_EMAIL(list);
  if (bad) {
    window.alert(`"${bad}" isn't a valid email address`);
    return null;
  }
  return list.slice(0, 5);
}
