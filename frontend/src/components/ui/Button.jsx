import { useRef } from "react";
import "./button.css";

/**
 * variant: "primary" | "secondary" | "ghost" | "danger"
 * magnetic: pulls slightly toward the cursor on hover (desktop only, subtle)
 */
export default function Button({
  children,
  variant = "primary",
  size = "md",
  icon = null,
  iconRight = null,
  loading = false,
  disabled = false,
  magnetic = false,
  className = "",
  onMouseMove,
  ...rest
}) {
  const ref = useRef(null);

  const handleMouseMove = (e) => {
    if (magnetic && ref.current && !disabled && !loading) {
      const rect = ref.current.getBoundingClientRect();
      const x = e.clientX - rect.left - rect.width / 2;
      const y = e.clientY - rect.top - rect.height / 2;
      ref.current.style.setProperty("--mx", `${x * 0.18}px`);
      ref.current.style.setProperty("--my", `${y * 0.18}px`);
    }
    onMouseMove?.(e);
  };

  const handleMouseLeave = () => {
    if (magnetic && ref.current) {
      ref.current.style.setProperty("--mx", "0px");
      ref.current.style.setProperty("--my", "0px");
    }
  };

  const spawnRipple = (e) => {
    if (disabled || loading) return;
    const btn = ref.current;
    if (!btn) return;
    const rect = btn.getBoundingClientRect();
    const ripple = document.createElement("span");
    const size = Math.max(rect.width, rect.height) * 1.2;
    ripple.className = "btn-ripple";
    ripple.style.width = ripple.style.height = `${size}px`;
    ripple.style.left = `${(e.clientX ?? rect.left + rect.width / 2) - rect.left - size / 2}px`;
    ripple.style.top = `${(e.clientY ?? rect.top + rect.height / 2) - rect.top - size / 2}px`;
    btn.appendChild(ripple);
    ripple.addEventListener("animationend", () => ripple.remove());
  };

  return (
    <button
      ref={ref}
      className={`btn btn-${variant} btn-${size} ${magnetic ? "btn-magnetic" : ""} ${loading ? "is-loading" : ""} ${className}`}
      disabled={disabled || loading}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      onPointerDown={spawnRipple}
      {...rest}
    >
      <span className="btn-content">
        {loading && <span className="btn-spinner" aria-hidden="true" />}
        {!loading && icon && <span className="btn-icon">{icon}</span>}
        <span className="btn-label">{children}</span>
        {!loading && iconRight && <span className="btn-icon btn-icon-right">{iconRight}</span>}
      </span>
    </button>
  );
}
