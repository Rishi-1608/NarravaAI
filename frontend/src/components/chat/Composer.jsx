import { useEffect, useRef } from "react";
import Icon from "../ui/Icon.jsx";

const MAX_LEN = 2000;

export default function Composer({ value, onChange, onSubmit, disabled, characterName }) {
  const ref = useRef(null);

  // Auto-grow up to ~6 lines.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "0px";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [value]);

  useEffect(() => {
    if (!disabled) ref.current?.focus();
  }, [disabled]);

  const onKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (value.trim() && !disabled) onSubmit({ preventDefault() {} });
    }
  };

  const canSend = value.trim().length > 0 && !disabled;

  return (
    <form className="composer" onSubmit={onSubmit}>
      <div className="composer-field">
        <textarea
          ref={ref}
          rows={1}
          value={value}
          maxLength={MAX_LEN}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder={`Ask ${characterName} anything…`}
          aria-label={`Message to ${characterName}`}
        />
        <button type="submit" className="composer-send" disabled={!canSend} aria-label="Send message">
          {disabled ? <span className="btn-spinner" aria-hidden="true" /> : <Icon name="send" size={17} />}
        </button>
      </div>
      <p className="composer-hint label-mono">
        Enter to send · Shift + Enter for a new line
        {value.length > MAX_LEN * 0.8 && <span> · {MAX_LEN - value.length} left</span>}
      </p>
    </form>
  );
}
