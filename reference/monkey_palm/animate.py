"""Monkey through the trees: every layer of the artist's PSD is bent by springs, the monkey is redrawn or held.

    vizier-kit layers <art.psd> -o layers
    python animate.py --layers layers                   # the final cut: the artist's own monkey drawings, held
    python animate.py --layers layers --monkey smooth   # alternative: redrawn on a jointed body

Retime with NEW (smooth) or SHOTS (original). KICKS is the rustle, HIT and the weights set how hard he lands.
All coordinates belong to this one drawing.
"""

import argparse
import cv2, numpy as np, os, glob, sys
from scipy.ndimage import distance_transform_edt
from PIL import Image
import rig_monkey

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--layers", default="layers", help="folder written by vizier-kit layers")
ap.add_argument("--monkey", choices=["smooth", "original"], default="original")
ap.add_argument("--out", help="default: build/<monkey>")
ARGS = ap.parse_args()
SMOOTH = ARGS.monkey == "smooth"
OUT = ARGS.out or f"build/{ARGS.monkey}"
H, W = 1640, 2360
FPS = 24
SUB = 12


def L(i):
    return cv2.imread(f"{ARGS.layers}/{i}.png", -1).astype(np.float32)


def pm(x):
    x = x.copy()
    x[..., :3] *= x[..., 3:] / 255
    return x  # premultiplied, 0..255


def over(b, l):
    return b * (1 - l[..., 3:] / 255) + l if b.shape[2] == 4 else b * (1 - l[..., 3:] / 255) + l[..., :3]


def stack(ids):
    o = np.zeros((H, W, 4), np.float32)
    for i in ids:
        o = over(o, pm(L(i)))
    return o


BG = np.full((H, W, 3), 255, np.float32)
for i in ("1_0_0", "1_0_1", "1_0_2"):
    BG = over(BG, pm(L(i)))
# ---------- palm fronds, back to front: layers, centre line root->tip, springiness (Hz)
FR = [
    (["1_2_0_0"], [(785, 1336), (788, 1450), (790, 1560)]),
    (["1_2_0_1"], [(700, 1300), (670, 1410), (640, 1525)]),
    (["1_2_0_2"], [(640, 1062), (530, 1260), (430, 1455)]),
    (["1_2_0_3"], [(590, 990), (430, 1160), (300, 1330)]),
    (["1_2_0_4"], [(700, 715), (430, 860), (175, 1120)]),
    (["1_2_0_5"], [(674, 705), (400, 790), (125, 1060)]),
    (["1_2_0_6"], [(676, 715), (400, 712), (130, 750)]),
    (["1_2_0_7"], [(745, 755), (500, 530), (260, 325)]),
    (["1_2_0_8"], [(775, 750), (690, 450), (545, 115)]),
    (["1_2_0_9"], [(775, 690), (870, 380), (905, 75)]),
    (["1_2_0_10_0", "1_2_0_10_1"], [(777, 728), (980, 560), (1220, 325)]),
    (["1_2_0_11"], [(765, 745), (1000, 610), (1320, 515)]),
    (["1_2_0_12_0", "1_2_0_12_1"], [(745, 745), (1000, 690), (1270, 770), (1510, 930)]),
    (["1_2_0_13_0", "1_2_0_13_1"], [(835, 770), (1000, 780), (1230, 920), (1435, 1135)]),
    (["1_2_0_14_0", "1_2_0_14_1"], [(950, 920), (1090, 1050), (1290, 1370)]),
    (["1_2_0_15_0", "1_2_0_15_1"], [(900, 1005), (980, 1200), (1155, 1445)]),
    (["1_2_0_16_0", "1_2_0_16_1"], [(905, 1195), (915, 1530)]),
    (["1_2_0_17_0", "1_2_0_17_1"], [(895, 1195), (1035, 1510)]),
    (["1_2_0_18_0", "1_2_0_18_1"], [(790, 740), (640, 580), (460, 455)]),
    (["1_2_0_19_0", "1_2_0_19_1"], [(815, 790), (960, 660), (1075, 535)]),
    (["1_2_0_20_0", "1_2_0_20_1"], [(680, 740), (430, 765), (180, 900)]),
]


