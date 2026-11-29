import { motion } from "framer-motion";
import { initials, sealStyle } from "../../lib/characters.js";

/** "Eleanor is writing…" — a quill stroke drawing itself beside their seal. */
export default function TypingIndicator({ name, sealKey }) {
  return (
    <motion.div
      className="line line-character line-typing"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.3 }}
      role="status"
      aria-live="polite"
    >
      {name ? (
        <span className="seal line-seal is-writing" style={sealStyle(sealKey || name)} aria-hidden="true">
          {initials(name)}
        </span>
      ) : (
        <span className="seal line-seal is-writing" aria-hidden="true">…</span>
      )}
      <div className="line-content">
        {name && <span className="speaker-name">{name}</span>}
        <span className="typing">
          <svg viewBox="0 0 80 16" width="80" height="16" aria-hidden="true">
            <path className="typing-stroke" d="M2 10c6-8 10 4 16-2s8-6 13 0 9 4 14-2 9-5 14 1 8 3 19-3" />
          </svg>
          <span className="typing-label">{name ? `${name.split(" ")[0]} is writing` : "Deciding who speaks"}</span>
        </span>
      </div>
    </motion.div>
  );
}
