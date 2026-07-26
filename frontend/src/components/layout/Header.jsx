import { motion } from "framer-motion";
import ThemeToggle from "../ui/ThemeToggle.jsx";
import "./header.css";

export default function Header({ breadcrumbs = [], user = null, onLogout = null }) {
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
          {user && (
            <div className="header-user-menu">
              <span className="header-username">{user.username}</span>
              <button className="btn-logout" onClick={onLogout} title="Log out">
                <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                  <polyline points="16 17 21 12 16 7" />
                  <line x1="21" y1="12" x2="9" y2="12" />
                </svg>
              </button>
            </div>
          )}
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
