"""Draw the fitted car along the path. Output is a perspective GUIDE, not finished linework."""

import numpy as np, cv2, os, fit_car as F
from crop import load
from car_rig_test import path

G = (52, 200, 120)[::-1]
LG = (90, 232, 160)
MG = (70, 205, 125)
DG = (30, 145, 75)
LINE = (35, 130, 70)
BLK = (42, 52, 50)
GR = (125, 145, 135)
WH = (240, 245, 240)
RED = (60, 60, 225)


class Z:
    def __init__(s, box, ss=3):
        s.x0, s.y0, s.x1, s.y1 = box
        s.ss = ss
        s.w = (s.x1 - s.x0) * ss
        s.h = (s.y1 - s.y0) * ss
        s.c = np.zeros((s.h, s.w, 3), np.uint8)
        s.a = np.zeros((s.h, s.w), np.uint8)
        s.z = np.full((s.h, s.w), 1e9, np.float32)

    def uvz(s, Q, cam):
        f, h, p = cam
        c, sn = np.cos(p), np.sin(p)
        z = -sn * (Q[:, 1] - h) + c * Q[:, 2]
        uv = (F.proj(Q, cam) - [s.x0, s.y0]) * s.ss
        return uv, z

    def tri(s, uv, z, col, bias):
        x0, y0 = np.maximum(np.floor(uv.min(0)).astype(int), 0)
        x1 = min(int(uv[:, 0].max()) + 2, s.w)
        y1 = min(int(uv[:, 1].max()) + 2, s.h)
        if x1 <= x0 or y1 <= y0:
            return
        A, B, C = uv
        d = (B[1] - C[1]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[1] - C[1])
        if abs(d) < 1e-6:
            return
        X, Y = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1))
        a = ((B[1] - C[1]) * (X - C[0]) + (C[0] - B[0]) * (Y - C[1])) / d
        b = ((C[1] - A[1]) * (X - C[0]) + (A[0] - C[0]) * (Y - C[1])) / d
        c = 1 - a - b
        iz = a / z[0] + b / z[1] + c / z[2]
        dep = 1 / np.where(iz > 0, iz, 1e-9) + bias
        R = (slice(y0, y1), slice(x0, x1))
        m = (a >= -1e-3) & (b >= -1e-3) & (c >= -1e-3) & (dep < s.z[R])
        s.z[R][m] = dep[m]
        s.c[R][m] = col
        s.a[R][m] = 255

    def poly(s, Q, cam, col, bias=0):
        uv, z = s.uvz(np.vstack([Q, Q.mean(0)]), cam)
        n = len(Q)
        for i in range(n):
            s.tri(uv[[i, (i + 1) % n, n]], z[[i, (i + 1) % n, n]], col, bias)

    def line(s, Q, cam, col, w, bias=-0.07, closed=False):
        if closed:
            Q = np.vstack([Q, Q[:1]])
        D = [np.linspace(a, b, max(2, int(np.linalg.norm(a - b) / 0.004))) for a, b in zip(Q[:-1], Q[1:])]
        uv, z = s.uvz(np.vstack(D), cam)
        z = z + bias
        r = max(1, int(w * s.ss / 2))
        o = [(i, j) for i in range(-r, r + 1) for j in range(-r, r + 1) if i * i + j * j <= r * r]
        u = np.round(uv).astype(int)
        for i, j in o:
            x = u[:, 0] + i
            y = u[:, 1] + j
            m = (x >= 0) & (y >= 0) & (x < s.w) & (y < s.h)
            m[m] = z[m] < s.z[y[m], x[m]] + 1e-4
            s.c[y[m], x[m]] = col
            s.a[y[m], x[m]] = 255

    def out(s):
        a = s.a.astype(np.float32)[..., None] / 255
        pre = cv2.resize(s.c * a, None, fx=1 / s.ss, fy=1 / s.ss, interpolation=cv2.INTER_AREA)
        al = cv2.resize(a, None, fx=1 / s.ss, fy=1 / s.ss, interpolation=cv2.INTER_AREA)
        return pre, al


def spline(p, n=14):
    p = np.array(p)
    t = np.linspace(0, 1, n)[:, None]
    return (1 - t) ** 2 * p[0] + 2 * t * (1 - t) * p[1] + t * t * p[2]


