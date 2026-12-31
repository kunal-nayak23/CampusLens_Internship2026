import { Fragment } from "react";

// Tiny, safe renderer for model answers: paragraphs, "-" bullets, "1." lists and **bold**.
// No HTML is ever injected, so text coming from a photo or the model cannot run code.
function inline(text, onCite) {
  return text.split(/(\*\*[^*\n]+\*\*|\[S\d+\])/g).map((part, i) => {
    if (part.length > 4 && part.startsWith("**") && part.endsWith("**")) {
      return <strong key={i}>{part.slice(2, -2)}</strong>;
    }
    if (onCite && /^\[S\d+\]$/.test(part)) {
      const ref = part.slice(1, -1);
      return (
        <button key={i} type="button" className="chip-btn" style={{ padding: "0 0.35rem", margin: "0 0.1rem", fontSize: "0.85em" }}
          onClick={() => onCite(ref)} title={`Jump to source ${ref}`}>
          {part}
        </button>
      );
    }
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export function parseBlocks(text) {
  const blocks = [];
  let para = [];
  let list = null;
  const flushPara = () => { if (para.length) blocks.push({ type: "p", lines: para }); para = []; };
  const flushList = () => { if (list) blocks.push(list); list = null; };

  for (const raw of String(text || "").replace(/\r/g, "").split("\n")) {
    const line = raw.trim();
    if (!line) { flushPara(); flushList(); continue; }
    const bullet = line.match(/^[-*•]\s+(.*)$/);
    const num = line.match(/^\d+[.)]\s+(.*)$/);
    if (bullet || num) {
      flushPara();
      const type = bullet ? "ul" : "ol";
      if (!list || list.type !== type) { flushList(); list = { type, items: [] }; }
      list.items.push((bullet || num)[1]);
    } else {
      flushList();
      para.push(line);
    }
  }
  flushPara(); flushList();
  return blocks;
}

export default function RichText({ text, className = "", onCite }) {
  return (
    <div className={`rich ${className}`}>
      {parseBlocks(text).map((b, i) =>
        b.type === "p" ? <p key={i}>{b.lines.map((l, j) => <Fragment key={j}>{j > 0 && <br />}{inline(l, onCite)}</Fragment>)}</p>
        : b.type === "ul" ? <ul key={i}>{b.items.map((it, j) => <li key={j}>{inline(it, onCite)}</li>)}</ul>
        : <ol key={i}>{b.items.map((it, j) => <li key={j}>{inline(it, onCite)}</li>)}</ol>
      )}
    </div>
  );
}
