"""Genuine multi-view 3D reconstruction (sparse point cloud) with OpenCV - no AI, no paid service.

SIFT features -> ratio-test matches -> essential matrix (RANSAC) -> relative pose -> triangulation from the first image;
extra images are registered with solvePnPRansac against the existing 3D points and add new points.

Limits that are reported, never hidden: intrinsics are ASSUMED (focal = 1.2 x longest side, EXIF ignored), scale is
arbitrary (up to scale), the result is sparse, and it only works when the photos overlap and show a mostly static scene
from different positions. If the geometry cannot be recovered the function returns ok=False - nothing is invented."""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass

import numpy as np

logger = logging.getLogger("campuslens.reconstruct")
MAX_SIDE = 1280
MAX_POINTS = 12000
MIN_INLIERS = 40
MIN_PARALLAX_DEG = 1.0


@dataclass
class View:
    index: int
    gray: np.ndarray
    rgb: np.ndarray
    kp: list
    desc: np.ndarray
    K: np.ndarray


def _load(data: bytes, index: int) -> View:
    import cv2
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    rgb = np.asarray(im)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    f = 1.2 * max(h, w)
    K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]], dtype=np.float64)
    kp, desc = cv2.SIFT_create(nfeatures=4000).detectAndCompute(gray, None)
    return View(index, gray, rgb, kp or [], desc if desc is not None else np.zeros((0, 128), np.float32), K)


def _match(a: View, b: View):
    import cv2
    if len(a.kp) < 20 or len(b.kp) < 20:
        return np.zeros((0, 2), np.float32), np.zeros((0, 2), np.float32), np.array([], int), np.array([], int)
    knn = cv2.BFMatcher(cv2.NORM_L2).knnMatch(a.desc, b.desc, k=2)
    good = [m for m, n in (p for p in knn if len(p) == 2) if m.distance < 0.75 * n.distance]
    ia = np.array([m.queryIdx for m in good], int)
    ib = np.array([m.trainIdx for m in good], int)
    pa = np.float32([a.kp[i].pt for i in ia]).reshape(-1, 2)
    pb = np.float32([b.kp[i].pt for i in ib]).reshape(-1, 2)
    return pa, pb, ia, ib


def _triangulate(K, R1, t1, R2, t2, p1, p2):
    import cv2
    P1 = K @ np.hstack([R1, t1.reshape(3, 1)])
    P2 = K @ np.hstack([R2, t2.reshape(3, 1)])
    X = cv2.triangulatePoints(P1, P2, p1.T.astype(np.float64), p2.T.astype(np.float64))
    return (X[:3] / X[3]).T


def _reproj_ok(K, R, t, X, p, tol=3.0):
    import cv2
    proj, _ = cv2.projectPoints(X.reshape(-1, 1, 3), cv2.Rodrigues(R)[0], t.reshape(3, 1), K, None)
    err = np.linalg.norm(proj.reshape(-1, 2) - p, axis=1)
    z = (R @ X.T + t.reshape(3, 1))[2]
    return (err < tol) & (z > 0)


