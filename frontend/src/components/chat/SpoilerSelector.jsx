import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import Icon from "../ui/Icon.jsx";
import "./scenario-selector.css";

/**
 * "I've read up to…" — characters won't reveal anything after that chapter.
 * chapters: [{ idx, title, part }]; until: chapter idx or null (finished).
 */
export default function SpoilerSelector({ chapters = [], until, onChange }) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef(null);
  const activeRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => rootRef.current && !rootRef.current.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    activeRef.current?.scrollIntoView({ block: "center" });
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!chapters.length) return null;

  const position = until == null ? -1 : chapters.findIndex((c) => c.idx === until);
  const label = until == null ? "Spoilers" : `Ch. ${position + 1}`;
  const choose = (value) => {
    onChange(value);
    setOpen(false);
  };

  return (
    <div className="scenario" ref={rootRef}>
      <button
        className={`tool-btn ${until != null ? "is-on is-whatif" : ""}`}
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="dialog"
        title={until == null ? "Characters may talk about the whole book" : "Characters won't reveal anything after this chapter"}
      >
        <Icon name={until == null ? "eye" : "eyeOff"} size={15} />
        <span>{label}</span>
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            className="scenario-pop"
            role="dialog"
            aria-label="How far have you read?"
            initial={{ opacity: 0, y: -6, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.98 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
          >
            <p className="scenario-pop-title">How far have you read?</p>
            <p className="scenario-pop-sub">Characters stay at that point in the story and won't reveal what comes later.</p>
            <div className="scenario-list" role="listbox">
              <button
                className={`scenario-option ${until == null ? "is-active" : ""}`}
                onClick={() => choose(null)}
                role="option"
                aria-selected={until == null}
                ref={until == null ? activeRef : undefined}
              >
                <Icon name="book" size={14} />
                <span className="scenario-option-text">I've finished the book</span>
              </button>
              {chapters.map((c, i) => (
                <button
                  key={c.idx}
                  className={`scenario-option ${until === c.idx ? "is-active" : ""}`}
                  onClick={() => choose(c.idx)}
                  role="option"
                  aria-selected={until === c.idx}
                  ref={until === c.idx ? activeRef : undefined}
                >
                  <span className="label-mono spoiler-num">{i + 1}</span>
                  <span className="scenario-option-text">
                    {c.title}
                    {c.part && <span className="spoiler-part">{c.part}</span>}
                  </span>
                </button>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
