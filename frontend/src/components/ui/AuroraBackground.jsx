import { useEffect, useMemo, useRef } from "react";
import "./aurora-background.css";

/**
 * "Lamplight": a reading-room atmosphere behind every page — a warm gilt
 * lamp glow overhead, a cool lapis glow below, paper grain, and a few dust
 * motes drifting up through the light. Parallaxes gently with the pointer.
 */
const MOTE_COUNT = 16;

export default function AuroraBackground({ variant = "full" }) {
  const ref = useRef(null);

  const motes = useMemo(
    () =>
      Array.from({ length: MOTE_COUNT }, (_, i) => ({
        id: i,
        left: `${(i * 61) % 100}%`,
        size: 1.5 + ((i * 7) % 5) * 0.6,
        duration: 18 + ((i * 13) % 17),
        delay: -((i * 29) % 30),
        drift: ((i % 2 ? 1 : -1) * (20 + ((i * 11) % 60))),
        opacity: 0.25 + ((i * 3) % 5) * 0.1,
      })),
    []
  );

  useEffect(() => {
    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduceMotion || !ref.current) return undefined;

    const el = ref.current;
    let frame = 0;
    const onMove = (e) => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const x = (e.clientX / window.innerWidth - 0.5) * 2;
        const y = (e.clientY / window.innerHeight - 0.5) * 2;
        el.style.setProperty("--px", `${x * 18}px`);
        el.style.setProperty("--py", `${y * 12}px`);
      });
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("pointermove", onMove);
    };
  }, []);

  return (
    <div className={`aurora aurora-${variant}`} ref={ref} aria-hidden="true">
      <span className="lamp lamp-gilt" />
      <span className="lamp lamp-lapis" />
      <span className="lamp-vignette" />
      <span className="motes">
        {motes.map((m) => (
          <span
            key={m.id}
            className="mote"
            style={{
              left: m.left,
              width: m.size,
              height: m.size,
              animationDuration: `${m.duration}s`,
              animationDelay: `${m.delay}s`,
              "--mote-x": `${m.drift}px`,
              "--mote-o": m.opacity,
            }}
          />
        ))}
      </span>
      <span className="aurora-grain" />
    </div>
  );
}
