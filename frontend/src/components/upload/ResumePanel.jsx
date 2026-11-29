import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import Button from "../ui/Button.jsx";

export default function ResumePanel({ onResume, loading, error }) {
  const [open, setOpen] = useState(false);
  const [value, setValue] = useState("");

  useEffect(() => {
    if (error) setOpen(true);
  }, [error]);

  return (
    <div className="resume-panel">
      <button className="resume-trigger" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
        <span>Open a book by its ID</span>
        <motion.svg
          viewBox="0 0 16 16"
          width="12"
          height="12"
          animate={{ rotate: open ? 180 : 0 }}
          transition={{ duration: 0.25 }}
        >
          <path d="M3 6l5 5 5-5" stroke="currentColor" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </motion.svg>
      </button>

      <AnimatePresence initial={false}>
        {open && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: "auto", opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
            style={{ overflow: "hidden" }}
          >
            <form
              className="resume-form"
              onSubmit={(e) => {
                e.preventDefault();
                onResume(value);
              }}
            >
              <input
                value={value}
                onChange={(e) => setValue(e.target.value)}
                placeholder="Paste a book ID"
                className="font-mono"
              />
              <Button type="submit" variant="secondary" size="sm" loading={loading} disabled={!value.trim()}>
                Open
              </Button>
            </form>
            {error && <p className="resume-error">{error}</p>}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
