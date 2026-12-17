"""Redraw the rigged car in Anura's chalk style: rounded body, textured fills, grainy brush lines, smoke, fire."""

import numpy as np, cv2, fit_car as F, make_whip as M
from render_rig import Z

SS = 3
LIGHT = np.array([99, 246, 167.0])
MID = np.array([80, 222, 143.0])
SHADE = np.array([52, 193, 117.0])
DL = (36, 146, 76)
ML = (49, 193, 116)
PL = (8, 50, 30)
PIPE = np.array([126, 145, 134.0])
TYRE = np.array([43, 59, 50.0])
TSP = np.array([112, 150, 132.0])
SM = np.array([240, 192, 171.0])
SML = (255, 201, 175)
FL = (45, 138, 255)
FLL = (105, 172, 255)
P = M.P
g = dict(zip(F.N, P))
zw = 0.88
Rw = 0.36
fx, rx = g["fw_c"][0] + 0.07, g["rw_c"][0]


def curve(xs, ys):
    from scipy.interpolate import PchipInterpolator

    return PchipInterpolator(xs, ys)


X0, X1 = -2.0, 2.1
yt = curve(
    [X0, -1.7, -1.1, -0.4, 0.3, 0.8, 1.35, 1.75, 2.0, X1], [0.88, 0.97, 1.0, 0.98, 1.03, 1.0, 0.86, 0.68, 0.53, 0.44]
)
yb = curve([X0, -1.6, -1.2, 0, 1.2, 1.8, X1], [0.27, 0.2, 0.16, 0.14, 0.12, 0.1, 0.13])


def w(x):
    x = np.asarray(x, float)
    f = np.clip((x - 0.75) / (X1 - 0.75), 0, 1)
    r = np.clip((-1.45 - x) / (-1.45 - X0), 0, 1)
    return zw * (1 - f**3.0) ** (1 / 2.3) * (1 - 0.22 * r**3)


ym = lambda x: yb(x) + 0.6 * (yt(x) - yb(x))
p = 2.7


def side(x, y):
    a = np.clip((y - ym(x)) / (yt(x) - ym(x)), 0, 1)
    low = np.clip((ym(x) - y) / (ym(x) - yb(x)), 0, 1)
    return w(x) * (1 - a**p) ** (1 / p) * (1 - 0.07 * low**2)


def top(x, z):
    return ym(x) + (yt(x) - ym(x)) * (1 - np.clip(abs(z) / np.maximum(w(x), 1e-6), 0, 1) ** p) ** (1 / p)


_x = np.linspace(0.76, X1, 400)
_w = w(_x)


def front(z, y):
    return np.interp(-abs(z) / (1 - 0.07 * np.clip((ym(1.9) - y) / (ym(1.9) - yb(1.9)), 0, 1) ** 2), -_w, _x)


def smooth(pts, n=40, closed=False):
    from scipy.interpolate import CubicSpline

    q = np.array(pts, float)
    if closed:
        q = np.vstack([q, q[:1]])
    t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1) + 1e-6)]
    return CubicSpline(t, q, bc_type="periodic" if closed else "natural")(np.linspace(0, t[-1], n))


rng = np.random.default_rng(3)


def noise(h, w_, s, seed):
    r = np.random.default_rng(seed)
    n = cv2.resize(
        r.random((int(h / s) + 2, int(w_ / s) + 2)).astype(np.float32), (w_, h), interpolation=cv2.INTER_CUBIC
    )
    return n


