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

export default function GroupCard({ group, memberNames, index, onSelect }) {
  return (
    <motion.button
      className="group-card"
      onClick={() => onSelect(group.group_id)}
      initial={{ opacity: 0, y: 22, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.42, delay: index * 0.06, ease: [0.16, 1, 0.3, 1] }}
      whileHover={{ y: -4 }}
      whileTap={{ scale: 0.98 }}
    >
      <span className="group-card-avatars">
        {group.character_ids.slice(0, 3).map((id) => {
          const [from, to] = paletteFor(id);
          return (
            <span key={id} className="group-card-avatar" style={{ background: `linear-gradient(155deg, ${from}, ${to})` }}>
              {initials(memberNames[id] || "?")}
            </span>
          );
        })}
      </span>
      <span className="group-card-copy">
        <span className="group-card-name">{group.name}</span>
        <span className="group-card-members">{group.character_ids.map((id) => memberNames[id]).join(", ")}</span>
      </span>
    </motion.button>
  );
}