def car(P, r, pose, cam, lw):
    g = dict(zip(F.N, P))
    tc = F.proj(F.place(np.array([[x, y, z] for x in (-2.2, 2.2) for y in (0, 1.8) for z in (-1.1, 1.1)]), pose), cam)
    b = np.r_[np.floor(tc.min(0) - 12), np.ceil(tc.max(0) + 12)].astype(int)
    s = Z(b)
    pl = lambda Q: F.place(np.array(Q, float), pose)
    zw = max(g["fw_c"][2], g["rw_c"][2], g["door_top"][2])
    dt = g["door_top"][1]
    wy = min(g["ws_base"][1], dt + 0.06)
    hx = g["headlight"][0]
    st = [
        (-1.97, max(g["rear_bot"][1], 0.2), g["rear_top"][1], g["rear_top"][2]),
        (-1.5, 0.2, max(g["rear_top"][1], dt * 0.96), zw * 0.95),
        (-0.6, 0.18, dt, zw),
        (g["door_top"][0], 0.18, dt, zw),
        (g["ws_base"][0] + 0.25, 0.18, wy - 0.02, zw),
        (g["fw_c"][0], 0.16, 0.86, zw),
        (hx - 0.08, 0.15, 0.72, zw * 0.88),
        (hx + 0.22, 0.17, 0.58, 0.5),
    ]
    for a, c in zip(st[:-1], st[1:]):
        for q in (1, -1):
            s.poly(
                pl([[a[0], a[1], q * a[3]], [c[0], c[1], q * c[3]], [c[0], c[2], q * c[3]], [a[0], a[2], q * a[3]]]),
                cam,
                MG,
            )
        s.poly(pl([[a[0], a[2], a[3]], [c[0], c[2], c[3]], [c[0], c[2], -c[3]], [a[0], a[2], -a[3]]]), cam, LG)
    a = st[-1]
    s.poly(pl([[a[0], a[1], a[3]], [a[0], a[2], a[3]], [a[0], a[2], -a[3]], [a[0], a[1], -a[3]]]), cam, MG)
    a = st[0]
    s.poly(pl([[a[0], a[1], a[3]], [a[0], a[2], a[3]], [a[0], a[2], -a[3]], [a[0], a[1], -a[3]]]), cam, MG)
    for q in (1, -1):
        s.line(pl([[a[0], a[1], q * a[3]] for a in st]), cam, LINE, lw)
        s.line(pl([[a[0], a[2], q * a[3]] for a in st]), cam, LINE, lw)
        dx = g["door_top"][0]
        s.line(pl([[dx, dt, q * zw], [dx, 0.6, q * zw], [g["door_bot"][0], 0.18, q * zw]]), cam, LINE, lw * 0.7)
    for a in (st[0], st[-1]):
        s.line(
            pl([[a[0], a[1], a[3]], [a[0], a[2], a[3]], [a[0], a[2], -a[3]], [a[0], a[1], -a[3]]]),
            cam,
            LINE,
            lw,
            closed=True,
        )
    ck = [
        [-1.15, dt + 0.02, 0.6],
        [g["ws_base"][0] - 0.05, dt + 0.02, 0.66],
        [g["ws_base"][0] - 0.05, dt + 0.02, -0.66],
        [-1.15, dt + 0.02, -0.6],
    ]
    s.poly(pl(ck), cam, (60, 110, 75), -0.05)
    s.line(pl(ck), cam, LINE, lw * 0.8, closed=True)
    t = np.linspace(0, 2 * np.pi, 28, endpoint=False)
    for w in ("fw_c", "rw_c"):
        for q in (1, -1):
            c = lambda R, z, y=r: [[g[w][0] + R * np.cos(u), y + R * np.sin(u), q * z] for u in t]
            s.poly(pl(c(r * 1.0, zw + 0.03)), cam, BLK, -0.03)
            s.line(pl(c(r * 1.0, zw + 0.03)), cam, LINE, lw, -0.1, True)
            s.line(
                pl(
                    [
                        [g[w][0] + r * 1.22 * np.cos(u), r + r * 1.22 * np.sin(u), q * zw]
                        for u in np.linspace(0, np.pi, 20)
                    ]
                ),
                cam,
                LINE,
                lw * 0.7,
            )
    for q in (1, -1):
        B, Tp = g["pipe_bot"], g["pipe_top"]
        for d in (0, 0.22):
            lo = spline([[B[0] + d * 0.8, B[1], 0], [B[0] - 0.05 + d, 0.75, 0], [Tp[0] + d, Tp[1], 0]])
            hi = lo + [0.2, 0, 0]
            lo[:, 2] = hi[:, 2] = q * (zw + 0.06)
            s.poly(pl(np.vstack([lo, hi[::-1]])), cam, GR, -0.06)
            s.line(pl(np.vstack([lo, hi[::-1]])), cam, (35, 50, 40), lw * 0.6, -0.12, True)
        X = hx - 0.0
        Y = g["headlight"][1]
        s.poly(
            pl(
                [
                    [hx - 0.05, Y - 0.1, q * (zw * 0.83)],
                    [hx - 0.05, Y + 0.03, q * (zw * 0.83)],
                    [hx + 0.16, Y - 0.06, q * 0.585],
                    [hx + 0.16, Y - 0.13, q * 0.585],
                ]
            ),
            cam,
            WH,
            -0.12,
        )
        s.line(
            pl(
                [
                    [hx - 0.05, Y - 0.1, q * (zw * 0.83)],
                    [hx - 0.05, Y + 0.03, q * (zw * 0.83)],
                    [hx + 0.16, Y - 0.06, q * 0.585],
                    [hx + 0.16, Y - 0.13, q * 0.585],
                ]
            ),
            cam,
            LINE,
            lw * 0.6,
            -0.15,
            True,
        )
        for zz in (0.38, 0.62):
            c = [[st[0][0] - 0.02, 0.6 + 0.09 * np.sin(u), q * (zz * st[0][3] / 0.78) + 0.09 * np.cos(u)] for u in t]
            s.poly(pl(c), cam, RED, -0.03)
            s.line(pl(c), cam, LINE, lw * 0.6, -0.06, True)
        c = [[-0.5, dt + 0.28 + 0.17 * np.sin(u), q * 0.36 + 0.15 * np.cos(u)] for u in t]
        s.poly(pl(c), cam, WH)
        s.line(pl(c), cam, LINE, lw * 0.8, -0.05, True)
    pq = [
        [st[0][0] - 0.02, 0.32, 0.24],
        [st[0][0] - 0.02, 0.46, 0.24],
        [st[0][0] - 0.02, 0.46, -0.24],
        [st[0][0] - 0.02, 0.32, -0.24],
    ]
    s.poly(pl(pq), cam, WH, -0.03)
    s.line(pl(pq), cam, LINE, lw * 0.6, -0.06, True)
    for y in (0.28, 0.36, 0.44):
        s.line(pl([[st[-1][0] + 0.01, y, -0.42], [st[-1][0] + 0.01, y, 0.42]]), cam, BLK, lw * 0.6)
    b0, t0 = g["ws_base"], g["ws_top"]
    s.line(
        pl(
            [
                [b0[0], b0[1] - 0.04, b0[2]],
                [t0[0], t0[1], t0[2]],
                [t0[0] + 0.05, t0[1] + 0.03, 0],
                [t0[0], t0[1], -t0[2]],
                [b0[0], b0[1] - 0.04, -b0[2]],
            ]
        ),
        cam,
        LINE,
        lw,
    )
    return s.out(), b


def stamp(im, o, b):
    (pre, al), (x0, y0, x1, y1) = o, b
    X0, Y0 = max(x0, 0), max(y0, 0)
    X1, Y1 = min(x1, F.W), min(y1, F.H)
    if X1 <= X0 or Y1 <= Y0:
        return im
    p = pre[Y0 - y0 : Y1 - y0, X0 - x0 : X1 - x0]
    a = al[Y0 - y0 : Y1 - y0, X0 - x0 : X1 - x0]
    a = a[..., None] if a.ndim == 2 else a
    im[Y0:Y1, X0:X1] = im[Y0:Y1, X0:X1] * (1 - a) + p
    return im
