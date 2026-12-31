import { useState } from "react";

export const PASSWORD_HINT = "At least 10 characters, with a letter and a number or symbol.";

export default function PasswordField({ id, label, value, onChange, autoComplete, hint, disabled, required = true }) {
  const [shown, setShown] = useState(false);
  return (
    <div className="field">
      <label className="label" htmlFor={id}>{label}</label>
      <div className="password-row">
        <input id={id} type={shown ? "text" : "password"} value={value} required={required} maxLength={128} disabled={disabled}
          autoComplete={autoComplete} autoCapitalize="none" spellCheck={false} onChange={(e) => onChange(e.target.value)}
          aria-describedby={hint ? `${id}-hint` : undefined} />
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setShown((s) => !s)} aria-pressed={shown}
          aria-label={`${shown ? "Hide" : "Show"} ${label.toLowerCase()}`}>{shown ? "Hide" : "Show"}</button>
      </div>
      {hint && <span id={`${id}-hint`} className="muted small">{hint}</span>}
    </div>
  );
}
