import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { PLYLoader } from "three/examples/jsm/loaders/PLYLoader.js";

export const MAX_MODEL_BYTES = 60 * 1024 * 1024;

/** Parse a user-supplied .glb / .gltf (self-contained) / .ply file in the browser. Nothing is uploaded. */
export async function importModel(file) {
  if (file.size > MAX_MODEL_BYTES) throw new Error("That file is larger than 60 MB. Use a smaller or decimated model on a 16 GB laptop.");
  const ext = file.name.split(".").pop().toLowerCase();
  const buf = await file.arrayBuffer();
  if (ext === "glb" || ext === "gltf") {
    const data = ext === "gltf" ? new TextDecoder().decode(buf) : buf;
    const gltf = await new Promise((res, rej) => new GLTFLoader().parse(data, "", res, (e) => rej(new Error(e?.message || "Could not read this glTF file."))));
    let meshes = 0, tris = 0;
    gltf.scene.traverse((o) => { if (o.isMesh) { meshes += 1; const g = o.geometry; tris += (g.index ? g.index.count : g.getAttribute("position").count) / 3; } });
    return { kind: "gltf", scene: gltf.scene, name: file.name, stats: `${meshes} mesh(es), ${Math.round(tris).toLocaleString()} triangles` };
  }
  if (ext === "ply") {
    const geometry = new PLYLoader().parse(buf);
    const n = geometry.getAttribute("position").count;
    const isMesh = !!geometry.index;
    return { kind: isMesh ? "mesh" : "points", geometry, name: file.name, stats: isMesh ? `mesh, ${n.toLocaleString()} vertices` : `point cloud, ${n.toLocaleString()} points` };
  }
  throw new Error("Use a .glb, .gltf (self-contained) or .ply file.");
}
