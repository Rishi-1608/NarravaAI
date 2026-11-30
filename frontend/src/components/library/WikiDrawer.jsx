import { useEffect, useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { fetchWikiList, fetchWikiPage } from "../../lib/api.js";
import Icon from "../ui/Icon.jsx";
import "./wiki-drawer.css";

const GROUPS = [
  { kind: "index", label: "Overview" },
  { kind: "character", label: "Characters" },
  { kind: "chapter", label: "Chapters" },
  { kind: "relationship", label: "Relationships" },
];

/** The book's OKF wiki, read in the app: page list on the left, page on the right. */
export default function WikiDrawer({ bookId, open, onClose }) {
  const [pages, setPages] = useState(null);
  const [path, setPath] = useState("index.md");
  const [page, setPage] = useState(null);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (!open) return;
    setError(null);
    fetchWikiList(bookId).then(setPages).catch((e) => setError(e.message));
  }, [open, bookId]);

  useEffect(() => {
    if (!open) return;
    setPage(null);
    fetchWikiPage(bookId, path).then(setPage).catch((e) => setError(e.message));
  }, [open, bookId, path]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const grouped = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = (pages || []).filter((p) => !q || p.title.toLowerCase().includes(q));
    return GROUPS.map((g) => ({
      ...g,
      items: list.filter((p) => (g.kind === "index" ? ["index", "timeline"].includes(p.kind) : p.kind === g.kind)),
    })).filter((g) => g.items.length);
  }, [pages, query]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div className="wiki-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
          <motion.aside
            className="wiki-drawer"
            role="dialog"
            aria-label="Book wiki"
            initial={{ x: 40, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 40, opacity: 0 }}
            transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
            onClick={(e) => e.stopPropagation()}
          >
            <nav className="wiki-nav" aria-label="Wiki pages">
              <div className="wiki-nav-head">
                <span className="label-mono">Wiki</span>
                <button className="wiki-close" onClick={onClose} aria-label="Close wiki">
                  <Icon name="close" size={14} />
                </button>
              </div>
              <input className="wiki-search" placeholder="Find a page" value={query} onChange={(e) => setQuery(e.target.value)} />
              <div className="wiki-nav-list">
                {grouped.map((g) => (
                  <div key={g.kind} className="wiki-nav-group">
                    <p className="label-mono wiki-nav-label">{g.label}</p>
                    {g.items.map((p) => (
                      <button key={p.path} className={`wiki-nav-item ${p.path === path ? "is-active" : ""}`} onClick={() => setPath(p.path)}>
                        {p.title}
                      </button>
                    ))}
                  </div>
                ))}
                {!pages && !error && <p className="wiki-muted">Loading pages…</p>}
              </div>
            </nav>
            <article className="wiki-page">
              {error && <p className="wiki-muted">{error}</p>}
              {!error && !page && <p className="wiki-muted">Loading…</p>}
              {page && <Markdown source={page.content} onLink={(p) => setPath(p.endsWith(".md") ? p : `${p}.md`)} />}
            </article>
          </motion.aside>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

/* --- A small renderer for the wiki's Markdown: headings, bullets, paragraphs,
   **bold**, _italic_ and [[path|label]] links. No HTML is ever injected. --- */

const INLINE = /\[\[([^\]|]+)(?:\|([^\]]+))?\]\]|\*\*([^*]+)\*\*|_([^_]+)_/g;

function Inline({ text, onLink }) {
  const out = [];
  let last = 0;
  let m;
  INLINE.lastIndex = 0;
  while ((m = INLINE.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1]) {
      const target = m[1];
      out.push(
        <button key={m.index} className="wiki-link" onClick={() => onLink(target)}>
          {m[2] || target.split("/").pop()}
        </button>
      );
    } else if (m[3]) out.push(<strong key={m.index}>{m[3]}</strong>);
    else out.push(<em key={m.index}>{m[4]}</em>);
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function Markdown({ source, onLink }) {
  const body = source.replace(/^---\n[\s\S]*?\n---\n/, "");
  const blocks = [];
  let list = null;
  body.split("\n").forEach((line, i) => {
    if (/^\s*[-*] /.test(line)) {
      list = list || [];
      list.push(<li key={i}><Inline text={line.replace(/^\s*[-*] /, "")} onLink={onLink} /></li>);
      return;
    }
    if (list) {
      blocks.push(<ul key={`ul${i}`}>{list}</ul>);
      list = null;
    }
    const h = /^(#{1,4}) (.*)$/.exec(line);
    if (h) {
      const Tag = `h${Math.min(h[1].length + 1, 5)}`;
      blocks.push(<Tag key={i}><Inline text={h[2]} onLink={onLink} /></Tag>);
    } else if (line.trim()) {
      blocks.push(<p key={i}><Inline text={line} onLink={onLink} /></p>);
    }
  });
  if (list) blocks.push(<ul key="ul-end">{list}</ul>);
  return <div className="wiki-md">{blocks}</div>;
}
