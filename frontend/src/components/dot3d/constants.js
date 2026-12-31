// Shared by the 3D view, the 2D overlay and the dashboard so colours always mean the same thing.
export const STATUS = {
  added: { label: "Added", color: "#1f9d55", tone: "good" },
  removed: { label: "Removed", color: "#d64545", tone: "bad" },
  moved: { label: "Moved", color: "#e08a00", tone: "warn" },
  modified: { label: "Modified", color: "#7a4fd0", tone: "info" },
  unchanged: { label: "Unchanged", color: "#8a8f99", tone: "neutral" },
};
export const STATUS_ORDER = ["added", "removed", "moved", "modified", "unchanged"];
export const REL_LABEL = {
  on: "on", under: "under", above: "above", next_to: "next to", inside: "inside", attached_to: "attached to",
  connected_to: "connected to", in_front_of: "in front of", behind: "behind", part_of: "part of",
};
export const PLANE_W = 10;
export const boxCenter = (b) => [(b[1] + b[3]) / 2, (b[0] + b[2]) / 2];
export const ease = (t) => t * t * (3 - 2 * t);
