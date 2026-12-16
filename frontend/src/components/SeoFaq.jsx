export function SeoFaq({ eyebrow, title, intro, faqs, testid }) {
  const ld = {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: faqs.map(([q, a]) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })),
  };
  return (
    <section className="max-w-7xl mx-auto px-6 lg:px-10 pb-20" data-testid={testid}>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(ld) }} />
      <span className="text-xs tracking-[0.3em] uppercase text-[#D4A94A] font-bold">{eyebrow}</span>
      <h2 className="serif text-3xl sm:text-4xl text-[#0B3B5C] mt-2 tracking-tight">{title}</h2>
      {intro && <p className="text-sm sm:text-base text-[#475569] mt-4 max-w-4xl leading-relaxed">{intro}</p>}
      <div className="mt-8 grid md:grid-cols-2 gap-4 items-start">
        {faqs.map(([q, a], i) => (
          <details key={q} className="group rounded-2xl border border-[#E2E8F0] bg-white p-5 open:shadow-sm" data-testid={`${testid}-item-${i}`}>
            <summary className="cursor-pointer font-semibold text-[#0B3B5C] text-sm sm:text-base list-none flex justify-between gap-4">
              {q}<span className="text-[#D4A94A] transition-transform group-open:rotate-45">+</span>
            </summary>
            <p className="text-sm text-[#475569] mt-3 leading-relaxed">{a}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