class Art:
    """premultiplied colour + alpha canvas with chalk strokes, at SS x final size"""

    def __init__(s, box, seed):
        s.x0, s.y0, s.x1, s.y1 = box
        s.w = (s.x1 - s.x0) * SS
        s.h = (s.y1 - s.y0) * SS
        s.c = np.zeros((s.h, s.w, 3), np.float32)
        s.a = np.zeros((s.h, s.w), np.float32)
        s.n = 0.6 * noise(s.h, s.w, 2.2, seed) + 0.4 * noise(s.h, s.w, 5, seed + 1)
        s.n2 = 0.5 * noise(s.h, s.w, 4, seed + 2) + 0.5 * noise(s.h, s.w, 10, seed + 3)
        s.seed = seed

    def over(s, col, m):
        m = m.astype(np.float32)
        col = np.asarray(col, np.float32)
        ys = np.flatnonzero(m.any(1))
        xs = np.flatnonzero(m.any(0))
        if not len(ys):
            return
        q = (slice(ys[0], ys[-1] + 1), slice(xs[0], xs[-1] + 1))
        k = m[q][..., None]
        col = col[q] if col.ndim == 3 else col
        s.c[q] = s.c[q] * (1 - k) + col * k
        s.a[q] = s.a[q] * (1 - k[..., 0]) + k[..., 0]

    def loc(s, uv):
        return (np.asarray(uv) - [s.x0, s.y0]) * SS

    def mask(s, uvs):
        m = np.zeros((s.h, s.w), np.uint8)
        cv2.fillPoly(m, [np.round(s.loc(u) * 8).astype(np.int32) for u in uvs], 255, cv2.LINE_AA, 3)
        return m.astype(np.float32) / 255

    def stroke(s, runs, width, col, rough=0.75, taper=False):
        m = np.zeros((s.h, s.w), np.uint8)
        for uv in runs:
            q = s.loc(uv)
            if len(q) < 2:
                continue
            d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
            if d[-1] < 2:
                continue
            t = np.arange(0, d[-1], 1.2)
            X = np.c_[np.interp(t, d, q[:, 0]), np.interp(t, d, q[:, 1])]
            k = max(int(len(t) / 45) + 3, 4)
            wob = np.interp(np.linspace(0, 1, len(t)), np.linspace(0, 1, k), rng.uniform(-1, 1, k))
            wid = np.interp(np.linspace(0, 1, len(t)), np.linspace(0, 1, k), rng.uniform(0.82, 1.18, k))
            dx = np.gradient(X, axis=0) if len(X) > 2 else np.ones_like(X)
            n_ = np.c_[-dx[:, 1], dx[:, 0]] / np.maximum(np.linalg.norm(dx, axis=1), 1e-6)[:, None]
            X = X + n_ * wob[:, None] * 0.9 * SS / 2
            if taper:
                wid = wid * np.clip(np.minimum(np.linspace(0, 1, len(t)), np.linspace(1, 0, len(t))) * 6 + 0.35, 0, 1)
            for (x, y), r in zip(X, wid * width * SS / 2):
                cv2.circle(m, (int(x * 8), int(y * 8)), int(r * 8), 255, -1, cv2.LINE_AA, 3)
        x, y, w_, h_ = cv2.boundingRect(m)
        if not w_:
            return
        x0 = max(x - 12, 0)
        y0 = max(y - 12, 0)
        q = (slice(y0, y + h_ + 12), slice(x0, x + w_ + 12))
        n = s.n[q]
        b = cv2.GaussianBlur(m[q], (0, 0), 0.55 * SS).astype(np.float32) / 255
        a = np.clip((b - 0.42 + (n - 0.5) * rough) * 5 + 0.5, 0, 1) * np.clip(b * 4, 0, 1)
        a *= np.clip(1.12 - 0.5 * np.clip(s.n2[q] - 0.62, 0, 1), 0, 1)
        a = a[..., None]
        s.c[q] = s.c[q] * (1 - a) + np.asarray(col, np.float32) * a
        s.a[q] = s.a[q] * (1 - a[..., 0]) + a[..., 0]

    def out(s):
        z = lambda i: cv2.resize(i, None, fx=1 / SS, fy=1 / SS, interpolation=cv2.INTER_AREA)
        return z(s.c), z(s.a)[..., None]


