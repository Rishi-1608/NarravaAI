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

export default function CharacterCard({ character, index, onSelect, selectMode = false, selected = false }) {
  const [from, to] = paletteFor(character.id);

  return (
    <motion.button
      className={`character-card ${selectMode ? "is-select-mode" : ""} ${selected ? "is-selected" : ""}`}
      onClick={() => onSelect(character.id)}
      initial={{ opacity: 0, y: 22, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.42, delay: index * 0.06, ease: [0.16, 1, 0.3, 1] }}
      whileHover={{ y: -4 }}
      whileTap={{ scale: 0.98 }}
    >
      <span className="character-avatar" style={{ background: `linear-gradient(155deg, ${from}, ${to})` }}>
        {initials(character.name)}
      </span>
      <span className="character-copy">
        <span className="character-name">{character.name}</span>
        <span className="character-snippet">{character.personality_summary}</span>
      </span>
      {selectMode ? (
        <span className={`character-card-checkbox ${selected ? "is-checked" : ""}`} aria-hidden="true">
          {selected && (
            <svg viewBox="0 0 16 16" width="11" height="11">
              <path d="M3 8.5l3.2 3L13 4" stroke="white" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          )}
        </span>
      ) : (
        <span className="character-card-arrow" aria-hidden="true">
          <svg viewBox="0 0 16 16" width="14" height="14">
            <path d="M4 8h8m0 0-3-3m3 3-3 3" stroke="currentColor" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
      )}
    </motion.button>
  );
}
