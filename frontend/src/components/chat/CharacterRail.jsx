import Icon from "../ui/Icon.jsx";
import { initials, sealStyle } from "../../lib/characters.js";

export default function CharacterRail({ characters, activeId, onSelect, onBackToLibrary }) {
  return (
    <aside className="rail" aria-label="Characters">
      <button className="rail-back" onClick={onBackToLibrary} aria-label="Back to the cast" title="Back to the cast">
        <Icon name="back" size={16} />
      </button>
      <span className="rail-rule" aria-hidden="true" />
      <nav className="rail-list">
        {characters.map((c) => {
          const active = c.id === activeId;
          return (
            <button
              key={c.id}
              className={`rail-item ${active ? "is-active" : ""}`}
              onClick={() => onSelect(c.id)}
              aria-current={active ? "true" : undefined}
              aria-label={`Talk to ${c.name}`}
            >
              {active && <span className="rail-halo" aria-hidden="true" />}
              <span className="seal rail-seal" style={sealStyle(c.id)}>
                {initials(c.name)}
              </span>
              <span className="rail-tip" role="tooltip">{c.name}</span>
            </button>
          );
        })}
      </nav>
    </aside>
  );
}
