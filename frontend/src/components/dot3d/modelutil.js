export function cloudToPly(cloud) {
  const n = cloud.point_count, rows = [];
  for (let i = 0; i < n; i += 1) rows.push(`${cloud.points[3 * i]} ${cloud.points[3 * i + 1]} ${cloud.points[3 * i + 2]} ${cloud.colors[3 * i]} ${cloud.colors[3 * i + 1]} ${cloud.colors[3 * i + 2]}`);
  const head = `ply\nformat ascii 1.0\ncomment CampusLens sparse reconstruction (up to scale)\nelement vertex ${n}\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n`;
  return new Blob([head + rows.join("\n") + "\n"], { type: "text/plain" });
}

export function disposeModel(model) {
  if (!model) return;
  if (model.geometry) model.geometry.dispose();
  if (model.scene) model.scene.traverse((o) => { o.geometry?.dispose?.(); const m = o.material; (Array.isArray(m) ? m : [m]).forEach((x) => x?.dispose?.()); });
}
