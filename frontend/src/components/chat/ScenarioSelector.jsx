import { useState, useRef, useEffect } from "react";
import { AnimatePresence, motion } from "framer-motion";
import Icon from "../ui/Icon.jsx";
import "./scenario-selector.css";

const PRESET_SCENARIOS = [
  "What if you had made the opposite choice at the turning point?",
  "What if you never met the person who changed your life?",
  "What if you lived in today's world?",
];
const MAX_SCENARIO = 240;

export default function ScenarioSelector({ activeScenario, onScenarioChange }) {
  const [open, setOpen] = useState(false);
  const [customScenarios, setCustomScenarios] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("narrava_scenarios") || "[]");
    } catch {
      return [];
    }
  });
  const [inputValue, setInputValue] = useState("");
  const rootRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (e) => rootRef.current && !rootRef.current.contains(e.target) && setOpen(false);
    const onKey = (e) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  useEffect(() => {
    localStorage.setItem("narrava_scenarios", JSON.stringify(customScenarios));
  }, [customScenarios]);

  const choose = (s) => {
    onScenarioChange(s);
    setOpen(false);
  };

  const handleAdd = (e) => {
    e?.preventDefault();
    const trimmed = inputValue.trim().slice(0, MAX_SCENARIO);
    if (!trimmed) return;
    if (!customScenarios.includes(trimmed)) setCustomScenarios((prev) => [...prev, trimmed]);
    setInputValue("");
    choose(trimmed);
  };

  const remove = (s, e) => {
    e.stopPropagation();
    setCustomScenarios((prev) => prev.filter((x) => x !== s));
    if (activeScenario === s) onScenarioChange(null);
  };

  const all = [...new Set([...PRESET_SCENARIOS, ...customScenarios])];

  return (
    <div className="scenario" ref={rootRef}>
      <button className={`tool-btn ${activeScenario ? "is-on is-whatif" : ""}`} onClick={() => setOpen((o) => !o)} aria-expanded={open} aria-haspopup="dialog">
        <Icon name="sparkle" size={15} />
        <span>What if</span>
      </button>

      <AnimatePresence>
        {open && (
          <motion.div
            className="scenario-pop"
            role="dialog"
            aria-label="Choose a what-if scenario"
            initial={{ opacity: 0, y: -6, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.98 }}
            transition={{ duration: 0.22, ease: [0.16, 1, 0.3, 1] }}
          >
            <p className="scenario-pop-title">Rewrite the story</p>
            <p className="scenario-pop-sub">The character answers as if this had happened. Each scenario keeps its own conversation.</p>

            <form className="scenario-input" onSubmit={handleAdd}>
              <input
                value={inputValue}
                maxLength={MAX_SCENARIO}
                onChange={(e) => setInputValue(e.target.value)}
                placeholder="What if you had never left the city?"
                autoFocus
              />
              <button type="submit" disabled={!inputValue.trim()}>
                Use this
              </button>
            </form>

            <div className="scenario-list" role="listbox">
              <button className={`scenario-option ${!activeScenario ? "is-active" : ""}`} onClick={() => choose(null)} role="option" aria-selected={!activeScenario}>
                <Icon name="book" size={14} />
                <span className="scenario-option-text">The original story</span>
              </button>
              {all.map((s) => (
                <button key={s} className={`scenario-option ${activeScenario === s ? "is-active" : ""}`} onClick={() => choose(s)} role="option" aria-selected={activeScenario === s}>
                  <Icon name="sparkle" size={14} />
                  <span className="scenario-option-text">{s}</span>
                  {customScenarios.includes(s) && (
                    <span className="scenario-remove" role="button" tabIndex={0} aria-label="Remove scenario" onClick={(e) => remove(s, e)} onKeyDown={(e) => e.key === "Enter" && remove(s, e)}>
                      <Icon name="close" size={12} />
                    </span>
                  )}
                </button>
              ))}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

/** Strip under the chat header while a what-if is active. */
export function ScenarioBanner({ scenario, onClear }) {
  return (
    <AnimatePresence>
      {scenario && (
        <motion.div
          className="scenario-banner"
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
        >
          <div className="scenario-banner-inner">
            <Icon name="sparkle" size={14} />
            <span className="label-mono">What if</span>
            <span className="scenario-banner-text">{scenario}</span>
            <button onClick={onClear}>Back to the original story</button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
