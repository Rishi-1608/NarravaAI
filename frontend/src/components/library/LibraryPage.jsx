import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import CharacterCard from "./CharacterCard.jsx";
import GroupCard from "./GroupCard.jsx";
import RelationshipMap from "./RelationshipMap.jsx";
import EmptyState from "../ui/EmptyState.jsx";
import Button from "../ui/Button.jsx";
import WikiDrawer from "./WikiDrawer.jsx";
import Icon from "../ui/Icon.jsx";
import { SkeletonCharacterCard } from "../ui/Skeleton.jsx";
import { downloadWiki, rebuildWiki } from "../../lib/api.js";
import { useToast } from "../../context/ToastContext.jsx";
import "../upload/upload-page.css";
import "./library-page.css";

const ease = [0.16, 1, 0.3, 1];
const VIEWS = [
  { key: "grid", label: "Cast", icon: "grid" },
  { key: "map", label: "Relationships", icon: "constellation" },
];

export default function LibraryPage({ book, groups, onSelectCharacter, onSelectGroup, onCreateGroup, onChangeBook, onWikiBuilt }) {
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);
  const [viewMode, setViewMode] = useState("grid");
  const [downloading, setDownloading] = useState(false);
  const [wikiOpen, setWikiOpen] = useState(false);
  const [building, setBuilding] = useState(false);
  const toast = useToast();

  const handleBuildWiki = async () => {
    setBuilding(true);
    try {
      const pages = await rebuildWiki(book.book_id);
      onWikiBuilt?.();
      toast.success(`${pages.length} pages from this book's chapters and characters.`, "Wiki ready");
      setWikiOpen(true);
    } catch (err) {
      toast.error(err.message || "Couldn't build the wiki.", "Wiki");
    } finally {
      setBuilding(false);
    }
  };

  const handleDownloadWiki = async () => {
    setDownloading(true);
    try {
      await downloadWiki(book.book_id);
    } catch (err) {
      toast.error(err.message || "Couldn't download the wiki.", "Download failed");
    } finally {
      setDownloading(false);
    }
  };

  const isLoading = book.characters == null;
  const hasCharacters = !isLoading && book.characters.length > 0;

  const memberNames = useMemo(() => {
    const map = {};
    book.characters?.forEach((c) => (map[c.id] = c.name));
    return map;
  }, [book.characters]);

  // Leads vs supporting cast (books read before roles existed show one grid).
  const castGroups = useMemo(() => {
    const all = book.characters || [];
    const leads = all.filter((c) => c.role === "lead");
    const supporting = all.filter((c) => c.role !== "lead");
    if (!leads.length || !supporting.length) return [{ key: "all", label: "Cast", items: all }];
    return [
      { key: "leads", label: "Leads", items: leads },
      { key: "supporting", label: "Supporting cast", items: supporting },
    ];
  }, [book.characters]);

  const toggleSelectMode = () => {
    setSelectMode((v) => !v);
    setSelectedIds([]);
  };

  const handleCardClick = (id) => {
    if (!selectMode) return onSelectCharacter(id);
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleStartGroup = () => {
    if (selectedIds.length < 2) return;
    onCreateGroup(selectedIds);
    setSelectMode(false);
    setSelectedIds([]);
  };

  return (
    <div className="library container">
      <motion.header className="library-head" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.7, ease }}>
        <span className="eyebrow-badge">
          {isLoading ? "Opening the book" : `Dramatis personae · ${book.characters.length} characters`}
        </span>
        <h1 className="library-title" title={book.title}>
          {book.title}
        </h1>
        <span className="library-rule" aria-hidden="true" />
        <div className="library-actions">
          {hasCharacters && (
            <div className="segmented" role="tablist" aria-label="View">
              {VIEWS.map((v) => (
                <button
                  key={v.key}
                  role="tab"
                  aria-selected={viewMode === v.key}
                  className={`segmented-item ${viewMode === v.key ? "is-active" : ""}`}
                  onClick={() => setViewMode(v.key)}
                >
                  <Icon name={v.icon} size={14} />
                  <span>{v.label}</span>
                </button>
              ))}
            </div>
          )}
          {book.has_wiki && (
            <Button variant="ghost" size="sm" onClick={() => setWikiOpen(true)} icon={<Icon name="scroll" size={14} />}>
              Wiki
            </Button>
          )}
          {!book.has_wiki && book.status && book.status !== "reading" && hasCharacters && (
            <Button
              variant="ghost"
              size="sm"
              onClick={handleBuildWiki}
              disabled={building}
              icon={<Icon name="scroll" size={14} />}
              title="Build a wiki of this book's characters and chapters (no AI calls)"
            >
              {building ? "Building…" : "Build wiki"}
            </Button>
          )}
          {book.has_wiki && book.status === "ready" && (
            <Button
              variant="ghost"
              size="sm"
              onClick={handleDownloadWiki}
              disabled={downloading}
              icon={<Icon name="book" size={14} />}
              title="The book's wiki: characters, chapters, relationships and timeline as linked Markdown (OKF)"
            >
              {downloading ? "Preparing…" : "Download wiki"}
            </Button>
          )}
          <Button variant="ghost" size="sm" onClick={onChangeBook} icon={<Icon name="back" size={14} />}>
            All books
          </Button>
        </div>
      </motion.header>

      {!isLoading && book.status === "reading" && (
        <motion.div className="reading-banner" role="status" initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}>
          <span className="stage-spinner" aria-hidden="true" />
          <span>
            <strong>Still reading this book{book.progress != null ? ` · ${Math.round(book.progress * 100)}%` : ""}.</strong>{" "}
            You can chat now; new characters appear here as they're found, and profiles get richer as more chapters are read.
          </span>
        </motion.div>
      )}

      {!isLoading && book.status === "interrupted" && (
        <div className="reading-banner is-stopped" role="status">
          <Icon name="book" size={16} />
          <span>
            <strong>Reading stopped before the end</strong> (the server restarted). These characters work; upload the
            book again to find the rest of the cast.
          </span>
        </div>
      )}

      {isLoading && (
        <div className="plate-grid" aria-busy="true" aria-label="Loading characters">
          {Array.from({ length: 6 }).map((_, i) => (
            <SkeletonCharacterCard key={i} />
          ))}
        </div>
      )}

      {!isLoading && !hasCharacters && (
        <EmptyState
          icon={<Icon name="book" size={26} />}
          title="No characters found in this book"
          description="The text may be too short or scanned as images. Try another PDF with selectable text."
          action={<Button variant="secondary" onClick={onChangeBook}>Upload another book</Button>}
        />
      )}

      {hasCharacters && groups.length > 0 && (
        <section className="library-section">
          <header className="section-head">
            <div>
              <span className="eyebrow-badge">Group scenes</span>
              <h2 className="section-title">Conversations in progress</h2>
            </div>
          </header>
          <div className="scene-grid">
            {groups.map((g, i) => (
              <GroupCard key={g.group_id} group={g} memberNames={memberNames} index={i} onSelect={onSelectGroup} />
            ))}
          </div>
        </section>
      )}

      {hasCharacters && (
        <>
          {/* No nested AnimatePresence here: it stalls the page-level exit transition. */}
          {viewMode === "map" ? (
            <motion.section
              key="map"
              className="library-section"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease }}
            >
              <RelationshipMap characters={book.characters} onSelectCharacter={onSelectCharacter} />
            </motion.section>
          ) : (
            <motion.section
              key="grid"
              className="library-section"
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease }}
            >
              <header className="section-head">
                <div>
                  <span className="eyebrow-badge">The cast</span>
                  <h2 className="section-title">{selectMode ? "Choose who joins the scene" : "Who would you like to talk to?"}</h2>
                  {selectMode && <p className="section-sub">{selectedIds.length} chosen · pick at least 2</p>}
                </div>
                <div className="library-toolbar-actions">
                  {selectMode && (
                    <Button variant="ghost" size="sm" onClick={toggleSelectMode}>
                      Cancel
                    </Button>
                  )}
                  <Button
                    variant={selectMode ? "primary" : "secondary"}
                    size="sm"
                    icon={<Icon name="users" size={14} />}
                    disabled={selectMode && selectedIds.length < 2}
                    onClick={selectMode ? handleStartGroup : toggleSelectMode}
                  >
                    {selectMode ? `Start scene with ${selectedIds.length}` : "New group scene"}
                  </Button>
                </div>
              </header>

              {castGroups.map((group) => (
                <div key={group.key} className="cast-group">
                  {castGroups.length > 1 && (
                    <p className="cast-group-title">
                      <span>{group.label}</span>
                      <span className="label-mono">{group.items.length}</span>
                    </p>
                  )}
                  <div className={`plate-grid ${group.key === "supporting" ? "is-compact" : ""}`}>
                    {group.items.map((c, i) => (
                      <CharacterCard
                        key={c.id}
                        character={c}
                        index={Math.min(i, 12)}
                        onSelect={handleCardClick}
                        selectMode={selectMode}
                        selected={selectedIds.includes(c.id)}
                        compact={group.key === "supporting"}
                      />
                    ))}
                  </div>
                </div>
              ))}
            </motion.section>
          )}
        </>
      )}

      <WikiDrawer bookId={book.book_id} open={wikiOpen} onClose={() => setWikiOpen(false)} />
    </div>
  );
}
