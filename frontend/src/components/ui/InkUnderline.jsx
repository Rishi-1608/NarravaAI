import { useId } from "react";
import "./ink-underline.css";

/**
 * A single flowing stroke that draws itself on mount. This is the
 * recurring signature motif: the AI "giving a book a living voice"
 * rendered as a line of ink writing itself, reused under hero
 * headings, section labels, and the upload progress indicator.
 */
export default function InkUnderline({ width = 180, className = "", delay = 0 }) {
  const id = useId();
  return (
    <svg
      className={`ink-underline ${className}`}
      viewBox={`0 0 ${width} 12`}
      width={width}
      height="12"
      aria-hidden="true"
      style={{ "--ink-delay": `${delay}ms` }}
    >
      <path
        id={id}
        d={`M2 7.5 C ${width * 0.22} 2, ${width * 0.4} 10.5, ${width * 0.58} 6 S ${width * 0.85} 2, ${width - 2} 7`}
        fill="none"
        stroke={`url(#ink-grad-${id})`}
        strokeWidth="3"
        strokeLinecap="round"
      />
      <defs>
        <linearGradient id={`ink-grad-${id}`} x1="0" x2="1">
          <stop offset="0%" stopColor="var(--signal-500)" />
          <stop offset="100%" stopColor="var(--amber-500)" />
        </linearGradient>
      </defs>
    </svg>
  );
}