def draw_car(a, b, t, seed, fire=1.0, cust=None):
    """cust = dict(pose, cam, sc, off, lean, vel, close): free camera shot instead of a point on the a->b path"""
    close = bool(cust and cust.get("close"))
    pose = cust["pose"] if cust else M.pose(a, b, t)
    cam = cust["cam"] if cust else M.cam
    k = M.LEAN.get((a, b), 0) * np.sin(np.pi * t)
    fx_ = M.fix
    sc = (1 - t) * fx_[a][0] + t * fx_[b][0]
    off = (1 - t) * fx_[a][1] + t * fx_[b][1]
    if cust:
        k, sc, off = cust["lean"], cust["sc"], np.array(cust["off"], float)
    c0 = M.base(M.place0(M.ref, pose), cam).mean(0)
    if close:
        c0 = np.zeros(2)

    def wld(Q):
        Q = np.array(Q, float).reshape(-1, 3).copy()
        Q[:, 2] -= k * np.maximum(Q[:, 1] - 0.1, 0)
        return M.place0(Q, pose)

    def depth(W_):
        f, h, pp = cam
        return -np.sin(pp) * (W_[:, 1] - h) + np.cos(pp) * W_[:, 2]

    def pr(Q):
        W_ = wld(Q)
        return (M.base(W_, cam) - c0) * sc + c0 + off, depth(W_)

    ext = pr([[x, y, z] for x in (-2.2, 2.2) for y in (0, 1.6) for z in (-1, 1)])[0]
    size = np.linalg.norm(ext.max(0) - ext.min(0))
    pxu = sc * cam[0] * F.W / pose[1]
    L = min(pxu * 0.048, 17 if not close else 21)
    H_ = min(0.62 * pxu, 640)
    pxt = min(pxu, 330)
    box = np.r_[np.floor(ext.min(0) - [0.75 * pxu, 1.15 * pxu]), np.ceil(ext.max(0) + [0.75 * pxu, 0.2 * pxu])]
    if cust:
        box = np.r_[np.maximum(box[:2], -60), np.minimum(box[2:], [F.W + 60, F.H + 60])]
    box = box.astype(int)
    A = Art(box, seed)
    R = Z(box, ss=SS)
    R.id = np.zeros((R.h, R.w), np.uint8)
    R.sh = np.zeros((R.h, R.w), np.float32)
    eye = np.array([0, cam[1], 0])
    vis = lambda pt, nrm: (wld([np.add(pt, nrm)])[0] - wld([pt])[0]) @ (eye - wld([pt])[0]) > 0

    def grid(V, id_, shade, bias=0):
        n, m = V.shape[:2]
        uv, z = pr(V)
        uv = ((uv - [R.x0, R.y0]) * SS).reshape(n, m, 2)
        z = z.reshape(n, m)
        W_ = wld(V).reshape(n, m, 3)
        for i in range(n - 1):
            for j in range(m - 1):
                nrm = np.cross(W_[i + 1, j] - W_[i, j], W_[i, j + 1] - W_[i, j])
                nrm = np.abs(nrm) / (np.linalg.norm(nrm) + 1e-9)
                s = shade(nrm, (i + 0.5) / n, (j + 0.5) / m)
                for T in (((i, j), (i + 1, j), (i + 1, j + 1)), ((i, j), (i + 1, j + 1), (i, j + 1))):
                    R.tri(np.array([uv[q] for q in T]), np.array([z[q] for q in T]), (id_, int(s * 255), 0), bias)

    xs = np.r_[np.linspace(X0, 0.8, 20), np.linspace(0.9, X1, 26)[:-1], X1 - 0.002]
    th = np.linspace(0, np.pi, 25)
    V = []
    for x in xs:
        W0 = w(x)
        up = [
            [x, ym(x) + (yt(x) - ym(x)) * np.sin(q) ** (2 / p), np.sign(np.cos(q)) * W0 * abs(np.cos(q)) ** (2 / p)]
            for q in th
        ]
        lo = [[x, y, float(side(x, y))] for y in np.linspace(yb(x), ym(x), 4)[:-1]]
        V.append(lo + up + [[q[0], q[1], -q[2]] for q in lo[::-1]])
    grid(np.array(V), 1, lambda n, i, j: 0.25 + 0.75 * n[1] ** 0.7)
    tail = np.array(
        [
            [[X0, y, s_ * float(side(X0, y))] for s_ in np.linspace(-1, 1, 5)]
            for y in np.linspace(yb(X0), yt(X0) - 0.01, 9)
        ]
    )
    grid(tail, 1, lambda n, i, j: 0.2)
    xe = X1 - 0.002
    grid(
        np.array(
            [
                [[xe, y, s_ * float(side(xe, min(y, ym(xe)))) * 1.02] for s_ in (-1, 0, 1)]
                for y in np.linspace(yb(xe), yt(xe) - 0.02, 9)
            ]
        ),
        1,
        lambda n, i, j: 0.35,
    )
    tt = np.linspace(0, 2 * np.pi, 40)
    for x in (fx, rx):
        for q in (1, -1):
            if vis((x, Rw, q * zw), (0, 0, q)):
                grid(
                    np.array(
                        [
                            [[x + rr * np.cos(u), Rw + rr * np.sin(u), q * (zw + 0.012)] for u in tt]
                            for rr in (0.001, Rw)
                        ]
                    ),
                    2,
                    lambda n, i, j: 0,
                )
    Bp, Tp = np.array([-0.62, 0.17]), np.array([-1.62, 1.1])
    pipes = []
    for q in (1, -1):
        for d in (0, 0.21):
            e = lambda o: smooth(
                [
                    [Bp[0] + 0.45 * (d + o), Bp[1], q * (zw + 0.05)],
                    [-0.66 + 0.8 * (d + o), 0.5, q * (zw + 0.07)],
                    [-1.0 + (d + o), 0.86, q * (zw + 0.05)],
                    [Tp[0] + 1.15 * (d + o), Tp[1], q * (zw - 0.07)],
                ],
                22,
            )
            lo, hi = e(0), e(0.21)
            pipes.append((lo, hi))
            if vis((0, 0.5, q * zw), (0, 0, q)):
                grid(np.stack([lo, hi]), 3, lambda n, i, j: 0, -0.01)
    sp = np.array([[[X0 + 0.22, 0.96, s_ * 0.76], [X0 - 0.13, 1.02, s_ * 0.74]] for s_ in np.linspace(-1, 1, 7)])
    grid(sp, 1, lambda n, i, j: 0.95)
    ids = R.c[..., 0]
    sh = cv2.GaussianBlur(R.c[..., 1].astype(np.float32) / 255, (0, 0), 1.6 * SS)
    solid = R.a > 0
    soft = lambda m, r=0.5: np.clip(
        (cv2.GaussianBlur(m.astype(np.float32), (0, 0), r * SS) - 0.5 + (A.n - 0.5) * 0.35) * 4 + 0.5, 0, 1
    )
    # airbrushed halo + body fill
    body = ids == 1
    glow = cv2.GaussianBlur((ids > 0).astype(np.float32), (0, 0), 0.05 * pxt * SS) * 0.4
    glow[solid] = 0
    A.over(LIGHT, np.clip(glow, 0, 1) * 0.8)
    S = np.clip(sh + 0.22 * (noise(R.h, R.w, max(0.45 * pxt * SS, 8), seed + 9) - 0.5), 0, 1)[..., None]
    base_ = np.where(
        S > 0.5,
        MID + (LIGHT - MID) * np.clip((S - 0.5) * 2.2, 0, 1),
        SHADE + (MID - SHADE) * np.clip(S * 2 + 0.15, 0, 1),
    )
    gr = np.clip(
        (A.n - 0.5) * 2.5 + (A.n2 - 0.5) * 2.2 + (noise(R.h, R.w, max(0.16 * pxt * SS, 6), seed + 31) - 0.5) * 1.1,
        -1,
        1,
    )[..., None]
    gr = cv2.GaussianBlur(gr, (0, 0), 0.35 * SS)[..., None]
    base_ = np.where(
        gr > 0, base_ + (np.array([125, 255, 190.0]) - base_) * gr * 0.55, base_ + (SHADE - base_) * -gr * 0.6
    )
    A.over(base_, soft(body | (ids == 2) | (ids == 3)))

    def runs(Q, bias=0.05, n=160):
        Q = np.array(Q, float)
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]
        u = np.linspace(0, d[-1], n)
        Q = np.c_[[np.interp(u, d, Q[:, i]) for i in range(3)]].T
        uv, z = pr(Q)
        l = np.round(A.loc(uv)).astype(int)
        ok = (l[:, 0] >= 0) & (l[:, 1] >= 0) & (l[:, 0] < R.w) & (l[:, 1] < R.h)
        v = np.zeros(n, bool)
        v[ok] = z[ok] - bias < R.z[l[ok, 1], l[ok, 0]]
        out = []
        cur = []
        for q_, f in zip(uv, v):
            if f:
                cur.append(q_)
            elif cur:
                out.append(np.array(cur))
                cur = []
        if cur:
            out.append(np.array(cur))
        return [o for o in out if len(o) > 3]

    def fill(Q, col, al=1.0, bias=0.05, grain=None):
        uv, z = pr(Q)
        m = A.mask([uv])
        m *= (R.z > z.mean() - 0.22) | ~solid
        m = soft(m > 0.5, 0.35) * al
        A.over(col if grain is None else np.where((gr > 0.12), np.array(grain, float), np.array(col, float)), m)

    Yc = lambda x, z: float(top(x, z)) + 0.005
    # cockpit
    ck = smooth(
        [
            [0.28, 0, 0],
            [0.2, 0, 0.6],
            [-0.3, 0, 0.7],
            [-0.95, 0, 0.66],
            [-1.08, 0, 0],
            [-0.95, 0, -0.66],
            [-0.3, 0, -0.7],
            [0.2, 0, -0.6],
        ],
        50,
        True,
    )
    ck[:, 1] = [Yc(x, z) for x, _, z in ck]
    fill(ck, (40, 160, 88), grain=(60, 200, 125))
    dep = ck.copy()
    dep[:, 0] = -0.42 + (ck[:, 0] + 0.42) * 0.86
    dep[:, 2] *= 0.86
    dep[:, 1] -= 0.02
    if not close:
        for q in (0.36, -0.36):
            st_ = smooth(
                [[-0.76, 1.12, q + 0.16], [-0.76, 1.12, q - 0.16], [-0.6, 0.98, q - 0.2], [-0.6, 0.98, q + 0.2]],
                24,
                True,
            )
            fill(st_, (62, 205, 128), bias=0.3)
            A.stroke(runs(st_, 0.1), L * 0.6, DL)
    else:
        near = -1 if pose[2] % (2 * np.pi) < np.pi / 2 or pose[2] % (2 * np.pi) > 1.5 * np.pi else 1
        top_ = np.array([[x, 1.0, near * z] for x, z in ((0.36, -0.74), (-1.0, -0.74), (-1.0, 0.8), (0.36, 0.8))])
        hole = A.mask([pr(top_)[0]]) > 0.5
        cover = cv2.dilate(hole.astype(np.uint8), np.ones((9, 9))) > 0  # what the open top lets us see

        def inn(Q, col, grain, line=True, lw=0.8, clip=True):
            uv = pr(Q)[0]
            m = A.mask([uv]) > 0.5
            m = soft(m & hole if clip else m, 0.35)
            A.over(np.where(gr > 0.1, np.array(grain, float), np.array(col, float)), m)
            if line:
                A.stroke([np.vstack([uv, uv[:1]])], L * lw, DL)

        fz = -near * 0.72
        inn([[0.36, 1.0, fz], [-1.0, 1.0, fz], [-1.0, 0.3, fz], [0.36, 0.3, fz]], (52, 178, 104), (66, 202, 124), False)
        inn([[0.36, 0.3, fz], [-1.0, 0.3, fz], [-1.0, 0.3, -fz], [0.36, 0.3, -fz]], (30, 112, 62), (36, 130, 72), False)
        inn([[0.36, 1.0, fz], [0.36, 1.0, -fz], [0.36, 0.3, -fz], [0.36, 0.3, fz]], (36, 140, 78), (46, 160, 92), False)
        A.stroke([pr(np.c_[np.linspace(-1.0, 0.4, 30), np.full(30, 1.0), np.full(30, fz)])[0]], L * 1.1, DL)
        for zc in (-near * 0.37, near * 0.37):  # far seat, then near seat

            def blob(P3):
                h2 = cv2.convexHull(np.float32(pr(P3)[0]))[:, 0]
                for _ in range(3):
                    n2 = np.roll(h2, -1, 0)
                    h2 = np.stack([0.8 * h2 + 0.2 * n2, 0.2 * h2 + 0.8 * n2], 1).reshape(-1, 2)
                return h2

            side_ = [[-0.8, 0.4], [-0.86, 0.8], [-0.94, 1.12], [-1.02, 1.17], [-1.1, 1.05], [-1.0, 0.4]]
            for P3, c1_, c2_ in (
                (
                    [
                        [x, y, zc + q * 0.24]
                        for x, y in ((-0.95, 0.5), (-0.95, 0.6), (-0.3, 0.62), (-0.26, 0.5))
                        for q in (1, -1)
                    ],
                    (60, 200, 124),
                    (84, 226, 152),
                ),
                ([[x, y, zc + q * 0.24] for x, y in side_ for q in (1, -1)], (70, 212, 136), (96, 240, 166)),
            ):
                h2 = blob(P3)
                m = A.mask([h2]) > 0.5
                cover |= m
                A.over(np.where(gr > 0.0, np.array(c2_, float), np.array(c1_, float)), soft(m, 0.35))
                A.stroke([np.vstack([h2, h2[:1]])], L * 0.9, DL)
            A.stroke(
                [
                    pr(
                        smooth(
                            [
                                [-0.8, 0.42, zc - near * 0.2],
                                [-0.87, 0.82, zc - near * 0.2],
                                [-0.96, 1.08, zc - near * 0.2],
                            ],
                            20,
                        )
                    )[0]
                ],
                L * 0.5,
                ML,
            )
            hr = smooth(
                [
                    [-0.98, 1.13, zc],
                    [-0.89, 1.22, zc],
                    [-0.9, 1.36, zc],
                    [-1.0, 1.43, zc],
                    [-1.1, 1.35, zc],
                    [-1.09, 1.2, zc],
                ],
                30,
                True,
            )
            A.over((246, 252, 249), soft(A.mask([pr(hr)[0]]) > 0.5, 0.3) * 0.92)
            A.stroke([pr(hr)[0]], L, DL)
        dsh = [[0.3, 1.03, fz], [0.3, 1.03, -fz * 0.95], [0.16, 0.9, -fz * 0.95], [0.16, 0.9, fz]]
        inn(dsh, (42, 158, 90), (58, 190, 116), True, 0.9, False)
        for zz in (-near * 0.42, -near * 0.12):
            A.stroke(
                [pr([[0.2 + 0.0 * u, 0.97 + 0.05 * np.sin(u), zz + 0.07 * np.cos(u)] for u in tt])[0]], L * 0.6, ML
            )
        hb = pr([[0.06, 0.92, near * 0.03]])[0][0]
        sw = (
            lambda r: hb
            + np.c_[0.042 * pxu * r * np.cos(tt) + 0.012 * pxu * r * np.sin(tt), 0.185 * pxu * r * np.sin(tt)]
        )  # drawn near edge-on, like frames 6-8
        A.stroke([np.array([pr([[0.22, 0.93, near * 0.03]])[0][0], hb])], L * 2, DL)
        A.stroke([sw(1)], L * 1.5, ML)
        A.stroke([sw(0.84)], L * 0.6, DL)
        hc = pr([[0.1, 1.0, near * 0.02]])[0][0]
        A.stroke([hc + 0.04 * pxu * np.c_[np.cos(tt), 1.05 * np.sin(tt)]], L * 1.2, ML)
        A.stroke([hc + 0.022 * pxu * np.c_[np.cos(tt), np.sin(tt)]], L * 0.8, ML)
        # near door top: outer skin hides everything below it
        nz = near * 0.8
        sk = np.array([[-1.12, 1.0, nz], [0.42, 1.02, nz], [0.42, 0.5, near * 0.9], [-1.12, 0.5, near * 0.9]])
        uv = pr(sk)[0]
        m = A.mask([uv]) > 0.5
        cover |= m
        A.over(base_, soft(m, 0.4))
        e = np.c_[
            np.linspace(-1.15, 0.45, 40),
            np.interp(np.linspace(-1.15, 0.45, 40), [-1.15, 0.45], [1.0, 1.03]),
            np.full(40, nz),
        ]
        A.stroke([pr(e)[0]], L * 1.15, DL)
        A.stroke([pr(e - [0, 0.035, 0])[0]], L * 0.6, ML)
    if not close:
        A.stroke(runs(ck), L, DL)
    # wheels
    for x in (fx, rx):
        for q in (1, -1):
            if not vis((x, Rw, q * zw), (0, 0, q)):
                continue
            if np.ptp(pr([[x + Rw, Rw, q * zw], [x - Rw, Rw, q * zw]])[0][:, 0]) < 0.09 * pxu:
                continue
            C = lambda r, z=zw + 0.013, cy=Rw: np.array([[x + r * np.cos(u), cy + r * np.sin(u), q * z] for u in tt])
            uv, _ = pr(C(Rw))
            m = soft(A.mask([uv]) * (ids == 2) > 0.4, 0.4)
            A.over(ML, m)
            uv, _ = pr(C(Rw * 0.84))
            m = soft(A.mask([uv]) * (ids == 2) > 0.4, 0.4)
            l = A.loc(uv)
            yy = np.clip((np.arange(R.h) - l[:, 1].min()) / np.ptp(l[:, 1]), 0, 1)[:, None]
            vs = cv2.GaussianBlur(noise(R.h, R.w, 2.5, seed + 20), (0, 0), sigmaX=0.4 * SS, sigmaY=1.3 * SS)
            sp_ = np.clip((vs - 0.56 + 0.13 * yy) * 9 * yy, 0, 0.75)[..., None]
            A.over(TYRE + (TSP - TYRE) * sp_, m)
            A.stroke(runs(C(Rw * 0.95)), L * 0.95, ML)
            ar = np.array(
                [
                    [x + Rw * 1.17 * np.cos(u), max(Rw + Rw * 1.17 * np.sin(u), 0.14), 0]
                    for u in np.linspace(-0.35, np.pi + 0.35, 40)
                ]
            )
            ar[:, 2] = q * (zw + 0.013)
            A.stroke(runs(ar), L * 1.25, DL)
    # panel lines
    hood = smooth(
        [
            [0.42, 0, 0.74],
            [0.95, 0, 0.7],
            [1.45, 0, 0.58],
            [1.72, 0, 0.32],
            [1.78, 0, 0],
            [1.72, 0, -0.32],
            [1.45, 0, -0.58],
            [0.95, 0, -0.7],
            [0.42, 0, -0.74],
        ],
        70,
    )
    hood[:, 1] = [Yc(x, z) for x, _, z in hood]
    A.stroke(runs(hood), L * 0.95, ML)
    h2 = hood.copy()
    h2[:, 0] = 0.42 + (hood[:, 0] - 0.42) * 0.94
    h2[:, 2] *= 0.92
    h2[:, 1] = [Yc(x, z) for x, _, z in h2]
    A.stroke(runs(h2), L * 0.35, ML)
    for q in (1, -1):
        on = lambda pts, n=40: (
            lambda c: np.c_[c[:, 0], c[:, 1], [q * (float(side(x, y)) + 0.004) for x, y in c[:, :2]]]
        )(smooth(pts, n))
        if vis((0, 0.5, q * zw), (0, 0, q)):
            A.stroke(runs(on([[0.2, 0.93], [0.1, 0.72], [0.14, 0.5], [0.3, 0.32], [0.33, 0.16]])), L * 0.8, DL)
            A.stroke(runs(on([[-0.42, 0.8], [-0.25, 0.8]], 8)), L * 0.7, DL)
            A.stroke(runs(on([[-0.5, 0.2], [0, 0.19], [0.62, 0.17]])), L * 0.6, ML)
        # headlight wraps the nose corner; fog light
        hl = on([[1.42, 0.66], [1.6, 0.665], [1.86, 0.5], [1.8, 0.44], [1.55, 0.5], [1.42, 0.66]], 30)
        uv, _ = pr(hl)
        r_ = runs(hl)
        if len(r_) and sum(map(len, r_)) > (35 if pxu < 450 else 110):
            fill(hl, (225, 240, 232), bias=0.1, grain=(250, 252, 250))
            A.stroke(r_, L * 0.85, ML)
        fo = on([[1.78, 0.3], [1.9, 0.31], [1.93, 0.26], [1.8, 0.24], [1.78, 0.3]], 16)
        r_ = runs(fo)
        if len(r_) and sum(map(len, r_)) > 90:
            fill(fo, (40, 62, 48), 0.85)
    fr = lambda z, y: [front(z, y) + 0.006, y, z]
    if vis((X1, 0.3, 0), (1, 0, 0)) or True:
        gq = [fr(z, 0.4) for z in np.linspace(-0.5, 0.5, 15)] + [fr(z, 0.2) for z in np.linspace(0.5, -0.5, 15)]
        r_ = runs(gq + gq[:1])
        if sum(map(len, r_)) > 60 and vis((X1, 0.3, 0), (1, 0, 0)):
            fill(gq, SHADE)
            A.stroke(r_, L * 0.6, ML)
            for y in (0.25, 0.3, 0.35):
                A.stroke(runs([fr(z, y) for z in np.linspace(-0.45, 0.45, 15)]), L * 0.42, (40, 75, 48), taper=True)
    # rear
    if vis((X0, 0.5, 0), (-1, 0, 0)):
        edge = [[X0 - 0.004, y, float(side(X0, y))] for y in np.linspace(0.28, 0.84, 12)]
        edge = edge + [[a_, b_, -c_] for a_, b_, c_ in edge[::-1]]
        A.stroke(runs(edge + edge[:1]), L, DL)
        for q in (1, -1):
            for z_ in (0.3, 0.5):
                c = np.array([[X0 - 0.006, 0.66 + 0.085 * np.sin(u), q * z_ + 0.085 * np.cos(u)] for u in tt])
                fill(c, (70, 90, 235), grain=(105, 125, 250))
                A.stroke(runs(c), L * 0.7, DL)
        pq = np.array(
            [
                [X0 - 0.006, 0.36, 0.22],
                [X0 - 0.006, 0.5, 0.22],
                [X0 - 0.006, 0.5, -0.22],
                [X0 - 0.006, 0.36, -0.22],
                [X0 - 0.006, 0.36, 0.22],
            ]
        )
        fill(pq, (235, 245, 238))
        A.stroke(runs(pq), L * 0.65, DL)
        A.stroke(runs([[X0 - 0.004, 0.3, z_] for z_ in (-0.6, 0.6)]), L * 0.6, ML)
    lip = np.vstack([sp[:, 0], sp[::-1, 1], sp[:1, 0]])
    A.stroke(runs(lip), L * 0.8, DL)
    # silhouette
    cs_, _ = cv2.findContours(
        cv2.morphologyEx(((ids == 1) | (ids == 2)).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)),
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_NONE,
    )
    for c in cs_:
        if len(c) < 80:
            continue
        c = c[:, 0].astype(float)
        kk = int(max(5, 0.025 * pxt * SS))
        ker = np.ones(kk) / kk
        cc = np.c_[[np.convolve(np.r_[c[-kk:, i], c[:, i], c[:kk, i]], ker, "same")[kk:-kk] for i in (0, 1)]].T
        l = np.clip(np.round(c).astype(int), 0, [R.w - 1, R.h - 1])
        tyre = cv2.dilate((ids == 2).astype(np.uint8), np.ones((3, 3), np.uint8))[l[:, 1], l[:, 0]] > 0
        if close:
            tyre |= (
                cover[l[:, 1], l[:, 0]] | (l[:, 0] < 45 * SS) | (l[:, 0] > R.w - 45 * SS) | (l[:, 1] > R.h - 45 * SS)
            )
        seg = []
        cur = []
        for q_, f in zip(cc / SS + [R.x0, R.y0], ~tyre):
            if f:
                cur.append(q_)
            elif cur:
                seg.append(np.array(cur))
                cur = []
        if cur:
            seg.append(np.array(cur))
        A.stroke([s_ for s_ in seg if len(s_) > 12], L * 1.15, DL)
    # pipes
    tips = []
    for i, (lo, hi) in enumerate(pipes):
        q = 1 if i < 2 else -1
        if not vis((0, 0.5, q * zw), (0, 0, q)):
            tips.append((pr([lo[-1]])[0][0], pr([hi[-1]])[0][0], False))
            continue
        uv = np.vstack([pr(lo)[0], pr(hi)[0][::-1]])
        A.over(PIPE + gr * 6, soft(A.mask([uv]) > 0.5, 0.3))
        tips.append((pr([lo[-1]])[0][0], pr([hi[-1]])[0][0], True))
    for i, (lo, hi) in enumerate(pipes):
        if not tips[i][2]:
            continue
        for e in (lo, hi):
            A.stroke([pr(e)[0]], L * 0.95, PL)
        A.stroke([np.linspace(*tips[i][:2], 8)], L * 1.3, PL)
        A.stroke([np.linspace(pr([lo[0]])[0][0], pr([hi[0]])[0][0], 8)], L, PL)
    # windshield, headrests, wheel, mirror
    ws = np.vstack(
        [
            smooth([[0.34, 1.02, 0.76], [0.16, 1.22, 0.7], [0, 1.38, 0.62]], 14),
            smooth(
                [[0, 1.38, 0.62], [-0.03, 1.425, 0.5], [-0.03, 1.45, 0], [-0.03, 1.425, -0.5], [0, 1.38, -0.62]], 30
            )[1:],
            smooth([[0, 1.38, -0.62], [0.16, 1.22, -0.7], [0.34, 1.02, -0.76]], 14)[1:],
        ]
    )
    right = wld([[0, 0, 0]]) * 0 + [1, 0, 0]
    for q in () if close else sorted((0.36, -0.36), key=lambda z: -depth(wld([[-0.7, 1.2, z]]))[0]):
        c, _ = pr([[-0.7, 1.27, q]])
        th2 = np.linspace(0, 2 * np.pi, 30)
        el = c + np.c_[0.155 * pxu * np.cos(th2), 0.175 * pxu * np.sin(th2)]
        A.over((244, 252, 248), soft(A.mask([el]) > 0.5, 0.3) * 0.9)
        A.stroke([el], L * 0.85, DL if q * np.sin(pose[2] + 1e-9) > -9 else ML)
    if not close:
        A.stroke(
            runs(
                np.array(
                    [
                        [0.02 + 0.05 * np.sin(u), 1.04 + 0.13 * np.sin(u), 0.36 + 0.15 * np.cos(u)]
                        for u in np.linspace(-0.2, np.pi + 0.2, 20)
                    ]
                ),
                0.3,
            ),
            L * 0.7,
            DL,
        )
    m, _ = pr([[0.0, 1.3, 0]])
    mm = m + np.array(
        [[-0.13, -0.03], [-0.02, -0.01], [0.1, -0.06], [0.14, 0.04], [0.04, 0.08], [-0.1, 0.06], [-0.13, -0.03]]
    ) * min(pxu * 0.9, 900)
    A.stroke([smooth(np.c_[mm, np.zeros(7)], 30)[:, :2]], L * 0.7, ML)
    A.stroke([pr(ws)[0]], L * (1.05 if not close else 1.5), ML)
    # flames, blown back against travel
    e = 1e-2
    pb = M.pose(a, b, min(t + e, 1))
    pa = M.pose(a, b, max(t - e, 0))
    V2 = M.base(M.place0(M.ref, pb), cam).mean(0) - M.base(M.place0(M.ref, pa), cam).mean(0)
    V2 = np.array(cust["vel"], float) if cust else V2
    V2 = V2 / (np.linalg.norm(V2) + 1e-6)
    fr_ = np.random.default_rng(seed + 50)
    groups = [tips[:2], tips[2:]]
    for G in groups:
        if not G[0][2] or fire <= 0:
            continue
        p0, p1 = G[0][0], G[1][1]
        d = np.array([-V2[0] * 0.75, -1.0])
        d /= np.linalg.norm(d)
        H = H_ * fire
        base2 = np.linspace(p0, p1, 7)
        pts = [p0]
        hs = [0.8, 0.2, 0.34, 1.05, 0.24, 0.4]
        for i in range(6):
            mid = (base2[i] + base2[i + 1]) / 2
            pts.append(mid + d * H * hs[i] * fr_.uniform(0.8, 1.2) + fr_.normal(0, 0.02 * pxu, 2))
        pts.append(p1)
        f = np.array(pts)
        mk = soft(A.mask([f]) > 0.5, 0.4)
        A.over(np.where(gr > -0.05, np.array(FLL, float), np.array(FL, float)), mk)
        A.stroke([f], L * 0.75, FL)
    return A.out(), (box,), pose, pr, pxu
