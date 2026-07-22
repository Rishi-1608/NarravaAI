import { useRef, useState } from "react";
import { motion } from "framer-motion";
import ProgressBar from "../ui/ProgressBar.jsx";
import StageTimeline from "./StageTimeline.jsx";

export default function Dropzone({ onFile, isBusy, stage, progress, fileName }) {
  const [dragActive, setDragActive] = useState(false);
  const inputRef = useRef(null);

  return (
    <motion.div
      className={`dropzone ${dragActive ? "is-active" : ""} ${isBusy ? "is-busy" : ""}`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragActive(true);
      }}
      onDragLeave={() => setDragActive(false)}
      onDrop={(e) => {
        e.preventDefault();
        setDragActive(false);
        onFile(e.dataTransfer.files?.[0]);
      }}
      onClick={() => !isBusy && inputRef.current?.click()}
      role="button"
      tabIndex={0}
      onKeyDown={(e) => {
        if ((e.key === "Enter" || e.key === " ") && !isBusy) {
          e.preventDefault();
          inputRef.current?.click();
        }
      }}
      aria-label="Upload a novel PDF"
      whileHover={!isBusy ? { y: -2 } : {}}
      animate={dragActive ? { scale: 1.015 } : { scale: 1 }}
      transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
    >
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf"
        hidden
        onChange={(e) => onFile(e.target.files?.[0])}
      />

      {!isBusy && (
        <>
          <div className="dz-icon">
            <svg viewBox="0 0 24 24" width="26" height="26" fill="none">
              <path
                d="M12 15V4M12 4l-4 4M12 4l4 4"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
              <path
                d="M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"
                stroke="currentColor"
                strokeWidth="1.8"
                strokeLinecap="round"
              />
            </svg>
          </div>
          <p className="dz-title">Drop your novel PDF here</p>
          <p className="dz-sub">or click to browse from your device · up to 10MB</p>
        </>
      )}

      {isBusy && (
        <div className="upload-progress">
          <div className="dz-filename">
            <span className="dz-filename-icon">📄</span>
            {fileName}
          </div>
          <StageTimeline stage={stage} progress={progress} />
          {stage === "upload" && <ProgressBar value={progress} label="Upload progress" />}
          {stage !== "upload" && <ProgressBar indeterminate label="Processing manuscript" />}
        </div>
      )}
    </motion.div>
  );
}
