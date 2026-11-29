import { motion } from "framer-motion";
import Icon from "../ui/Icon.jsx";
import { firstLetter, sealStyle } from "../../lib/characters.js";

export default function CharacterCard({ character, index, onSelect, selectMode = false, selected = false, compact = false }) {
  const onPointerMove = (e) => {
    const el = e.currentTarget;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--fx", `${((e.clientX - r.left) / r.width) * 100}%`);
    el.style.setProperty("--fy", `${((e.clientY - r.top) / r.height) * 100}%`);
  };

  const name = character.name;
  // A short voice tag ("Measured", "Blunt") — but not non-answers like
  // "Not directly quoted", which non-fiction profiles often produce.
  const voice = (character.speech_style || "").split(/[.,;:(]/)[0].trim();
  const showVoice = voice && voice.length <= 32 && !/\b(not|no|never|unknown|n\/a|quoted|shown|speech is)\b/i.test(voice);

  return (
    <motion.button
      className={`plate ${compact ? "is-compact" : ""} ${selectMode ? "is-select-mode" : ""} ${selected ? "is-selected" : ""}`}
      style={sealStyle(character.id)}
      onClick={() => onSelect(character.id)}
      onPointerMove={onPointerMove}
      aria-pressed={selectMode ? selected : undefined}
      initial={{ opacity: 0, y: 26, rotateX: -8 }}
      animate={{ opacity: 1, y: 0, rotateX: 0 }}
      transition={{ duration: 0.6, delay: 0.08 + index * 0.06, ease: [0.16, 1, 0.3, 1] }}
      whileHover={{ y: -4 }}
      whileTap={{ scale: 0.985 }}
    >
      <span className="plate-foil" aria-hidden="true" />
      <span className="plate-body">
        <span className="plate-head">
          <span className="plate-initial" aria-hidden="true">
            <span className="foil-text">{firstLetter(name)}</span>
          </span>
          <span className="plate-name">{name}</span>
        </span>

        {character.aliases?.length > 0 && (
          <span className="plate-aliases">also {character.aliases.slice(0, 2).join(", ")}</span>
        )}

        <span className="plate-summary">{character.personality_summary}</span>

        <span className="plate-foot">
          <span className="label-mono plate-voice">{showVoice ? voice : ""}</span>
          {selectMode ? (
            <span className={`plate-check ${selected ? "is-checked" : ""}`} aria-hidden="true">
              {selected && <Icon name="check" size={12} strokeWidth={2.4} />}
            </span>
          ) : (
            <span className="plate-cta" aria-hidden="true">
              Talk <Icon name="send" size={13} />
            </span>
          )}
        </span>
      </span>
    </motion.button>
  );
}
