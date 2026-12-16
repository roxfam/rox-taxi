import { useEffect, useRef } from "react";

// Anchor points (% of the sleigh-team artwork) on each moving layer.
export const ANCHORS = {
  sleigh: { s1: [30.6, 48.11], s2: [30.4, 50.63] },
  1: { a1: [37.2, 52.83], a2: [37.2, 55.35], b1: [49.8, 55.97], b2: [50.5, 60.69] },
  2: { c1: [55.6, 56.92], c2: [55.6, 61.64], d1: [71.6, 55.66], d2: [72.0, 57.86] },
  3: { e1: [77.2, 55.03], e2: [77.2, 57.86] },
};
const ROPES = [["s1", "a1"], ["s2", "a2"], ["b1", "c1"], ["b2", "c2"], ["d1", "e1"], ["d2", "e2"]];

export const Anchors = ({ layer }) => Object.entries(ANCHORS[layer]).map(([id, [x, y]]) => (
  <i key={id} data-anchor={id} style={{ position: "absolute", left: `${x}%`, top: `${y}%`, width: 0, height: 0 }} />
));

// Leather reins redrawn every frame between the sleigh and each reindeer pair, sagging as the gap changes.
export function SantaReins({ runRef }) {
  const pathRefs = useRef([]);
  useEffect(() => {
    let raf;
    const rest = {};
    const tick = () => {
      const run = runRef.current;
      if (run) {
        const box = run.getBoundingClientRect();
        const pt = (id) => {
          const r = run.querySelector(`[data-anchor="${id}"]`)?.getBoundingClientRect();
          return r ? [r.left - box.left, r.top - box.top] : null;
        };
        const k = box.width / 1000;
        ROPES.forEach(([a, b], i) => {
          const p = pt(a), q = pt(b), el = pathRefs.current[i];
          if (!p || !q || !el) return;
          const len = Math.hypot(q[0] - p[0], q[1] - p[1]);
          rest[i] = rest[i] || len;
          const sag = k * 1.5 + Math.max(0, rest[i] - len) * 0.9;
          el.setAttribute("d", `M${p[0]},${p[1]} Q${(p[0] + q[0]) / 2},${(p[1] + q[1]) / 2 + sag} ${q[0]},${q[1]}`);
          el.setAttribute("stroke-width", String(Math.max(1, k * 2.2)));
        });
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [runRef]);
  return (
    <svg className="rox-reins" aria-hidden data-testid="holiday-reins">
      {ROPES.map((_, i) => <path key={i} ref={(el) => { pathRefs.current[i] = el; }} fill="none" stroke="#4a3b22" strokeLinecap="round" />)}
    </svg>
  );
}
