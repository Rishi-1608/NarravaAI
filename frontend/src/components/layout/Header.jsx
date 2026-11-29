import { motion } from "framer-motion";
import ThemeToggle from "../ui/ThemeToggle.jsx";
import Icon from "../ui/Icon.jsx";
import { initials, sealStyle } from "../../lib/characters.js";
import "./header.css";

function BrandMark() {
  return (
    <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true" className="brand-mark">
      <defs>
        <linearGradient id="brand-foil" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#f6e2ae" />
          <stop offset="0.45" stopColor="#e9c46a" />
          <stop offset="0.75" stopColor="#e8a3c0" />
          <stop offset="1" stopColor="#9db0ff" />
        </linearGradient>
      </defs>
      <rect x="1" y="1" width="30" height="30" rx="7" className="brand-mark-field" />
      <rect x="3.5" y="3.5" width="25" height="25" rx="4.5" fill="none" stroke="url(#brand-foil)" strokeWidth="1" opacity="0.8" />
      <text x="16" y="23.5" textAnchor="middle" className="brand-mark-letter" fill="url(#brand-foil)">
        N
      </text>
    </svg>
  );
}

export default function Header({ breadcrumbs = [], user = null, onLogout = null }) {
  return (
    <header className="app-header">
      <div className="app-header-inner">
        <div className="brand">
          <BrandMark />
          <span className="brand-name">
            Narrava<span className="brand-ai">AI</span>
          </span>
        </div>

        {breadcrumbs.length > 0 && (
          <nav className="breadcrumbs" aria-label="Breadcrumb">
            {breadcrumbs.map((b, i) => (
              <motion.span
                key={`${b.label}-${i}`}
                className="breadcrumb-item"
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.3, delay: i * 0.05, ease: [0.16, 1, 0.3, 1] }}
              >
                {i > 0 && <span className="breadcrumb-sep" aria-hidden="true">❧</span>}
                {b.onClick ? (
                  <button onClick={b.onClick}>{b.label}</button>
                ) : (
                  <span className="breadcrumb-current" aria-current="page">{b.label}</span>
                )}
              </motion.span>
            ))}
          </nav>
        )}

        <div className="app-header-actions">
          <button
            className="cmdk-hint"
            onClick={() => window.dispatchEvent(new KeyboardEvent("keydown", { key: "k", ctrlKey: true }))}
            aria-label="Open quick jump"
          >
            <Icon name="search" size={14} />
            <span>Jump to</span>
            <kbd>Ctrl K</kbd>
          </button>
          <ThemeToggle />
          {user && (
            <div className="header-user">
              <span className="seal header-user-seal" style={sealStyle(user.username)} aria-hidden="true">
                {initials(user.username)}
              </span>
              <span className="header-username">{user.username}</span>
              <button className="header-logout" onClick={onLogout} aria-label="Log out" title="Log out">
                <Icon name="logout" size={15} />
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
