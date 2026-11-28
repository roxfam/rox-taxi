// Festive gift-card art shared by the gift card page and the home holiday hero.
export const XMAS_THEMES = [
  { id: "xmas_santa", label: "Santa's Sleigh", grad: "from-[#7F1D1D] via-[#B91C1C] to-[#991B1B]", line: "Santa stopped in Nassau for you", motif: "santa" },
  { id: "xmas_tree", label: "Palm Christmas", grad: "from-[#052E16] via-[#14532D] to-[#166534]", line: "Under the palm tree this Christmas", motif: "tree" },
  { id: "xmas_snow", label: "Snow to Sun", grad: "from-[#0B192C] via-[#1E3A5F] to-[#0E7490]", line: "Trade the snow for sunshine", motif: "snow" },
];

const DOTS = [[12, 18], [78, 12], [88, 52], [22, 70], [55, 28], [66, 80], [38, 46], [92, 30], [6, 44]];

function Motif({ motif }) {
  if (motif === "tree") {
    return (
      <svg viewBox="0 0 100 100" className="absolute right-2 bottom-1 w-[42%] h-[80%] opacity-90" aria-hidden>
        <path d="M50 8 L72 40 H60 L80 66 H62 L86 92 H14 L38 66 H20 L40 40 H28 Z" fill="#22C55E" opacity=".35" />
        <path d="M50 8 L72 40 H60 L80 66 H62 L86 92 H14 L38 66 H20 L40 40 H28 Z" fill="none" stroke="#F5E1A4" strokeWidth="1.2" />
        <polygon points="50,0 53,7 60,7 54,11 56,18 50,14 44,18 46,11 40,7 47,7" fill="#F5E1A4" />
        {[[44, 34, "#F87171"], [58, 52, "#FDE68A"], [36, 60, "#FDE68A"], [64, 78, "#F87171"], [30, 84, "#93C5FD"], [52, 70, "#F87171"]].map(([x, y, c]) => <circle key={`${x}${y}`} cx={x} cy={y} r="3" fill={c} />)}
      </svg>
    );
  }
  if (motif === "santa") {
    return (
      <svg viewBox="0 0 80 64" className="absolute right-3 top-3 w-[34%] rotate-[18deg] drop-shadow-lg" aria-hidden>
        <path d="M10 50 C12 30 24 12 44 8 C56 6 66 12 70 22 C64 20 58 22 56 30 C54 38 56 44 60 50 Z" fill="#EF4444" stroke="#7F1D1D" strokeWidth="1" />
        <rect x="4" y="46" width="62" height="14" rx="7" fill="#F8FAFC" />
        <circle cx="70" cy="24" r="8" fill="#F8FAFC" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 100 100" className="absolute inset-0 w-full h-full" preserveAspectRatio="none" aria-hidden>
      <circle cx="84" cy="22" r="13" fill="#FDE68A" opacity=".9" />
      <circle cx="84" cy="22" r="20" fill="#FDE68A" opacity=".15" />
      <path d="M0 86 Q30 76 60 86 T100 84 V100 H0 Z" fill="#F8FAFC" opacity=".85" />
    </svg>
  );
}

// Decorative layer placed inside a relative, overflow-hidden card.
export function XmasCardArt({ motif }) {
  return (
    <div className="absolute inset-0 pointer-events-none overflow-hidden" aria-hidden data-testid={`xmas-art-${motif}`}>
      {DOTS.map(([x, y]) => <span key={`${x}-${y}`} className="absolute w-1 h-1 rounded-full bg-white/70" style={{ left: `${x}%`, top: `${y}%` }} />)}
      <div className="absolute top-0 bottom-0 w-3 bg-[#F5E1A4]/70" style={{ left: "62%" }} />
      <div className="absolute left-0 right-0 h-3 bg-[#F5E1A4]/70" style={{ top: "58%" }} />
      <Motif motif={motif} />
    </div>
  );
}
