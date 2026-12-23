"""ייצוב "מסילה": מדידת תנועת המצלמה והחלפת המסלול כולו בקו חלק. מטפל גם בנדנוד הליכה איטי."""
import itertools
import os
import sys
from concurrent.futures import ThreadPoolExecutor
import vlib as v

LEVELS = ["line", 2.5, 1.8, 1.2, 0.8, 0.5, 0.3]  # מהחלק ביותר לעדין ביותר (שניות החלקה)


def gauss(a, s):
    import numpy as np
    r = min(int(3 * s) + 1, len(a) - 1)
    k = np.exp(-.5 * (np.arange(-r, r + 1) / s) ** 2)
    return np.stack([np.convolve(np.pad(c, r, "reflect", reflect_type="odd"), k / k.sum(), "valid") for c in a.T], 1)


def matrices(C, zoom, w, h):
    """C: תיקון לכל פריים (x, y, לוג-זום, סיבוב), סביב מרכז התמונה"""
    import numpy as np
    out = []
    for x, y, l, r in C:
        s = np.exp(l) * zoom
        c, q = s * np.cos(r), s * np.sin(r)
        out.append(np.array([[c, -q, w / 2 + x * zoom - c * w / 2 + q * h / 2], [q, c, h / 2 + y * zoom - q * w / 2 - c * h / 2]]))
    return out


def zoom_needed(C, w, h, top=3.0):
    """הזום הקטן ביותר שמסתיר את כל השוליים"""
    import cv2, numpy as np
    pts = np.array([[0, w, 0, w], [0, 0, h, h], [1, 1, 1, 1.]])

    def ok(z):
        for m in matrices(C, z, w, h):
            p = cv2.invertAffineTransform(m) @ pts
            if p.min() < 0 or p[0].max() > w - 1 or p[1].max() > h - 1:
                return False
        return True
    lo, hi = 1.0, top
    if not ok(hi):
        return float("inf")
    for _ in range(18):
        m = (lo + hi) / 2
        lo, hi = (lo, m) if ok(m) else (m, hi)
    return hi


def pair(a, b):
    """תנועה בין שני פריימים אפורים: dx, dy, לוג-זום, סיבוב. None אם אין התאמה אמינה"""
    import cv2, numpy as np
    h, w = b.shape
    pts = []
    for r, c in itertools.product(range(5), range(5)):
        y, x = r * h // 5, c * w // 5
        q = cv2.goodFeaturesToTrack(a[y:y + h // 5, x:x + w // 5], 20, .02, 8)
        if q is not None:
            pts.append(q + np.float32([x, y]))
    if not pts:
        return None
    p = np.concatenate(pts)
    k = dict(winSize=(17, 17), maxLevel=3, criteria=(3, 25, .005))
    q, s, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, **k)
    z, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **k)
    ok = (s.ravel() == 1) & (s2.ravel() == 1) & (np.linalg.norm((p - z)[:, 0], axis=1) < .2)
    if ok.sum() < 12:
        return None
    o = np.float32([w / 2, h / 2])
    m, inl = cv2.estimateAffinePartial2D(p[ok, 0] - o, q[ok, 0] - o, ransacReprojThreshold=.7, maxIters=800, confidence=.995)
    if m is None or inl.sum() < 10:
        return None
    return [m[0, 2], m[1, 2], np.log(np.hypot(m[0, 0], m[1, 0])), np.arctan2(m[1, 0], m[0, 0])]


