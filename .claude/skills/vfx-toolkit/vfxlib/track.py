"""Planar tracking: homographies from a reference frame, with drift correction and an honest failure mode."""
from __future__ import annotations
import cv2, hashlib, json
import numpy as np
from .core import FrameSource, Unsupported, log

LK = dict(winSize=(25, 25), maxLevel=4, criteria=(3, 30, .01))


def _pts(H, p):
    return cv2.perspectiveTransform(np.float32(p).reshape(-1, 1, 2), H).reshape(-1, 2)


def track_plane(src: FrameSource, ref_t, quad01, ctx, rigid=False, allow_partial=False):
    """Homographies (reference -> frame) for the surface inside quad01, in normalised 0-1 units.

    Returns (H [n,3,3], valid [n], quality 0-1)."""
    n = src.n
    key = hashlib.sha256(json.dumps([str(src.m.path), src.m.path.stat().st_mtime_ns, src.start, n, src.fps, round(ref_t, 4), np.round(quad01, 5).tolist(), rigid, src.fit, src.focus, "v3"]).encode()).hexdigest()[:16]
    f = ctx.cache / f"track-{key}.npz"
    if f.exists():
        d = np.load(f)
        H, valid, q = d["H"], d["valid"], float(d["q"])
    else:
        h = 960
        w = int(round(h * src.W / src.H / 2)) * 2
        S = FrameSource(src.m, w, h, src.fps, start=src.start, end=src.start + src.duration, fit=src.fit, focus=src.focus)
        gray = lambda i: cv2.createCLAHE(2.0, (8, 8)).apply(cv2.cvtColor(S.get(i), cv2.COLOR_BGR2GRAY))
        r = min(int(round(ref_t * src.fps)), n - 1)
        q01 = np.float32(quad01)
        c = q01.mean(0)
        poly = ((q01 - c) * 1.08 + c) * [w, h]
        g0 = gray(r)
        mask = np.zeros((h, w), np.uint8)
        cv2.fillConvexPoly(mask, np.int32(poly), 255)
        p0 = cv2.goodFeaturesToTrack(g0, 500, .008, 6, mask=mask)
        if p0 is None or len(p0) < 12:
            raise Unsupported("The chosen region has too little texture to track (fewer than 12 features). Pick a region with visible detail: signage, edges, a patterned surface.")
        p0 = p0.reshape(-1, 2)
        H, valid, score = np.tile(np.eye(3), (n, 1, 1)), np.zeros(n, bool), np.zeros(n)
        valid[r], score[r] = True, 1
        need = 8 if len(p0) < 40 else 12

        def fit(a, b):
            if rigid:
                M, i = cv2.estimateAffinePartial2D(a, b, ransacReprojThreshold=2.0)
                return (None if M is None else np.vstack([M, [0, 0, 1]])), i
            return cv2.findHomography(a, b, cv2.RANSAC, 2.0)

        for step in (1, -1):
            prev, Hp = g0, np.eye(3)
            i = r + step
            while 0 <= i < n:
                g = gray(i)
                q = _pts(Hp, p0)
                on = (q[:, 0] > 4) & (q[:, 0] < w - 4) & (q[:, 1] > 4) & (q[:, 1] < h - 4)
                if on.sum() < need:
                    break
                a = q[on].reshape(-1, 1, 2)
                b, s1, _ = cv2.calcOpticalFlowPyrLK(prev, g, a, None, **LK)
                bk, s2, _ = cv2.calcOpticalFlowPyrLK(g, prev, b, None, **LK)
                ok = (s1[:, 0] > 0) & (s2[:, 0] > 0) & (np.abs(bk - a).max((1, 2)) < 1.0)
                if ok.sum() < need:
                    break
                Hi, inl = fit(p0[on][ok], b.reshape(-1, 2)[ok])
                if Hi is None or inl.sum() < need or inl.mean() < .3:
                    break
                # drift correction: compare directly with the warped reference
                wr = cv2.warpPerspective(g0, Hi, (w, h))
                a2 = _pts(Hi, p0)[on].reshape(-1, 1, 2).astype(np.float32)
                b2, s3, _ = cv2.calcOpticalFlowPyrLK(wr, g, a2, None, winSize=(21, 21), maxLevel=2)
                ok2 = (s3[:, 0] > 0) & (np.abs(b2 - a2).max((1, 2)) < 6)
                if ok2.sum() >= need:
                    H2, inl2 = fit(p0[on][ok2], b2.reshape(-1, 2)[ok2])
                    if H2 is not None and inl2.sum() >= max(need, .5 * inl.sum()):
                        Hi, inl = H2, inl2
                area = cv2.contourArea(_pts(Hi, q01 * [w, h])) / max(cv2.contourArea(np.float32(q01 * [w, h])), 1)
                if not .02 < area < 50:
                    break
                H[i], valid[i], score[i] = Hi, True, float(inl.mean())
                prev, Hp = g, Hi
                i += step
        S.close()
        N = np.diag([w, h, 1.0])
        H = np.linalg.inv(N) @ H @ N
        q = float(score[valid].mean())
        np.savez(f, H=H, valid=valid, q=q)
    if not valid.all():
        v = np.nonzero(valid)[0]
        msg = f"Tracking holds from {v[0] / src.fps:.2f}s to {v[-1] / src.fps:.2f}s only (of {n / src.fps:.2f}s)."
        if not allow_partial:
            raise Unsupported(msg + " The surface leaves the frame, blurs or is covered after that. Trim with --start/--end, pick another region, or pass --allow-partial to fade the element in and out with the track.")
        ctx.note(msg + " The element fades out where the track ends.")
    log(f"track: {valid.mean():.0%} of frames, {q:.0%} inliers")
    if q < .5:
        ctx.note(f"Track confidence is low ({q:.0%} inliers); check the preview for sliding.")
    return H, valid, q


