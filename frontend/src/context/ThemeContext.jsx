import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

const ThemeContext = createContext(null);
const STORAGE_KEY = "narravaai:theme"; // "light" | "dark" | "system"

function getSystemPref() {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function resolve(mode) {
  return mode === "system" ? getSystemPref() : mode;
}

export function ThemeProvider({ children }) {
  const [mode, setMode] = useState(() => {
    try {
      return localStorage.getItem(STORAGE_KEY) || "system";
    } catch {
      return "system";
    }
  });
  const [resolved, setResolved] = useState(() => resolve(mode));

  useEffect(() => {
    const applied = resolve(mode);
    setResolved(applied);
    document.documentElement.setAttribute("data-theme", applied);
    try {
      localStorage.setItem(STORAGE_KEY, mode);
    } catch {
      /* storage unavailable — theme just won't persist */
    }
  }, [mode]);

  useEffect(() => {
    if (mode !== "system") return undefined;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = () => {
      const applied = getSystemPref();
      setResolved(applied);
      document.documentElement.setAttribute("data-theme", applied);
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [mode]);

  const setThemeAnimated = useCallback((next, originEvent) => {
    const run = () => setMode(next);

    const reduceMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (reduceMotion || !document.startViewTransition) {
      run();
      return;
    }

    // Animate the switch as a circular reveal expanding from the toggle button.
    const x = originEvent?.clientX ?? window.innerWidth - 40;
    const y = originEvent?.clientY ?? 40;
    const endRadius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y)
    );

    const transition = document.startViewTransition(() => run());
    transition.ready.then(() => {
      document.documentElement.animate(
        {
          clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${endRadius}px at ${x}px ${y}px)`],
        },
        { duration: 560, easing: "cubic-bezier(0.65, 0, 0.35, 1)", pseudoElement: "::view-transition-new(root)" }
      );
    });
  }, []);

  const value = useMemo(
    () => ({ mode, resolved, setMode: setThemeAnimated }),
    [mode, resolved, setThemeAnimated]
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used within ThemeProvider");
  return ctx;
}
