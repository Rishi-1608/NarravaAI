import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import Button from "../ui/Button.jsx";
import "./group-chat.css";

function initials(name) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
}

export default function GroupMemberPicker({
  open,
  title = "Choose characters",
  confirmLabel = "Start group chat",
  allCharacters,
  excludeIds = [],
  minSelect = 2,
  onConfirm,
  onClose,
}) {
  const [selected, setSelected] = useState([]);

  if (!open) return null;

  const pickable = allCharacters.filter((c) => !excludeIds.includes(c.id));

  const toggle = (id) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleConfirm = () => {
    onConfirm(selected);
    setSelected([]);
  };

  return (
    <AnimatePresence>
      <motion.div
        className="picker-scrim"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        onClick={onClose}
      >
        <motion.div
          className="picker-modal glass-panel"
          initial={{ opacity: 0, y: 16, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 10, scale: 0.98 }}
          transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
          onClick={(e) => e.stopPropagation()}
        >
          <div className="picker-head">
            <h3>{title}</h3>
            <button className="icon-btn" onClick={onClose} aria-label="Close">
              <svg viewBox="0 0 16 16" width="14" height="14">
                <path d="M3 3l10 10M13 3 3 13" stroke="currentColor" strokeWidth="1.6" fill="none" strokeLinecap="round" />
              </svg>
            </button>
          </div>

          {pickable.length === 0 ? (
            <p className="picker-empty">Everyone from this book is already in the group.</p>
          ) : (
            <div className="picker-list">
              {pickable.map((c) => {
                const checked = selected.includes(c.id);
                return (
                  <button
                    key={c.id}
                    type="button"
                    className={`picker-row ${checked ? "is-checked" : ""}`}
                    onClick={() => toggle(c.id)}
                  >
                    <span className="picker-avatar">{initials(c.name)}</span>
                    <span className="picker-copy">
                      <span className="picker-name">{c.name}</span>
                      <span className="picker-snippet">{c.personality_summary}</span>
                    </span>
                    <span className={`picker-checkbox ${checked ? "is-checked" : ""}`} aria-hidden="true">
                      {checked && (
                        <svg viewBox="0 0 16 16" width="11" height="11">
                          <path d="M3 8.5l3.2 3L13 4" stroke="white" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round" />
                        </svg>
                      )}
                    </span>
                  </button>
                );
              })}
            </div>
          )}

          <div className="picker-footer">
            <span className="picker-count">
              {selected.length} selected{minSelect > 1 ? ` (min ${minSelect})` : ""}
            </span>
            <div className="picker-footer-actions">
              <Button variant="ghost" size="sm" onClick={onClose}>Cancel</Button>
              <Button
                variant="primary"
                size="sm"
                disabled={selected.length < minSelect}
                onClick={handleConfirm}
              >
                {confirmLabel}
              </Button>
            </div>
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
