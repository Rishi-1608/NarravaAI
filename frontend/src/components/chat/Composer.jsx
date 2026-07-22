import Button from "../ui/Button.jsx";

export default function Composer({ value, onChange, onSubmit, disabled, characterName }) {
  return (
    <form className="composer" onSubmit={onSubmit}>
      <input
        type="text"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={`Write to ${characterName}…`}
        disabled={disabled}
        aria-label={`Message to ${characterName}`}
      />
      <Button
        type="submit"
        variant="primary"
        size="md"
        disabled={!value.trim()}
        loading={disabled}
        magnetic
        icon={
          !disabled && (
            <svg viewBox="0 0 20 20" width="16" height="16" fill="none">
              <path d="M3 10h13m0 0-5-5m5 5-5 5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          )
        }
        aria-label="Send message"
      >
        Send
      </Button>
    </form>
  );
}
