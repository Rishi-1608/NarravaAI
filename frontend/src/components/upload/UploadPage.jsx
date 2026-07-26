import { useCallback, useState, useEffect } from "react";
import { motion } from "framer-motion";
import { uploadNovel, ApiError, fetchAllCharacters, listUniversalGroups, createUniversalGroup } from "../../lib/api.js";
import { useToast } from "../../context/ToastContext.jsx";
import InkUnderline from "../ui/InkUnderline.jsx";
import Dropzone from "./Dropzone.jsx";
import ResumePanel from "./ResumePanel.jsx";
import Bookshelf from "../library/Bookshelf.jsx";
import UniverseGroupModal from "../library/UniverseGroupModal.jsx";
import "./upload-page.css";

export default function UploadPage({ onUploaded, onResume, onDeleteBook, onResumeGroup, resumeLoading, resumeError, books = [] }) {
  const toast = useToast();
  const [progress, setProgress] = useState(0);
  const [stage, setStage] = useState(null);
  const [error, setError] = useState(null);
  const [fileName, setFileName] = useState(null);

  // Universal cross-book states
  const [allCharacters, setAllCharacters] = useState([]);
  const [universalGroups, setUniversalGroups] = useState([]);
  const [modalOpen, setModalOpen] = useState(false);

  const loadUniversalData = useCallback(async () => {
    if (books.length === 0) return;
    try {
      const [chars, groups] = await Promise.all([
        fetchAllCharacters(),
        listUniversalGroups(),
      ]);
      setAllCharacters(chars);
      setUniversalGroups(groups);
    } catch (err) {
      console.error("Failed to load universal cross-book data:", err);
    }
  }, [books.length]);

  useEffect(() => {
    loadUniversalData();
  }, [loadUniversalData]);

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
        setTimeout(() => {
          onUploaded(result);
          loadUniversalData();
        }, 500);
      } catch (e) {
        setStage(null);
        setProgress(0);
        const msg = e instanceof ApiError ? e.message : "Upload processing failed.";
        setError(msg);
        toast.error(msg, "Upload failed");
      }
    },
    [onUploaded, loadUniversalData, toast]
  );

  const handleCreateUniversalGroup = async (charDescriptors, name) => {
    try {
      const newGroup = await createUniversalGroup(charDescriptors, name);
      toast.success(`Universal group "${newGroup.name}" created!`, "Group created");
      setModalOpen(false);
      loadUniversalData();
      if (onResumeGroup) {
        onResumeGroup(newGroup);
      }
    } catch (err) {
      toast.error(err.message || "Failed to create cross-book group chat.");
    }
  };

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

      <Bookshelf books={books} onSelectBook={onResume} onDeleteBook={onDeleteBook} />

      {books.length > 0 && (
        <section className="universal-groups-section" style={{ marginTop: "40px" }}>
          <div className="bookshelf-header" style={{ display: "flex", justifyContent: "between", alignItems: "center" }}>
            <div className="bookshelf-title-group">
              <span className="bookshelf-badge">Multi-Book Universe</span>
              <h2>Cross-Book Group Chats</h2>
            </div>
            <button
              onClick={() => setModalOpen(true)}
              className="universe-create-btn"
              style={{ fontSize: "0.85rem", padding: "8px 16px" }}
            >
              🌌 Create Cross-Book Chat
            </button>
          </div>

          {universalGroups.length > 0 ? (
            <div className="universal-groups-grid" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))", gap: "16px", marginTop: "20px" }}>
              {universalGroups.map((g) => (
                <div
                  key={g.group_id}
                  onClick={() => onResumeGroup && onResumeGroup(g)}
                  className="universe-group-card"
                  style={{
                    background: "rgba(255, 255, 255, 0.03)",
                    border: "1px solid rgba(255, 255, 255, 0.06)",
                    borderRadius: "14px",
                    padding: "16px",
                    cursor: "pointer",
                    transition: "all 0.2s"
                  }}
                  onMouseEnter={(e) => {
                    e.currentTarget.style.borderColor = "rgba(167, 139, 250, 0.4)";
                    e.currentTarget.style.background = "rgba(167, 139, 250, 0.03)";
                  }}
                  onMouseLeave={(e) => {
                    e.currentTarget.style.borderColor = "rgba(255, 255, 255, 0.06)";
                    e.currentTarget.style.background = "rgba(255, 255, 255, 0.03)";
                  }}
                >
                  <h4 style={{ margin: "0 0 6px", fontSize: "0.95rem", color: "#fff" }}>{g.name}</h4>
                  <p style={{ margin: 0, fontSize: "0.78rem", color: "rgba(255, 255, 255, 0.4)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    Members: {g.characters ? g.characters.map(c => c.character_id).join(", ") : g.character_ids.join(", ")}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <div
              style={{
                background: "rgba(255, 255, 255, 0.02)",
                border: "1px dashed rgba(255, 255, 255, 0.08)",
                borderRadius: "16px",
                padding: "30px",
                textAlign: "center",
                marginTop: "20px",
                color: "rgba(255, 255, 255, 0.4)",
                fontSize: "0.85rem"
              }}
            >
              No cross-book chats yet. Create one to let characters from different stories meet and chat!
            </div>
          )}
        </section>
      )}

      <UniverseGroupModal
        open={modalOpen}
        books={books}
        allCharacters={allCharacters}
        onClose={() => setModalOpen(false)}
        onCreateGroup={handleCreateUniversalGroup}
      />
    </div>
  );
}

