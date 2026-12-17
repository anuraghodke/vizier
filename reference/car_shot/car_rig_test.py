"""Synthetic feasibility test: recover a car's 3D rig from landmarks in TWO drawings,
then in-between it in 3D. Not a drawing pipeline: landmarks come from a known toy car.
World: X/Z ground, Y up. Fixed camera. Car length is fixed at 4 to remove scale ambiguity."""

import numpy as np, cv2
from scipy.optimize import least_squares

L = 4.0
W_, H_ = 960, 540
# dims: width, sill y, hood y, roof y, cabin(rear,roofrear,rooffront,front) x, roof inset, wheel r, wheel x rear/front
DT = np.array([1.75, 0.3, 0.85, 1.4, -1.7, -1.0, 0.35, 1.0, 0.22, 0.33, -1.2, 1.25])
D0 = np.array([1.8, 0.3, 0.9, 1.5, -1.5, -1.0, 0.3, 0.9, 0.15, 0.35, -1.3, 1.3])  # generic template


def points(d):
    w, s, h, r, c0, c1, c2, c3, ins, wr, x0, x1 = d
    a = w / 2
    b = a - ins
    P = []
    for z in (-a, a):
        P += [[-L / 2, s, z], [L / 2, s, z], [L / 2, h, z], [-L / 2, h, z]]
    for z, q in ((-a, -b), (a, b)):
        P += [[c0, h, z], [c3, h, z], [c2, r, q], [c1, r, q]]
    for z in (-a, a):
        for x in (x0, x1):
            P += [[x, wr, z], [x - wr, wr, z], [x + wr, wr, z], [x, 2 * wr, z], [x, 0, z]]
    return np.array(P)


# polygon -> landmark ids
F = [
    [0, 1, 2, 3],
    [4, 5, 6, 7],
    [1, 5, 6, 2],
    [0, 4, 7, 3],
    [3, 2, 6, 7],
    [8, 9, 10, 11],
    [12, 13, 14, 15],
    [9, 13, 14, 10],
    [8, 12, 15, 11],
    [11, 10, 14, 15],
]
OUT = [(0, 0, -1), (0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1), (1, 1, 0), (-1, 1, 0), (0, 1, 0)]


def place(P, pose):
    x, z, y = pose
    c, s = np.cos(y), np.sin(y)
    return np.c_[c * P[:, 0] + s * P[:, 2] + x, P[:, 1], -s * P[:, 0] + c * P[:, 2] + z]


def project(Q, cam):
    f, h, p = cam
    Y = Q[:, 1] - h
    c, s = np.cos(p), np.sin(p)
    y = c * Y + s * Q[:, 2]
    z = np.maximum(-s * Y + c * Q[:, 2], 0.3)
    return np.c_[W_ / 2 + f * W_ * Q[:, 0] / z, H_ / 2 - f * W_ * y / z], z


def visible(d, pose, cam):
    Q = place(points(d), pose)
    C = np.array([0, cam[1], 0])
    vis = np.zeros(len(Q), bool)
    for f, o in zip(F, OUT):
        n = place(np.array([o], float), (0, 0, pose[2]))[0]
        if n @ (C - Q[f].mean(0)) > 0:
            vis[f] = True
    for k, z in enumerate((-1, 1)):
        n = place(np.array([[0, 0, z]], float), (0, 0, pose[2]))[0]
        j = 16 + 10 * k
        if n @ (C - Q[j : j + 10].mean(0)) > 0:
            vis[j : j + 10] = True
    return vis


def fit(obs, vis, yaw0, cam0=(1.0, 1.6, 0.1)):
    def unpack(v):
        return v[:12], v[12:15], v[15:18], v[18:21]

    px0 = []
    for o, v, y in zip(obs, vis, yaw0):  # rough placement from image position/size
        c = o[v].mean(0)
        ext = np.ptp(o[v][:, 0])
        z = cam0[0] * W_ * 3.2 / ext
        px0 += [(c[0] - W_ / 2) * z / (cam0[0] * W_), z, y]
    x0 = np.r_[D0, px0, cam0]

    def res(v):
        d, a, b, cam = unpack(v)
        P = points(d)
        r = []
        for pose, o, m in zip((a, b), obs, vis):
            r.append((project(place(P, pose), cam)[0] - o)[m].ravel() / 4)
        return np.r_[np.concatenate(r), (d - D0) / 0.35, (cam - np.array(cam0)) / np.array([0.5, 1.0, 0.15])]

    s = least_squares(res, x0, x_scale=np.maximum(np.abs(x0), 0.2), loss="soft_l1", max_nfev=300)
    return (*unpack(s.x), s.cost)


