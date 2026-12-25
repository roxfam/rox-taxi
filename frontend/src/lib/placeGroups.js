// Splits pickup/drop-off places into popular spots and Airbnb & vacation rentals.
const RENTAL_RE = /airbnb|vacation rental/i;

export const isRental = (label) => RENTAL_RE.test(label || "");

const norm = (s) => (s || "").toLowerCase().replace(/[’']/g, "").normalize("NFD").replace(/[\u0300-\u036f]/g, "");

// Every typed word must appear somewhere in the label (or extra keywords).
export function matchesPlace(label, q, keywords = []) {
  const words = norm(q).split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const hay = norm([label, ...keywords].join(" "));
  return words.every((w) => hay.includes(w));
}

export function splitPlaces(items, labelOf = (x) => x) {
  const popular = [];
  const rentals = [];
  items.forEach((it) => (isRental(labelOf(it)) ? rentals : popular).push(it));
  rentals.sort((a, b) => labelOf(a).localeCompare(labelOf(b)));
  return { popular, rentals };
}
