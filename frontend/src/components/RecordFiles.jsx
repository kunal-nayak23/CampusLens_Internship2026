import { api } from "../api/client.js";
import Icon from "./Icons.jsx";

/** The stored files of a record: image thumbnails (open full size) and documents (open or download). */
export default function RecordFiles({ uploads, label = "Uploaded files", groups }) {
  if (!uploads?.length) return null;
  const sets = groups ? groups.map(([key, title]) => [title, uploads.filter((u) => u.label === key)]).filter(([, list]) => list.length)
    : [[label, uploads]];
  return (
    <div className="record-files">
      {sets.map(([title, list]) => (
        <div key={title}>
          <p className="label">{title} <span className="muted small">({list.length})</span></p>
          <ul className="file-strip">
            {list.map((u, i) => (
              <li key={u.id}>
                <a href={api.imageUrl(u.id)} target="_blank" rel="noreferrer" title={`Open ${u.original_filename}`}>
                  {u.mime_type.startsWith("image/")
                    ? <img src={api.imageUrl(u.id)} alt={`${title} ${i + 1}: ${u.original_filename}`} loading="lazy" />
                    : <span className="doc-tile"><Icon name="doc" size={26} /><span>{u.original_filename.split(".").pop().toUpperCase()}</span></span>}
                  <span className="small file-name">{u.original_filename}</span>
                </a>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
