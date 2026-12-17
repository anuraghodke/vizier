"""Rev-up built by bending Anura's own frame 1 and 2 drawings, then the styled whip loop.
Edit REV to retime. Each row: lean, bounce, tail, slide, (unused), fire, smoke, frames held (24 fps)."""

import numpy as np, cv2, os, glob, closeup as C
from PIL import Image

ORIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fixtures", "car_shot", "input", "")
STRETCH = 0.42  # 1 = the first, wilder version; 0 = body stays rigid
REV = [  # lean<0 = left. px at the car's drawn size
    (0, 0, 0, 0, 0, 0, 0, 8),  # engine off
    (0, -2, 0, 0, 0, 0, 0, 2),
    (1, 1, 0, 0, 0, 0, 0, 2),
    (-1, -2, 0, 0, 0, 0, 0, 2),
    (1, 1, 0, 0, 0, 0, 0, 2),  # catches, idles
    (-9, -2, -2, 0, 0.15, 0, 0, 2),
    (5, 1, 2, 0, 0.25, 0, 0, 2),
    (13, -1, 4, 0, 0.3, 0, 0, 2),
    (-4, 1, -2, 0, 0.3, 0, 0, 2),
    (-7, -1, -2, 0, 0.2, 0, 0, 2),
    (2, 0, 1, 0, 0.12, 0, 0, 2),  # first blip
    (0, -1, 0, 0, 0.1, 0, 0, 2),
    (0, 1, 0, 0, 0.1, 0, 0, 2),  # breath
    (-14, -3, -5, 0, 0.4, 0, 0, 2),
    (4, 0, 4, 0, 0.5, 0, 0, 1),
    (20, -3, 9, 0, 0.6, 0, 0, 2),
    (2, 0, 0, 0, 0.7, 0, 0, 1),
    (-20, -3, -10, 0, 0.75, 0, 0, 2),
    (0, 0, 0, 0, 0.8, 0, 0, 1),
    (21, -3, 12, 0, 0.9, 0, 0, 2),
    (0, 0, 0, 0, 0.95, 0, 0, 1),
    (-18, -3, -12, 0, 1, 0, 0, 2),
    (-2, 0, 0, 0, 1, 0, 0, 1),  # big rev, hard rocking
    (7, 2, 9, 1, 1, 0.55, 0.45, 2),
    (-6, 3, -8, -1, 1, 1.15, 0.75, 2),
    (6, 2, 10, 2, 1, 0.85, 1, 2),
    (-5, 3, -7, 2, 1, 1.35, 1.25, 2),
    (9, 4, 8, 9, 1, 1.0, 1.5, 2),
    (13, 5, 9, 15, 1, 1.5, 1.75, 3),
]  # burnout, tail wags, then coils back
X0, Y0, X1, Y1 = 840, 740, 1440, 1060
U = 3


def rgba(p):
    im = cv2.imread(p, cv2.IMREAD_UNCHANGED).astype(np.float32)
    a = im[..., 3:] / 255
    return im[..., :3] * a, a


def over(c, a, c2, a2):
    return c * (1 - a2) + c2, a * (1 - a2) + a2