def measure(frames, mats=None, batch=48):
    """frames: פריימים אפורים. mats: תיקון שיוחל לפני המדידה. מחזיר (מסלול מצטבר, פריימים בלי התאמה)"""
    import cv2, numpy as np
    clahe = lambda: cv2.createCLAHE(3, (8, 8))

    def prep(a):
        i, g = a
        g = clahe().apply(g)
        return g if mats is None else cv2.warpAffine(g, mats[min(i, len(mats) - 1)], g.shape[::-1], flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    old, res, last, it = cv2.getNumThreads(), [], None, enumerate(frames)
    cv2.setNumThreads(1)
    try:
        with ThreadPoolExecutor(os.cpu_count() or 2) as ex:
            while chunk := list(itertools.islice(it, batch)):  # מנות קטנות, כדי לא למלא את הזיכרון
                g = list(ex.map(prep, chunk))
                seq = ([last] if last is not None else []) + g
                res += ex.map(lambda q: pair(*q), zip(seq, seq[1:]))
                last = g[-1]
    finally:
        cv2.setNumThreads(old)
    lost = [i + 1 for i, r in enumerate(res) if r is None]
    M = np.array([r or [0, 0, 0, 0] for r in res], float).reshape(-1, 4)
    return np.vstack([np.zeros(4), M.cumsum(0)]), lost


def target(P, level, fps):
    """המסלול הרצוי"""
    import numpy as np
    if level != "line":
        return gauss(P, level * fps)
    t = np.linspace(-1, 1, len(P))
    return np.stack([np.polyval(np.polyfit(t, P[:, i], d), t) for i, d in enumerate((2, 3, 5, 0))], 1)


def wobble(P, fps, size):
    """נדנוד שנשאר בטווח של עד 2 שניות, בפיקסלים: x, y, זום, סיבוב"""
    import numpy as np
    D = P - gauss(P, fps * 1.0)
    D = (D - gauss(D, fps * 1.0)) * [1, 1, size / 2, size / 2]  # פעמיים: עקומה חלקה ומכוונת אינה נדנוד
    e = min(int(fps / 2), len(D) // 5)  # בקצוות אין מספיק מידע להחלקה אמינה
    D = D[e:len(D) - e]
    return np.sqrt((D ** 2).mean(0))


def solve(gray, w, h, fps, max_crop=.12, passes=2, log=lambda s: None):
    """gray(): מחזיר בכל קריאה מעבר חדש על הפריימים האפורים. מחזיר (מטריצות בגודל w על h, זום, רמה, נדנוד לפני, אחרי)"""
    import numpy as np
    P, lost = measure(gray())
    if len(P) < 12:
        v.die("הסרטון קצר מדי לייצוב")
    if len(lost) > max(2, len(P) * .02):
        v.die("אי אפשר לעקוב אחרי התנועה בחלק גדול מהסרטון (חשוך, מטושטש או עמוס מדי). כדאי לנסות --mode standard")
    if lost:
        v.die("נמצא מעבר בין צילומים בשניות " + ", ".join(f"{i / fps:.1f}" for i in lost) + ". יש לפצל קודם עם /auto-scenes")
    before = wobble(P, fps, h)

    def finish(C):
        C = C - [0, 0, C[:, 2].mean(), 0]
        return C, zoom_needed(C, w, h)
    for level in LEVELS:
        C, z = finish(target(P, level, fps) - P)
        if z <= 1 + max_crop:
            break
    else:
        v.die(f"התנועה חזקה מדי: נדרש חיתוך של {(z - 1) * 100:.0f}%. אפשר להגדיל את --max-crop")
    best = (C, z, P, before)
    for k in range(passes + 1):
        Q, _ = measure(gray(), matrices(C, z, w, h))
        q = wobble(Q, fps, h)
        log(f"סבב {k + 1}: נדנוד {q[0]:.2f}/{q[1]:.2f} פיקסלים")
        if (q * [1, 1, .3, .5]).sum() < (best[3] * [1, 1, .3, .5]).sum():
            best = (C, z, Q, q)
        elif k:
            break
        if k == passes:
            break
        # המדידה עצמה רועשת מעט, לכן גם התיקון מוחלק
        N = C + (target(Q, level, fps) - Q) * (1 if k == 0 else .7)
        s = fps / 50
        N, nz = finish(np.concatenate([gauss(N[:, :2], max(.5, 2 * s)), gauss(N[:, 2:], max(.5, 5 * s))], 1))
        if nz > 1 + max_crop:
            break
        C, z = N, nz
    C, z, _, after = best
    return matrices(C, z, w, h), z, level, before, after
