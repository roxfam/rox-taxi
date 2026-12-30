import { useEffect, useRef } from "react";
import { playCheer, playPop } from "../lib/nySound";

const COLORS = ["#FFD98A", "#FFFFFF", "#FFB4A2", "#9BE7FF", "#F5E1A4", "#C4B5FD", "#FCA5A5"];
const year = () => String(new Date().getMonth() === 0 ? new Date().getFullYear() : new Date().getFullYear() + 1);
// Drone show script: [text (\n = two lines), LED colour A, LED colour B]
const SCRIPT = [
  ["THANK YOU", [255, 205, 110], [255, 150, 175]],
  ["FOR TRAVELING\nWITH US", [130, 215, 255], [255, 236, 190]],
  [null, [196, 160, 255], [255, 210, 120]],
  ["HAPPY\nNEW YEAR", [255, 140, 170], [255, 214, 120]],
  ["@logo", [212, 169, 74], [255, 226, 160]],
  ["@away", [200, 215, 235], [255, 236, 200]],
];
const N = 820;
const CW = 600, CH = 160;

// Midnight in Nassau (EST, UTC-5). `?nyTest=20` on the URL simulates midnight 20s after page load.
const TEST_AT = (() => {
  const s = Number(new URLSearchParams(window.location.search).get("nyTest"));
  return s > 0 ? Date.now() + s * 1000 : 0;
})();
export function nassauMidnightMs() {
  return TEST_AT || Date.UTC(Number(year()), 0, 1, 5, 0, 0);
}
// null | { count: 10..1 } | { finale: true }
export function midnightPhase(now = Date.now()) {
  const rem = nassauMidnightMs() - now;
  if (rem > 10500) return null;
  if (rem > 0) return { count: Math.min(10, Math.ceil(rem / 1000)) };
  if (rem > -90000) return { finale: true };
  return null;
}

// Evenly spaced drone positions along a phrase (normalised 0..1).
function shapePoints(text, logo) {
  const c = document.createElement("canvas");
  c.width = CW; c.height = CH;
  const g = c.getContext("2d");
  if (text === "@logo" && logo) {
    const h = CH * 0.96, w = h * (logo.width / logo.height);
    g.drawImage(logo, (CW - w) / 2, (CH - h) / 2, w, h);
  } else {
  const lines = text.split("\n");
  let size = /^\d{1,2}$/.test(text) ? 150 : lines.length > 1 ? 66 : 104;
  const font = (s) => `600 ${s}px "Helvetica Neue", Arial, sans-serif`;
  g.font = font(size);
  if ("letterSpacing" in g) g.letterSpacing = `${Math.round(size * 0.12)}px`;
  const widest = Math.max(...lines.map((l) => g.measureText(l).width));
  if (widest > CW - 24) {
    size = Math.floor(size * ((CW - 24) / widest));
    g.font = font(size);
    if ("letterSpacing" in g) g.letterSpacing = `${Math.round(size * 0.12)}px`;
  }
  g.fillStyle = "#fff"; g.textAlign = "center"; g.textBaseline = "middle";
  const lh = size * 1.12;
  lines.forEach((l, k) => g.fillText(l, CW / 2, CH / 2 + (k - (lines.length - 1) / 2) * lh + 3));
  }
  const d = g.getImageData(0, 0, CW, CH).data;
  const lit = [];
  for (let y = 0; y < CH; y += 2) for (let x = 0; x < CW; x += 2) if (d[(y * CW + x) * 4 + 3] > 150) lit.push([x, y]);
  for (let i = lit.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [lit[i], lit[j]] = [lit[j], lit[i]]; }
  // Greedy blue-noise pick: keep points at least `gap` px apart, shrink gap until N fit.
  let out = [];
  for (let gap = 5; gap >= 1.5 && out.length < N; gap -= 0.5) {
    out = [];
    const grid = new Map();
    const cell = (x, y) => `${Math.floor(x / gap)},${Math.floor(y / gap)}`;
    for (const [x, y] of lit) {
      let ok = true;
      for (let ox = -1; ox <= 1 && ok; ox++) for (let oy = -1; oy <= 1 && ok; oy++) {
        const p = grid.get(`${Math.floor(x / gap) + ox},${Math.floor(y / gap) + oy}`);
        if (p && (p[0] - x) ** 2 + (p[1] - y) ** 2 < gap * gap) ok = false;
      }
      if (ok) { grid.set(cell(x, y), [x, y]); out.push([x, y]); if (out.length >= N) break; }
    }
  }
  const pts = out.map(([x, y]) => [x / CW, y / CH]);
  while (pts.length < N) pts.push(pts[pts.length % Math.max(out.length, 1)] || [0.5, 0.5]);
  return pts.sort((a, b) => a[0] - b[0]);
}

