"""Full animation in the chalk style. Keys 1, 2, 3 are Anura's own drawings; everything else is generated."""

import closeup as C
import numpy as np, cv2, os, glob, fit_car as F, make_whip as M, styled as S
from PIL import Image

ORIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fixtures", "car_shot", "input", "")
OUT = "styled_frames"
os.makedirs(OUT, exist_ok=True)
[os.remove(f) for f in glob.glob(OUT + "/*.png")]
seq = (
    [("key", 1), ("key", 2)]
    + [("car", 1, 3, t) for t in M.SPACING[1, 3]]
    + [("key", 3)]
    + [("car", 3, 4, t) for t in M.SPACING[3, 4]]
    + [("car", 3, 4, 1.0)]
    + [("car", 4, 5, t) for t in M.SPACING[4, 5]]
    + [("car", 4, 5, 1.0)]
    + [("cust", x) for x in C.SH]
    + [("smoke",), ("smoke",)]
)
names = (
    [
        "01_key1_original",
        "02_key2_original",
        "03_between_1_3",
        "04_between_1_3",
        "05_key3_original",
        "06_between_3_4",
        "07_between_3_4",
        "08_between_3_4",
        "09_key4_redrawn",
        "10_between_4_5",
        "11_between_4_5",
        "12_between_4_5",
        "13_key5_redrawn",
    ]
    + [f"{14+i}_{x[0]}" for i, x in enumerate(C.SH)]
    + ["24_end_smoke", "25_end_smoke"]
)
rg = np.random.default_rng(11)
puffs = []  # birth,x,y,r
for x, y, r in [
    (200, 885, 82),
    (305, 915, 80),
    (120, 975, 66),
    (395, 985, 52),
    (235, 1010, 92),
    (125, 1075, 62),
    (180, 1130, 60),
    (265, 1135, 62),
]:
    puffs.append((4, x, y, r))
cars = {}
for i, q in enumerate(seq):
    if q[0] in ("key", "smoke"):
        continue
    if q[0] == "cust":
        x = q[1]
        S.SS = 2 if x[7] else 3
        o, (bx,), pose, pr, u = S.draw_car(4, 5, 1.0, 500 + i * 13, cust=C.cust(x))
        S.SS = 3
        cars[i] = (o, bx)
        if x[0].startswith("close"):
            continue
        ex_ = "exit" in x[0]
        for kk in range(15 if ex_ else 9):  # smoke off the back wheels
            e = pr([[-2.15 - rg.uniform(0, 1.5), rg.uniform(0.45, 1.5) if ex_ else 0.2, rg.uniform(-0.8, 0.8)]])[0][0]
            puffs.append(
                (
                    i if "exit" in x[0] else -i,
                    e[0],
                    e[1] - rg.uniform(0, 0.45) * min(u, 700),
                    min(u, 620) * rg.uniform(0.3, 0.55) * (1.15 if ex_ else 1),
                )
            )
        continue
    _, a, b, t = q
    o, (bx,), pose, pr, u = S.draw_car(a, b, t, 200 + 17 * i)
    cars[i] = (o, bx)
    # lay a continuous trail from the rear wheels along the path since the previous drawing
    prev = seq[i - 1][3] if seq[i - 1][0] == "car" and seq[i - 1][1:3] == (a, b) else 0.0
    for sub in np.linspace(prev, t, 5)[1:]:
        ps_ = M.pose(a, b, sub)
        sc = (1 - sub) * M.fix[a][0] + sub * M.fix[b][0]
        off = (1 - sub) * M.fix[a][1] + sub * M.fix[b][1]
        c0 = M.base(M.place0(M.ref, ps_), M.cam).mean(0)
        uu = sc * M.cam[0] * F.W / ps_[1]
        for z in (-0.7, 0.7):
            c = (M.base(M.place0(np.array([[S.rx - 0.75, 0.2, z]]), ps_), M.cam)[0] - c0) * sc + c0 + off
            puffs.append(
                (
                    i,
                    c[0] + rg.normal(0, 0.12 * uu),
                    c[1] - rg.uniform(0.05, 0.4) * uu,
                    uu * rg.uniform(0.34, 0.58) * (0.6 if i < 4 else 1),
                )
            )


