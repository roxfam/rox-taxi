// Splits pickup/drop-off places into popular spots, hotels & resorts, and Airbnb & vacation rentals.
const RENTAL_RE = /airbnb|vacation rental/i;
const HOTEL_RE = /hotel|resort|\binn\b|suites|atlantis|baha mar|sandals|melia|riu |warwick|hilton|one&only|ocean club|margaritaville|graycliff|marriott|land'or|compass point/i;

export const isRental = (label) => RENTAL_RE.test(label || "");
export const isHotel = (label) => !isRental(label) && !/golf/i.test(label || "") && HOTEL_RE.test(label || "");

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
  const hotels = [];
  const rentals = [];
  items.forEach((it) => {
    const l = labelOf(it);
    (isRental(l) ? rentals : isHotel(l) ? hotels : popular).push(it);
  });
  const az = (a, b) => labelOf(a).localeCompare(labelOf(b));
  hotels.sort(az);
  rentals.sort(az);
  return { popular, hotels, rentals };
}
