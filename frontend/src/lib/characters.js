// Shared character identity helpers: one place for initials and the
// per-character "seal" colour, instead of a copy in every component.

// Pigments from an illuminator's palette — each reads on vellum and lapis night.
const SEALS = [
  { name: "lapis", ink: "#6f8bff", deep: "#26307a" },
  { name: "gilt", ink: "#e0b44f", deep: "#6b4a0c" },
  { name: "verdigris", ink: "#4fc1a6", deep: "#0f4d40" },
  { name: "madder", ink: "#e3738f", deep: "#6e1f35" },
  { name: "tyrian", ink: "#a77be8", deep: "#3d1f6e" },
  { name: "ochre", ink: "#d98e4a", deep: "#5e2f0b" },
];

function hash(str = "") {
  let h = 0;
  for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) >>> 0;
  return h;
}

export function sealFor(key = "") {
  return SEALS[hash(String(key)) % SEALS.length];
}

/** Inline style that sets --seal / --seal-deep for `.seal` and bookplates. */
export function sealStyle(key = "") {
  const s = sealFor(key);
  return { "--seal": s.ink, "--seal-deep": s.deep };
}

export function initials(name = "") {
  return (
    String(name)
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase())
      .join("") || "?"
  );
}

export function firstLetter(name = "") {
  return (String(name).trim()[0] || "?").toUpperCase();
}

export function prefersReducedMotion() {
  return typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
}
