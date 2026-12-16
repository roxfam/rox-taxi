import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Camera, ChevronLeft, ChevronRight } from "lucide-react";
import { api } from "../lib/api";
import { PhotoOfTheMonth } from "./PhotoOfTheMonth";
import { GuestPhotoLightbox } from "./GuestPhotoLightbox";

const resolveUrl = (u) => (u && u.startsWith("http") ? u : `${process.env.REACT_APP_BACKEND_URL}${u}`);
const uniq = (xs) => { const s = new Set(); return xs.filter((p) => !s.has(p.url) && s.add(p.url)); };

function useAutoScroll(ref, paused, count) {
  useEffect(() => {
    if (paused || count < 2) return undefined;
    const t = setInterval(() => {
      const el = ref.current;
      if (!el) return;
      const atEnd = el.scrollLeft + el.clientWidth >= el.scrollWidth - 8;
      el.scrollBy({ left: atEnd ? -el.scrollWidth : 240, behavior: "smooth" });
    }, 3500);
    return () => clearInterval(t);
  }, [ref, paused, count]);
}

const NavBtn = ({ dir, onClick }) => (
  <button type="button" onClick={onClick} aria-label={dir < 0 ? "Previous photos" : "Next photos"}
    className="w-10 h-10 rounded-full border border-[#E2E8F0] bg-white text-[#0B3B5C] grid place-items-center shadow-sm hover:bg-[#0B3B5C] hover:text-white transition-colors"
    data-testid={`home-guest-photos-${dir < 0 ? "prev" : "next"}`}>
    {dir < 0 ? <ChevronLeft className="w-5 h-5" /> : <ChevronRight className="w-5 h-5" />}
  </button>
);

// Approved guest photos (each shown once) the guest can scroll forward or back; gently auto-advances.
export default function GuestPhotoMarquee() {
  const [photos, setPhotos] = useState([]);
  const [open, setOpen] = useState(null);
  const [hold, setHold] = useState(false);
  const ref = useRef(null);
  const drop = (url) => setPhotos((xs) => xs.filter((x) => x.url !== url));
  const step = (dir) => { setHold(true); ref.current?.scrollBy({ left: dir * 240 * 2, behavior: "smooth" }); };
  useAutoScroll(ref, hold || open !== null, photos.length);
  useEffect(() => {
    api.get("/gallery").then(({ data }) => setPhotos(Array.isArray(data) ? uniq(data.filter((p) => p.category === "guests")).slice(0, 24) : [])).catch(() => setPhotos([]));
  }, []);
  return (
    <section className="py-12" data-testid="home-guest-photos">
      <div className="max-w-7xl mx-auto px-6 lg:px-10 flex flex-wrap items-end justify-between gap-4 mb-6">
        <div>
          <div className="text-xs tracking-[0.3em] uppercase text-[#D4A94A]">Guest photos</div>
          <h2 className="serif text-3xl text-[#0B3B5C] mt-1">Moments from our guests</h2>
        </div>
        <div className="flex items-center gap-2">
          {photos.length > 1 && <><NavBtn dir={-1} onClick={() => step(-1)} /><NavBtn dir={1} onClick={() => step(1)} /></>}
          <Link to="/gallery#submit" className="inline-flex items-center gap-2 rounded-full bg-[#0B3B5C] text-white px-5 py-2.5 text-sm font-semibold hover:bg-[#0B192C] transition-colors" data-testid="home-guest-photos-upload">
            <Camera className="w-4 h-4" /> Share your photo
          </Link>
        </div>
      </div>
      <PhotoOfTheMonth />
      {photos.length === 0 ? (
        <p className="max-w-7xl mx-auto px-6 lg:px-10 text-sm text-[#64748B]" data-testid="home-guest-photos-empty">Be the first to share a photo from your trip. Approved photos appear here.</p>
      ) : (
        <div ref={ref} onMouseEnter={() => setHold(true)} onMouseLeave={() => setHold(false)} onTouchStart={() => setHold(true)}
          className="max-w-7xl mx-auto px-6 lg:px-10 flex gap-4 overflow-x-auto snap-x snap-mandatory scroll-smooth pb-3 [scrollbar-width:thin]" data-testid="home-guest-photos-strip">
          {photos.map((p, i) => (
            <button type="button" key={p.id || p.url} onClick={() => setOpen(i)}
              className="relative shrink-0 snap-start w-56 h-56 rounded-2xl overflow-hidden border border-[#EFE7D5] bg-white shadow-[0_6px_18px_rgba(11,25,44,0.08)] cursor-zoom-in"
              data-testid={`home-guest-photo-${i}`}>
              <img src={resolveUrl(p.thumb || p.url)} alt={p.title || "Guest photo from a Rox trip"} loading="lazy" onError={() => drop(p.url)} onLoad={(e) => { if (e.currentTarget.naturalWidth < 50) drop(p.url); }} className="w-full h-full object-cover hover:scale-105 transition-transform duration-700" />
            </button>
          ))}
        </div>
      )}
      <GuestPhotoLightbox photos={photos} index={open} onIndex={setOpen} onClose={() => setOpen(null)} />
    </section>
  );
}