function burst(parts, x, y, scale) {
  if (parts.length > 7000) return 1;
  const col = COLORS[Math.floor(Math.random() * COLORS.length)];
  const col2 = Math.random() < 0.4 ? COLORS[Math.floor(Math.random() * COLORS.length)] : col;
  const n = 110 + Math.floor(Math.random() * 60);
  const sp = (1.3 + Math.random() * 0.9) * scale;
  // 3D shell: particles fly out on a sphere, tilted, and are projected with perspective.
  const depth = 0.6 + Math.random() * 0.8;
  const tilt = (Math.random() - 0.5) * 1.2, spin = Math.random() * 6.28;
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    const yy = 1 - (i / (n - 1)) * 2, rad = Math.sqrt(1 - yy * yy), th = golden * i + spin;
    let dx = Math.cos(th) * rad, dy = yy, dz = Math.sin(th) * rad;
    const ry = dy * Math.cos(tilt) - dz * Math.sin(tilt);
    dz = dy * Math.sin(tilt) + dz * Math.cos(tilt); dy = ry;
    const v = sp * depth * (0.85 + Math.random() * 0.15);
    parts.push({ cx: x, cy: y, X: 0, Y: 0, Z: 0, vx: dx * v, vy: dy * v, vz: dz * v, x, y, px: x, py: y, depth,
      life: 1, decay: 0.0045 + Math.random() * 0.004, col: i % 2 ? col : col2, glitter: Math.random() < 0.35 });
  }
  return depth;
}

