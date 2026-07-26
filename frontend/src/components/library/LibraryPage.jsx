import { useMemo, useState } from "react";
import { motion } from "framer-motion";
import CharacterCard from "./CharacterCard.jsx";
import GroupCard from "./GroupCard.jsx";
import RelationshipMap from "./RelationshipMap.jsx";
import EmptyState from "../ui/EmptyState.jsx";
import Button from "../ui/Button.jsx";
import { SkeletonCharacterCard } from "../ui/Skeleton.jsx";
import "./library-page.css";

export default function LibraryPage({ book, groups, onSelectCharacter, onSelectGroup, onCreateGroup, onChangeBook }) {
  const [selectMode, setSelectMode] = useState(false);
  const [selectedIds, setSelectedIds] = useState([]);
  const [viewMode, setViewMode] = useState("grid"); // "grid" | "map"

  const isLoading = book.characters == null;
  const hasCharacters = !isLoading && book.characters.length > 0;

  const memberNames = useMemo(() => {
    const map = {};
    book.characters?.forEach((c) => (map[c.id] = c.name));
    return map;
  }, [book.characters]);

  const toggleSelectMode = () => {
    setSelectMode((v) => !v);
    setSelectedIds([]);
  };

  const handleCardClick = (id) => {
    if (!selectMode) {
      onSelectCharacter(id);
      return;
    }
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleStartGroup = () => {
    if (selectedIds.length < 2) return;
    onCreateGroup(selectedIds);
    setSelectMode(false);
    setSelectedIds([]);
  };

  return (
    <div className="library-page container">
      <motion.div
        className="library-header"
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
      >
        <div>
          <span className="library-eyebrow">{isLoading ? "Opening book…" : "Now reading"}</span>
          <h1 title={book.title}>{book.title}</h1>
        </div>
        <div style={{ display: "flex", gap: "var(--space-2)" }}>
          {hasCharacters && (
            <div className="view-mode-toggle" style={{ display: "flex", background: "var(--bg-sunken)", borderRadius: "var(--radius-md)", padding: "2px" }}>
              <Button
                variant={viewMode === "grid" ? "secondary" : "ghost"}
                size="sm"
                onClick={() => setViewMode("grid")}
              >
                ▦ Grid
              </Button>
              <Button
                variant={viewMode === "map" ? "secondary" : "ghost"}
                size="sm"
                onClick={() => setViewMode("map")}
              >
                🕸 Map
              </Button>
            </div>
          )}
          <Button variant="ghost" size="sm" onClick={onChangeBook}>
            Choose a different book
          </Button>
        </div>
      </motion.div>

      {isLoading && (
        <div className="character-grid" aria-busy="true" aria-label="Loading characters">
          {Array.from({ length: 4 }).map((_, i) => (
            <SkeletonCharacterCard key={i} />
          ))}
        </div>
      )}

      {!isLoading && !hasCharacters && (
        <EmptyState
          icon="📖"
          title="No characters found yet"
          description="This book doesn't have any indexed characters. Try uploading a different manuscript."
          action={<Button variant="secondary" onClick={onChangeBook}>Upload another PDF</Button>}
        />
      )}

      {hasCharacters && groups.length > 0 && (
        <>
          <p className="library-section-title">Group chats</p>
          <div className="group-card-grid">
            {groups.map((g, i) => (
              <GroupCard key={g.group_id} group={g} memberNames={memberNames} index={i} onSelect={onSelectGroup} />
            ))}
          </div>
        </>
      )}

      {hasCharacters && viewMode === "map" && (
        <div style={{ marginTop: "var(--space-4)" }}>
          <RelationshipMap characters={book.characters} onSelectCharacter={onSelectCharacter} />
        </div>
      )}

      {hasCharacters && viewMode === "grid" && (
        <>
          <div className="library-toolbar">
            <p className="library-section-title" style={{ marginBottom: 0 }}>Characters</p>
            {selectMode ? (
              <span className="library-toolbar-hint">
                {selectedIds.length} selected — pick at least 2
              </span>
            ) : null}
            <div style={{ display: "flex", gap: "var(--space-2)" }}>
              {selectMode && (
                <Button variant="ghost" size="sm" onClick={toggleSelectMode}>
                  Cancel
                </Button>
              )}
              <Button
                variant={selectMode ? "primary" : "secondary"}
                size="sm"
                disabled={selectMode && selectedIds.length < 2}
                onClick={selectMode ? handleStartGroup : toggleSelectMode}
              >
                {selectMode ? "Start group chat" : "New group chat"}
              </Button>
            </div>
          </div>

          <div className="character-grid">
            {book.characters.map((c, i) => (
              <CharacterCard
                key={c.id}
                character={c}
                index={i}
                onSelect={handleCardClick}
                selectMode={selectMode}
                selected={selectedIds.includes(c.id)}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}
