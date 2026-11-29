import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import InkText from "../ui/InkText.jsx";
import { prefersReducedMotion } from "../../lib/characters.js";

// An original sample scene showing what a conversation feels like.
const SCENE = [
  { who: "you", text: "Why did you never send the letter?" },
  {
    who: "Eleanor Hart",
    text: "Because sending it would have made it true. I kept it in the drawer with the train tickets — both of them unused.",
    passages: 3,
  },
  { who: "you", text: "Do you regret it?" },
  { who: "Eleanor Hart", text: "Every winter. Never in spring.", passages: 1 },
];

const LINE_GAP_MS = 2600;

export default function ScriptDemo() {
  const reduce = prefersReducedMotion();
  const [shown, setShown] = useState(reduce ? SCENE.length : 1);
  const [cycle, setCycle] = useState(0);

  useEffect(() => {
    if (reduce) return undefined;
    const t = setTimeout(() => {
      if (shown < SCENE.length) setShown((n) => n + 1);
      else {
        setCycle((c) => c + 1);
        setShown(1);
      }
    }, shown < SCENE.length ? LINE_GAP_MS : LINE_GAP_MS * 2.2);
    return () => clearTimeout(t);
  }, [shown, reduce]);

  return (
    <div className="script-demo" aria-label="Example conversation">
      <p className="script-demo-heading label-mono">Act I · a sample scene</p>
      <AnimatePresence mode="wait">
        <motion.ol
          key={cycle}
          className="script-lines"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0, filter: "blur(4px)" }}
          transition={{ duration: 0.5 }}
        >
          {SCENE.slice(0, shown).map((line, i) => ({ line, i })).slice(Math.floor((shown - 1) / 2) * 2).map(({ line, i }) =>
            line.who === "you" ? (
              <motion.li
                key={`${cycle}-${i}`}
                className="script-line script-line-you"
                initial={{ opacity: 0, x: 10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
              >
                <span className="label-mono">You</span>
                <p>{line.text}</p>
              </motion.li>
            ) : (
              <li key={`${cycle}-${i}`} className="script-line script-line-character">
                <span className="speaker-name">{line.who}</span>
                <InkText text={line.text} startDelay={120} />
                <span className="script-stamp label-mono">
                  {line.passages} passage{line.passages === 1 ? "" : "s"} consulted
                </span>
              </li>
            )
          )}
        </motion.ol>
      </AnimatePresence>
    </div>
  );
}
