"""Snappy version: few in-betweens, uneven spacing, drift, body lean. Edit the settings block to retime."""

import numpy as np, cv2, os, glob, sys, fit_car as F
import render_rig as RR
from crop import load
from PIL import Image

# ---- settings ----
SPACING = {
    (1, 3): [0.20, 0.56],  # launch: slow start, then goes
    (3, 4): [0.25, 0.50, 0.75],  # full speed past camera, even and wide
    (4, 5): [0.32, 0.62, 0.87],
}  # whip round the back, then settle
DRIFT = {1: 0, 3: 28, 4: 38, 5: 22}  # degrees the car's travel lags behind its nose at each key
LEAN = {(1, 3): 0.10, (3, 4): 0.17, (4, 5): 0.15}  # peak body lean toward the outside of the turn
PULL = 0.85  # path roundness: lower = tighter loop
# -------------------
P, r, ps, cs, _ = F.solve([1, 3, 4, 5], True)
cam = cs[1]
K = [1, 3, 4, 5]
yaw = {}
prev = None
for k in K:
    y = ps[k][2] % (2 * np.pi)
    while prev is not None and y > prev:
        y -= 2 * np.pi  # the loop always turns the same way
    yaw[k] = prev = y
base = F.proj
place0 = F.place
fix = {}
for k in K:  # nudge the rig to each drawing's real size and place
    q, o, _l = F.obs3d(k, P, r)
    u = base(place0(q, ps[k]), cam)
    a = u - u.mean(0)
    b = o - o.mean(0)
    fix[k] = ((a * b).sum() / (a * a).sum(), o.mean(0) - u.mean(0), u.mean(0))
ref = np.array([[x, y, z] for x in (-1.9, 1.9) for y in (0.1, 1.0) for z in (-0.8, 0.8)])


def pose(a, b, t):
    h = lambda k: np.array([np.cos(yaw[k] + np.radians(DRIFT[k])), -np.sin(yaw[k] + np.radians(DRIFT[k]))])
    A, B = ps[a][:2], ps[b][:2]
    D = np.linalg.norm(B - A) * PULL * (1.35 if (a, b) == (4, 5) else 1)
    p = (
        (2 * t**3 - 3 * t * t + 1) * A
        + (t**3 - 2 * t * t + t) * h(a) * D
        + (3 * t * t - 2 * t**3) * B
        + (t**3 - t * t) * h(b) * D
    )
    return np.array([p[0], p[1], (1 - t) * yaw[a] + t * yaw[b]])


def frame(a, b, t):
    p = pose(a, b, t)
    k = LEAN[a, b] * np.sin(np.pi * t)
    s = (1 - t) * fix[a][0] + t * fix[b][0]
    off = (1 - t) * fix[a][1] + t * fix[b][1]
    c = base(place0(ref, p), cam).mean(0)
    F.proj = lambda Q, cm: (base(Q, cm) - c) * s + c + off

    def lean(Q, pp):  # shear by height, so the tyres stay on the ground
        Q = np.array(Q, float).copy()
        Q[:, 2] -= k * np.maximum(Q[:, 1] - 0.1, 0)
        return place0(Q, pp)

    F.place = lean
    o, bx = RR.car(P, r, p, cam, 4 * 28 / p[1] * s)
    F.proj = base
    F.place = place0
    return o, bx, p


if __name__ == "__main__":
    os.makedirs("guides", exist_ok=True)
    [os.remove(f) for f in glob.glob("guides/*.png")]
    white = lambda: np.full((F.H, F.W, 3), 255, np.uint8)
    seq = [(load(1), "1", "key"), (load(2), "2", "key")]
    trail = white()
    n = 0
    for (a, b), T in SPACING.items():
        for t in T:
            o, bx, p = frame(a, b, t)
            n += 1
            im = RR.stamp(white(), o, bx)
            RR.stamp(trail, o, bx)
            al = np.zeros((F.H, F.W, 1), np.float32)
            A = o[1][..., None] if o[1].ndim == 2 else o[1]
            al = RR.stamp(np.zeros((F.H, F.W, 3), np.float32), (np.repeat(A, 3, 2), A), bx)[..., :1]
            rgb = np.clip((im - 255 * (1 - al)) / np.maximum(al, 1e-3), 0, 255)
            cv2.imwrite(f"guides/{n:02d}_between_{a}_and_{b}.png", np.dstack([rgb, al * 255]).astype(np.uint8))
            u = F.proj(place0(ref, p), cam)
            print(a, b, t, "yaw", round(np.degrees(p[2])), "box", bx)
            seq.append((im, f"{a}>{b}", "ib"))
        seq.append((load(b), str(b), "key"))
    L = [cv2.resize(s[0], (1180, 820), interpolation=cv2.INTER_AREA) for s in seq]
    I = [Image.fromarray(x[..., ::-1]) for x in L]
    on1 = {"1": 8, "2": 10, "3": 2, "4": 2, "5": 14}  # exposures at 24 fps; every in-between = 1
    for name, m in (("whip_on_ones", 1), ("whip_on_twos", 2)):
        d = [(on1[s[1]] * (m if s[1] in "34" else 1) if s[2] == "key" else m) for s in seq]
        if m == 2:
            d = [2 if s[1] in ("3", "4") else x for s, x in zip(seq, d)]
        cum = np.round(np.cumsum([0] + d) * 100 / 24).astype(int)
        I[0].save(
            name + ".gif", save_all=True, append_images=I[1:], duration=[int(x) * 10 for x in np.diff(cum)], loop=0
        )
        print(name, d, "move seconds", sum(d[2:-1]) / 24)
    for k in (1, 3, 4, 5):
        m = load(k)
        g = np.where(
            (m.max(2).astype(int) - m.min(2) > 40)[..., None]
            & (m[..., 1:2] > m[..., 0:1].astype(int) + 40)
            & (m[..., 1:2] > m[..., 2:3].astype(int) + 20),
            m,
            255,
        )
        trail = np.minimum(trail, g.astype(np.uint8))
    cv2.imwrite("whip_spacing.png", cv2.resize(trail[700:1300], (1770, 450), interpolation=cv2.INTER_AREA))
    th = [
        cv2.copyMakeBorder(
            cv2.putText(
                cv2.resize(s[0][600:1400], (590, 200), interpolation=cv2.INTER_AREA),
                s[1],
                (8, 24),
                0,
                0.7,
                (0, 0, 200),
                1,
            ),
            1,
            1,
            1,
            1,
            0,
            value=(190, 190, 190),
        )
        for s in seq
    ]
    th += [np.full_like(th[0], 255)] * (-len(th) % 3)
    cv2.imwrite("whip_sheet.png", np.vstack([np.hstack(th[i : i + 3]) for i in range(0, len(th), 3)]))
