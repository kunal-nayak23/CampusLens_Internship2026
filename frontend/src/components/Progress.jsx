import Icon from "./Icons.jsx";
import Spinner from "./Spinner.jsx";

/**
 * Honest progress for a long single request: the server does the steps in order, but only
 * reports when everything is finished, so steps are shown as "expected" based on elapsed time.
 */
export default function Progress({ steps, elapsed, label = "Working" }) {
  let acc = 0;
  const idx = steps.findIndex((s) => { acc += s.seconds; return elapsed < acc; });
  const active = idx === -1 ? steps.length - 1 : idx;
  return (
    <div className="progress" role="status" aria-live="polite">
      <div className="row-between">
        <strong><Spinner label={label} /> {label}…</strong>
        <span className="muted small">{elapsed}s</span>
      </div>
      <div className="bar" aria-hidden="true"><span /></div>
      <ol className="progress-steps">
        {steps.map((s, i) => (
          <li key={s.label} className={i < active ? "is-done" : i === active ? "is-active" : ""}>
            {i < active ? <Icon name="check" size={16} /> : i === active ? <Spinner size={14} label={s.label} /> : <span style={{ width: 16 }} />}
            {s.label}
          </li>
        ))}
      </ol>
      {elapsed > 45 && <p className="muted small">Large or detailed images can take a minute or two. The server will report an error rather than hang.</p>}
    </div>
  );
}
