import { motion } from "framer-motion";
import { initials, sealStyle } from "../../lib/characters.js";

export default function GroupCard({ group, memberNames, index, onSelect }) {
  const ids = group.character_ids || [];
  return (
    <motion.button
      className="scene-card"
      onClick={() => onSelect(group.group_id)}
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay: index * 0.05, ease: [0.16, 1, 0.3, 1] }}
      whileHover={{ y: -3 }}
    >
      <span className="scene-seals" aria-hidden="true">
        {ids.slice(0, 4).map((id) => (
          <span key={id} className="seal scene-seal" style={sealStyle(id)}>
            {initials(memberNames[id] || id)}
          </span>
        ))}
      </span>
      <span className="scene-name">{group.name}</span>
      <span className="scene-members">{ids.map((id) => memberNames[id] || id).join(" · ")}</span>
    </motion.button>
  );
}
