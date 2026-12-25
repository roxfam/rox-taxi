import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import Seo from "../components/Seo";
import { GUIDES, GUIDE_HUB } from "../lib/seoGuides";

const URL = "https://roxtaxi.com/guides";

export default function GuidesHub() {
  return (
    <div className="bg-[#FBF7EF] min-h-screen" data-testid="guides-hub">
      <Seo title={GUIDE_HUB.title} description={GUIDE_HUB.description} canonical={URL}
        jsonLd={{ "@context": "https://schema.org", "@type": "CollectionPage", name: GUIDE_HUB.h1, url: URL,
          hasPart: GUIDES.map((g) => ({ "@type": "Article", headline: g.h1, url: `${URL}/${g.slug}` })) }} />
      <header className="bg-[#0B192C] text-white py-20">
        <div className="max-w-5xl mx-auto px-6">
          <h1 className="serif text-4xl sm:text-5xl lg:text-6xl" data-testid="guides-hub-title">{GUIDE_HUB.h1}</h1>
          <p className="mt-5 text-white/80 max-w-2xl text-base sm:text-lg">{GUIDE_HUB.intro}</p>
        </div>
      </header>
      <div className="max-w-5xl mx-auto px-6 py-14 grid sm:grid-cols-2 gap-5">
        {[...GUIDES, { slug: null, to: "/travel-to-nassau", eyebrow: "Trip planning", h1: "Travel to Nassau: the complete guide", description: "Weather, money, safety, where to stay and a one-day cruise itinerary." }].map((g) => (
          <Link key={g.slug || g.to} to={g.to || `/guides/${g.slug}`} className="group rounded-2xl bg-white border border-[#E2E8F0] p-6 hover:-translate-y-0.5 hover:shadow-lg transition-[transform,box-shadow]" data-testid={`guides-card-${g.slug || "travel"}`}>
            <p className="text-xs tracking-[0.25em] uppercase text-[#D4A94A]">{g.eyebrow}</p>
            <h2 className="serif text-2xl text-[#0B3B5C] mt-2">{g.h1}</h2>
            <p className="mt-2 text-sm text-[#64748B] line-clamp-3">{g.description}</p>
            <span className="mt-4 inline-flex items-center gap-1 text-[#E86A3C] font-semibold text-sm">Read guide<ChevronRight className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" /></span>
          </Link>
        ))}
      </div>
    </div>
  );
}
