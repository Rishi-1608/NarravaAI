import { motion } from "framer-motion";
import ThemeToggle from "../ui/ThemeToggle.jsx";
import "./header.css";

export default function Header({ breadcrumbs = [] }) {
  return (
    <header className="app-header glass-panel">
      <div className="app-header-inner">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" width="20" height="20">
              <rect width="32" height="32" rx="9" fill="var(--signal-500)" />
              <path
                d="M9 22V10.5C9 9.67 9.67 9 10.5 9H21.5C22.33 9 23 9.67 23 10.5V19.5C23 20.33 22.33 21 21.5 21H12L9 24V22Z"
                fill="white"
                fillOpacity="0.94"
              />
            </svg>
          </span>
          <span className="brand-name">NarravaAI</span>
        </div>

        <nav className="breadcrumbs" aria-label="Breadcrumb">
          {breadcrumbs.map((b, i) => (
            <motion.span
              key={b.label}
              className="breadcrumb-item"
              initial={{ opacity: 0, x: -6 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ duration: 0.25, delay: i * 0.04 }}
            >
              {i > 0 && <span className="breadcrumb-sep">/</span>}
              {b.onClick ? (
                <button onClick={b.onClick}>{b.label}</button>
              ) : (
                <span className="breadcrumb-current">{b.label}</span>
              )}
            </motion.span>
          ))}
        </nav>

        <div className="app-header-actions">
          <button
            className="cmdk-hint"
            onClick={() => window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", metaKey: true }))}
          >
            <span>Quick jump</span>
            <kbd>⌘K</kbd>
          </button>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
