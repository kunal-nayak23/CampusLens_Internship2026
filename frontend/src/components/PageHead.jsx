import Icon from "./Icons.jsx";

/** Page heading used outside the three modules. */
export default function PageHead({ icon, eyebrow, title, accent = "indigo", children }) {
  return (
    <header className={`page-header accent-${accent}`}>
      <span className="page-header-icon" aria-hidden="true"><Icon name={icon} size={26} /></span>
      <div>
        <p className="eyebrow">{eyebrow}</p>
        <h1>{title}</h1>
        {children && <p className="lead">{children}</p>}
      </div>
    </header>
  );
}
