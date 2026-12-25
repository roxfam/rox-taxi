import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { guideBySlug } from "../lib/seoGuides";

const PAGES = [
  { to: "/taxi", label: "Nassau taxi fares & booking" },
  { to: "/tours", label: "Nassau tours & excursions" },
  { to: "/rentals", label: "Car rentals in Nassau" },
  { to: "/travel-to-nassau", label: "Travel to Nassau guide" },
  { to: "/cruise-schedule", label: "Nassau cruise ship schedule" },
];

export default function GuideRelated({ g }) {
  const related = g.related.map(guideBySlug).filter(Boolean);
  return (
    <section className="mt-14 grid sm:grid-cols-2 gap-6" data-testid="guide-related">
      <div>
        <h2 className="serif text-2xl text-[#0B3B5C]">More Nassau guides</h2>
        <ul className="mt-3 space-y-2">
          {related.map((r) => (
            <li key={r.slug}><Link to={`/guides/${r.slug}`} className="inline-flex items-center gap-1 text-[#E86A3C] font-semibold hover:underline" data-testid={`guide-related-${r.slug}`}>{r.h1}<ChevronRight className="w-4 h-4" /></Link></li>
          ))}
        </ul>
      </div>
      <div>
        <h2 className="serif text-2xl text-[#0B3B5C]">Plan & book</h2>
        <ul className="mt-3 space-y-2">
          {PAGES.map((p) => (
            <li key={p.to}><Link to={p.to} className="inline-flex items-center gap-1 text-[#0B3B5C] hover:text-[#E86A3C]" data-testid={`guide-link-${p.to.slice(1)}`}>{p.label}<ChevronRight className="w-4 h-4" /></Link></li>
          ))}
        </ul>
      </div>
    </section>
  );
}
