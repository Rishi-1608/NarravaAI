import { useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import Icon from "../ui/Icon.jsx";
import "./bookshelf.css";

// Leather bindings, each stamped in the same gilt foil.
const BINDINGS = [
  { name: "lapis", from: "#2a3a8f", to: "#121a4a" },
  { name: "oxblood", from: "#7a2232", to: "#3a0d17" },
  { name: "forest", from: "#1f5a4a", to: "#0b2a22" },
  { name: "aubergine", from: "#4e2a6e", to: "#1f0f30" },
  { name: "tobacco", from: "#6b4220", to: "#2e1a0a" },
  { name: "slate", from: "#33405a", to: "#161c2a" },
];

function bindingFor(title = "") {
  let h = 0;
  for (let i = 0; i < title.length; i++) h = (h * 31 + title.charCodeAt(i)) >>> 0;
  return BINDINGS[h % BINDINGS.length];
}

function formatDate(created) {
  if (!created) return "";
  const d = new Date(/Z|[+-]\d\d:?\d\d$/.test(created) ? created : `${created}Z`);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function BookCover({ book, index, onOpen, onDelete, confirming, onCancelConfirm }) {
  const binding = bindingFor(book.title);

  const onPointerMove = (e) => {
    const el = e.currentTarget;
    const r = el.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width - 0.5;
    const y = (e.clientY - r.top) / r.height - 0.5;
    el.style.setProperty("--rx", `${(-y * 10).toFixed(2)}deg`);
    el.style.setProperty("--ry", `${(x * 14).toFixed(2)}deg`);
    el.style.setProperty("--gx", `${(x + 0.5) * 100}%`);
  };
  const onPointerLeave = (e) => {
    e.currentTarget.style.setProperty("--rx", "0deg");
    e.currentTarget.style.setProperty("--ry", "0deg");
    onCancelConfirm();
  };

  return (
    <motion.div
      className="book"
      layout
      initial={{ opacity: 0, y: 24 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, scale: 0.9, transition: { duration: 0.2 } }}
      transition={{ duration: 0.55, delay: index * 0.05, ease: [0.16, 1, 0.3, 1] }}
    >
      <button
        className="book-volume"
        onClick={() => onOpen(book.id)}
        onPointerMove={onPointerMove}
        onPointerLeave={onPointerLeave}
        style={{ "--bind-from": binding.from, "--bind-to": binding.to }}
        aria-label={`Open ${book.title}`}
      >
        <span className="book-cover">
          <span className="book-frame" aria-hidden="true" />
          <span className="book-title">{book.title}</span>
          <span className="book-ornament" aria-hidden="true">❦</span>
          <span className="book-meta">
            {book.status === "reading"
              ? `Reading… ${book.num_characters} characters so far`
              : book.status === "interrupted"
                ? "Reading stopped early"
                : `${book.num_chunks} passages`}
          </span>
          <span className="book-glare" aria-hidden="true" />
        </span>
        <span className="book-pages" aria-hidden="true" />
      </button>

      <div className="book-caption">
        <span className="book-date">{formatDate(book.created_at)}</span>
        <button
          className={`book-delete ${confirming ? "is-confirming" : ""}`}
          onClick={() => onDelete(book.id)}
          aria-label={confirming ? `Confirm deleting ${book.title}` : `Delete ${book.title}`}
        >
          {confirming ? "Delete for good?" : <Icon name="trash" size={13} />}
        </button>
      </div>
    </motion.div>
  );
}

export default function Bookshelf({ books = [], onSelectBook, onDeleteBook }) {
  const [filter, setFilter] = useState("");
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);

  const filteredBooks = useMemo(() => {
    const q = filter.trim().toLowerCase();
    return q ? books.filter((b) => b.title.toLowerCase().includes(q)) : books;
  }, [books, filter]);

  if (!books.length) return null;

  const handleDelete = (bookId) => {
    if (confirmDeleteId === bookId) {
      onDeleteBook?.(bookId);
      setConfirmDeleteId(null);
    } else {
      setConfirmDeleteId(bookId);
    }
  };

  return (
    <section className="home-section bookshelf">
      <header className="section-head">
        <div>
          <span className="eyebrow-badge">
            Your shelf · {books.length} {books.length === 1 ? "book" : "books"}
          </span>
          <h2 className="section-title">Pick up where you left off</h2>
        </div>
        {books.length > 4 && (
          <label className="shelf-search">
            <Icon name="search" size={14} />
            <input type="search" placeholder="Find a book" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Find a book on your shelf" />
          </label>
        )}
      </header>

      <div className="shelf">
        <div className="shelf-row">
          <AnimatePresence>
            {filteredBooks.map((b, i) => (
              <BookCover
                key={b.id}
                book={b}
                index={i}
                onOpen={onSelectBook}
                onDelete={handleDelete}
                confirming={confirmDeleteId === b.id}
                onCancelConfirm={() => confirmDeleteId === b.id && setConfirmDeleteId(null)}
              />
            ))}
          </AnimatePresence>
          {filteredBooks.length === 0 && <p className="shelf-empty">No book on your shelf matches “{filter}”.</p>}
        </div>
        <div className="shelf-plank" aria-hidden="true" />
      </div>
    </section>
  );
}
