import numpy as np, cv2, os, fit_car as F, zipfile
from crop import load, B
from car_rig_test import path
from render_rig import car, stamp

P, r, ps, cs, _ = F.solve([1, 3, 4, 5], True)
cam = cs[1]
PP, rr, pp, cc, _ = F.solve([1, 3], True)


def lw(p):
    return 4 * 28 / p[1]


# overlay check
rows = []
for k in (1, 3, 4, 5):
    Pk, rk, pk, ck = (P, r, ps[k], cam)
    im = load(k).copy()
    gd = stamp(np.full_like(im, 255), *car(Pk, rk, pk, ck, lw(ps[k])))
    x0, y0, x1, y1 = B[k]
    x0, x1 = max(0, x0 - 15), min(F.W, x1 + 15)
    y0 -= 15
    y1 += 15
    q, o, _l = F.obs3d(k, Pk, rk)
    uv = F.proj(F.place(q, pk), ck)
    s = 560 / (x1 - x0)
    c = cv2.resize(im[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    d = cv2.resize(gd[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    c0 = (c * 0.55 + 115).astype(np.uint8)
    for a, b in zip(o, uv):
        a = ((a - [x0, y0]) * s).astype(int)
        b = ((b - [x0, y0]) * s).astype(int)
        cv2.line(c0, tuple(a), tuple(b), (0, 0, 220), 2, cv2.LINE_AA)
        cv2.circle(c0, tuple(a), 5, (220, 90, 20), -1, cv2.LINE_AA)
        cv2.circle(c0, tuple(b), 5, (0, 0, 220), 2, cv2.LINE_AA)
    h = 360
    pad = lambda i: cv2.copyMakeBorder(
        i[:h], 0, max(0, h - i.shape[0]), 0, 10, cv2.BORDER_CONSTANT, value=(255, 255, 255)
    )
    rows.append(np.hstack([pad(c), pad(c0), pad(d)]))
cv2.imwrite("rig_check.png", np.vstack(rows))
# motion
seg = [(1, 3, 7), (3, 4, 7), (4, 5, 9)]
fr = []
n = 0
os.makedirs("guides_even_spacing", exist_ok=True)
for a, b, m in seg:
    use = (P, r, ps, cam)
    for i in range(m + 1):
        t = i / (m + 1)
        fr.append((a, b, t, use[0], use[1], path(use[2][a], use[2][b], t) if i else use[2][a], use[3]))
fr.append((5, 5, 0, P, r, ps[5], cam))
small = []
for j, (a, b, t, Pk, rk, p, c) in enumerate(fr):
    o, bx = car(Pk, rk, p, c, lw(p))
    im = stamp(np.full((F.H, F.W, 3), 255, np.uint8), o, bx)
    if t > 0:
        al = stamp(
            np.zeros((F.H, F.W, 3), np.float32),
            (np.repeat(o[1][..., None] if o[1].ndim == 2 else o[1], 3, 2), o[1]),
            bx,
        )[..., 0]
        k = np.maximum(al, 1e-4)[..., None]
        rgb = np.clip((im - 255 * (1 - al[..., None])) / k, 0, 255)
        cv2.imwrite(
            f"guides_even_spacing/guide_{a}to{b}_{int(round(t*100)):02d}.png",
            np.dstack([rgb, al * 255]).astype(np.uint8),
        )
    sm = cv2.resize(im[650:1250], (1180, 300), interpolation=cv2.INTER_AREA)
    cv2.putText(
        sm,
        ("key %d" % a) if t == 0 else f"{a} to {b}  t={t:.2f}",
        (12, 26),
        0,
        0.65,
        (30, 30, 200) if t == 0 else (120, 120, 120),
        1,
        cv2.LINE_AA,
    )
    small.append(sm)
    print(a, b, round(t, 2), np.round([p[0], p[1], np.degrees(p[2]) % 360], 1))
from PIL import Image

I = [Image.fromarray(s[..., ::-1]) for s in small]
I[0].save(
    "rig_motion.gif", save_all=True, append_images=I[1:], duration=[500 if f[2] == 0 else 110 for f in fr], loop=0
)
L = [small[i] for i in range(len(small))]
cv2.imwrite(
    "sheet.png",
    np.vstack(
        [
            np.hstack(
                [
                    cv2.copyMakeBorder(
                        cv2.resize(x, (590, 150), interpolation=cv2.INTER_AREA), 1, 1, 1, 1, 0, value=(200, 200, 200)
                    )
                    for x in (L + [np.full_like(L[0], 255)] * 3)[i : i + 3]
                ]
            )
            for i in range(0, len(L), 3)
        ]
    ),
)
