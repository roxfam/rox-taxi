import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowRight, Sparkles } from "lucide-react";
import { api, money } from "../lib/api";
import { cdn } from "../lib/img";

const PICKS = [
  { id: "junkanoo-party-bus", tag: "Junkanoo spirit", blurb: "Cowbells, goatskin drums and island rhythm \u2014 the Bahamian way to celebrate the season." },
  { id: "nassau-city-tour", tag: "Festive Nassau", blurb: "Stroll the pastel streets of downtown dressed up for the holidays with a local guide." },
  { id: "atlantis-tour", tag: "Paradise sparkle", blurb: "See Paradise Island and Atlantis in holiday mode \u2014 a bucket-list stop for the whole family." },
];

export default function HolidayTourPicks() {
  const [tours, setTours] = useState([]);
  useEffect(() => {
    api.get("/tours").then((r) => {
      const byId = Object.fromEntries(r.data.map((t) => [t.id, t]));
      setTours(PICKS.filter((p) => byId[p.id]).map((p) => ({ ...byId[p.id], ...p })));
    }).catch(() => {});
  }, []);
  if (!tours.length) return null;
  return (
    <section className="relative bg-[#0B192C] text-white py-20 overflow-hidden" data-testid="holiday-tour-picks">
      <div className="absolute -top-24 -right-24 w-96 h-96 rounded-full bg-[#B91C1C]/20 blur-3xl" aria-hidden />
      <div className="absolute -bottom-24 -left-24 w-96 h-96 rounded-full bg-[#D4A94A]/15 blur-3xl" aria-hidden />
      <div className="relative max-w-7xl mx-auto px-6 lg:px-10">
        <span className="inline-flex items-center gap-2 text-xs tracking-[0.3em] uppercase text-[#F5E1A4]"><Sparkles className="w-3.5 h-3.5" /> Holiday tour picks</span>
        <h2 className="serif text-4xl sm:text-5xl mt-4 leading-tight">Celebrate the season, <em className="italic text-[#F5E1A4]">island style.</em></h2>
        <div className="mt-12 grid md:grid-cols-3 gap-6">
          {tours.map((t, i) => (
            <motion.div key={t.id} initial={{ opacity: 0, y: 24 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true }} transition={{ duration: 0.6, delay: i * 0.12 }} className="h-full">
              <Link to={`/tours?book=${t.id}`} data-testid={`holiday-pick-${t.id}`}
                className="group h-full flex flex-col rounded-3xl overflow-hidden bg-white/5 border border-[#D4A94A]/25 hover:border-[#D4A94A]/70 transition-colors">
                <div className="relative h-56 overflow-hidden">
                  <img src={cdn(t.image || t.image_url, { w: 800 })} alt={t.name} loading="lazy" className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-700" />
                  <div className="absolute inset-0 bg-gradient-to-t from-[#0B192C] via-transparent to-transparent" />
                  <span className="absolute top-4 left-4 rounded-full bg-[#B91C1C] text-white text-[10px] font-bold tracking-[0.2em] uppercase px-3 py-1 shadow-lg">{t.tag}</span>
                </div>
                <div className="p-6 flex-1 flex flex-col">
                  <h3 className="serif text-2xl leading-snug">{t.name}</h3>
                  <p className="mt-2 text-sm text-white/70 leading-relaxed">{t.blurb}</p>
                  <div className="mt-auto pt-5 flex items-center justify-between">
                    <span className="text-sm text-white/60">from <b className="text-[#F5E1A4] text-lg">{money(t.price)}</b></span>
                    <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#E86A3C] group-hover:gap-2.5 transition-all">Book now <ArrowRight className="w-4 h-4" /></span>
                  </div>
                </div>
              </Link>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}
