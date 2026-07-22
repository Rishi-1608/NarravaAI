import "./progress-bar.css";

export default function ProgressBar({ value = 0, indeterminate = false, label }) {
  return (
    <div className="progress-bar" role="progressbar" aria-valuenow={indeterminate ? undefined : value} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
      <div className="progress-track">
        <div
          className={`progress-fill ${indeterminate ? "is-indeterminate" : ""}`}
          style={!indeterminate ? { width: `${Math.min(100, Math.max(0, value))}%` } : undefined}
        />
      </div>
    </div>
  );
}
