import { useEffect, useId, useRef, useState } from "react";
import Icon from "./Icons.jsx";
import { useAppInfo } from "../hooks/useAppInfo.jsx";

const EXT_NAMES = { "image/jpeg": "JPG", "image/png": "PNG", "image/webp": "WebP" };
const formatSize = (b) => (b >= 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);
const makeId = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;

// Documents some tools accept besides images. The server checks the real type from the file's content.
const DOC_TYPES = {
  pdf: { mimes: ["application/pdf"], exts: [".pdf"], name: "PDF" },
  docx: { mimes: ["application/vnd.openxmlformats-officedocument.wordprocessingml.document"], exts: [".docx"], name: "DOCX" },
  xlsx: { mimes: ["application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"], exts: [".xlsx"], name: "XLSX" },
  txt: { mimes: ["text/plain"], exts: [".txt"], name: "TXT" },
  md: { mimes: ["text/markdown"], exts: [".md", ".markdown"], name: "Markdown" },
  csv: { mimes: ["text/csv"], exts: [".csv"], name: "CSV" },
};
export const isImageFile = (file) => (file?.type || "").startsWith("image/");

/**
 * Controlled image picker. `files` is an array of { id, file, previewUrl, label }.
 * Validates type, size and count on the client; the backend re-validates everything.
 *   multiple      allow several images (default false)
 *   labelOptions  optional [{value,label}] -> shows a label dropdown per image
 *   documents     optional keys of DOC_TYPES also accepted (e.g. ["pdf"]), up to documentMaxMb each
 *   maxCount      optional file count that replaces the per-request image limit (tools that read PDFs page by page)
 *   noun          optional ["a file", "files"] wording for the drop zone
 */