class Frond:
    """bends along its centre line: the base barely turns, the tip whips and lags behind"""

    def __init__(s, n, ids, pts):
        s.im = stack(ids)
        ys, xs = np.where(s.im[..., 3] > 3)
        s.pts = np.array(pts, float)
        s.len = np.linalg.norm(np.diff(s.pts, axis=0), axis=1).sum()
        pad = int(60 + 0.28 * s.len)
        s.x0, s.y0 = max(xs.min() - pad, 0), max(ys.min() - pad, 0)
        s.x1, s.y1 = min(xs.max() + pad, W), min(ys.max() + pad, H)
        s.im = s.im[s.y0 : s.y1, s.x0 : s.x1]
        gy, gx = np.mgrid[s.y0 : s.y1 : 6, s.x0 : s.x1 : 6].astype(np.float32)
        s.g = np.stack([gx, gy], -1)
        best = np.full(gx.shape, 1e9)
        s.u = np.zeros(gx.shape, np.float32)
        acc = 0
        for a, b in zip(s.pts[:-1], s.pts[1:]):
            d = b - a
            l = np.hypot(*d)
            t = np.clip(((s.g - a) @ d) / (l * l), 0, 1)
            r = np.hypot(*np.moveaxis(s.g - (a + t[..., None] * d), -1, 0))
            m = r < best
            best[m] = r[m]
            s.u[m] = ((acc + t * l) / s.len)[m]
            acc += l
        r = np.random.default_rng(n)
        s.w = 2 * np.pi * np.clip(1.45 * (650 / s.len) ** 0.5, 1.4, 3.0) * r.uniform(0.92, 1.08)
        s.a = s.av = s.b = s.bv = 0.0
        s.side = 1
        s.n = 20
        q = np.linspace(0, 1, s.n + 1)
        cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(s.pts, axis=0), axis=1))] / s.len
        s.c = np.stack([np.interp(q, cum, s.pts[:, 0]), np.interp(q, cum, s.pts[:, 1])], 1)
        s.q = q

    def step(s, dt, load, calm=0.0):
        s.av += dt * (s.w**2 * (load - s.a) - 2 * (0.11 + calm) * s.w * s.av)
        s.a += dt * s.av
        w2 = s.w * 1.9
        s.bv += dt * (w2**2 * (s.a - s.b) - 2 * (0.16 + calm) * w2 * s.bv)
        s.b += dt * s.bv  # tip follows late

    def field(s, sway):
        ang = s.a * 0.35 + s.a * 0.55 * s.q + (s.b - s.a * 0.4) * s.q**2
        mid = (ang[1:] + ang[:-1]) / 2
        seg = np.diff(s.c, axis=0)
        rot = np.stack(
            [seg[:, 0] * np.cos(mid) - seg[:, 1] * np.sin(mid), seg[:, 0] * np.sin(mid) + seg[:, 1] * np.cos(mid)], 1
        )
        nc = np.vstack([s.c[0], s.c[0] + np.cumsum(rot, 0)])
        ip = lambda v: np.interp(s.u.ravel(), s.q, v).reshape(s.u.shape)
        c0 = np.stack([ip(s.c[:, 0]), ip(s.c[:, 1])], -1)
        c1 = np.stack([ip(nc[:, 0]), ip(nc[:, 1])], -1)
        an = ip(ang)
        d = s.g - c0
        return (
            np.stack(
                [
                    c1[..., 0] + d[..., 0] * np.cos(an) - d[..., 1] * np.sin(an),
                    c1[..., 1] + d[..., 0] * np.sin(an) + d[..., 1] * np.cos(an),
                ],
                -1,
            )
            - s.g
            + sway(s.g)
        )