def path(a, b, t):  # car follows its heading; no sideways slide
    pa, pb = np.array(a[:2]), np.array(b[:2])
    dy = (b[2] - a[2] + np.pi) % (2 * np.pi) - np.pi
    h = lambda y: np.array([np.cos(y), -np.sin(y)])
    D = np.linalg.norm(pb - pa)
    sg = 1 if h(a[2] + dy / 2) @ (pb - pa) >= 0 else -1
    # tangent length k matches a circular arc
    th = max(abs(dy), 1e-4)
    k = D * 2 * np.tan(th / 4) / np.sin(th / 2) * sg
    m0, m1 = h(a[2]) * k, h(b[2]) * k
    p = (2 * t**3 - 3 * t**2 + 1) * pa + (t**3 - 2 * t**2 + t) * m0 + (3 * t**2 - 2 * t**3) * pb + (t**3 - t**2) * m1
    v = (6 * t * t - 6 * t) * pa + (3 * t * t - 4 * t + 1) * m0 + (6 * t - 6 * t * t) * pb + (3 * t * t - 2 * t) * m1
    v = v * sg
    return np.array([p[0], p[1], np.arctan2(-v[1], v[0])])


def truth(y0, turn, R, start):  # exact circular arc
    def at(t):
        y = y0 + turn * t
        s = np.sign(turn)
        return np.array([start[0] + s * R * (np.sin(y) - np.sin(y0)), start[1] + s * R * (np.cos(y) - np.cos(y0)), y])

    return at


CAM = np.array([0.85, 1.9, 0.12])


def trial(rng, turn, noise, yawerr):
    while True:
        tr = truth(
            rng.uniform(-np.pi, np.pi),
            turn * rng.choice([-1, 1]),
            rng.uniform(4, 7),
            (rng.uniform(-3, 3), rng.uniform(9, 14)),
        )
        ps = [tr(t) for t in np.linspace(0, 1, 9)]
        if all(p[1] > 6.5 and abs(p[0]) < 0.42 * p[1] / 0.85 for p in ps):
            break
    a, b = tr(0), tr(1)
    P = points(DT)
    obs = []
    vis = []
    for p in (a, b):
        uv = project(place(P, p), CAM)[0]
        v = visible(DT, p, CAM)
        obs.append(uv + rng.normal(0, noise * np.ptp(uv[:, 0]), uv.shape))
        vis.append(v)
    y = [a[2] + rng.uniform(-yawerr, yawerr), b[2] + rng.uniform(-yawerr, yawerr)]
    d, fa, fb, cam, c = fit(obs, vis, y)
    e3 = []
    e2 = []
    for t in (0.25, 0.5, 0.75):
        m = tr(t)
        g = project(place(P, m), CAM)[0]
        size = np.ptp(g[:, 0])
        v = visible(DT, m, CAM) & vis[0] & vis[1]
        if not v.any():
            continue
        q = project(place(points(d), path(fa, fb, t)), cam)[0]
        l = (1 - t) * obs[0] + t * obs[1]
        e3.append(np.linalg.norm(q - g, axis=1)[v].mean() / size)
        e2.append(np.linalg.norm(l - g, axis=1)[v].mean() / size)
    yw = max(abs((f[2] - g[2] + np.pi) % (2 * np.pi) - np.pi) for f, g in ((fa, a), (fb, b)))
    return (np.mean(e3) if e3 else np.nan), (np.mean(e2) if e2 else np.nan), np.degrees(yw)


