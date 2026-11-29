import { useEffect, useState } from "react";
import Icon from "../ui/Icon.jsx";
import Button from "../ui/Button.jsx";
import { initials, sealStyle } from "../../lib/characters.js";
import "../chat/group-chat.css";
import "./universe-group-modal.css";

export default function UniverseGroupModal({ open, books, allCharacters, onClose, onCreateGroup }) {
  const [groupName, setGroupName] = useState("");
  const [selected, setSelected] = useState([]); // [{ book_id, character_id }]

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  const sections = books
    .map((b) => ({ bookId: b.id, bookTitle: b.title, characters: allCharacters.filter((c) => c.book_id === b.id) }))
    .filter((s) => s.characters.length > 0);

  const isSelected = (bookId, charId) => selected.some((c) => c.book_id === bookId && c.character_id === charId);
  const toggle = (bookId, charId) =>
    setSelected((prev) =>
      isSelected(bookId, charId) ? prev.filter((c) => !(c.book_id === bookId && c.character_id === charId)) : [...prev, { book_id: bookId, character_id: charId }]
    );

  const bookCount = new Set(selected.map((s) => s.book_id)).size;

  const handleCreate = () => {
    if (selected.length < 2) return;
    onCreateGroup(selected, groupName.trim());
    setGroupName("");
    setSelected([]);
  };

  return (
    <div className="universe-modal-overlay" onClick={onClose}>
      <div className="universe-modal" role="dialog" aria-modal="true" aria-labelledby="universe-title" onClick={(e) => e.stopPropagation()}>
        <div className="universe-modal-header">
          <div>
            <span className="eyebrow-badge">Cross-book scene</span>
            <h2 id="universe-title">Who's in the room?</h2>
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            <Icon name="close" size={16} />
          </button>
        </div>

        <div className="universe-name">
          <label className="field">
            <span className="field-label">Scene name (optional)</span>
            <input type="text" placeholder="A dinner party across centuries" value={groupName} onChange={(e) => setGroupName(e.target.value)} maxLength={80} />
          </label>
        </div>

        <div className="universe-modal-body">
          {sections.map((section) => (
            <section key={section.bookId} className="universe-book">
              <p className="universe-book-title">
                <Icon name="book" size={14} />
                <span>{section.bookTitle}</span>
              </p>
              <div className="universe-chips">
                {section.characters.map((c) => {
                  const on = isSelected(section.bookId, c.id);
                  return (
                    <button key={c.id} className={`universe-chip ${on ? "is-on" : ""}`} onClick={() => toggle(section.bookId, c.id)} aria-pressed={on}>
                      <span className="seal universe-chip-seal" style={sealStyle(`${section.bookId}:${c.id}`)}>
                        {on ? <Icon name="check" size={12} strokeWidth={2.4} /> : initials(c.name)}
                      </span>
                      <span className="universe-chip-name">{c.name}</span>
                    </button>
                  );
                })}
              </div>
            </section>
          ))}
          {sections.length === 0 && <p className="picker-empty">Upload a few books first — their characters will appear here.</p>}
        </div>

        <div className="universe-modal-footer">
          <span className="universe-footer-count">
            {selected.length} chosen{bookCount > 1 ? ` from ${bookCount} books` : ""} · at least 2
          </span>
          <Button variant="primary" size="sm" disabled={selected.length < 2} onClick={handleCreate} icon={<Icon name="users" size={14} />}>
            Start the scene
          </Button>
        </div>
      </div>
    </div>
  );
}
