import { useMemo } from "react";
import { prefersReducedMotion } from "../../lib/characters.js";
import "./ink-text.css";

/**
 * The signature motion: a character's reply "inks in" word by word, each
 * word settling from blur onto the page like fresh ink.
 *
 * - Only used for freshly-arrived replies (history renders instantly).
 * - Total reveal is capped (~1.8s) so long replies don't drag.
 * - Reduced-motion users get plain text.
 */
const PER_WORD_MS = 34;
const MAX_TOTAL_MS = 1800;

export default function InkText({ text = "", as: Tag = "p", className = "", startDelay = 0 }) {
  const parts = useMemo(() => String(text).split(/(\s+)/), [text]);

  if (prefersReducedMotion()) {
    return <Tag className={className}>{text}</Tag>;
  }

  const wordCount = parts.filter((p) => p && !/^\s+$/.test(p)).length || 1;
  const step = Math.min(PER_WORD_MS, MAX_TOTAL_MS / wordCount);

  let w = 0;
  return (
    <Tag className={`ink-text ${className}`}>
      <span className="visually-hidden">{text}</span>
      {parts.map((part, i) => {
        if (!part) return null;
        if (/^\s+$/.test(part)) return part;
        const delay = startDelay + w * step;
        w += 1;
        return (
          <span key={i} className="ink-word" aria-hidden="true" style={{ animationDelay: `${delay}ms` }}>
            {part}
          </span>
        );
      })}
    </Tag>
  );
}