def smoke(i):
    S.SS = 1
    A = S.Art((0, 0, F.W, F.H), 900 + i)
    S.rng = np.random.default_rng(70 + i)
    for j, (b, x, y, r) in sorted(enumerate(puffs), key=lambda q: q[1][2] - 0.5 * q[1][3]):
        age = i - b if b >= 0 else (0 if -b == i else -1)
        if 0 <= b < 13 and i > 13:
            continue
        if age < 0 or (i < 5 and b == 4) or (i > 4 and b < 4):
            continue
        rr = (
            r * (1 + 0.3 * min(age, 3) ** 0.75) * np.clip(1 - (age - 2.5) / (5 if b != 4 else 6.5), 0, 1) ** 0.6
            if age > 2.5
            else r * (1 + 0.3 * age**0.75)
        )
        if rr < 0.62 * r:
            continue
        rr = float(rr)
        y2 = y - 0.2 * r * age
        al = 1.0
        if al <= 0.02:
            continue
        th = np.linspace(0, 2 * np.pi, 50)
        wr = np.random.default_rng(j)
        w1, w2 = wr.uniform(0, 6.28, 2)
        rad = rr * (1 + 0.035 * np.sin(3 * th + w1) + 0.025 * np.sin(5 * th + w2))
        C = np.c_[x + rad * np.cos(th), y2 + rad * np.sin(th)]
        if (C[:, 0].max() < 0) or C[:, 0].min() > F.W:
            continue
        m = A.mask([C])
        halo = cv2.GaussianBlur(m, (0, 0), max(rr * 0.07, 2))
        A.over((253, 222, 206), np.clip(halo, 0, 1) * 0.45 * al * (m < 0.5))
        yy, xx = np.mgrid[0 : F.H, 0 : F.W]
        d = np.clip(np.hypot(xx - (x + rr * wr.uniform(-0.3, 0.3)), yy - (y2 + rr * 0.35)) / (1.3 * rr), 0, 1)[
            ..., None
        ]
        col = (
            S.SM * (1 - d) + np.array([252, 203, 178.0]) * d
            if j % 3
            else np.array([237, 199, 182.0]) * (1 - d) + np.array([250, 200, 175.0]) * d
        )
        A.over(col, m * al * 0.97)
        s0 = wr.uniform(2.7, 3.4)
        s1 = s0 + wr.uniform(2.3, 3.4)
        k = np.linspace(s0, s1, 40)
        rk = np.interp(k % 6.2832, th, rad) * 0.97
        if al > 0.35:
            A.stroke([np.c_[x + rk * np.cos(k), y2 + rk * np.sin(k)]], max(7, rr * 0.12), (255, 212, 188), taper=True)
        if wr.random() < 0.35 and al > 0.6:
            k = np.linspace(s0 + 0.9, s0 + 1.5, 10)
            A.stroke(
                [np.c_[x + rr * 0.6 * np.cos(k), y2 + rr * 0.6 * np.sin(k)]],
                max(6, rr * 0.09),
                (255, 212, 188),
                taper=True,
            )
    o = A.c, A.a[..., None]
    S.SS = 3
    return o


# ---- the smoke-out: a near layer that swallows the screen at key 4, see-through so the car still reads ----
GROW = {5: 0.2, 6: 0.52, 7: 0.85, 8: 1.0, 9: 0.98, 10: 0.82, 11: 0.6, 12: 0.36}
SEE = {5: 0.8, 6: 0.74, 7: 0.72, 8: 0.72, 9: 0.66, 10: 0.5, 11: 0.4, 12: 0.28}
bg = np.random.default_rng(21)
BIG = []
for gx in range(7):
    for gy in range(4):
        BIG.append(
            (
                gx * 400 - 40 + bg.normal(0, 70),
                gy * 480 + 90 + bg.normal(0, 70),
                bg.uniform(265, 400),
                bg.uniform(0, 6.28),
                bg.uniform(0, 6.28),
                bg.uniform(2.7, 3.6),
            )
        )
bg.shuffle(BIG)
BIG.sort(key=lambda p: p[1] + bg.normal(0, 160))


