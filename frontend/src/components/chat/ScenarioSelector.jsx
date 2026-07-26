import { useState, useRef, useEffect } from "react";
import "./scenario-selector.css";

const PRESET_SCENARIOS = [
  "What if you never met your closest ally?",
  "What if you had made the opposite choice at the turning point?",
  "What if you lived in the modern world?",
];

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
  const dropdownRef = useRef(null);

  // Close on outside click
  useEffect(() => {
    function handleClickOutside(e) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target)) {
        setOpen(false);
      }
    }
    if (open) document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [open]);

  // Save custom scenarios to localStorage
  useEffect(() => {
    localStorage.setItem("narrava_scenarios", JSON.stringify(customScenarios));
  }, [customScenarios]);

  const handleAddScenario = () => {
    const trimmed = inputValue.trim();
    if (!trimmed) return;
    if (!customScenarios.includes(trimmed)) {
      setCustomScenarios((prev) => [...prev, trimmed]);
    }
    onScenarioChange(trimmed);
    setInputValue("");
    setOpen(false);
  };

  const handleRemoveScenario = (s, e) => {
    e.stopPropagation();
    setCustomScenarios((prev) => prev.filter((x) => x !== s));
    if (activeScenario === s) onScenarioChange(null);
  };

  const allScenarios = [...new Set([...PRESET_SCENARIOS, ...customScenarios])];

  return (
    <div className="scenario-selector" ref={dropdownRef} style={{ position: "relative" }}>
      <div
        className={`scenario-toggle ${activeScenario ? "active" : ""}`}
        onClick={() => setOpen(!open)}
      >
        <span className="icon">🔮</span>
        <span>{activeScenario ? "What If" : "Scenario"}</span>
      </div>

      {activeScenario && (
        <span className="scenario-active-badge" title={activeScenario}>
          {activeScenario}
        </span>
      )}

      {open && (
        <div className="scenario-dropdown">
          <h4>💭 "What If" Scenarios</h4>

          <div className="scenario-input-row">
            <input
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAddScenario()}
              placeholder='e.g. "What if you never left the city?"'
              autoFocus
            />
            <button onClick={handleAddScenario}>Activate</button>
          </div>

          <div className="scenario-chips">
            <div
              className={`scenario-original ${!activeScenario ? "active" : ""}`}
              onClick={() => {
                onScenarioChange(null);
                setOpen(false);
              }}
            >
              📖 Original Story
            </div>

            {allScenarios.map((s) => (
              <div
                key={s}
                className={`scenario-chip ${activeScenario === s ? "active" : ""}`}
                onClick={() => {
                  onScenarioChange(s);
                  setOpen(false);
                }}
              >
                <span className="chip-text">{s}</span>
                {customScenarios.includes(s) && (
                  <span
                    className="chip-remove"
                    onClick={(e) => handleRemoveScenario(s, e)}
                  >
                    ✕
                  </span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
