import { useEffect } from "react";
import { AnimatePresence, motion } from "framer-motion";
import Icon from "../ui/Icon.jsx";
import { firstLetter, sealStyle } from "../../lib/characters.js";

const SECTIONS = [
  ["personality_summary", "Personality & worldview"],
  ["speech_style", "How they speak"],
  ["known_backstory", "What the book tells us"],
  ["key_relationships", "Relationships"],
];

export default function DossierDrawer({ character, open, onClose }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div className="drawer-scrim" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.25 }} onClick={onClose} />
          <motion.aside
            className="dossier"
            style={sealStyle(character.id)}
            initial={{ x: "104%" }}
            animate={{ x: 0 }}
            exit={{ x: "104%" }}
            transition={{ type: "spring", stiffness: 320, damping: 34 }}
            role="dialog"
            aria-modal="true"
            aria-label={`About ${character.name}`}
          >
            <div className="dossier-top">
              <span className="eyebrow-badge">Character dossier</span>
              <button className="icon-btn" onClick={onClose} aria-label="Close dossier" autoFocus>
                <Icon name="close" size={16} />
              </button>
            </div>

            <div className="dossier-title">
              <span className="plate-initial dossier-initial" aria-hidden="true">
                <span className="foil-text">{firstLetter(character.name)}</span>
              </span>
              <div>
                <h3>{character.name}</h3>
                {character.aliases?.length > 0 && <p className="dossier-aliases">Also called {character.aliases.join(", ")}</p>}
              </div>
            </div>

            <dl className="dossier-notes">
              {SECTIONS.map(([key, label], i) =>
                character[key] ? (
                  <motion.div key={key} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 + i * 0.06, duration: 0.4 }}>
                    <dt className="label-mono">{label}</dt>
                    <dd>{character[key]}</dd>
                  </motion.div>
                ) : null
              )}
              {character.unresolved_questions && (
                <motion.div className="dossier-marginalia" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.45, duration: 0.4 }}>
                  <dt className="label-mono">Between the lines</dt>
                  <dd>{character.unresolved_questions}</dd>
                  <p className="dossier-hint">The book hints at these but never says. Ask — they'll answer as they would.</p>
                </motion.div>
              )}
            </dl>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
