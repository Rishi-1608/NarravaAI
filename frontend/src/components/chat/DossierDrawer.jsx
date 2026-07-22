import { AnimatePresence, motion } from "framer-motion";

export default function DossierDrawer({ character, open, onClose }) {
  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            className="drawer-scrim"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            onClick={onClose}
          />
          <motion.aside
            className="dossier-drawer glass-panel"
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", stiffness: 340, damping: 34 }}
            role="dialog"
            aria-label={`${character.name} dossier`}
          >
            <div className="dossier-drawer-head">
              <span className="eyebrow-badge">Character dossier</span>
              <button className="icon-btn" onClick={onClose} aria-label="Close dossier">
                <svg viewBox="0 0 16 16" width="14" height="14">
                  <path d="M3 3l10 10M13 3 3 13" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
                </svg>
              </button>
            </div>

            <h3>{character.name}</h3>
            {character.aliases?.length > 0 && (
              <p className="dossier-aliases">Also known as: {character.aliases.join(", ")}</p>
            )}

            <dl className="dossier-notes">
              <div>
                <dt>Personality &amp; worldview</dt>
                <dd>{character.personality_summary}</dd>
              </div>
              <div>
                <dt>Speech style &amp; demeanor</dt>
                <dd>{character.speech_style}</dd>
              </div>
              <div>
                <dt>Known backstory</dt>
                <dd>{character.known_backstory}</dd>
              </div>
              <div>
                <dt>Key relationships</dt>
                <dd>{character.key_relationships}</dd>
              </div>
              {character.unresolved_questions && (
                <div className="dossier-note-marginal">
                  <dt>Unspoken narrative dynamics</dt>
                  <dd>{character.unresolved_questions}</dd>
                </div>
              )}
            </dl>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}
