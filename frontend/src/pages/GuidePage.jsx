import { Link, Navigate, useParams } from "react-router-dom";
import { ChevronRight, BookOpen } from "lucide-react";
import Seo from "../components/Seo";
import { guideBySlug, guideImage, guideOgImage } from "../lib/seoGuides";
import GuideRelated from "../components/GuideRelated";

const SITE = "https://roxtaxi.com";

function ldFor(g, url) {
  return {
    "@context": "https://schema.org",
    "@graph": [
      { "@type": "Article", "@id": `${url}#article`, headline: g.h1, description: g.description, url, inLanguage: "en",
        author: { "@id": `${SITE}/#business` }, publisher: { "@id": `${SITE}/#business` }, image: guideOgImage(g.slug),
        datePublished: "2026-12-25", dateModified: "2026-12-25",
        about: { "@type": "City", name: "Nassau", containedInPlace: { "@type": "Country", name: "Bahamas" } } },
      { "@type": "FAQPage", "@id": `${url}#faq`,
        mainEntity: g.faq.map((f) => ({ "@type": "Question", name: f.q, acceptedAnswer: { "@type": "Answer", text: f.a } })) },
      { "@type": "BreadcrumbList", itemListElement: [
        { "@type": "ListItem", position: 1, name: "Home", item: `${SITE}/` },
        { "@type": "ListItem", position: 2, name: "Guides", item: `${SITE}/guides` },
        { "@type": "ListItem", position: 3, name: g.h1, item: url },
      ] },
    ],
  };
}

function Section({ s, i }) {
  return (
    <section className="mt-12" data-testid={`guide-section-${i}`}>
      <h2 className="serif text-3xl text-[#0B3B5C]">{s.h2}</h2>
      {(s.paras || []).map((p) => <p key={p.slice(0, 24)} className="mt-4 text-[#334155] leading-relaxed">{p}</p>)}
      {s.bullets && (
        <ul className="mt-4 space-y-2 list-disc pl-5 text-[#334155]">
          {s.bullets.map((b) => <li key={b}>{b}</li>)}
        </ul>
      )}
    </section>
  );
}

export default function GuidePage() {
  const { slug } = useParams();
  const g = guideBySlug(slug);
  if (!g) return <Navigate to="/guides" replace />;
  const url = `${SITE}/guides/${g.slug}`;
  return (
    <div className="bg-[#FBF7EF] min-h-screen" data-testid="guide-page">
      <Seo title={g.title} description={g.description} keywords={g.keywords} canonical={url} ogImage={guideOgImage(g.slug)} jsonLd={ldFor(g, url)} />
      <header className="relative bg-[#0B192C] text-white py-20 sm:py-28 overflow-hidden">
        <img src={guideImage(g.slug)} alt={g.imageAlt} fetchpriority="high" className="absolute inset-0 w-full h-full object-cover" data-testid="guide-hero-image" />
        <div className="absolute inset-0 bg-gradient-to-r from-[#0B192C]/90 via-[#0B192C]/70 to-[#0B192C]/30" />
        <div className="relative max-w-4xl mx-auto px-6">
          <nav className="text-xs text-white/60 flex items-center gap-1" data-testid="guide-breadcrumb">
            <Link to="/" className="hover:text-[#D4A94A]">Home</Link><ChevronRight className="w-3 h-3" />
            <Link to="/guides" className="hover:text-[#D4A94A]">Guides</Link>
          </nav>
          <p className="mt-6 text-xs tracking-[0.3em] uppercase text-[#D4A94A] flex items-center gap-2"><BookOpen className="w-3.5 h-3.5" />{g.eyebrow}</p>
          <h1 className="serif text-4xl sm:text-5xl lg:text-6xl mt-3 leading-tight" data-testid="guide-title">{g.h1}</h1>
          <p className="mt-6 text-white/85 text-base sm:text-lg leading-relaxed max-w-3xl">{g.intro}</p>
          <Link to={g.cta.to} className="mt-8 inline-flex items-center gap-2 bg-[#E86A3C] hover:bg-[#d65d31] text-white font-semibold px-6 py-3 rounded-full transition-colors" data-testid="guide-hero-cta">
            {g.cta.label}<ChevronRight className="w-4 h-4" />
          </Link>
        </div>
      </header>
      <article className="max-w-4xl mx-auto px-6 pb-16">
        {g.sections.map((s, i) => <Section key={s.h2} s={s} i={i} />)}
        <section className="mt-14" data-testid="guide-faq">
          <h2 className="serif text-3xl text-[#0B3B5C]">Frequently asked questions</h2>
          {g.faq.map((f) => (
            <details key={f.q} className="mt-4 rounded-xl bg-white border border-[#E2E8F0] p-4">
              <summary className="font-semibold text-[#0B3B5C] cursor-pointer">{f.q}</summary>
              <p className="mt-2 text-[#334155]">{f.a}</p>
            </details>
          ))}
        </section>
        <GuideRelated g={g} />
      </article>
    </div>
  );
}