def draw(img, Q, uv, z, col=(40, 40, 40)):
    n = lambda p: np.round(p * 8).astype(np.int32)
    items = [(z[f].mean(), f) for f in F]
    for k in range(4):
        j = 16 + 5 * k
        items.append((z[j : j + 5].mean(), ("w", j)))
    body = [i for i in items if i[1][0] != "w" and max(i[1]) < 8]
    cab = [i for i in items if i[1][0] != "w" and min(i[1]) >= 8]
    wh = sorted([i for i in items if i[1][0] == "w"], key=lambda i: -i[0])
    order = wh[:2] + sorted(body, key=lambda i: -i[0]) + sorted(cab, key=lambda i: -i[0]) + wh[2:]
    for _, f in order:
        if f[0] == "w":
            j = f[1]
            c = uv[j]
            u = (uv[j + 2] - uv[j + 1]) / 2
            w = (uv[j + 3] - uv[j + 4]) / 2
            a = np.linspace(0, 2 * np.pi, 40)
            p = c + np.outer(np.cos(a), u) + np.outer(np.sin(a), w)
        else:
            p = uv[f]
        fill = (255, 255, 255) if f[0] != "w" else (205, 205, 205)
        if f[0] != "w" and min(f) >= 8 and f != F[9]:
            fill = (240, 225, 205)
        cv2.fillPoly(img, [n(p)], fill, cv2.LINE_AA, 3)
        cv2.polylines(img, [n(p)], True, col, 2, cv2.LINE_AA, 3)


if __name__ == "__main__":
    for turn in (20, 45, 90, 135):
        for noise in (0, 0.01, 0.025):
            rng = np.random.default_rng(1)
            r = np.array([trial(rng, np.radians(turn), noise, np.radians(25)) for _ in range(40)])
            print(
                f"turn {turn:3d} noise {noise*100:3.1f}% | 3D err {np.nanmedian(r[:,0])*100:5.1f}% (p90 {np.nanpercentile(r[:,0],90)*100:5.1f}) | 2D lerp {np.nanmedian(r[:,1])*100:5.1f}% (p90 {np.nanpercentile(r[:,1],90)*100:5.1f}) | yaw err>15deg {np.mean(r[:,2]>15)*100:3.0f}%",
                flush=True,
            )
    rng = np.random.default_rng(1)
    for e in (25, 60, 180):
        rng = np.random.default_rng(2)
        r = np.array([trial(rng, np.radians(90), 0.01, np.radians(e)) for _ in range(40)])
        print(f"initial yaw guess off by up to {e}: failures {np.mean(r[:,2]>15)*100:.0f}%", flush=True)
    # picture
    rng = np.random.default_rng(4)
    tr = truth(np.radians(-150), np.radians(95), 5.2, (1.8, 14.5))
    P = points(DT)
    obs = []
    vis = []
    zs = []
    for p in (tr(0), tr(1)):
        uv, z = project(place(P, p), CAM)
        obs.append(uv + rng.normal(0, 0.01 * np.ptp(uv[:, 0]), uv.shape))
        vis.append(visible(DT, p, CAM))
        zs.append(z)
    d, fa, fb, cam, _ = fit(obs, vis, [tr(0)[2] + 0.3, tr(1)[2] - 0.3])
    rows = []
    for mode in ("2D point interpolation", "3D rig from the two keys", "True motion"):
        row = []
        for t in (0, 0.25, 0.5, 0.75, 1):
            im = np.full((H_, W_, 3), 255, np.uint8)
            if mode[0] == "2":
                uv = (1 - t) * obs[0] + t * obs[1]
                z = (1 - t) * zs[0] + t * zs[1]
            elif mode[0] == "3":
                uv, z = project(place(points(d), path(fa, fb, t)), cam)
            else:
                uv, z = project(place(P, tr(t)), CAM)
            draw(im, None, uv, z)
            im = im[180:365, 380:730]
            im = cv2.resize(im, (400, 211), interpolation=cv2.INTER_AREA)
            cv2.rectangle(im, (0, 0), (399, 210), (215, 215, 215), 1)
            row.append(im)
        r = np.hstack(row)
        h = np.full((34, r.shape[1], 3), 255, np.uint8)
        cv2.putText(h, mode, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (30, 30, 30), 1, cv2.LINE_AA)
        rows += [h, r]
    cv2.imwrite("car_rig_test.png", np.vstack(rows))