def build():
    c1, a1 = rgba(ORIG + "frame_1.png")
    c2, a2 = rgba(ORIG + "frame_2.png")
    sl = (slice(Y0, Y1), slice(X0, X1))
    c1r, a1r, c2r, a2r = c1[sl], a1[sl], c2[sl], a2[sl]
    d = np.abs(c2r - c1r).max(2) + 255 * np.abs(a2r - a1r)[..., 0] > 14
    d = cv2.dilate(d.astype(np.uint8), np.ones((3, 3))) > 0
    yy, xx = np.mgrid[Y0:Y1, X0:X1].astype(np.float32)
    u2 = c2r / np.maximum(a2r, 1e-3)
    B_, G_, R_ = u2[..., 0], u2[..., 1], u2[..., 2]
    grow = lambda m: cv2.dilate(m.astype(np.uint8), np.ones((2, 2))) > 0
    fire = (d & grow((R_ > G_ + 35) & (B_ < 170) & (a2r[..., 0] > 0.1) & (yy < 890)))[..., None]
    smk = (d & grow((B_ > R_ + 30) & (B_ > 190) & (a2r[..., 0] > 0.05) & (yy > 882)))[..., None]
    FI = np.dstack([c2r * fire, a2r * fire])
    SK = np.dstack([c2r * smk, a2r * smk])
    # lift the wheels onto their own layer and patch the body behind them, so the body can swing freely
    PT = [(1076, 952, 19.5, 38.5), (1198, 947, 14.5, 27.5)]
    wh = np.zeros(yy.shape, np.float32)
    for x, y, rx, ry in PT:
        wh = np.maximum(wh, np.clip((1 - np.hypot((xx - x) / rx, (yy - y) / ry)) * 10 + 0.5, 0, 1))
    wh *= 1 - ((xx < 1187) & (xx > 1150) & (yy < 962))
    hole = cv2.dilate((wh > 0.02).astype(np.uint8), np.ones((3, 3)))
    flat = np.clip(c1r + 255 * (1 - a1r), 0, 255).astype(np.uint8)
    src = hole | (yy > np.where(xx < 1130, 976, 964)).astype(np.uint8)
    r_ = np.random.default_rng(5)
    H_, W_ = yy.shape
    nz = (
        cv2.resize(
            r_.random((int(H_ / 1.4), int(W_ / 1.4))).astype(np.float32), (W_, H_), interpolation=cv2.INTER_CUBIC
        )[..., None]
        - 0.5
    )
    body_ = np.median(flat[905 - Y0 : 955 - Y0, 1213 - X0 : 1228 - X0].reshape(-1, 3), 0)
    pat = np.where(
        (xx < 1130)[..., None], np.array([34, 122, 64.0]) + nz * 26, body_ + nz * np.array([46, 40, 44.0])
    ).astype(np.float32)
    ho = hole[..., None] > 0
    inside = (yy < np.where(xx < 1130, 978, 966))[..., None]
    bc = np.where(ho, np.where(inside, pat, 0), c1r)
    ba = np.where(ho, np.where(inside, 1.0, 0.0), a1r)
    BO = np.dstack([bc, ba])
    WL = np.dstack([c1r * wh[..., None], a1r * wh[..., None]])
    big = lambda i: cv2.resize(i.astype(np.float32), None, fx=U, fy=U, interpolation=cv2.INTER_CUBIC)
    B3, F3, S3, W3 = big(BO), big(FI), big(SK), big(WL)
    h_, w_ = B3.shape[:2]
    gy, gx = np.mgrid[0:h_, 0:w_].astype(np.float32)
    gx = (gx + 0.5) / U - 0.5 + X0
    gy = (gy + 0.5) / U - 0.5 + Y0

    def rm(I, sx, sy):
        return cv2.remap(
            I,
            np.float32((sx - X0 + 0.5) * U - 0.5),
            np.float32((sy - Y0 + 0.5) * U - 0.5),
            cv2.INTER_CUBIC,
            borderValue=0,
        )

    def disp(x, y, L, b, T):
        h = np.clip((988 - y) / 150, 0, 1.15)
        k = np.clip(h * 3.5, 0, 1)
        dx = L * h**0.8 + T * np.clip((x - 1030) / 200, 0, 1.2) * (0.35 + 0.65 * k)
        dy = L * 0.33 * np.clip((x - 1072) / 165, -1.1, 1.1) * k + b * k
        return dx, dy

    out = []
    for i, (L, b, T, sd, sp, fi, sm, ex) in enumerate(REV):
        L, T, b = L * STRETCH, T * STRETCH, b * (0.4 + 0.6 * STRETCH)
        qx = gx - sd
        dx, dy = disp(qx, gy, L, b, T)
        dx, dy = disp(qx - dx, gy - dy, L, b, T)
        body = rm(B3, qx - dx, gy - dy)
        lay = []
        if sm:
            g = sm * np.random.default_rng(i).uniform(0.94, 1.06)
            lay.append(rm(S3, 1196 + (gx - 1196 - sd) / g, 988 + (gy - 988) / (g * (1.12 if i % 2 else 0.95))))
        lay.append(body)
        lay.append(rm(W3, qx - np.where(gx > 1135, T * 0.3, 0) - L * 0.03, gy))
        if fi:
            lay.append(
                rm(F3, qx - dx - (0.25 if i % 2 else -0.1) * (876 - gy) * (gy < 876), 876 + (gy - dy - 876) / fi)
            )
        c = np.zeros((h_, w_, 3), np.float32)
        a = np.zeros((h_, w_, 1), np.float32)
        for l in lay:
            A = np.clip(l[..., 3:], 0, 1)
            c, a = over(c, a, np.clip(l[..., :3], 0, 255 * A), A)
        c = cv2.resize(c, (X1 - X0, Y1 - Y0), interpolation=cv2.INTER_AREA)
        a = cv2.resize(a, (X1 - X0, Y1 - Y0), interpolation=cv2.INTER_AREA)[..., None]
        fc = np.zeros(c1.shape, np.float32)
        fa = np.zeros(a1.shape, np.float32)
        fc[sl] = c
        fa[sl] = a
        if sp == 0 and i == 0:
            fc, fa = c1.copy(), a1.copy()
        out.append((fc, fa, ex))
    return out


