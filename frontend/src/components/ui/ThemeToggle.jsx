import { useTheme } from "../../context/ThemeContext.jsx";
import "./theme-toggle.css";

export default function ThemeToggle() {
  const { resolved, setMode } = useTheme();

  const toggle = (e) => {
    setMode(resolved === "dark" ? "light" : "dark", e);
  };

  return (
    <button
      className="theme-toggle"
      onClick={toggle}
      aria-label={`Switch to ${resolved === "dark" ? "light" : "dark"} mode`}
      title={`Switch to ${resolved === "dark" ? "light" : "dark"} mode`}
    >
      <span className={`theme-toggle-track ${resolved}`}>
        <span className="theme-toggle-thumb">
          <svg className="icon-sun" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="4.2" fill="currentColor" />
            <g stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
              <path d="M12 2.5v2.4M12 19.1v2.4M4.2 4.2l1.7 1.7M18.1 18.1l1.7 1.7M2.5 12h2.4M19.1 12h2.4M4.2 19.8l1.7-1.7M18.1 5.9l1.7-1.7" />
            </g>
          </svg>
          <svg className="icon-moon" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path
              d="M20 14.2A8.6 8.6 0 1 1 9.8 4a7 7 0 0 0 10.2 10.2Z"
              fill="currentColor"
            />
          </svg>
        </span>
      </span>
    </button>
  );
}
