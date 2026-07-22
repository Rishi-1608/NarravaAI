import { useEffect, useRef } from "react";
import "./aurora-background.css";

export default function AuroraBackground({ variant = "full" }) {
  const ref = useRef(null);

  useEffect(() => {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduceMotion || !ref.current) return undefined;

    const el = ref.current;
    const onMove = (e) => {
      const x = (e.clientX / window.innerWidth - 0.5) * 2;
      const y = (e.clientY / window.innerHeight - 0.5) * 2;
      el.style.setProperty("--px", `${x * 14}px`);
      el.style.setProperty("--py", `${y * 14}px`);
    };
    window.addEventListener("mousemove", onMove, { passive: true });
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  return (
    <div className={`aurora aurora-${variant}`} ref={ref} aria-hidden="true">
      <span className="aurora-blob aurora-blob-signal" />
      <span className="aurora-blob aurora-blob-amber" />
      <span className="aurora-blob aurora-blob-soft" />
      <span className="aurora-grain" />
    </div>
  );
}