def reconstruct(images: list[tuple[int, bytes]]) -> dict:
    """images: [(upload position, bytes)]. Returns a JSON-ready dict; ok=False with a reason when it cannot be done."""
    import cv2
    if len(images) < 2:
        return {"ok": False, "reason": "At least two overlapping photos are needed."}
    views = [_load(b, i) for i, b in images]
    v0 = views[0]
    # choose the partner of view 0 with the most matches
    best = None
    for v in views[1:]:
        pa, pb, ia, ib = _match(v0, v)
        if len(pa) >= MIN_INLIERS and (best is None or len(pa) > len(best[1][0])):
            best = (v, (pa, pb, ia, ib))
    if best is None:
        return {"ok": False, "reason": "The photos share too few matching features. Use photos of the same static scene taken from different positions, with at least 60% overlap."}
    v1, (pa, pb, ia, ib) = best
    E, mask = cv2.findEssentialMat(pa, pb, v0.K, method=cv2.RANSAC, prob=0.999, threshold=1.5)
    if E is None or E.shape != (3, 3) or mask is None or int(mask.sum()) < MIN_INLIERS:
        return {"ok": False, "reason": "No consistent camera geometry was found between the photos (not enough inliers). The camera may not have moved, or the scene changed too much."}
    m = mask.ravel().astype(bool)
    n_pose, R, t, pmask = cv2.recoverPose(E, pa[m], pb[m], v0.K)
    if n_pose < MIN_INLIERS:
        return {"ok": False, "reason": "The relative camera pose could not be recovered reliably."}
    t = t.ravel()
    p_a, p_b, i_a = pa[m][pmask.ravel() > 0], pb[m][pmask.ravel() > 0], ia[m][pmask.ravel() > 0]
    X = _triangulate(v0.K, np.eye(3), np.zeros(3), R, t, p_a, p_b)
    ok = _reproj_ok(v0.K, np.eye(3), np.zeros(3), X, p_a) & _reproj_ok(v0.K, R, t, X, p_b)
    # reject near-zero parallax (depth would be meaningless)
    ray_a = np.linalg.inv(v0.K) @ np.vstack([p_a.T, np.ones(len(p_a))]); ray_b = R.T @ (np.linalg.inv(v1.K) @ np.vstack([p_b.T, np.ones(len(p_b))]))
    cosang = np.sum(ray_a * ray_b, 0) / (np.linalg.norm(ray_a, axis=0) * np.linalg.norm(ray_b, axis=0))
    ok &= np.degrees(np.arccos(np.clip(cosang, -1, 1))) > MIN_PARALLAX_DEG
    if ok.sum() < MIN_INLIERS:
        return {"ok": False, "reason": "The viewpoints are too close together to measure depth. Move the camera sideways between photos."}
    X, p_a, i_a = X[ok], p_a[ok], i_a[ok]
    pts, cols = [X], [v0.rgb[np.clip(p_a[:, 1].astype(int), 0, v0.rgb.shape[0] - 1), np.clip(p_a[:, 0].astype(int), 0, v0.rgb.shape[1] - 1)]]
    kp_to_3d = {int(k): j for j, k in enumerate(i_a)}  # keypoint index in view 0 -> point row
    cams = [{"upload_index": v0.index, "R": np.eye(3).tolist(), "t": [0, 0, 0], "center": [0, 0, 0]},
            {"upload_index": v1.index, "R": R.tolist(), "t": t.tolist(), "center": (-R.T @ t).tolist()}]
    registered = [v0.index, v1.index]
    skipped = []
    for v in views:
        if v is v0 or v is v1:
            continue
        pa2, pb2, ia2, ib2 = _match(v0, v)
        rows = [(kp_to_3d[int(i)], j) for j, i in enumerate(ia2) if int(i) in kp_to_3d]
        if len(rows) < 12:
            skipped.append({"upload_index": v.index, "reason": "too few matches with the reference photo"})
            continue
        obj = X[[r for r, _ in rows]].astype(np.float64)
        img = pb2[[j for _, j in rows]].astype(np.float64)
        okp, rvec, tvec, inl = cv2.solvePnPRansac(obj, img, v.K, None, reprojectionError=4.0, iterationsCount=200)
        if not okp or inl is None or len(inl) < 12:
            skipped.append({"upload_index": v.index, "reason": "camera pose could not be verified"})
            continue
        Rv, _ = cv2.Rodrigues(rvec); tv = tvec.ravel()
        cams.append({"upload_index": v.index, "R": Rv.tolist(), "t": tv.tolist(), "center": (-Rv.T @ tv).tolist()})
        registered.append(v.index)
        # new points: matches between view 0 and this view that are not yet triangulated
        new = [j for j, i in enumerate(ia2) if int(i) not in kp_to_3d]
        if len(new) >= 8:
            Xn = _triangulate(v0.K, np.eye(3), np.zeros(3), Rv, tv, pa2[new], pb2[new])
            good = _reproj_ok(v0.K, np.eye(3), np.zeros(3), Xn, pa2[new]) & _reproj_ok(v.K, Rv, tv, Xn, pb2[new])
            for k, g in zip(np.array(new)[good], range(good.sum())):
                kp_to_3d[int(ia2[k])] = sum(len(p) for p in pts) + g
            if good.any():
                pts.append(Xn[good])
                q = pa2[new][good]
                cols.append(v0.rgb[np.clip(q[:, 1].astype(int), 0, v0.rgb.shape[0] - 1), np.clip(q[:, 0].astype(int), 0, v0.rgb.shape[1] - 1)])
            X = np.vstack(pts)
    P, C = np.vstack(pts), np.vstack(cols)
    # drop gross outliers (beyond 3 x median distance from the median point)
    med = np.median(P, 0); d = np.linalg.norm(P - med, axis=1)
    keep = d < 3 * max(np.median(d), 1e-6) + 1e-6
    P, C = P[keep], C[keep]
    if len(P) > MAX_POINTS:
        sel = np.random.default_rng(0).choice(len(P), MAX_POINTS, replace=False)
        P, C = P[sel], C[sel]
    # scale so the cloud spans ~10 units (display only; real scale is unknown)
    span = float(np.percentile(np.linalg.norm(P - np.median(P, 0), axis=1), 95)) or 1.0
    s = 5.0 / span
    ctr = np.median(P, 0)
    P = (P - ctr) * s
    for c in cams:
        c["center"] = ((np.array(c["center"]) - ctr) * s).tolist()
    # OpenCV camera frame is x right, y down, z forward; flip y/z for a y-up display frame
    flip = np.array([1, -1, -1.0])
    P = P * flip
    for c in cams:
        c["center"] = (np.array(c["center"]) * flip).round(3).tolist()
        c["R"] = np.round(np.array(c["R"]), 4).tolist(); c["t"] = np.round(np.array(c["t"]), 4).tolist()
    return {
        "ok": True, "kind": "sparse_point_cloud", "genuine": True,
        "points": np.round(P, 3).reshape(-1).tolist(), "colors": C.astype(np.uint8).reshape(-1).tolist(),
        "point_count": int(len(P)), "cameras": cams, "registered_uploads": registered, "skipped": skipped,
        "assumptions": ["Camera focal length assumed (1.2 x longest image side); EXIF is ignored.",
                        "Scale is arbitrary (reconstruction is up to scale).",
                        "Sparse points only: a point cloud of matched features, not a surface or mesh.",
                        "Assumes a mostly static scene; objects that changed between photos can produce wrong points."],
        "method": "OpenCV SIFT + essential matrix + triangulation + PnP registration (no AI model).",
    }
