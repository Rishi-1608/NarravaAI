import { motion } from "framer-motion";
import AnimatedCounter from "../ui/AnimatedCounter.jsx";
import Icon from "../ui/Icon.jsx";

// A real sequence, so the steps are numbered.
const STAGES = [
  { key: "upload", label: "Uploading the PDF" },
  { key: "reading", label: "Reading every page" },
  { key: "characters", label: "Reading every chapter · characters join your shelf as they're found" },
  { key: "indexing", label: "Indexing passages so characters can quote them" },
];

export default function StageTimeline({ stage, progress }) {
  // "done" marks every step complete.
  const currentIndex = stage === "done" ? STAGES.length : STAGES.findIndex((s) => s.key === stage);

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
            transition={{ duration: 0.35, delay: i * 0.07, ease: [0.16, 1, 0.3, 1] }}
          >
            <span className="stage-dot">
              {state === "done" ? (
                <motion.span initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 500, damping: 20 }}>
                  <Icon name="check" size={11} strokeWidth={2.4} />
                </motion.span>
              ) : (
                <span className="stage-num">{i + 1}</span>
              )}
            </span>
            <span className="stage-label">{s.label}</span>
            {state === "active" && progress != null && (
              <span className="stage-pct">
                <AnimatedCounter value={progress} suffix="%" />
              </span>
            )}
            {state === "active" && progress == null && <span className="stage-spinner" aria-hidden="true" />}
          </motion.li>
        );
      })}
    </ol>
  );
}