export default function NewYearSky() {
  const ref = useRef(null);
  useEffect(() => {
    const cv = ref.current;
    const ctx = cv.getContext("2d");
    const fx = document.createElement("canvas");
    const fctx = fx.getContext("2d");
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let W = 0, H = 0, raf = 0, t = 0, step = 0, nextAt = 0, ledA = [255, 255, 255], ledB = [255, 255, 255], toA = ledA, toB = ledB;
    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const rockets = [], parts = [];
    const mobile = () => W < 768;
    const drones = Array.from({ length: N }, (_, i) => {
      const gx = (i % 60) / 60, gy = 1.25 + Math.floor(i / 60) * 0.03;
      return { x: gx, y: gy, tx: gx, ty: gy, sx: gx, sy: gy, ph: Math.random() * 6.28, delay: 0, tint: 0.85 + Math.random() * 0.15,
        z: 0.8 + Math.random() * 0.4, jx: Math.random() * 6.28, jy: Math.random() * 6.28, warm: (Math.random() - 0.5) * 18, flash: 0 };
    });
    let moveStart = 0, celebrated = true, lastCount = 0, finale = false, boost = 1, curLogo = false, curAway = false, logoK = 0, lastPop = 0;
    const logoImg = new Image();
    logoImg.src = "/drone-logo.png";

    const resize = () => {
      W = cv.clientWidth; H = cv.clientHeight;
      for (const c of [cv, fx]) { c.width = W * dpr; c.height = H * dpr; }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      fctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    const box = () => {
      if (mobile()) return { x: W * 0.03, y: 6, w: W * 0.94, h: (W * 0.94) * (CH / CW) };
      const w = Math.min(W * 0.45, 600);
      return { x: W * 0.975 - w, y: 0, w, h: w * (CH / CW) };
    };
    const nextShape = (override, fast) => {
      const [txt, a, bb] = override || SCRIPT[step % SCRIPT.length];
      const away = txt === "@away";
      // Show over: the fleet flies back down to its landing pad below the skyline, lights fading.
      const pts = away
        ? drones.map((_, i) => [(i % 60) / 60 + (Math.random() - 0.5) * 0.01, 1.35 + Math.floor(i / 60) * 0.035])
        : shapePoints(txt === "@logo" && !logoImg.complete ? "ROX" : txt || `WELCOME\n${year()}`, logoImg);
      // Each drone flies its own curved route at its own altitude, like a real fleet avoiding collisions.
      drones.forEach((d, i) => {
        d.sx = d.x; d.sy = d.y; d.tx = pts[i][0]; d.ty = pts[i][1];
        const dx = d.tx - d.sx, dy = d.ty - d.sy, dist = Math.hypot(dx, dy);
        const side = (Math.random() - 0.5) * (fast ? 0.15 : 0.5) * dist;
        d.cx = (d.sx + d.tx) / 2 - dy * side; d.cy = (d.sy + d.ty) / 2 + dx * side - (fast ? 0.04 : 0.15 + Math.random() * 0.25) * d.z;
        d.delay = fast ? pts[i][0] * 6 + Math.random() * 4 : away ? Math.random() * 90 : pts[i][0] * 55 + Math.random() * 18;
        d.dur = fast ? 26 + Math.random() * 6 : away ? 150 + Math.random() * 60 : 110 + Math.min(dist, 2) * 90 + Math.random() * 35;
      });
      toA = a; toB = bb; moveStart = t; celebrated = Boolean(fast) || away; curLogo = txt === "@logo"; curAway = away;
      if (!override) step += 1;
    };

    const launch = () => {
      rockets.push({ x: W * (0.05 + Math.random() * 0.9), y: H, vy: -(H / 140) * (0.85 + Math.random() * 0.3),
        top: H * (0.1 + Math.random() * 0.25) });
    };
    const ease = (k) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2);

    const step60 = () => {
      t += 1;
      fctx.globalCompositeOperation = "destination-out";
      fctx.fillStyle = "rgba(0,0,0,0.12)";
      fctx.fillRect(0, 0, W, H);
      fctx.globalCompositeOperation = "lighter";

      if (Math.random() < (mobile() ? 0.008 : 0.014) * boost) launch();
      if (boost > 1 && Math.random() < 0.05) for (let k = 0; k < 3; k++) launch();
      for (let i = rockets.length - 1; i >= 0; i--) {
        const r = rockets[i];
        r.y += r.vy; r.vy *= 0.992; r.x += Math.sin(t * 0.15 + i) * 0.2;
        fctx.fillStyle = "rgba(255,220,160,0.9)";
        fctx.beginPath(); fctx.arc(r.x, r.y, 1.5, 0, 6.283); fctx.fill();
        if (r.y <= r.top || r.vy > -0.8) {
          const depth = burst(parts, r.x, r.y, (mobile() ? 0.8 : 1.1) * (boost > 1 ? 1.35 : 1));
          if (t - lastPop > 7) { lastPop = t; playPop(depth, (r.x / W) * 2 - 1); }
          rockets.splice(i, 1);
        }
      }
      for (let i = parts.length - 1; i >= 0; i--) {
        const p = parts[i];
        p.px = p.x; p.py = p.y;
        p.vx *= 0.985; p.vy = p.vy * 0.985 + 0.012 * p.depth; p.vz *= 0.985;
        p.X += p.vx; p.Y += p.vy; p.Z += p.vz;
        const persp = 260 / (260 + p.Z * 2.2);
        p.x = p.cx + p.X * persp; p.y = p.cy + p.Y * persp;
        p.life -= p.decay;
        if (p.life <= 0) { parts.splice(i, 1); continue; }
        const near = Math.min(1.6, Math.max(0.35, persp * p.depth));
        fctx.strokeStyle = p.col; fctx.globalAlpha = (p.glitter ? p.life * (0.4 + Math.random() * 0.6) : p.life) * Math.min(1, 0.45 + near * 0.5);
        fctx.lineWidth = 0.6 + near * 1.3;
        fctx.beginPath(); fctx.moveTo(p.px, p.py); fctx.lineTo(p.x, p.y); fctx.stroke();
        fctx.globalAlpha = 1;
      }
    };

    let last = 0, acc = 0;
    const frame = (now) => {
      acc += Math.min(100, now - (last || now));
      last = now;
      let n = 0;
      while (acc >= 16.67 && n < 4) { step60(); acc -= 16.67; n += 1; }

      ctx.clearRect(0, 0, W, H);
      ctx.drawImage(fx, 0, 0, W, H);
      const phase = midnightPhase();
      if (phase?.count) {
        if (phase.count !== lastCount) { lastCount = phase.count; nextShape([String(phase.count), [255, 226, 160], [255, 255, 255]], true); }
        nextAt = t + 1e9; boost = 0.4;
      } else if (phase?.finale) {
        if (!finale) {
          finale = true;
          nextShape(["HAPPY\nNEW YEAR", [255, 214, 150], [255, 246, 228]], true);
          playCheer(1.8);
          for (let k = 0; k < 14; k++) launch();
        }
        nextAt = t + 1e9; boost = 9;
      } else if (lastCount || finale) {
        lastCount = 0; finale = false; boost = 1; nextAt = t;
      }
      if (t >= nextAt) { nextShape(); const cur = SCRIPT[(step - 1) % SCRIPT.length][0]; nextAt = t + (cur === "@logo" ? 720 : cur === "@away" ? 330 : 470); }
      ledA = ledA.map((v, k) => v + (toA[k] - v) * 0.025);
      ledB = ledB.map((v, k) => v + (toB[k] - v) * 0.025);
      const b0 = box();
      // The logo finale flies a little bigger and lower than the words.
      logoK += ((curLogo ? 1 : 0) - logoK) * 0.03;
      const grow = 1 + logoK * (mobile() ? 0.18 : 0.62);
      const b = { x: b0.x + (b0.w - b0.w * grow) / 2, y: b0.y + logoK * (mobile() ? 2 : 24), w: b0.w * grow, h: b0.h * grow };
      // Celebrate each finished formation with a pair of bursts on either side.
      if (t - moveStart >= 230 && !celebrated && !reduce) {
        celebrated = true;
        playCheer(0.6);
        for (const side of [-1, 1]) {
          rockets.push({ x: b.x + b.w / 2 + side * (b.w / 2 + 30 + Math.random() * 40), y: H, vy: -(H / 140), top: b.y + b.h * (0.2 + Math.random() * 0.4) });
        }
      }
      // Soft warm haze behind the fleet, so the lights sit in the same smoky sky as the fireworks.
      const haze = ctx.createRadialGradient(b.x + b.w / 2, b.y + b.h / 2, 10, b.x + b.w / 2, b.y + b.h / 2, b.w * 0.6);
      haze.addColorStop(0, "rgba(255,214,150,0.07)");
      haze.addColorStop(1, "rgba(255,214,150,0)");
      ctx.fillStyle = haze;
      ctx.fillRect(b.x - b.w * 0.2, b.y - b.h * 0.6, b.w * 1.4, b.h * 2.2);
      const sway = Math.sin(t * 0.004) * 4;
      const swell = 1 + Math.sin(t * 0.003) * 0.012;
      const holding = t - moveStart > 300 && !curAway;
      if (holding) for (let q = 0; q < 2; q++) if (Math.random() < 0.5) drones[Math.floor(Math.random() * N)].flash = 1;
      // A bright shimmer band sweeps across each finished formation.
      const sweep = holding ? ((t - moveStart - 300) * 0.006) % 1.8 - 0.4 : -9;
      ctx.globalCompositeOperation = "lighter";
      for (const d of drones) {
        const k = Math.min(1, Math.max(0, (t - moveStart - d.delay) / (d.dur || 190)));
        const e = ease(k);
        const u = 1 - e;
        const cx = d.cx ?? (d.sx + d.tx) / 2, cy = d.cy ?? (d.sy + d.ty) / 2;
        // Quadratic flight path + a small settle wobble on arrival.
        const since = t - moveStart - d.delay - (d.dur || 190);
        const settle = since > 0 && since < 90 ? Math.exp(-since / 22) * Math.sin(since * 0.35) * 0.012 : 0;
        d.x = u * u * d.sx + 2 * u * e * cx + e * e * d.tx;
        d.y = u * u * d.sy + 2 * u * e * cy + e * e * d.ty + settle;
        // GPS hover drift + gentle wind sway of the whole formation.
        const jx = Math.sin(t * 0.021 + d.jx) * 0.6 + Math.sin(t * 0.0067 + d.jy) * 0.4;
        const jy = Math.cos(t * 0.017 + d.jy) * 0.6;
        const x = b.x + b.w / 2 + (d.x - 0.5) * b.w * swell + sway * d.z + jx;
        const y = b.y + d.y * b.h + jy;
        const moving = k > 0 && k < 1;
        d.flash *= 0.9;
        const band = Math.exp(-((d.x - sweep) ** 2) / 0.003);
        const wave = 0.8 + 0.2 * Math.sin(t * 0.03 - d.x * 9);
        const a = Math.min(1, (moving ? 0.4 : wave) * d.tint + d.flash * 0.6 + band * 0.4) * (curAway ? 1 - e * 0.92 : 1);
        const mix = 0.5 + 0.5 * Math.sin(d.x * 5 + d.y * 2.5 - t * 0.018);
        let r = ledA[0] + (ledB[0] - ledA[0]) * mix + d.warm;
        let g = ledA[1] + (ledB[1] - ledA[1]) * mix;
        let bl = ledA[2] + (ledB[2] - ledA[2]) * mix - d.warm;
        if (moving) { r = r * 0.6 + 95; g = g * 0.6 + 85; bl = bl * 0.6 + 70; }
        if (d.flash > 0.05 || band > 0.05) { const f = Math.min(1, d.flash + band * 0.7); r += (255 - r) * f; g += (255 - g) * f; bl += (255 - bl) * f; }
        r = Math.round(Math.min(255, Math.max(0, r))); g = Math.round(Math.min(255, g)); bl = Math.round(Math.min(255, Math.max(0, bl)));
        const s = (mobile() ? 0.7 : 1) * d.z * (1 + band * 0.5 + d.flash * 0.3);
        if (!d.hist) d.hist = [];
        d.hist.push(x, y);
        if (d.hist.length > 16) d.hist.splice(0, 2);
        if (moving && d.hist.length >= 4) {
          // Faint light streak behind a drone in flight.
          ctx.strokeStyle = `rgba(${r},${g},${bl},${0.22 * d.tint})`;
          ctx.lineWidth = 1.1 * s;
          ctx.beginPath(); ctx.moveTo(d.hist[0], d.hist[1]);
          for (let h = 2; h < d.hist.length; h += 2) ctx.lineTo(d.hist[h], d.hist[h + 1]);
          ctx.stroke();
        }
        ctx.fillStyle = `rgba(${r},${g},${bl},${a * 0.045})`;
        ctx.beginPath(); ctx.arc(x, y, 6 * s, 0, 6.283); ctx.fill();
        ctx.fillStyle = `rgba(${r},${g},${bl},${a * 0.16})`;
        ctx.beginPath(); ctx.arc(x, y, 2.4 * s, 0, 6.283); ctx.fill();
        ctx.fillStyle = `rgba(${Math.min(255, r + 30)},${Math.min(255, g + 30)},${Math.min(255, bl + 30)},${a * 0.9})`;
        ctx.beginPath(); ctx.arc(x, y, 1.1 * s, 0, 6.283); ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
      raf = requestAnimationFrame(frame);
    };

    resize();
    window.addEventListener("resize", resize);
    if (reduce) {
      step = 2;
      nextShape();
      const b = box();
      ctx.fillStyle = "rgba(255,217,138,.95)";
      drones.forEach((d) => { ctx.beginPath(); ctx.arc(b.x + d.tx * b.w, b.y + d.ty * b.h, 1.3, 0, 6.283); ctx.fill(); });
    } else {
      raf = requestAnimationFrame(frame);
    }
    const vis = () => {
      cancelAnimationFrame(raf);
      if (!document.hidden && !reduce) { last = 0; raf = requestAnimationFrame(frame); }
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
