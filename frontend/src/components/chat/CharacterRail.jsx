import { motion } from "framer-motion";

const PALETTES = [
  ["#5B4FE8", "#8B7FFF"],
  ["#D89A3D", "#F2CD8A"],
  ["#1F9C82", "#6FD4B7"],
  ["#E1483D", "#F0968E"],
];

function initials(name) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
}

function paletteFor(id) {
  let hash = 0;
  for (let i = 0; i < id.length; i++) hash = (hash * 31 + id.charCodeAt(i)) >>> 0;
  return PALETTES[hash % PALETTES.length];
}

export default function CharacterRail({ characters, activeId, onSelect, onBackToLibrary }) {
  return (
    <aside className="character-rail glass-panel">
      <button className="rail-back" onClick={onBackToLibrary} aria-label="Back to all characters" title="Back to all characters">
        <svg viewBox="0 0 16 16" width="14" height="14">
          <path d="M12 3 5 8l7 5" stroke="currentColor" strokeWidth="1.7" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      <div className="rail-list">
        {characters.map((c) => {
          const [from, to] = paletteFor(c.id);
          const active = c.id === activeId;
          return (
            <button
              key={c.id}
              className={`rail-avatar-btn ${active ? "is-active" : ""}`}
              onClick={() => onSelect(c.id)}
              title={c.name}
              aria-current={active}
            >
              <span className="rail-avatar" style={{ background: `linear-gradient(155deg, ${from}, ${to})` }}>
                {initials(c.name)}
              </span>
              {active && (
                <motion.span
                  className="rail-active-bar"
                  layoutId="rail-active-bar"
                  transition={{ type: "spring", stiffness: 500, damping: 34 }}
                />
              )}
            </button>
          );
        })}
      </div>
    </aside>
  );
}
