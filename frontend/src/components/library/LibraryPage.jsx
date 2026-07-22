import { motion } from "framer-motion";
import CharacterCard from "./CharacterCard.jsx";
import EmptyState from "../ui/EmptyState.jsx";
import Button from "../ui/Button.jsx";
import { SkeletonCharacterCard } from "../ui/Skeleton.jsx";
import "./library-page.css";

export default function LibraryPage({ book, onSelectCharacter, onChangeBook }) {
  const isLoading = book.characters == null;
  const hasCharacters = !isLoading && book.characters.length > 0;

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
        <Button variant="ghost" size="sm" onClick={onChangeBook}>
          Choose a different book
        </Button>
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

      {hasCharacters && (
        <div className="character-grid">
          {book.characters.map((c, i) => (
            <CharacterCard key={c.id} character={c} index={i} onSelect={onSelectCharacter} />
          ))}
        </div>
      )}
    </div>
  );
}
