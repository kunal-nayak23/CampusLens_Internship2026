import { api } from "../../api/client.js";
import { STATUS } from "./constants.js";

/** The two analysed photos with detection boxes. Boxes are Gemini detections (0-1000 scale), coloured by change status. */
export default function Overlay2D({ run, uploads, selectedId, onSelect }) {
  const up = (id) => uploads.find((u) => u.id === id);
  const sides = [
    { key: "baseline", title: "Baseline", id: run.baseline_upload_id, idx: run.baseline_index, box: "baseline_box" },
    { key: "compare", title: "Compare", id: run.compare_upload_id, idx: run.compare_index, box: "compare_box" },
  ];
  return (
    <div className="d3-2d">
      {sides.map((s) => {
        const u = up(s.id);
        return (
          <figure key={s.key} className="d3-2d-fig">
            <div className="d3-2d-img" style={{ aspectRatio: u ? `${u.width} / ${u.height}` : "4 / 3" }}>
              <img src={api.imageUrl(s.id)} alt={`${s.title} image ${s.idx + 1}`} />
              <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="false">
                {run.entities.filter((e) => e[s.box]).map((e) => {
                  const [y0, x0, y1, x1] = e[s.box], sel = selectedId === e.id, c = STATUS[e.status].color;
                  return (
                    <g key={e.id} onClick={() => onSelect(sel ? null : e.id)} style={{ cursor: "pointer" }}>
                      <rect x={x0} y={y0} width={x1 - x0} height={y1 - y0} fill={c} fillOpacity={sel ? 0.28 : 0.1} stroke={c}
                        strokeWidth={sel ? 5 : 3} strokeDasharray={e.status === "removed" ? "14 8" : undefined} vectorEffect="non-scaling-stroke" />
                    </g>
                  );
                })}
              </svg>
              {run.entities.filter((e) => e[s.box] && (selectedId === e.id)).map((e) => (
                <span key={e.id} className="d3-2d-tag" style={{ left: `${e[s.box][1] / 10}%`, top: `${Math.max(0, e[s.box][0] / 10 - 6)}%`, background: STATUS[e.status].color }}>{e.label}</span>
              ))}
            </div>
            <figcaption className="muted small">{s.title} · Image {s.idx + 1}</figcaption>
          </figure>
        );
      })}
    </div>
  );
}