def warp(im, f, step):
    h, w = im.shape[:2]
    F = cv2.resize(f.astype(np.float32), (f.shape[1] * step, f.shape[0] * step), interpolation=cv2.INTER_CUBIC)[:h, :w]
    gy, gx = np.mgrid[0:h, 0:w].astype(np.float32)
    mx, my = gx - F[..., 0], gy - F[..., 1]
    for _ in range(4):
        s = cv2.remap(F, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        mx, my = gx - s[..., 0], gy - s[..., 1]
    o = cv2.remap(im, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT)
    a = np.clip(o[..., 3:], 0, 255)
    return np.concatenate([np.clip(o[..., :3], 0, a), a], -1)


# ---------- the other tree
B = {
    "low": (
        None,
        0,
        [
            (2400, 1100),
            (2290, 1050),
            (2160, 1042),
            (1995, 1060),
            (1850, 1031),
            (1750, 960),
            (1712, 920),
            (1620, 912),
            (1480, 945),
            (1230, 968),
        ],
    ),
    "subA": ("low", 6, [(1712, 920), (1695, 830), (1715, 735)]),
    "subB": ("low", 6, [(1712, 920), (1620, 840), (1530, 812)]),
    "subC": ("low", 4, [(1850, 1031), (1700, 1075), (1590, 1085), (1510, 1070)]),
    "subD": ("low", 3, [(1995, 1060), (1900, 1130), (1765, 1170)]),
    "up": ("low", 1, [(2320, 1040), (2210, 965), (2130, 950), (2040, 880), (1960, 868), (1810, 895)]),
    "subE": ("up", 2, [(2130, 955), (2000, 965), (1890, 1005)]),
}


class Tree:
    def __init__(s):
        s.E = []
        s.ix = {}
        for n, (par, pi, pts) in B.items():
            for j in range(len(pts) - 1):
                pa = s.ix[(n, j - 1)] if j else (s.ix[(par, pi - 1)] if par else -1)
                s.ix[(n, j)] = len(s.E)
                s.E.append([np.array(pts[j], float), np.array(pts[j + 1], float), pa])
        m = len(s.E)
        s.th = np.zeros(m)
        s.v = np.zeros(m)
        dp = np.zeros(m)
        for i, e in enumerate(s.E):
            dp[i] = 0 if e[2] < 0 else dp[e[2]] + 1
        s.w = 2 * np.pi * (1.45 + 1.2 * np.clip(dp / 7, 0, 1)) * np.random.default_rng(4).uniform(0.9, 1.1, m)
        gy, gx = np.mgrid[0 : H + 8 : 8, 0 : W + 8 : 8].astype(np.float32)
        s.g = np.stack([gx, gy], -1)
        ws = []
        for a, b, _ in s.E:
            d = b - a
            t = np.clip(((s.g - a) @ d) / (d @ d), 0, 1)
            ws.append(1 / (np.hypot(*np.moveaxis(s.g - (a + t[..., None] * d), -1, 0)) + 9) ** 3.2)
        ws = np.array(ws)
        s.ws = (ws / ws.sum(0)).astype(np.float32)

    def step(s, dt, load):
        tg = np.zeros(len(s.th))
        for n, j, q, wt in load:
            i = s.ix[(n, j)]
            while i >= 0:
                tg[i] += BAMP * wt * np.clip((q[0] - s.E[i][0][0]) / 400, -1.2, 1.2)
                i = s.E[i][2]
        s.v += dt * (s.w**2 * (tg - s.th) - 2 * 0.12 * s.w * s.v)
        s.th += dt * s.v

    def field(s):
        T = []
        out = np.zeros_like(s.g)
        sp = np.zeros(s.g.shape[:2], np.float32)
        for i, (a, b, pa) in enumerate(s.E):
            R0, t0 = T[pa] if pa >= 0 else (np.eye(2), np.zeros(2))
            c, k = np.cos(s.th[i]), np.sin(s.th[i])
            R = np.array([[c, -k], [k, c]])
            Rn = R0 @ R
            tn = R0 @ (a - R @ a) + t0
            T.append((Rn, tn))
            out += s.ws[i][..., None] * ((s.g @ Rn.T + tn) - s.g).astype(np.float32)
            sp += s.ws[i] * abs(s.v[i])
        return out, sp


BR = stack([f"1_1_0_{i}" for i in range(4)])
LV = stack(
    [f"1_1_1_{i}" for i in range(3)]
)  # outline layer is hidden in the new PSD; it is only read below to tell leaves apart
LOUT = L("1_1_1_3")[..., 3]
LFILL = L("1_1_1_0")[..., 3]
lab = cv2.connectedComponentsWithStats(
    cv2.morphologyEx(((LOUT > 110) | (LFILL > 200)).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
)
keep = [c for c in range(1, lab[0]) if lab[2][c, 4] > 150]
seed = np.where(np.isin(lab[1], keep), lab[1], 0)
ii = distance_transform_edt(seed == 0, return_distances=False, return_indices=True)
own = seed[ii[0], ii[1]]
CL = []
for c in keep:  # every clump of touching leaves becomes one little piece
    m = (own == c) & (LV[..., 3] > 1)
    ys, xs = np.where(m)
    if not len(xs):
        continue
    x0, x1, y0, y1 = max(xs.min() - 2, 0), xs.max() + 3, max(ys.min() - 2, 0), ys.max() + 3
    CL.append(
        (
            LV[y0:y1, x0:x1] * m[y0:y1, x0:x1, None],
            x0,
            y0,
            np.array([lab[2][c, 0] + lab[2][c, 2] / 2, lab[2][c, 1] + lab[2][c, 3] / 2]),
            np.sqrt(lab[2][c, 4]),
        )
    )
TRUNK = stack([f"1_2_1_{i}" for i in range(3)])
NUT = stack([f"1_2_2_{i}" for i in range(3)])
VINE = stack([f"1_2_3_{i}" for i in range(4)])
CORE = over(over(TRUNK, NUT), VINE)
# ---------- monkey poses (her layers), plus what is hidden behind leaves, filled so no gap opens when leaves move
if not SMOOTH:

    def mon(i, xmax=W):
        m = pm(L(i))
        m[:, xmax:] = 0
        return m

    FMASK = stack(FR[12][0] + FR[19][0])[..., 3] > 60
    LM = np.maximum(LV[..., 3], LOUT) > 60

    def under(m, cover, r):
        s = (m[..., 3] > 90).astype(np.uint8)
        c = cv2.morphologyEx(s, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r))) * cv2.erode(
            cover.astype(np.uint8), np.ones((3, 3), np.uint8)
        )
        a = cv2.GaussianBlur(c.astype(np.float32), (0, 0), 1.0)[..., None] * 255
        ink = np.median(m[..., :3][m[..., 3] > 240], 0)
        return np.concatenate([ink * a / 255, a], -1).astype(np.float32)

    MO = {2: mon("3"), 3: mon("4"), 4: mon("6"), 5: mon("7", 1880), 6: mon("8", 1690), 7: mon("9")}
    MO[5][1000:] = 0
    MO[5][:780] = 0
    MU = {
        2: under(MO[2], LM, 31),
        3: under(MO[3], LM, 61),
        4: under(MO[4], LM, 71),
        6: under(MO[6], FMASK | LM, 85),
        7: under(MO[7], FMASK, 45),
    }
