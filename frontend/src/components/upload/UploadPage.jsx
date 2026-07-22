import { useCallback, useState } from "react";
import { motion } from "framer-motion";
import { uploadNovel, ApiError } from "../../lib/api.js";
import { useToast } from "../../context/ToastContext.jsx";
import InkUnderline from "../ui/InkUnderline.jsx";
import Dropzone from "./Dropzone.jsx";
import ResumePanel from "./ResumePanel.jsx";
import "./upload-page.css";

export default function UploadPage({ onUploaded, onResume, resumeLoading, resumeError }) {
  const toast = useToast();
  const [progress, setProgress] = useState(0);
  const [stage, setStage] = useState(null);
  const [error, setError] = useState(null);
  const [fileName, setFileName] = useState(null);

  const handleFile = useCallback(
    async (file) => {
      if (!file) return;
      if (file.type !== "application/pdf") {
        setError("Please select a valid PDF file. NarravaAI currently processes novels in PDF format.");
        return;
      }
      if (file.size > 10 * 1024 * 1024) {
        setError("That file is over 10MB. Try a smaller PDF.");
        return;
      }

      setError(null);
      setFileName(file.name);
      setStage("upload");
      setProgress(0);

      try {
        const result = await uploadNovel(file, {
          onProgress: (pct) => {
            setProgress(pct);
            if (pct >= 100) setStage("read");
          },
        });
        setStage("index");
        toast.success(`Found ${result.characters?.length ?? 0} characters in "${result.title}".`, "Manuscript indexed");
        setTimeout(() => onUploaded(result), 500);
      } catch (e) {
        setStage(null);
        setProgress(0);
        const msg = e instanceof ApiError ? e.message : "Upload processing failed.";
        setError(msg);
        toast.error(msg, "Upload failed");
      }
    },
    [onUploaded, toast]
  );

  const isBusy = stage !== null;

  return (
    <div className="upload-page container">
      <motion.div
        className="upload-hero"
        initial={{ opacity: 0, y: 16 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, ease: [0.16, 1, 0.3, 1] }}
      >
        <span className="eyebrow-badge">A novel, given a voice</span>
        <h1>
          Talk to the people
          <br />
          who live in your <em>books.</em>
        </h1>
        <InkUnderline width={150} delay={400} className="hero-underline" />
        <p className="lede">
          Upload any novel as a PDF. NarravaAI reads the manuscript, builds a profile for every
          character in it, and lets you hold a real, grounded conversation with any of them.
        </p>
      </motion.div>

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, delay: 0.1, ease: [0.16, 1, 0.3, 1] }}
      >
        <Dropzone
          onFile={handleFile}
          isBusy={isBusy}
          stage={stage}
          progress={progress}
          fileName={fileName}
        />

        {error && (
          <motion.div
            className="upload-error"
            role="alert"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
          >
            <strong>Couldn&apos;t process that file.</strong> {error}
          </motion.div>
        )}

        <ResumePanel onResume={onResume} loading={resumeLoading} error={resumeError} />
      </motion.div>
    </div>
  );
}
