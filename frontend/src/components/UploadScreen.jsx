import { useCallback, useRef, useState } from "react";
import { uploadNovel, ApiError } from "../api.js";

const STAGES = [
  { key: "upload", label: "Laying the manuscript on the desk" },
  { key: "read", label: "Reading for characters" },
  { key: "index", label: "Indexing every passage" },
];

export default function UploadScreen({ onUploaded }) {
  const [dragActive, setDragActive] = useState(false);
  const [progress, setProgress] = useState(0);
  const [stage, setStage] = useState(null); // null | "upload" | "read" | "index"
  const [error, setError] = useState(null);
  const [fileName, setFileName] = useState(null);
  const inputRef = useRef(null);

  const handleFile = useCallback(async (file) => {
    if (!file) return;
    if (file.type !== "application/pdf") {
      setError("That's not a PDF. Marginalia only reads novels in PDF form, for now.");
      return;
    }
    if (file.size > 25 * 1024 * 1024) {
      setError("That manuscript is over 25MB — trim it down and try again.");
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
      // brief beat so "indexing" registers before we switch views
      setTimeout(() => onUploaded(result), 450);
    } catch (e) {
      setStage(null);
      setProgress(0);
      const msg = e instanceof ApiError ? e.message : "Something went wrong.";
      setError(msg);
    }
  }, [onUploaded]);

  const onDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    handleFile(e.dataTransfer.files?.[0]);
  };

  const isBusy = stage !== null;

  return (
    <div className="upload-screen">
      <div className="upload-hero">
        <span className="eyebrow">Marginalia</span>
        <h1>
          Give the book back its <em>voice.</em>
        </h1>
        <p className="lede">
          Drop in a novel. Marginalia reads it, finds who lives inside it, and
          lets you sit down and talk with them — including the things the
          story only ever implies.
        </p>
      </div>

      <div
        className={`dropzone ${dragActive ? "is-active" : ""} ${isBusy ? "is-busy" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={onDrop}
        onClick={() => !isBusy && inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if ((e.key === "Enter" || e.key === " ") && !isBusy) inputRef.current?.click();
        }}
        aria-label="Upload a novel PDF"
      >
        <input
          ref={inputRef}
          type="file"
          accept="application/pdf"
          hidden
          onChange={(e) => handleFile(e.target.files?.[0])}
        />

        <div className="dropzone-corner tl" />
        <div className="dropzone-corner tr" />
        <div className="dropzone-corner bl" />
        <div className="dropzone-corner br" />

        {!isBusy && (
          <>
            <div className="quill-mark" aria-hidden="true">
              ✒︎
            </div>
            <p className="dz-title">Drop your novel here</p>
            <p className="dz-sub">or click to choose a PDF — up to 25MB</p>
          </>
        )}

        {isBusy && (
          <div className="upload-progress">
            <p className="dz-filename">{fileName}</p>
            <div className="stage-list">
              {STAGES.map((s, i) => {
                const currentIndex = STAGES.findIndex((x) => x.key === stage);
                const state =
                  i < currentIndex ? "done" : i === currentIndex ? "active" : "pending";
                return (
                  <div className={`stage-row stage-${state}`} key={s.key}>
                    <span className="stage-dot" aria-hidden="true">
                      {state === "done" ? "✓" : ""}
                    </span>
                    <span className="stage-label">{s.label}</span>
                    {s.key === "upload" && state === "active" && (
                      <span className="stage-pct">{progress}%</span>
                    )}
                  </div>
                );
              })}
            </div>
            {stage !== "upload" && (
              <p className="dz-note">
                This can take 10–30 seconds depending on the book's length.
              </p>
            )}
          </div>
        )}
      </div>

      {error && (
        <div className="upload-error" role="alert">
          <strong>Couldn't read that.</strong> {error}
        </div>
      )}

      <p className="upload-footnote">
        Nothing is stored beyond this session's memory — restart the backend
        and the desk is cleared.
      </p>
    </div>
  );
}
