import { useState } from "react";
import "./universe-group-modal.css";

const PALETTES = [
  ["#5B4FE8", "#8B7FFF"],
  ["#D89A3D", "#F2CD8A"],
  ["#1F9C82", "#6FD4B7"],
  ["#E1483D", "#F0968E"],
];

function paletteFor(id) {
  let hash = 0;
  for (let i = 0; i < id.length; i++) hash = (hash * 31 + id.charCodeAt(i)) >>> 0;
  return PALETTES[hash % PALETTES.length];
}

export default function UniverseGroupModal({ open, books, allCharacters, onClose, onCreateGroup }) {
  const [groupName, setGroupName] = useState("");
  const [selectedChars, setSelectedChars] = useState([]); // Array of { book_id, character_id }

  if (!open) return null;

  // Group characters by book
  const charactersByBook = books.reduce((acc, book) => {
    const bookChars = allCharacters.filter((c) => c.book_id === book.id);
    if (bookChars.length > 0) {
      acc.push({
        bookId: book.id,
        bookTitle: book.title,
        characters: bookChars,
      });
    }
    return acc;
  }, []);

  const handleToggleChar = (bookId, charId) => {
    setSelectedChars((prev) => {
      const exists = prev.some(
        (c) => c.book_id === bookId && c.character_id === charId
      );
      if (exists) {
        return prev.filter(
          (c) => !(c.book_id === bookId && c.character_id === charId)
        );
      } else {
        return [...prev, { book_id: bookId, character_id: charId }];
      }
    });
  };

  const handleCreate = () => {
    if (selectedChars.length < 2) return;
    onCreateGroup(selectedChars, groupName.trim());
    setGroupName("");
    setSelectedChars([]);
  };

  return (
    <div className="universe-modal-overlay" onClick={onClose}>
      <div className="universe-modal" onClick={(e) => e.stopPropagation()}>
        <div className="universe-modal-header">
          <h2>🌌 Create Cross-Book Chat</h2>
          <button className="close-btn" onClick={onClose}>✕</button>
        </div>

        <input
          type="text"
          className="universe-name-input"
          placeholder="Group chat name (optional)..."
          value={groupName}
          onChange={(e) => setGroupName(e.target.value)}
        />

        <div className="universe-modal-body">
          {charactersByBook.map((section) => (
            <div key={section.bookId} className="universe-book-section">
              <div className="universe-book-title">
                <span className="book-icon">📖</span>
                <span>{section.bookTitle}</span>
              </div>
              <div className="universe-char-grid">
                {section.characters.map((c) => {
                  const isSelected = selectedChars.some(
                    (sc) => sc.book_id === section.bookId && sc.character_id === c.id
                  );
                  const [from, to] = paletteFor(c.id);
                  return (
                    <div
                      key={c.id}
                      className={`universe-char-card ${isSelected ? "selected" : ""}`}
                      onClick={() => handleToggleChar(section.bookId, c.id)}
                    >
                      <div
                        className="avatar"
                        style={{ background: `linear-gradient(135deg, ${from}, ${to})` }}
                      >
                        {c.name[0]?.toUpperCase()}
                      </div>
                      <span className="char-name" title={c.name}>{c.name}</span>
                      {isSelected && <span className="check">✓</span>}
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
          {charactersByBook.length === 0 && (
            <p style={{ color: "rgba(255,255,255,0.4)", textAlign: "center", padding: "20px 0" }}>
              Upload novels first to see their characters here.
            </p>
          )}
        </div>

        <div className="universe-modal-footer">
          <span className="universe-footer-count">
            Selected: <strong>{selectedChars.length}</strong> character(s)
          </span>
          <button
            className="universe-create-btn"
            disabled={selectedChars.length < 2}
            onClick={handleCreate}
          >
            Create Universe Chat
          </button>
        </div>
      </div>
    </div>
  );
}
