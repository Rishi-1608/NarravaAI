import { useCallback, useState, useEffect } from "react";
import { motion } from "framer-motion";
import { uploadNovel, followUploadJob, fetchActiveUploadJob, ApiError, fetchAllCharacters, listUniversalGroups, createUniversalGroup } from "../../lib/api.js";
import { useToast } from "../../context/ToastContext.jsx";
import { initials, sealStyle } from "../../lib/characters.js";
import Icon from "../ui/Icon.jsx";
import Dropzone from "./Dropzone.jsx";
import ResumePanel from "./ResumePanel.jsx";
import Bookshelf from "../library/Bookshelf.jsx";
import UniverseGroupModal from "../library/UniverseGroupModal.jsx";
import "./upload-page.css";

const ease = [0.16, 1, 0.3, 1];
const MAX_MB = 10;
// Jobs already announced. A job can be followed twice (leave the page and come
// back while it runs), and each book should be announced once.
const announced = new Set();

export default function UploadPage({ onUploaded, onBookAvailable, onResume, onDeleteBook, onResumeGroup, resumeLoading, resumeError, books = [] }) {
  const toast = useToast();
  const [progress, setProgress] = useState(0);
  const [stage, setStage] = useState(null);
  const [error, setError] = useState(null);
  const [fileName, setFileName] = useState(null);
  const [stageMessage, setStageMessage] = useState("");
  const [partial, setPartial] = useState(null); // { bookId, count } once the first characters are on the shelf

  const [allCharacters, setAllCharacters] = useState([]);
  const [universalGroups, setUniversalGroups] = useState([]);
  const [modalOpen, setModalOpen] = useState(false);

  const loadUniversalData = useCallback(async () => {
    if (books.length === 0) return;
    try {
      const [chars, groups] = await Promise.all([fetchAllCharacters(), listUniversalGroups()]);
      setAllCharacters(chars);
      // Only cross-book groups belong here; single-book groups live in their book's library.
      setUniversalGroups(groups.filter((g) => !g.book_id));
    } catch (err) {
      console.error("Failed to load cross-book data:", err);
    }
  }, [books.length]);

  useEffect(() => {
    loadUniversalData();
  }, [loadUniversalData]);

  // Map a backend job onto the timeline (queued counts as "upload" finishing).
  const applyJob = useCallback(
    (job) => {
      const s = job.stage === "queued" ? "upload" : job.stage === "done" ? "indexing" : job.stage;
      setStage(s);
      setProgress(job.progress == null ? null : Math.round(job.progress * 100));
      setStageMessage(job.message || "");
      if (job.book_id && job.characters_found > 0 && job.status !== "done") {
        setPartial((prev) => {
          if (prev?.count !== job.characters_found) onBookAvailable?.(); // refresh the shelf
          return { bookId: job.book_id, count: job.characters_found };
        });
        if (!announced.has(`first:${job.job_id}`)) {
          announced.add(`first:${job.job_id}`);
          toast.success("The first characters are ready. Start chatting while the rest of the book is read.", "Book on your shelf");
        }
      }
    },
    [onBookAvailable, toast]
  );

  const finish = useCallback(
    (result) => {
      setStage("done");
      setPartial(null);
      if (announced.has(`done:${result.book_id}`)) return;
      announced.add(`done:${result.book_id}`);
      toast.success(`Found ${result.characters?.length ?? 0} characters in “${result.title}”.`, "Book ready");
      setTimeout(() => {
        onUploaded(result);
        loadUniversalData();
      }, 700);
    },
    [onUploaded, loadUniversalData, toast]
  );

  const fail = useCallback((e) => {
    setStage(null);
    setProgress(0);
    setStageMessage("");
    setPartial(null);
    setError(e instanceof ApiError ? e.message : "The upload didn't finish. Check your connection and try again.");
  }, []);

  // Resume an upload that was in progress when the page was refreshed.
  useEffect(() => {
    let cancelled = false;
    fetchActiveUploadJob().then(async (job) => {
      if (!job || cancelled) return;
      setFileName(job.filename);
      applyJob(job);
      try {
        const result = await followUploadJob(job.job_id, { onJob: (j) => !cancelled && applyJob(j) });
        if (!cancelled) finish(result);
      } catch (e) {
        if (!cancelled) fail(e);
      }
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleFile = useCallback(
    async (file) => {
      if (!file) return;
      const isPdf = file.type === "application/pdf" || /\.pdf$/i.test(file.name);
      const isEpub = file.type === "application/epub+zip" || /\.epub$/i.test(file.name);
      if (!isPdf && !isEpub) {
        setError("That file isn't a PDF or EPUB. Export the novel as one and try again.");
        return;
      }
      if (file.size > MAX_MB * 1024 * 1024) {
        setError(`That file is over ${MAX_MB} MB. Try a smaller file or a single volume.`);
        return;
      }

      setError(null);
      setFileName(file.name);
      setStage("upload");
      setProgress(0);
      setPartial(null);

      setStageMessage("");
      try {
        const result = await uploadNovel(file, {
          onProgress: (pct) => setProgress(pct),
          onJob: applyJob,
        });
        finish(result);
      } catch (e) {
        fail(e);
      }
    },
    [applyJob, finish, fail]
  );

  const handleCreateUniversalGroup = async (charDescriptors, name) => {
    try {
      const newGroup = await createUniversalGroup(charDescriptors, name);
      toast.success(`“${newGroup.name}” is ready.`, "Scene created");
      setModalOpen(false);
      loadUniversalData();
      onResumeGroup?.(newGroup);
    } catch (err) {
      toast.error(err.message || "Couldn't create the scene.", "Scene not created");
    }
  };

  const nameFor = (bookId, charId) =>
    allCharacters.find((c) => c.book_id === bookId && c.id === charId)?.name || charId;

  const isBusy = stage !== null;

  return (
    <div className="home container">
      <section className="home-hero">
        <motion.div
          className="home-hero-copy"
          initial={{ opacity: 0, y: 22 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, ease }}
        >
          <span className="eyebrow-badge">Upload · Meet the cast · Ask anything</span>
          <h1 className="home-title">
            Talk to the people who live in your <em className="foil-text">books.</em>
          </h1>
          <p className="home-lede">
            Drop in a novel. We read every page, find who lives there, and let you ask them what the
            author never wrote down.
          </p>
        </motion.div>

        <motion.div
          className="home-hero-drop"
          initial={{ opacity: 0, y: 28, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.9, delay: 0.15, ease }}
        >
          <Dropzone
            onFile={handleFile}
            isBusy={isBusy}
            stage={stage}
            progress={progress}
            message={stageMessage}
            fileName={fileName}
            maxMb={MAX_MB}
            action={
              partial && (
                <button
                  type="button"
                  className="pill-btn dz-open-early"
                  onClick={(e) => {
                    e.stopPropagation();
                    onResume(partial.bookId);
                  }}
                >
                  <Icon name="book" size={14} />
                  Start chatting · {partial.count} {partial.count === 1 ? "character" : "characters"} so far
                </button>
              )
            }
          />

          {error && (
            <motion.p className="upload-error" role="alert" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
              {error}
            </motion.p>
          )}

          <ResumePanel onResume={onResume} loading={resumeLoading} error={resumeError} />
        </motion.div>
      </section>

      <Bookshelf books={books} onSelectBook={onResume} onDeleteBook={onDeleteBook} />

      {books.length > 0 && (
        <section className="home-section">
          <header className="section-head">
            <div>
              <span className="eyebrow-badge">Across your shelf</span>
              <h2 className="section-title">Cross-book scenes</h2>
              <p className="section-sub">Put characters from different novels in one conversation.</p>
            </div>
            <button className="pill-btn" onClick={() => setModalOpen(true)}>
              <Icon name="plus" size={14} />
              New scene
            </button>
          </header>

          {universalGroups.length > 0 ? (
            <div className="scene-grid">
              {universalGroups.map((g, i) => {
                const members = g.characters?.length
                  ? g.characters.map((c) => ({ key: `${c.book_id}:${c.character_id}`, name: nameFor(c.book_id, c.character_id) }))
                  : g.character_ids.map((id) => ({ key: id, name: id }));
                return (
                  <motion.button
                    key={g.group_id}
                    className="scene-card"
                    onClick={() => onResumeGroup?.(g)}
                    initial={{ opacity: 0, y: 16 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={{ once: true }}
                    transition={{ duration: 0.5, delay: i * 0.05, ease }}
                    whileHover={{ y: -3 }}
                  >
                    <span className="scene-seals" aria-hidden="true">
                      {members.slice(0, 4).map((m) => (
                        <span key={m.key} className="seal scene-seal" style={sealStyle(m.key)}>
                          {initials(m.name)}
                        </span>
                      ))}
                    </span>
                    <span className="scene-name">{g.name}</span>
                    <span className="scene-members">{members.map((m) => m.name).join(" · ")}</span>
                  </motion.button>
                );
              })}
            </div>
          ) : (
            <div className="scene-empty">
              <Icon name="globe" size={22} />
              <p>No cross-book scenes yet. Start one to see how characters from different stories get along.</p>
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