if __name__ == "__main__":
    OUT = "final_frames"
    os.makedirs(OUT, exist_ok=True)
    [os.remove(f) for f in glob.glob(OUT + "/*")]
    rev = build()
    fr = []
    rows = ["file,hold_on_ones,hold_on_twos"]
    n = 0

    def put(c, a, name, e1, e2):
        global n
        n += 1
        f = f"{n:02d}_{name}.png"
        cv2.imwrite(f"{OUT}/{f}", np.clip(np.dstack([c / np.maximum(a, 1e-3), a * 255]), 0, 255).astype(np.uint8))
        rows.append(f"{f},{e1},{e2}")
        fr.append((np.clip(c + 255 * (1 - a), 0, 255).astype(np.uint8), e1, e2))

    for i, (c, a, e) in enumerate(rev):
        put(c, a, "rev" if REV[i][5] == 0 else "burnout", e, e)
    W = [f for f in sorted(glob.glob("styled_frames/*.png")) if "car_only" not in f][2:]
    assert len(W) == len(C.ONES)
    for f, e, e2 in zip(W, C.ONES, C.TWOS):
        c, a = rgba(f)
        put(c, a, os.path.basename(f)[3:-4], e, e2)
    open(OUT + "/timing.csv", "w").write("\n".join(rows) + "\n")
    I = [
        Image.fromarray(cv2.resize(x[0], (1180, 820), interpolation=cv2.INTER_AREA)[..., ::-1]).quantize(
            255, method=Image.Quantize.MEDIANCUT
        )
        for x in fr
    ]
    for nme, k in (("final_on_ones", 1), ("final_on_twos", 2)):
        d = [x[k] for x in fr]
        cu = np.round(np.cumsum([0] + d) * 100 / 24).astype(int)
        I[0].save(nme + ".gif", save_all=True, append_images=I[1:], duration=[int(x) * 10 for x in np.diff(cu)], loop=0)
        print(nme, sum(d) / 24, "s; rev", sum(x[2] for x in rev) / 24)
    # zoomed rev preview + contact sheet
    Zm = [cv2.resize(x[0][780:1040, 850:1370], (1040, 520), interpolation=cv2.INTER_CUBIC) for x in fr[: len(rev)]]
    cu = np.round(np.cumsum([0] + [x[2] for x in rev]) * 100 / 24).astype(int)
    J = [Image.fromarray(z[..., ::-1]).quantize(255) for z in Zm]
    J[0].save(
        "rev_closeup.gif", save_all=True, append_images=J[1:], duration=[int(x) * 10 for x in np.diff(cu)], loop=0
    )
    th = [
        cv2.copyMakeBorder(
            cv2.putText(
                cv2.resize(z, (400, 200), interpolation=cv2.INTER_AREA), str(i + 1), (6, 18), 0, 0.5, (0, 0, 200), 1
            ),
            1,
            1,
            1,
            1,
            0,
            value=(205,) * 3,
        )
        for i, z in enumerate(Zm)
    ]
    th += [np.full_like(th[0], 255)] * (-len(th) % 5)
    cv2.imwrite("rev_sheet.png", np.vstack([np.hstack(th[i : i + 5]) for i in range(0, len(th), 5)]))
