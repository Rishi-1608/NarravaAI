import { useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import "./bookshelf.css";

// Helper to generate a consistent, beautiful color palette for any book title
function getBookStyle(title = "") {
  let hash = 0;
  for (let i = 0; i < title.length; i++) {
    hash = title.charCodeAt(i) + ((hash << 5) - hash);
  }

  const hues = [
    { name: "crimson", bg: "linear-gradient(145deg, #7c1a20, #400c10)", accent: "#e88086", foil: "#f6d38a" },
    { name: "emerald", bg: "linear-gradient(145deg, #124d3b, #07261d)", accent: "#5ae6b8", foil: "#dcf3ee" },
    { name: "midnight", bg: "linear-gradient(145deg, #1c274c, #0a0f24)", accent: "#7f98ff", foil: "#d3dbff" },
    { name: "amber", bg: "linear-gradient(145deg, #7c4d12, #3d2305)", accent: "#f5b759", foil: "#fce9c8" },
    { name: "violet", bg: "linear-gradient(145deg, #4c1d70, #220b36)", accent: "#c67fff", foil: "#ebd3ff" },
    { name: "slate", bg: "linear-gradient(145deg, #2b333e, #13181f)", accent: "#94a8c0", foil: "#e2e9f3" },
  ];

  const index = Math.abs(hash) % hues.length;
  return hues[index];
}

export default function Bookshelf({ books = [], onSelectBook, onDeleteBook, onUploadClick }) {
  const [filter, setFilter] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  const filteredBooks = useMemo(() => {
    if (!filter.trim()) return books;
    return books.filter((b) => b.title.toLowerCase().includes(filter.toLowerCase()));
  }, [books, filter]);

  if (!books || books.length === 0) {
    return null;
  }

  const handleDelete = (e, bookId) => {
    e.stopPropagation();
    if (confirmDeleteId === bookId) {
      onDeleteBook && onDeleteBook(bookId);
      setConfirmDeleteId(null);
    } else {
      setConfirmDeleteId(bookId);
    }
  };

  return (
    <section className="bookshelf-section">
      <div className="bookshelf-header">
        <div className="bookshelf-title-group">
          <span className="bookshelf-badge">Manuscript Archives</span>
          <h2>Your Personal Bookshelf</h2>
        </div>

        {books.length > 3 && (
          <div className="bookshelf-search">
            <svg viewBox="0 0 20 20" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="8.5" cy="8.5" r="5.5" />
              <path d="M12.5 12.5L16 16" />
            </svg>
            <input
              type="text"
              placeholder="Search shelf..."
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            />
          </div>
        )}
      </div>

      <div className="bookshelf-stage">
        <div className="books-rack">
          <AnimatePresence>
            {filteredBooks.map((b, i) => {
              const style = getBookStyle(b.title);
              const dateStr = new Date(b.created_at + "Z").toLocaleDateString(undefined, {
                month: "short",
                day: "numeric",
                year: "numeric",
              });
              const isConfirming = confirmDeleteId === b.id;

              return (
                <motion.div
                  key={b.id}
                  className="book-spine-card"
                  initial={{ opacity: 0, y: 20, rotateY: -10 }}
                  animate={{ opacity: 1, y: 0, rotateY: 0 }}
                  exit={{ opacity: 0, scale: 0.9 }}
                  transition={{ duration: 0.4, delay: i * 0.05 }}
                  onClick={() => onSelectBook(b.id)}
                  style={{ "--book-bg": style.bg, "--book-accent": style.accent, "--book-foil": style.foil }}
                >
                  <button
                    className={`book-delete-btn ${isConfirming ? "confirming" : ""}`}
                    onClick={(e) => handleDelete(e, b.id)}
                    onMouseLeave={() => setConfirmDeleteId(null)}
                    title={isConfirming ? "Click again to confirm delete" : "Delete manuscript"}
                  >
                    {isConfirming ? "Confirm?" : "✕"}
                  </button>

                  <div className="book-volume">
                    <div className="book-cover">
                      <div className="book-ribbon" />
                      <div className="book-cover-inner">
                        <span className="book-format">PDF MANUSCRIPT</span>
                        <h3 className="book-title">{b.title}</h3>
                        <div className="book-footer-meta">
                          <span className="book-chunks">{b.num_chunks} segments</span>
                          <span className="book-date">{dateStr}</span>
                        </div>
                      </div>
                    </div>
                    <div className="book-pages-edge" />
                  </div>

                  <div className="book-hover-action">
                    <span>Open Manuscript &rarr;</span>
                  </div>
                </motion.div>
              );
            })}
          </AnimatePresence>

          {onUploadClick && (
            <motion.button
              className="add-book-spine"
              onClick={onUploadClick}
              whileHover={{ scale: 1.02 }}
              whileTap={{ scale: 0.98 }}
            >
              <div className="add-book-icon">+</div>
              <span>Upload New PDF</span>
            </motion.button>
          )}
        </div>

        {/* Realistic Wooden / Glass Shelf Base */}
        <div className="shelf-plank">
          <div className="shelf-lip" />
        </div>
      </div>
    </section>
  );
}
