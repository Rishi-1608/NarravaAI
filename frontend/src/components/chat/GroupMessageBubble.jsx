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

export default function GroupMessageBubble({ message }) {
  const isUser = message.role === "user";
  const [from, to] = !isUser ? paletteFor(message.characterId || message.characterName || "?") : [];

  return (
    <motion.div
      className={`bubble-row ${isUser ? "user" : "assistant"} group-row`}
      initial={{ opacity: 0, y: 10, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
    >
      {!isUser && (
        <span className="group-bubble-avatar" style={{ background: `linear-gradient(155deg, ${from}, ${to})` }}>
          {initials(message.characterName || "?")}
        </span>
      )}
      <div className={`bubble ${isUser ? "user" : "assistant"}`}>
        {!isUser && <span className="group-bubble-name">{message.characterName}</span>}
        <p>{message.content}</p>
        {!isUser && (
          <span className="chunk-stamp" title="Retrieved text passages used to ground this reply">
            {message.chunks > 0
              ? `${message.chunks} passage${message.chunks === 1 ? "" : "s"} consulted`
              : "Reasoning from character profile"}
          </span>
        )}
      </div>
    </motion.div>
  );
}
