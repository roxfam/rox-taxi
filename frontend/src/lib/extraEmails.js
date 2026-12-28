// Comma/space separated "also send to" emails <-> array.
export const parseEmails = (s) => String(s || "").split(/[\s,;]+/).map((x) => x.trim()).filter(Boolean);

export const BAD_EMAIL = (list) => list.find((e) => !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(e));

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
