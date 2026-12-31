import { Suspense, useEffect, useMemo, useState } from "react";
import { Canvas } from "@react-three/fiber";
import { Html, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { PLANE_W, STATUS, ease } from "./constants.js";

/** One Canvas for three kinds of content. Only "cloud" is real geometry; "graph" is a layout of 2D detections. */

function useTexture(url) {
  const [tex, setTex] = useState(null);
  useEffect(() => {
    if (!url) { setTex(null); return undefined; }
    let dead = false;
    const loader = new THREE.TextureLoader();
    loader.setCrossOrigin("use-credentials");
    loader.load(url, (t) => { if (!dead) { t.colorSpace = THREE.SRGBColorSpace; setTex(t); } }, undefined, () => {});
    return () => { dead = true; };
  }, [url]);
  useEffect(() => () => tex?.dispose(), [tex]);
  return tex;
}

function ImagePlane({ url, z, opacity, height }) {
  const tex = useTexture(url);
  if (!tex) return null;
  return (
    <mesh position={[0, 0, z]}>
      <planeGeometry args={[PLANE_W, height]} />
      <meshBasicMaterial map={tex} transparent opacity={opacity} depthWrite={false} side={THREE.DoubleSide} />
    </mesh>
  );
}

const lerp = (a, b, k) => a + (b - a) * k;

function GraphScene({ run, t, layout, showLabels, showImages, selectedId, onSelect, urls, height }) {
  const k = ease(t);
  const L = layout === "layered" ? 2.2 : 0;
  const toWorld = (c) => (c ? [(c[0] / 1000 - 0.5) * PLANE_W, -(c[1] / 1000 - 0.5) * height] : null);
  const ents = useMemo(() => run.entities.map((e) => {
    const b = toWorld(e.baseline_center), c = toWorld(e.compare_center);
    const box = e.compare_box || e.baseline_box;
    const area = Math.max(0, (box[2] - box[0]) * (box[3] - box[1])) / 1e6;
    return { ...e, b, c, r: 0.14 + 0.4 * Math.sqrt(area) };
  }), [run, height]); // eslint-disable-line react-hooks/exhaustive-deps
  const byId = useMemo(() => Object.fromEntries(ents.map((e) => [e.id, e])), [ents]);

  // blended position at time t (layered mode uses the two states separately)
  const blend = (e) => { const b = e.b || e.c, c = e.c || e.b; return [lerp(b[0], c[0], k), lerp(b[1], c[1], k), 0]; };
  const alpha = (status) => (layout === "layered" ? 1 : status === "added" ? k : status === "removed" ? 1 - k : 1);
  const relAlpha = alpha;

  const nodes = [];
  if (layout === "layered") {
    ents.forEach((e) => {
      if (e.b) nodes.push({ key: `${e.id}b`, e, pos: [e.b[0], e.b[1], -L], ghost: e.status === "added" });
      if (e.c) nodes.push({ key: `${e.id}c`, e, pos: [e.c[0], e.c[1], L], ghost: e.status === "removed" });
    });
  } else {
    ents.forEach((e) => nodes.push({ key: e.id, e, pos: blend(e), ghost: false }));
  }
  const posOf = (id, side) => {
    const e = byId[id]; if (!e) return null;
    if (layout !== "layered") return blend(e);
    const p = side === "baseline" ? e.b : e.c;
    return p ? [p[0], p[1], side === "baseline" ? -L : L] : null;
  };

  return (
    <>
      {showImages && urls.baseline && <ImagePlane url={urls.baseline} z={layout === "layered" ? -L - 0.05 : -0.3} opacity={layout === "layered" ? 0.55 : 1 - k} height={height} />}
      {showImages && urls.compare && <ImagePlane url={urls.compare} z={layout === "layered" ? L - 0.05 : -0.29} opacity={layout === "layered" ? 0.55 : k} height={height} />}
      {run.relations.map((r, i) => {
        const sides = layout === "layered" ? (r.status === "unchanged" ? ["baseline", "compare"] : [r.status === "removed" ? "baseline" : "compare"]) : ["blend"];
        return sides.map((side) => {
          const a = posOf(r.source, side), b = posOf(r.target, side);
          if (!a || !b) return null;
          const col = r.status === "added" ? STATUS.added.color : r.status === "removed" ? STATUS.removed.color : "#6b7280";
          return <Line key={`${i}${side}`} points={[a, b]} color={col} lineWidth={1.6} transparent opacity={0.15 + 0.7 * relAlpha(r.status)} dashed={r.status === "removed"} dashSize={0.2} gapSize={0.12} />;
        });
      })}
      {layout === "layered" && ents.filter((e) => e.b && e.c && e.status !== "unchanged").map((e) => (
        <Line key={`m${e.id}`} points={[[e.b[0], e.b[1], -L], [e.c[0], e.c[1], L]]} color={STATUS[e.status].color} lineWidth={1} transparent opacity={0.6} dashed dashSize={0.15} gapSize={0.1} />
      ))}
      {nodes.map(({ key, e, pos, ghost }) => {
        const a = ghost ? 0.25 : alpha(e.status);
        if (a <= 0.02) return null;
        const sel = selectedId === e.id, col = STATUS[e.status].color;
        return (
          <group key={key} position={pos} scale={0.6 + 0.4 * a}>
            <mesh onClick={(ev) => { ev.stopPropagation(); onSelect(sel ? null : e.id); }} onPointerOver={() => (document.body.style.cursor = "pointer")} onPointerOut={() => (document.body.style.cursor = "")}>
              <sphereGeometry args={[e.r, 24, 18]} />
              <meshStandardMaterial color={col} transparent opacity={a} emissive={col} emissiveIntensity={sel ? 0.7 : 0.15} roughness={0.45} />
            </mesh>
            {sel && <mesh rotation={[Math.PI / 2, 0, 0]}><torusGeometry args={[e.r * 1.5, 0.02, 8, 48]} /><meshBasicMaterial color="#111214" /></mesh>}
            {showLabels && a > 0.5 && (
              <Html center distanceFactor={11} position={[0, e.r + 0.28, 0]} style={{ pointerEvents: "none" }}>
                <div className="d3-label" style={{ borderColor: col, fontWeight: sel ? 700 : 500 }}>{e.label}</div>
              </Html>
            )}
          </group>
        );
      })}
    </>
  );
}

function CloudScene({ cloud, showLabels }) {
  const geom = useMemo(() => {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(cloud.points, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(cloud.colors.map((c) => c / 255), 3));
    return g;
  }, [cloud]);
  useEffect(() => () => geom.dispose(), [geom]);
  return (
    <>
      <points geometry={geom}><pointsMaterial size={0.045} vertexColors sizeAttenuation /></points>
      {cloud.cameras.map((c, i) => (
        <group key={i} position={c.center}>
          <mesh><coneGeometry args={[0.12, 0.28, 4]} /><meshBasicMaterial color="#111214" /></mesh>
          {showLabels && <Html center distanceFactor={11} position={[0, 0.3, 0]} style={{ pointerEvents: "none" }}><div className="d3-label">Camera · image {c.upload_index + 1}</div></Html>}
        </group>
      ))}
      <gridHelper args={[12, 12, "#9aa0a6", "#d9dbd5"]} position={[0, -3.2, 0]} />
    </>
  );
}

function ModelScene({ model }) {
  const obj = useMemo(() => {
    if (!model) return null;
    let o;
    if (model.kind === "gltf") o = model.scene.clone(true);
    else if (model.kind === "points") {
      const hasColor = !!model.geometry.getAttribute("color");
      o = new THREE.Points(model.geometry, new THREE.PointsMaterial({ size: 0.03, vertexColors: hasColor, color: hasColor ? 0xffffff : 0x4a5568, sizeAttenuation: true }));
    } else {
      if (!model.geometry.getAttribute("normal")) model.geometry.computeVertexNormals();
      const hasColor = !!model.geometry.getAttribute("color");
      o = new THREE.Mesh(model.geometry, new THREE.MeshStandardMaterial({ color: hasColor ? 0xffffff : 0xb8bcc4, vertexColors: hasColor, side: THREE.DoubleSide, roughness: 0.7 }));
    }
    // normalise to a ~6 unit box centred on the origin
    const box = new THREE.Box3().setFromObject(o);
    const size = box.getSize(new THREE.Vector3()), ctr = box.getCenter(new THREE.Vector3());
    const s = 6 / (Math.max(size.x, size.y, size.z) || 1);
    const wrap = new THREE.Group();
    o.position.sub(ctr);
    wrap.add(o); wrap.scale.setScalar(s);
    return wrap;
  }, [model]);
  return obj ? <primitive object={obj} /> : null;
}

export default function Viewer3D({ mode, run, cloud, model, t = 0, layout = "blend", showLabels = true, showImages = true, selectedId, onSelect = () => {}, urls = {}, aspect = 0.75, height3d = 520 }) {
  const planeH = PLANE_W * aspect;
  return (
    <Canvas style={{ height: height3d, width: "100%", touchAction: "none" }} camera={{ position: mode === "graph" ? [0, 0, 12.5] : [0, 1.5, 11], fov: 50 }} dpr={[1, 1.75]} onPointerMissed={() => onSelect(null)}
      gl={{ antialias: true, powerPreference: "default" }}>
      <color attach="background" args={["#f3f4ef"]} />
      <ambientLight intensity={0.9} />
      <directionalLight position={[4, 6, 8]} intensity={1.1} />
      <Suspense fallback={null}>
        {mode === "graph" && run && <GraphScene run={run} t={t} layout={layout} showLabels={showLabels} showImages={showImages} selectedId={selectedId} onSelect={onSelect} urls={urls} height={planeH} />}
        {mode === "cloud" && cloud && <CloudScene cloud={cloud} showLabels={showLabels} />}
        {mode === "model" && model && <ModelScene model={model} />}
      </Suspense>
      <OrbitControls makeDefault enableDamping dampingFactor={0.12} enablePan enableZoom enableRotate minDistance={2} maxDistance={40} />
    </Canvas>
  );
}
