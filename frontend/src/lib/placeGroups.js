// Splits pickup/drop-off places into popular spots and Airbnb & vacation rentals.
const RENTAL_RE = /airbnb|vacation rental/i;

export const isRental = (label) => RENTAL_RE.test(label || "");

export function splitPlaces(items, labelOf = (x) => x) {
  const popular = [];
  const rentals = [];
  items.forEach((it) => (isRental(labelOf(it)) ? rentals : popular).push(it));
  rentals.sort((a, b) => labelOf(a).localeCompare(labelOf(b)));
  return { popular, rentals };
}
