import { useEffect, useRef } from "react";

const COLORS = ["#FFD98A", "#FFFFFF", "#FFB4A2", "#9BE7FF", "#F5E1A4", "#C4B5FD", "#FCA5A5"];
const SHAPES = [() => String(new Date().getMonth() === 0 ? new Date().getFullYear() : new Date().getFullYear() + 1), () => "ROX", () => "♥"];

// Sample lit pixels of a word into n target points (normalised 0..1).
function shapePoints(text, n) {
  const c = document.createElement("canvas");
  c.width = 400; c.height = 160;
  const g = c.getContext("2d");
  g.fillStyle = "#fff";
  g.font = `900 ${text.length > 2 ? 130 : 150}px Georgia, serif`;
  g.textAlign = "center"; g.textBaseline = "middle";
  g.fillText(text, 200, 86);
  const d = g.getImageData(0, 0, 400, 160).data;
  const pts = [];
  for (let y = 0; y < 160; y += 5) for (let x = 0; x < 400; x += 5) if (d[(y * 400 + x) * 4 + 3] > 128) pts.push([x / 400, y / 160]);
  const out = [];
  for (let i = 0; i < n; i++) out.push(pts[Math.floor((i / n) * pts.length)] || [Math.random(), Math.random()]);
  return out;
}

function burst(parts, x, y, scale) {
  const col = COLORS[Math.floor(Math.random() * COLORS.length)];
  const col2 = Math.random() < 0.4 ? COLORS[Math.floor(Math.random() * COLORS.length)] : col;
  const n = 70 + Math.floor(Math.random() * 50);
  const sp = (2.2 + Math.random() * 1.8) * scale;
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2 + Math.random() * 0.08;
    const v = sp * (0.55 + Math.random() * 0.45);
    parts.push({ x, y, px: x, py: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: 1, decay: 0.009 + Math.random() * 0.008,
      col: i % 2 ? col : col2, glitter: Math.random() < 0.35 });
  }
}

export default function NewYearSky() {
  const ref = useRef(null);
  useEffect(() => {
    const cv = ref.current;
    const ctx = cv.getContext("2d");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let W = 0, H = 0, raf = 0, t = 0, shape = 0, nextShapeAt = 0;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const rockets = [], parts = [];
    const mobile = () => W < 768;
    const N = 140;
    const drones = Array.from({ length: N }, () => ({ x: Math.random(), y: Math.random() * 0.4, tx: Math.random(), ty: Math.random() * 0.4, tw: Math.random() * 6 }));

    const resize = () => {
      W = cv.clientWidth; H = cv.clientHeight;
      cv.width = W * dpr; cv.height = H * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const box = () => {
      if (mobile()) return { x: W * 0.12, y: 10, w: W * 0.76, h: W * 0.3 };
      const w = Math.min(W * 0.4, 380);
      return { x: W * 0.74 - w / 2, y: 12, w, h: w / 2.5 };
    };
    const setShape = () => {
      const pts = shapePoints(SHAPES[shape % SHAPES.length](), N);
      drones.forEach((d, i) => { d.tx = pts[i][0]; d.ty = pts[i][1]; });
      shape += 1;
    };
    const scatter = () => drones.forEach((d) => { d.tx = Math.random(); d.ty = Math.random() * 0.9; });

    const launch = () => {
      rockets.push({ x: W * (0.05 + Math.random() * 0.9), y: H, vy: -(H / 85) * (0.85 + Math.random() * 0.3),
        top: H * (0.06 + Math.random() * 0.26), trail: [] });
    };

    const frame = () => {
      t += 1;
      ctx.globalCompositeOperation = "destination-out";
      ctx.fillStyle = "rgba(0,0,0,0.22)";
      ctx.fillRect(0, 0, W, H);
      ctx.globalCompositeOperation = "lighter";

      if (t >= nextShapeAt) {
        setShape();
        nextShapeAt = t + 420;
      }
      if (t === nextShapeAt - 90) scatter();
      const b = box();
      for (const d of drones) {
        d.x += (d.tx - d.x) * 0.035; d.y += (d.ty - d.y) * 0.035;
        const x = b.x + d.x * b.w, y = b.y + d.y * b.h;
        const a = 0.65 + Math.sin(t * 0.08 + d.tw) * 0.35;
        ctx.fillStyle = `rgba(190,225,255,${a * 0.18})`;
        ctx.beginPath(); ctx.arc(x, y, 4.5, 0, 6.283); ctx.fill();
        ctx.fillStyle = `rgba(235,245,255,${a})`;
        ctx.beginPath(); ctx.arc(x, y, 1.6, 0, 6.283); ctx.fill();
      }

      if (Math.random() < (mobile() ? 0.02 : 0.04)) launch();
      for (let i = rockets.length - 1; i >= 0; i--) {
        const r = rockets[i];
        r.y += r.vy; r.vy *= 0.985; r.x += Math.sin(t * 0.3 + i) * 0.3;
        ctx.fillStyle = "rgba(255,220,160,0.9)";
        ctx.beginPath(); ctx.arc(r.x, r.y, 1.6, 0, 6.283); ctx.fill();
        ctx.fillStyle = "rgba(255,180,90,0.25)";
        ctx.fillRect(r.x - 0.6, r.y, 1.2, 14);
        if (r.y <= r.top || r.vy > -1.2) { burst(parts, r.x, r.y, mobile() ? 0.8 : 1.15); rockets.splice(i, 1); }
      }
      for (let i = parts.length - 1; i >= 0; i--) {
        const p = parts[i];
        p.px = p.x; p.py = p.y;
        p.vx *= 0.975; p.vy = p.vy * 0.975 + 0.035; p.x += p.vx; p.y += p.vy;
        p.life -= p.decay;
        if (p.life <= 0) { parts.splice(i, 1); continue; }
        const a = p.glitter ? p.life * (0.4 + Math.random() * 0.6) : p.life;
        ctx.strokeStyle = p.col; ctx.globalAlpha = a; ctx.lineWidth = 1.6;
        ctx.beginPath(); ctx.moveTo(p.px, p.py); ctx.lineTo(p.x, p.y); ctx.stroke();
        ctx.globalAlpha = 1;
      }
      raf = requestAnimationFrame(frame);
    };

    resize();
    window.addEventListener("resize", resize);
    if (reduce) {
      setShape();
      drones.forEach((d) => { d.x = d.tx; d.y = d.ty; });
      const b = box();
      ctx.fillStyle = "rgba(235,245,255,.9)";
      drones.forEach((d) => { ctx.beginPath(); ctx.arc(b.x + d.x * b.w, b.y + d.y * b.h, 1.6, 0, 6.283); ctx.fill(); });
    } else {
      raf = requestAnimationFrame(frame);
    }
    const vis = () => {
      cancelAnimationFrame(raf);
      if (!document.hidden && !reduce) raf = requestAnimationFrame(frame);
    };
    document.addEventListener("visibilitychange", vis);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", vis);
    };
  }, []);
  return <canvas ref={ref} className="absolute inset-0 w-full h-full pointer-events-none" aria-hidden data-testid="holiday-sky-canvas" />;
}