# ---------- timing
# retiming: frame in this cut -> time in the original smooth take (edit the top row to change the pace)
NEW = [0, 3, 7, 11, 12, 17, 20, 23, 26, 29, 32, 35, 39, 42, 45]
OLD = [0, 7, 14, 21, 24, 32, 35, 41, 43, 49, 55, 60, 67, 73, 78]
RUSTLE = 1.6
HIT = 1.4  # RUSTLE: frames per rustle beat; HIT: how hard he lands
# smooth: frames before he enters, until he is hidden, after
STILL = 10
GONE = 43
REST = 72
BAMP = 0.0085
# original: drawing, frames held, weight on the tree, weight on the fronds
SHOTS = [
    (1, 10, [], {}),
    (2, 5, [("up", 1, (2270, 1030), 0.8), ("low", 1, (2270, 1030), 0.8)], {}),
    (3, 7, [("low", 2, (2070, 1010), 1.2)], {}),
    (4, 11, [("low", 5, (1765, 930), 1.05)], {}),
    (5, 6, [("subB", 0, (1600, 850), 1.1)], {}),
    (6, 8, [], {12: 0.145, 13: 0.055}),
    (7, 6, [], {12: 0.10, 11: 0.04, 19: 0.14, 10: 0.04}),
]
T6 = STILL + GONE if SMOOTH else sum(x[1] for x in SHOTS)  # frame the rustle starts


