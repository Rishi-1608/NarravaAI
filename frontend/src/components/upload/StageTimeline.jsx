import { motion } from "framer-motion";
import AnimatedCounter from "../ui/AnimatedCounter.jsx";

const STAGES = [
  { key: "upload", label: "Uploading manuscript" },
  { key: "read", label: "Discovering character profiles" },
  { key: "index", label: "Indexing passages into memory" },
];

export default function StageTimeline({ stage, progress }) {
  const currentIndex = STAGES.findIndex((s) => s.key === stage);

  return (
    <ol className="stage-timeline">
      {STAGES.map((s, i) => {
        const state = i < currentIndex ? "done" : i === currentIndex ? "active" : "pending";
        return (
          <motion.li
            key={s.key}
            className={`stage-row stage-${state}`}
            initial={{ opacity: 0, x: -8 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ duration: 0.3, delay: i * 0.06, ease: [0.16, 1, 0.3, 1] }}
          >
            <span className="stage-dot">
              {state === "done" ? (
                <motion.svg
                  viewBox="0 0 16 16"
                  width="10"
                  height="10"
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  transition={{ type: "spring", stiffness: 500, damping: 20 }}
                >
                  <path d="M2 8l4 4 8-8" stroke="white" strokeWidth="2.4" fill="none" strokeLinecap="round" strokeLinejoin="round" />
                </motion.svg>
              ) : (
                i + 1
              )}
            </span>
            <span className="stage-label">{s.label}</span>
            {s.key === "upload" && state === "active" && (
              <span className="stage-pct">
                <AnimatedCounter value={progress} suffix="%" />
              </span>
            )}
            {state === "active" && s.key !== "upload" && <span className="stage-spinner" aria-hidden="true" />}
          </motion.li>
        );
      })}
    </ol>
  );
}
