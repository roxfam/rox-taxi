import { Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import Seo from "../components/Seo";
import { GUIDES, GUIDE_HUB, guideImage, guideOgImage } from "../lib/seoGuides";

const URL = "https://roxtaxi.com/guides";

export default function GuidesHub() {
  return (
    <div className="bg-[#FBF7EF] min-h-screen" data-testid="guides-hub">
      <Seo title={GUIDE_HUB.title} description={GUIDE_HUB.description} canonical={URL} ogImage={guideOgImage("hub")}
        jsonLd={{ "@context": "https://schema.org", "@type": "CollectionPage", name: GUIDE_HUB.h1, url: URL,
          hasPart: GUIDES.map((g) => ({ "@type": "Article", headline: g.h1, url: `${URL}/${g.slug}` })) }} />
      <header className="relative bg-[#0B192C] text-white py-20 sm:py-28 overflow-hidden">
        <img src={guideImage("hub")} alt={GUIDE_HUB.imageAlt} fetchpriority="high" className="absolute inset-0 w-full h-full object-cover" data-testid="guides-hub-image" />
        <div className="absolute inset-0 bg-gradient-to-r from-[#0B192C]/90 via-[#0B192C]/65 to-[#0B192C]/20" />
        <div className="relative max-w-5xl mx-auto px-6">
          <h1 className="serif text-4xl sm:text-5xl lg:text-6xl" data-testid="guides-hub-title">{GUIDE_HUB.h1}</h1>
          <p className="mt-5 text-white/80 max-w-2xl text-base sm:text-lg">{GUIDE_HUB.intro}</p>
        </div>
      </header>
      <div className="max-w-5xl mx-auto px-6 py-14 grid sm:grid-cols-2 gap-5">
        {[...GUIDES, { slug: null, to: "/travel-to-nassau", img: "hub", imageAlt: GUIDE_HUB.imageAlt, eyebrow: "Trip planning", h1: "Travel to Nassau: the complete guide", description: "Weather, money, safety, where to stay and a one-day cruise itinerary." }].map((g) => (
          <Link key={g.slug || g.to} to={g.to || `/guides/${g.slug}`} className="group rounded-2xl bg-white border border-[#E2E8F0] overflow-hidden hover:-translate-y-0.5 hover:shadow-lg transition-[transform,box-shadow]" data-testid={`guides-card-${g.slug || "travel"}`}>
            <img src={guideImage(g.slug || g.img)} alt={g.imageAlt} loading="lazy" className="w-full h-44 object-cover group-hover:scale-[1.03] transition-transform duration-500" />
            <div className="p-6">
            <p className="text-xs tracking-[0.25em] uppercase text-[#D4A94A]">{g.eyebrow}</p>
            <h2 className="serif text-2xl text-[#0B3B5C] mt-2">{g.h1}</h2>
            <p className="mt-2 text-sm text-[#64748B] line-clamp-3">{g.description}</p>
            <span className="mt-4 inline-flex items-center gap-1 text-[#E86A3C] font-semibold text-sm">Read guide<ChevronRight className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" /></span>
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