def engulf(i):
    g = GROW.get(i)
    if g is None:
        return None
    S.SS = 1
    A = S.Art((0, 0, F.W, F.H), 1500 + i)
    S.rng = np.random.default_rng(170 + i)
    yy, xx = np.mgrid[0 : F.H, 0 : F.W]
    th = np.linspace(0, 2 * np.pi, 70)
    for j, (x, y, r, w1, w2, s0) in enumerate(BIG):
        late = i > 8
        reach = np.clip(
            1.35 * g - 0.35 * (x / F.W if not late else 1 - x / F.W), 0, 1
        )  # rolls in from the left, thins out
        if late and (j * 7) % 10 / 10 > g + 0.12:
            continue
        rr = r * (0.3 + 0.7 * reach) * (1.0 + 0.05 * max(i - 8, 0))
        if reach < 0.12:
            continue
        px = x + (i - 8) * (-14 if late else 10)
        py = 1120 + (y - 1120) * min(reach * 1.05, 1) - (18 * (i - 8) if late else 0)
        rad = rr * (1 + 0.04 * np.sin(3 * th + w1) + 0.03 * np.sin(5 * th + w2))
        cc = np.c_[px + rad * np.cos(th), py + rad * np.sin(th)]
        m = A.mask([cc])
        d = np.clip(np.hypot(xx - px - rr * 0.15, yy - py - rr * 0.4) / (1.35 * rr), 0, 1)[..., None]
        A.over((S.SM if j % 3 else np.array([236, 198, 184.0])) * (1 - d) + np.array([253, 207, 184.0]) * d, m)
        k = np.linspace(s0, s0 + 2.7, 60)
        rk = np.interp(k % 6.2832, th, rad) * 0.97
        A.stroke([np.c_[px + rk * np.cos(k), py + rk * np.sin(k)]], 19, (255, 216, 194), taper=True)
        if j % 4 == 0:
            k = np.linspace(s0 + 0.9, s0 + 1.4, 14)
            A.stroke([np.c_[px + rr * 0.62 * np.cos(k), py + rr * 0.62 * np.sin(k)]], 15, (255, 216, 194), taper=True)
    S.SS = 3
    return A.c * SEE[i], A.a[..., None] * SEE[i]


frames = []
for i, q in enumerate(seq):
    if q[0] == "key":
        im = cv2.imread(ORIG + f"frame_{q[1]}.png", cv2.IMREAD_UNCHANGED).astype(np.float32)
        al = im[..., 3:] / 255 if im.shape[2] == 4 else np.ones(im.shape[:2] + (1,), np.float32)
        c = im[..., :3] * al
    else:
        c, al = smoke(i)
        fd = 1 - 0.8 * min(max(GROW.get(i, 0) - 0.2, 0) * 1.4, 1)
        c = c * fd
        al = al * fd
        if q[0] == "smoke":
            cv2.imwrite(
                f"{OUT}/{names[i]}.png",
                np.clip(np.dstack([c / np.maximum(al, 1e-3), al * 255]), 0, 255).astype(np.uint8),
            )
            frames.append(np.clip(c + 255 * (1 - al), 0, 255).astype(np.uint8))
            continue
        (pre, a), (x0, y0, x1, y1) = cars[i]
        X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x1, F.W), min(y1, F.H)
        sl = (slice(Y0, Y1), slice(X0, X1))
        p = pre[Y0 - y0 : Y1 - y0, X0 - x0 : X1 - x0]
        a = a[Y0 - y0 : Y1 - y0, X0 - x0 : X1 - x0]
        c[sl] = c[sl] * (1 - a) + p
        al[sl] = al[sl] * (1 - a) + a
        E = engulf(i)
        if E:
            cm = np.zeros((F.H, F.W), np.float32)
            cm[sl] = a[..., 0]
            cm = np.clip(
                cv2.GaussianBlur(cv2.resize(cm, None, fx=0.125, fy=0.125, interpolation=cv2.INTER_AREA), (0, 0), 6) * 2,
                0,
                1,
            )
            cm = 1 - 0.36 * cv2.resize(cm, (F.W, F.H))[..., None]  # thinner right in front of the car
            E = (E[0] * cm, E[1] * cm)
            c = c * (1 - E[1]) + E[0]
            al = al * (1 - E[1]) + E[1]
        co = np.zeros((F.H, F.W, 4), np.uint8)
        co[sl] = np.clip(np.dstack([p / np.maximum(a, 1e-3), a * 255]), 0, 255)
        cv2.imwrite(f"{OUT}/{names[i]}_car_only.png", co)
    cv2.imwrite(
        f"{OUT}/{names[i]}.png", np.clip(np.dstack([c / np.maximum(al, 1e-3), al * 255]), 0, 255).astype(np.uint8)
    )
    frames.append(np.clip(c + 255 * (1 - al), 0, 255).astype(np.uint8))
th = [
    cv2.copyMakeBorder(
        cv2.putText(
            cv2.resize(f, (656, 456), interpolation=cv2.INTER_AREA),
            n[:2] + " " + " ".join(n.split("_")[1:]),
            (8, 22),
            0,
            0.55,
            (60, 60, 60),
            1,
            cv2.LINE_AA,
        ),
        1,
        1,
        1,
        1,
        0,
        value=(205, 205, 205),
    )
    for f, n in zip(frames, names)
]
th += [np.full_like(th[0], 255)] * (-len(th) % 3)
cv2.imwrite("styled_sheet.png", np.vstack([np.hstack(th[i : i + 3]) for i in range(0, len(th), 3)]))
