import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import "./command-palette.css";

export default function CommandPalette({ commands }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef(null);

  useEffect(() => {
    function onKeyDown(e) {
      const isCombo = (e.key === "k" || e.key === "K") && (e.metaKey || e.ctrlKey);
      if (isCombo) {
        e.preventDefault();
        setOpen((o) => !o);
      } else if (e.key === "Escape" && open) {
        setOpen(false);
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  useEffect(() => {
    if (open) {
      setQuery("");
      setActiveIndex(0);
      requestAnimationFrame(() => inputRef.current?.focus());
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => {
      document.body.style.overflow = "";
    };
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = q
      ? commands.filter(
          (c) => c.label.toLowerCase().includes(q) || c.group?.toLowerCase().includes(q)
        )
      : commands;
    return list;
  }, [commands, query]);

  const grouped = useMemo(() => {
    const map = new Map();
    filtered.forEach((c) => {
      const group = c.group || "Actions";
      if (!map.has(group)) map.set(group, []);
      map.get(group).push(c);
    });
    return [...map.entries()];
  }, [filtered]);

  const run = (cmd) => {
    setOpen(false);
    cmd.perform();
  };

  const onInputKeyDown = (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((i) => Math.min(i + 1, filtered.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter" && filtered[activeIndex]) {
      run(filtered[activeIndex]);
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="cmdk-scrim"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.18 }}
          onClick={() => setOpen(false)}
        >
          <motion.div
            className="cmdk-panel glass-panel"
            initial={{ opacity: 0, y: -16, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -12, scale: 0.97 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-label="Command palette"
          >
            <div className="cmdk-input-row">
              <span className="cmdk-glyph" aria-hidden="true">⌘</span>
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setActiveIndex(0);
                }}
                onKeyDown={onInputKeyDown}
                placeholder="Jump to a character, switch book, toggle theme…"
                aria-label="Search commands"
              />
              <kbd>Esc</kbd>
            </div>

            <div className="cmdk-list">
              {grouped.length === 0 && <p className="cmdk-empty">No matches.</p>}
              {grouped.map(([group, items]) => (
                <div key={group} className="cmdk-group">
                  <p className="cmdk-group-label">{group}</p>
                  {items.map((cmd) => {
                    const index = filtered.indexOf(cmd);
                    return (
                      <button
                        key={cmd.id}
                        className={`cmdk-item ${index === activeIndex ? "is-active" : ""}`}
                        onMouseEnter={() => setActiveIndex(index)}
                        onClick={() => run(cmd)}
                      >
                        <span className="cmdk-item-icon">{cmd.icon}</span>
                        <span className="cmdk-item-label">{cmd.label}</span>
                        {cmd.hint && <span className="cmdk-item-hint">{cmd.hint}</span>}
                      </button>
                    );
                  })}
                </div>
              ))}
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
