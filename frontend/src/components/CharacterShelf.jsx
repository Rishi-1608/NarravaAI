function initials(name) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
}

// Deterministic pin color variation so the shelf doesn't look monotone —
// derived from the character id, not random, so it's stable across renders.
function pinHue(id) {
  let hash = 0;
  for (let i = 0; i < id.length; i++) hash = (hash * 31 + id.charCodeAt(i)) >>> 0;
  const hues = ["brass", "ribbon", "slate"];
  return hues[hash % hues.length];
}

export default function CharacterShelf({ characters, activeId, onSelect, bookTitle, onChangeBook }) {
  return (
    <aside className="shelf">
      <div className="shelf-header">
        <span className="shelf-eyebrow">Now reading</span>
        <h2 className="shelf-title" title={bookTitle}>
          {bookTitle}
        </h2>
        <button className="link-btn" onClick={onChangeBook}>
          Choose a different book
        </button>
      </div>

      <div className="shelf-list" role="list">
        {characters.map((c) => (
          <button
            key={c.id}
            role="listitem"
            className={`dossier-card ${activeId === c.id ? "is-active" : ""}`}
            onClick={() => onSelect(c.id)}
          >
            <span className={`pin pin-${pinHue(c.id)}`} aria-hidden="true">
              {initials(c.name)}
            </span>
            <span className="dossier-copy">
              <span className="dossier-name">{c.name}</span>
              <span className="dossier-snippet">{c.personality_summary}</span>
            </span>
            {activeId === c.id && <span className="ribbon-tab" aria-hidden="true" />}
          </button>
        ))}
      </div>
    </aside>
  );
}
