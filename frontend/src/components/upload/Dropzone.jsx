import { useRef, useState } from "react";
import { motion } from "framer-motion";
import ProgressBar from "../ui/ProgressBar.jsx";
import Icon from "../ui/Icon.jsx";
import StageTimeline from "./StageTimeline.jsx";

export default function Dropzone({ onFile, isBusy, stage, progress, message, fileName, maxMb = 10, action = null }) {
  const [dragActive, setDragActive] = useState(false);
  const inputRef = useRef(null);
  const ref = useRef(null);

  // Foil sheen follows the pointer across the manuscript slot.
  const onPointerMove = (e) => {
    const el = ref.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    el.style.setProperty("--fx", `${((e.clientX - r.left) / r.width) * 100}%`);
    el.style.setProperty("--fy", `${((e.clientY - r.top) / r.height) * 100}%`);
  };

  const open = () => !isBusy && inputRef.current?.click();

  return (
    <motion.div
      ref={ref}
      className={`dropzone ${dragActive ? "is-active" : ""} ${isBusy ? "is-busy" : ""}`}
      onPointerMove={onPointerMove}
      onDragOver={(e) => {
        e.preventDefault();
        if (!isBusy) setDragActive(true);
      }}
      onDragLeave={() => setDragActive(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragActive(false);
        if (!isBusy) onFile(e.dataTransfer.files?.[0]);
      }}
      onClick={open}
      role="button"
      tabIndex={isBusy ? -1 : 0}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          open();
        }
      }}
      aria-label="Upload a novel (PDF or EPUB)"
      aria-busy={isBusy}
      animate={dragActive ? { scale: 1.015 } : { scale: 1 }}
      transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
    >
      <input ref={inputRef} type="file" accept="application/pdf,.pdf,application/epub+zip,.epub" hidden onChange={(e) => onFile(e.target.files?.[0])} />
      <span className="dz-sheen" aria-hidden="true" />
      <span className="bookplate-corner tl" aria-hidden="true" />
      <span className="bookplate-corner tr" aria-hidden="true" />
      <span className="bookplate-corner bl" aria-hidden="true" />
      <span className="bookplate-corner br" aria-hidden="true" />

      {!isBusy ? (
        <div className="dz-idle">
          <motion.span
            className="dz-book"
            aria-hidden="true"
            animate={dragActive ? { rotateX: 18, y: -6 } : { rotateX: 0, y: 0 }}
            transition={{ type: "spring", stiffness: 260, damping: 18 }}
          >
            <Icon name="book" size={34} strokeWidth={1.2} />
          </motion.span>
          <p className="dz-title">{dragActive ? "Let go to open it" : "Drop a novel here"}</p>
          <p className="dz-sub">
            or <span className="dz-link">choose a PDF or EPUB</span> · up to {maxMb} MB
          </p>
        </div>
      ) : (
        <div className="upload-progress">
          <p className="dz-filename">
            <Icon name="book" size={15} />
            <span>{fileName}</span>
          </p>
          <StageTimeline stage={stage} progress={progress} />
          {progress == null || stage === "done" ? (
            <ProgressBar indeterminate={stage !== "done"} value={100} label="Reading the book" />
          ) : (
            <ProgressBar value={progress} label="Progress" />
          )}
          {message && (
            <p className="dz-stage-message label-mono" aria-live="polite">
              {message}
            </p>
          )}
          {action}
        </div>
      )}
    </motion.div>
  );
}
