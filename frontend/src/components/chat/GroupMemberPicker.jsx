import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import Button from "../ui/Button.jsx";
import Icon from "../ui/Icon.jsx";
import { initials, sealStyle } from "../../lib/characters.js";
import "./group-chat.css";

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
              <Icon name="close" size={16} />
            </button>
          </div>

          {pickable.length === 0 ? (
            <p className="picker-empty">Everyone from this book is already in the scene.</p>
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
                    <span className="seal picker-avatar" style={sealStyle(c.id)}>{initials(c.name)}</span>
                    <span className="picker-copy">
                      <span className="picker-name">{c.name}</span>
                      <span className="picker-snippet">{c.personality_summary}</span>
                    </span>
                    <span className={`picker-checkbox ${checked ? "is-checked" : ""}`} aria-hidden="true">
                      {checked && (
                        <Icon name="check" size={12} strokeWidth={2.4} />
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
