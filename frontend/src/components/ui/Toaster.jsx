import { AnimatePresence, motion } from "framer-motion";
import "./toaster.css";

const ICONS = {
  success: "✓",
  danger: "!",
  info: "i",
};

export default function Toaster({ toasts, onDismiss }) {
  return (
    <div className="toast-stack" role="region" aria-label="Notifications" aria-live="polite">
      <AnimatePresence initial={false}>
        {toasts.map((t) => (
          <motion.div
            key={t.id}
            layout
            initial={{ opacity: 0, y: 24, scale: 0.94 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, x: 60, scale: 0.92, transition: { duration: 0.22 } }}
            transition={{ type: "spring", stiffness: 420, damping: 32 }}
            className={`toast toast-${t.tone}`}
          >
            <span className="toast-icon" aria-hidden="true">{ICONS[t.tone] ?? "i"}</span>
            <div className="toast-copy">
              {t.title && <p className="toast-title">{t.title}</p>}
              {t.message && <p className="toast-message">{t.message}</p>}
            </div>
            <button className="toast-close" onClick={() => onDismiss(t.id)} aria-label="Dismiss notification">
              ×
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}