def loads(f, x):  # where his weight sits at frame f of the run
    if f < 3 or f >= 72:
        return [], {}
    if f < 12:
        return [("up", 1, (x, 0), 0.8), ("low", 1, (x, 0), 0.8)], {}
    if f < 19:
        return [("low", 1, (x, 0), 1.1)], {}
    if f < 27:
        return [("low", 2, (x, 0), 1.2)], {}
    if f < 31:
        return [("low", 3, (x, 0), 1.15)], {}
    if f < 40:
        return [("low", 5, (x, 0), 1.1)], {}
    if f < 46:
        return [("low", 5, (x, 0), 1.35), ("subB", 0, (1640, 0), 0.5)], {}
    if f < 52:
        return [], {}
    if f < 63:
        return [], {12: 0.105, 13: 0.04}
    return [], {12: 0.07, 11: 0.03, 19: 0.10, 10: 0.03}


KICKS = [
    (0, [12, 13, 11, 19], 1.0),
    (3, [19, 10, 11], 0.9),
    (6, [9, 10, 8], 0.95),
    (9, [18, 7, 8], 1.0),
    (12, [6, 20, 5, 4], 1.0),  # scrambles over the top, right to left
    (19, [3, 2, 4], 0.9),
    (21, [2, 1, 0, 3], 0.85),
    (24, [15, 16, 17, 14], 1.0),
    (27, [13, 14, 12], 0.95),
]  # a pause, then round the bottom
HID = [
    (0, 980, 730, 1),
    (3, 920, 700, 1),
    (6, 820, 710, 1),
    (9, 720, 730, 1),
    (12, 640, 840, 1),
    (15, 640, 930, 0.35),
    (18, 640, 1020, 0.12),
    (20, 660, 1130, 1),
    (24, 860, 1180, 1),
    (27, 930, 1000, 1),
    (30, 900, 900, 0.3),
    (33, 900, 900, 0),
    (60, 900, 900, 0),
]
if __name__ == "__main__":
    tr = Tree()
    F = [Frond(i, a, b) for i, (a, b) in enumerate(FR)]
    rr = np.random.default_rng(9)
    seq = range(T6 + REST)
    held = [(k, b, p) for k, n, b, p in SHOTS for _ in range(n)] + [(8, [], {})] * REST
    ph = np.random.default_rng(5).uniform(0, 6.28, (len(CL), 3))
    sway_a = sway_v = 0.0
    g8 = tr.g
    os.makedirs(OUT, exist_ok=True)
    [os.remove(f) for f in glob.glob(OUT + "/[0-9]*.png")]
    small = []
    last = 1
    rr.normal(0, 1, (26, 36, 2))  # unused draw: keeps the random sequence of the approved cut
    sm = lambda a, b, x: float(np.clip((x - a) / (b - a), 0, 1)) ** 2 * (
        3 - 2 * float(np.clip((x - a) / (b - a), 0, 1))
    )
    for i in seq:
        jx = (i - T6) / RUSTLE
        j = np.floor(jx) if i >= T6 else -1
        tick = i >= T6 and j != np.floor((i - 1 - T6) / RUSTLE)
        low = lambda a, b: [tr.ix[("low", e)] for e in range(a, b)]
        if SMOOTH:
            k = 0
            fn = i - STILL
            on = 0 <= fn <= 45
            f_ = float(np.interp(fn, NEW, OLD)) if on else (-1.0 if fn < 0 else 99.0)
            pv = float(np.interp(fn - 1, NEW, OLD)) if 0 < fn <= 45 else -1.0
            hit = lambda t: on and pv < t <= f_
            mk = rig_monkey.at_time(f_) if on else None
            bl, pl = loads(f_, mk["M"][0]) if on else ([], {})
            bl = [(a, b, c, w * 0.92) for a, b, c, w in bl]
            pl = {a: w * HIT for a, w in pl.items()}
            on_palm = 52 <= f_ < 72
            if hit(14) or hit(21) or hit(32):
                tr.v[low(3, 7)] -= 0.12
            if hit(46):
                tr.v[low(2, 7)] -= 0.12
                tr.v[tr.ix[("subB", 0)]] -= 1.2
                tr.v[tr.ix[("subA", 0)]] += 0.8
            if hit(52):
                sway_v -= 0.05
                F[12].av += 0.6
            if hit(64):
                F[12].av -= 0.5
                F[19].av += 0.7
        else:
            on = False
            k, bl, pl = held[i]
            on_palm = k in (6, 7)
            if k != last:
                if k in (3, 4, 5):
                    tr.v[low(3, 7)] -= 0.13
                if k == 6:
                    tr.v[low(2, 7)] -= 0.12
                    tr.v[tr.ix[("subB", 0)]] -= 1.2
                    tr.v[tr.ix[("subA", 0)]] += 0.8
                    sway_v -= 0.05
                    F[12].av += 0.6
                if k == 7:
                    F[12].av -= 0.5
                    F[19].av += 0.7
                last = k
        if tick:
            for t0, fs, a in KICKS:
                if t0 <= j <= t0 + 2:
                    for f in fs:
                        F[f].av += (
                            (1 if (j - t0) % 2 == 0 else -1) * rr.uniform(0.7, 1.25) * a * 1.5 * (1 if f % 2 else -1)
                        )
                    sway_v += rr.normal(0, 0.012)
            if 0 <= j < 30:
                for f in F:
                    f.av += rr.normal(0, 0.22)
        if i > T6 + REST - 18:  # last moments: ease exactly back to the drawing
            for f in F:
                f.a *= 0.8
                f.b *= 0.8
                f.av *= 0.8
                f.bv *= 0.8
            sway_a *= 0.8
            sway_v *= 0.8
            tr.th *= 0.8
            tr.v *= 0.8
        for _ in range(SUB):
            dt = 1 / FPS / SUB
            tr.step(dt, bl)
            sway_v += dt * (
                (2 * np.pi * 0.95) ** 2 * (0.010 * on_palm - sway_a)
                - 2 * (0.12 + np.clip((jx - 30) / 12, 0, 1) * 0.4) * 2 * np.pi * 0.95 * sway_v
            )
            sway_a += dt * sway_v
            for n, f in enumerate(F):
                f.step(dt, pl.get(n, 0.0), np.clip((jx - 30) / 12, 0, 1) * 0.35)
        PX, PY = 823, 1640
        cs, sn = np.cos(sway_a), np.sin(sway_a)  # the whole palm leans as one solid piece about the foot of the trunk
        sway = lambda g: np.stack(
            [(cs - 1) * (g[..., 0] - PX) - sn * (g[..., 1] - PY), sn * (g[..., 0] - PX) + (cs - 1) * (g[..., 1] - PY)],
            -1,
        ).astype(np.float32)
        fb, sp = tr.field()
        out = BG.copy()
        if i == 0:
            fb *= 0
        out = over(out, warp(BR, fb, 8))
        at = lambda fld, p: fld[
            int(np.clip(p[1] / 8, 0, fld.shape[0] - 1)), int(np.clip(p[0] / 8, 0, fld.shape[1] - 1))
        ]

        def pose():  # his joints ride whatever he is holding
            tw = 1 - sm(43, 48, f_)
            pw = sm(50, 55, f_)
            ff = F[12].field(sway) if pw else None
            o = {}

            def mv(p):
                d = np.zeros(2)
                if tw:
                    d = d + tw * at(fb, p)
                if pw:
                    q = F[12]
                    d = (
                        d
                        + pw
                        * ff[
                            int(np.clip((p[1] - q.y0) / 6, 0, ff.shape[0] - 1)),
                            int(np.clip((p[0] - q.x0) / 6, 0, ff.shape[1] - 1)),
                        ]
                    )
                return p + d

            for n, v in mk.items():
                o[n] = v if n in ("s", "hd") else (np.array([mv(p) for p in v]) if v.ndim == 2 else mv(v))
            return rig_monkey.draw(o, 50 + i // 2)

        if on and f_ < 51:
            rig_monkey.put(out, pose())  # in front of the branches, behind the leaves
        if k in (2, 3, 4):
            out = over(out, warp(MU[k], fb, 8))
        jig = 0.0 if j < 0 else max(0, 1 - j / 14)
        for n, (im, x0, y0, p, sz) in enumerate(CL):  # leaves ride their branch, then flutter with its speed
            D = at(fb, p)
            D2 = at(fb, p + [40, 0])
            v = float(np.clip(at(sp, p), 0, 1.6))
            fl = v * np.sin(ph[n] + i * 0.5 * np.array([2.4, 2.9, 2.1]))
            tilt = np.arctan2(D2[1] - D[1], 40 + D2[0] - D[0]) + fl[0] * 0.30 * min(1, 38 / sz)
            c, s = np.cos(tilt), np.sin(tilt)
            q = p - [x0, y0]
            T = p + D + fl[1:] * 5 * min(1, 45 / sz)
            M = np.array([[c, -s, T[0] - c * q[0] + s * q[1]], [s, c, T[1] - s * q[0] - c * q[1]]])
            h, w = im.shape[:2]
            Q = np.array([[0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]]) @ M.T
            a0, b0 = np.floor(Q.min(0) - 2).astype(int)
            a1, b1 = np.ceil(Q.max(0) + 2).astype(int)
            M[:, 2] -= [a0, b0]
            o = cv2.warpAffine(
                im,
                M,
                (a1 - a0, b1 - b0),
                flags=cv2.INTER_CUBIC if abs(T - p).sum() + abs(tilt) > 1e-6 else cv2.INTER_NEAREST,
            )
            al = np.clip(o[..., 3:], 0, 255)
            X0, Y0, X1, Y1 = max(a0, 0), max(b0, 0), min(a1, W), min(b1, H)
            if X1 > X0 and Y1 > Y0:
                sl = (slice(Y0, Y1), slice(X0, X1))
                pp = (slice(Y0 - b0, Y1 - b0), slice(X0 - a0, X1 - a0))
                out[sl] = out[sl] * (1 - al[pp] / 255) + np.clip(o[..., :3], 0, al)[pp]
        if k in (2, 3, 4, 5):
            out = over(out, warp(MO[k], fb, 8))
        for n, f in enumerate(F):
            fld = f.field(sway)
            if n == 12 and on and f_ >= 51:
                rig_monkey.put(out, pose())  # on the palm: tucked behind the front fronds and the vines
            s_ = (slice(f.y0, f.y1), slice(f.x0, f.x1))
            if n == 12 and k in (6, 7):
                out[s_] = over(out[s_], warp(MU[k][s_], fld, 6))
            out[s_] = over(out[s_], warp(f.im, fld, 6))
        if k in (6, 7):
            f = F[12]
            s_ = (slice(f.y0, f.y1), slice(f.x0, f.x1))
            out[s_] = over(out[s_], warp(MO[k][s_], f.field(sway), 6))
        # trunk, coconuts and vines share one rigid transform: stuck together, no shake, no squash or stretch
        RM = np.array([[cs, -sn, PX - cs * PX + sn * PY], [sn, cs, PY - sn * PX - cs * PY]])
        if abs(sway_a) < 1e-5:
            core = CORE
        else:
            core = cv2.warpAffine(CORE, RM, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            a_ = np.clip(core[..., 3:], 0, 255)
            core = np.concatenate([np.clip(core[..., :3], 0, a_), a_], -1)
        out = over(out, core)
        im = np.clip(out + 0.5, 0, 255).astype(np.uint8)
        cv2.imwrite(f"{OUT}/{i+1:03d}.png", im)
        small.append(cv2.resize(im, (1180, 820), interpolation=cv2.INTER_AREA))
        print(i + 1, "of", len(seq), flush=True)
    J = [Image.fromarray(x[..., ::-1]) for x in small]
    mix = Image.new("RGB", (1180, 820 * 3))
    [mix.paste(J[q], (0, 820 * z)) for z, q in enumerate((0, 30, 70))]
    pal = mix.quantize(255, method=Image.Quantize.MEDIANCUT)
    J = [x.quantize(palette=pal, dither=Image.Dither.NONE) for x in J]
    J[0].save(
        OUT + "/preview.gif",
        save_all=True,
        append_images=J[1:],
        duration=[(40, 40, 50, 40, 40, 40)[q % 6] for q in range(len(J))],
        loop=0,
    )