export default function ImageUploader({
  files,
  onChange,
  multiple = false,
  maxFiles,
  labelOptions,
  disabled = false,
  hint,
  documents = [],
  documentMaxMb = 20,
  maxCount,
  noun,
}) {
  const { limits } = useAppInfo();
  const inputId = useId();
  const inputRef = useRef(null);
  const [errors, setErrors] = useState([]);
  const [dragging, setDragging] = useState(false);
  const prevUrls = useRef(new Set());

  const countLimit = multiple ? (maxCount || Math.min(maxFiles || limits.max_files_per_request, limits.max_files_per_request)) : 1;
  const maxBytes = limits.max_upload_mb * 1024 * 1024;
  const accepted = limits.allowed_mime_types;
  const docs = documents.map((k) => DOC_TYPES[k]).filter(Boolean);
  const isDoc = (file) => docs.some((d) => d.mimes.includes(file.type) || d.exts.some((e) => file.name.toLowerCase().endsWith(e)));
  const typeText = [...accepted.map((t) => EXT_NAMES[t] || t), ...docs.map((d) => d.name)].join(", ");
  const [one, many] = noun || ["an image", "images"];
  const acceptAttr = [...accepted, ...docs.flatMap((d) => [...d.mimes, ...d.exts])].join(",");

  // Release object URLs for previews that were removed by the user or parent.
  // Do NOT revoke all URLs on unmount, because toggling camera capture can unmount ImageUploader
  // while the parent still holds the selected files.
  useEffect(() => {
    const current = new Set(files.map((f) => f.previewUrl));
    prevUrls.current.forEach((url) => !current.has(url) && URL.revokeObjectURL(url));
    prevUrls.current = current;
  }, [files]);

  function addFiles(fileList) {
    const incoming = Array.from(fileList || []);
    if (!incoming.length) return;
    const problems = [];
    const next = multiple ? [...files] : [];

    for (const file of incoming) {
      const doc = !accepted.includes(file.type) && isDoc(file);
      if (!accepted.includes(file.type) && !doc) {
        problems.push(`"${file.name}" is not a supported file. Use ${typeText}.`);
      } else if (doc && file.size > documentMaxMb * 1048576) {
        problems.push(`"${file.name}" is ${formatSize(file.size)}; the limit for documents is ${documentMaxMb} MB.`);
      } else if (!doc && file.size > maxBytes) {
        problems.push(`"${file.name}" is ${formatSize(file.size)}; the limit is ${limits.max_upload_mb} MB.`);
      } else if (file.size === 0) {
        problems.push(`"${file.name}" is empty.`);
      } else if (next.some((f) => f.file.name === file.name && f.file.size === file.size)) {
        problems.push(`"${file.name}" is already added.`);
      } else if (next.length >= countLimit) {
        problems.push(`You can add at most ${countLimit} ${countLimit === 1 ? "file" : "files"} here.`);
        break;
      } else {
        next.push({
          id: makeId(),
          file,
          previewUrl: URL.createObjectURL(file),
          label: labelOptions ? labelOptions[0].value : "",
        });
      }
    }
    setErrors(problems);
    onChange(next);
  }

  const remove = (id) => {
    setErrors([]);
    onChange(files.filter((f) => f.id !== id));
  };
  const setLabel = (id, label) => onChange(files.map((f) => (f.id === id ? { ...f, label } : f)));

  const full = files.length >= countLimit;
  const openPicker = () => !disabled && inputRef.current?.click();

  return (
    <div className="uploader">
      {!(full && !multiple) && (
        <div
          className={`dropzone${dragging ? " is-dragging" : ""}${disabled ? " is-disabled" : ""}`}
          role="button"
          tabIndex={disabled ? -1 : 0}
          aria-disabled={disabled}
          aria-describedby={`${inputId}-hint`}
          onClick={openPicker}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), openPicker())}
          onDragOver={(e) => { e.preventDefault(); !disabled && setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); !disabled && addFiles(e.dataTransfer.files); }}
        >
          <Icon name="upload" size={30} />
          <p className="dropzone-title">
            <span className="link-like">Choose {multiple ? many : one}</span> or drag and drop
          </p>
          <p id={`${inputId}-hint`} className="muted small">
            {hint || `${typeText} · up to ${limits.max_upload_mb} MB each${docs.length ? ` (documents up to ${documentMaxMb} MB)` : ""}`}
            {multiple && ` · ${files.length}/${countLimit} added`}
          </p>
          <input
            ref={inputRef}
            id={inputId}
            type="file"
            hidden
            multiple={multiple}
            accept={acceptAttr}
            disabled={disabled}
            onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }}
          />
        </div>
      )}

      {errors.length > 0 && (
        <ul className="field-errors" role="alert">
          {errors.map((m) => <li key={m}>{m}</li>)}
        </ul>
      )}

      {files.length > 0 && (
        <ul className={`previews${multiple ? " previews-grid" : ""}`} aria-label="Selected files">
          {files.map((item, i) => (
            <li key={item.id} className="preview">
              {isImageFile(item.file) ? <img src={item.previewUrl} alt={`Preview of ${item.file.name}`} />
                : <span className="doc-tile" aria-hidden="true"><Icon name="doc" size={26} /><span>{item.file.name.split(".").pop().toUpperCase()}</span></span>}
              <div className="preview-meta">
                <span className="preview-name" title={item.file.name}>{item.file.name}</span>
                <span className="muted small">{formatSize(item.file.size)}
                  {item.file.type === "application/pdf" && <> · <a href={item.previewUrl} target="_blank" rel="noreferrer">Preview</a></>}</span>
                {labelOptions && (
                  <select
                    aria-label={`Role of image ${i + 1}`}
                    value={item.label}
                    disabled={disabled}
                    onChange={(e) => setLabel(item.id, e.target.value)}
                  >
                    {labelOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                )}
              </div>
              <button
                type="button"
                className="icon-btn danger"
                onClick={() => remove(item.id)}
                disabled={disabled}
                aria-label={`Remove ${item.file.name}`}
              >
                <Icon name="trash" size={18} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