def smooth_quads(H, valid, quad01, win=5):
    """Per-frame corner positions (0-1) with light temporal smoothing against jitter."""
    Q = np.stack([_pts(h, quad01) for h in H]).astype(np.float64)
    v = np.nonzero(valid)[0]
    if len(v) > win:
        from scipy.signal import savgol_filter
        Q[v[0]:v[-1] + 1] = savgol_filter(Q[v[0]:v[-1] + 1], win, 2, axis=0, mode="interp")
    return Q


def visibility(valid, fps, sec=.3):
    v = np.nonzero(valid)[0]
    i = np.arange(len(valid))
    f = max(1, sec * fps)
    a = np.ones(len(valid))
    if v[0] > 0:
        a = np.minimum(a, (i - v[0]) / f)
    if v[-1] < len(valid) - 1:
        a = np.minimum(a, (v[-1] - i) / f)
    return np.clip(a, 0, 1)


def align_images(a, b):
    """Homography mapping image b onto a, from SIFT matches. Raises when the views do not match."""
    ga, gb = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)
    s = cv2.SIFT_create(6000)
    ka, da = s.detectAndCompute(ga, None)
    kb, db = s.detectAndCompute(gb, None)
    if da is None or db is None or min(len(ka), len(kb)) < 20:
        raise Unsupported("Not enough detail in the images to align them.")
    m = [x for x, y in cv2.BFMatcher().knnMatch(db, da, k=2) if x.distance < .78 * y.distance]
    if len(m) < 12:
        raise Unsupported(f"The two views do not match (only {len(m)} shared features). Shoot 'after' from the same spot, or give matching points.")
    H, inl = cv2.findHomography(np.float32([kb[x.queryIdx].pt for x in m]), np.float32([ka[x.trainIdx].pt for x in m]), cv2.RANSAC, 4.0)
    if H is None or inl.sum() < 12 or inl.mean() < .2:
        raise Unsupported("The two views share some detail but no consistent camera position. Give matching points or reshoot from the same spot.")
    # one matching object (a sign, a screen) is not a matching viewpoint: matches must span the frame
    p = np.float32([ka[x.trainIdx].pt for x, k in zip(m, inl[:, 0]) if k])
    lo, hi = np.percentile(p, [5, 95], axis=0)
    cover = float(np.prod((hi - lo) / [a.shape[1], a.shape[0]]))
    if cover < .2:
        raise Unsupported(f"The two shots match only in one part of the picture ({cover:.0%} of the frame), so they were taken from different positions. "
                          "Aligning them would distort the room. Shoot 'after' from the same spot, or force it with --points.")
    return H, float(inl.mean()), int(inl.sum())
