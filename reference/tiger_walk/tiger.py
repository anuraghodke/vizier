"""Tiger walking at a floor-level camera that travels with it. phase 0..6 = one full cycle; 0,1,2 = drawings A,B,C; 3,4,5 = the other paw."""

import os
import cv2, numpy as np
from scipy.interpolate import PchipInterpolator
from vizier.kit.brush import ChiselCanvas, curve

LAYERS = os.environ.get("TIGER_LAYERS", "layers")  # folder written by `vizier-kit layers`; animate.py sets it
W, H, SS = 2360, 1640, 2
F, YH, HC, CX = 520.0, 1594.0, 0.03, 1252.0  # camera from fit_camera.py: size = F/depth, floor at YH + HC*size
OR, OY, OD = (253, 154, 68), (250, 168, 66), (236, 140, 62)  # oranges (RGB)
FO, FP, FD = (250, 174, 98), (240, 180, 122), (228, 132, 62)  # fill: light orange, peach, shaded orange
PE, PL, WH_ = (242, 198, 154), (236, 206, 178), (250, 234, 222)  # peaches, off-white
NAVY = (0, 2, 134)
# ---- one paw over the cycle (the other is 3 phases later)
DEPTH = {0: 1.00, 1: 0.88, 2: 1.23, 3: 1.62, 4: 2.02, 5: 2.20}  # planted 1..4 slides back, then swings through
LIFT = {0: 0.19, 1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0, 5: 0.70}
XOFF = {0: 150, 1: 148, 2: 166, 3: 176, 4: 172, 5: 160}  # px from the midline


def cyc(t, p):
    k = np.array([t[i % 6] for i in range(-6, 13)], float)
    return float(PchipInterpolator(np.arange(-6, 13), k)(p % 6))


def wave(p, peak, per):
    return np.cos(2 * np.pi * (p - peak) / per)


path = curve


class Canvas(ChiselCanvas):
    """The kit's chisel brush, limited to the part of the frame the tiger uses. Background navy is painted exactly."""

    def __init__(self):
        super().__init__(W, H, box=(640, 160, 1860, 1640), supersample=SS)

    def stroke(self, points, width, color, seed, **k):
        super().stroke(points, width, color, seed, solid=tuple(color) == NAVY, **k)


# ---- head: drawing A's own pixels on a rounded form
HC0 = np.array([1256.0, 606.0])
HPOLY = [
    (940, 370),
    (1560, 370),
    (1560, 690),
    (1452, 770),
    (1420, 797),
    (1383, 797),
    (1352, 812),
    (1290, 822),
    (1180, 822),
    (1120, 790),
    (1082, 765),
    (1030, 772),
    (990, 772),
    (960, 640),
]


def load_head(layer, poly):
    a = cv2.cvtColor(cv2.imread(f"{LAYERS}/{layer}.png", -1), cv2.COLOR_BGRA2RGBA).astype(np.float32)
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.array(poly, np.int32)], 255, cv2.LINE_AA)
    a[..., 3] *= m / 255.0
    n, lab, st, _ = cv2.connectedComponentsWithStats((a[..., 3] > 8).astype(np.uint8))
    a[..., 3] *= np.isin(lab, [i for i in range(1, n) if st[i, 4] > 120])  # drop dust
    a[..., :3] *= a[..., 3:] / 255
    return a


HEAD = load_head(2, HPOLY)
# the roar: drawing B's own head, open mouth. jaw 1 = as drawn, less = closing, more = wider
ROAR = load_head(
    3,
    [
        (940, 370),
        (1560, 370),
        (1560, 690),
        (1455, 700),
        (1440, 775),
        (1428, 815),
        (1372, 824),
        (1335, 818),
        (1300, 840),
        (1230, 840),
        (1204, 806),
        (1130, 788),
        (1085, 772),
        (1062, 752),
        (1028, 772),
        (960, 700),
    ],
)


def thicken(a):
    """Give the roar's pale paint the same thickness as the calm face's (measured alpha percentiles, matched), so the navy stops tinting it."""
    al = a[..., 3]
    c = a[..., :3] * 255 / np.maximum(al, 1)[..., None]
    yy, xx = np.mgrid[0:H, 0:W]
    pale = np.clip((c[..., 2] - 112) / 30, 0, 1) * np.clip((c[..., 0] - 135) / 30, 0, 1)
    face = np.interp(al, [0, 30, 120, 156, 192, 221, 239, 255], [0, 55, 172, 212, 238, 248, 252, 255])
    side = np.interp(al, [0, 30, 186, 213, 232, 245, 255], [0, 50, 230, 246, 252, 254, 255])
    k = np.clip((xx - 1365) / 30, 0, 1) * np.clip((yy - 525) / 20, 0, 1)
    n = al + pale * (face * (1 - k) + side * k - al)
    out = np.concatenate([c * n[..., None] / 255, n[..., None]], -1).astype(np.float32)
    out[al < 1] = 0
    return out


ROAR = thicken(ROAR)
ROUT = [
    (1020, 395),
    (1100, 418),
    (1240, 395),
    (1400, 425),
    (1500, 445),
    (1480, 540),
    (1494, 672),
    (1440, 690),
    (1425, 808),
    (1335, 815),
    (1300, 836),
    (1230, 836),
    (1130, 785),
    (1030, 768),
    (1035, 650),
    (985, 620),
    (1035, 520),
]
JY = np.arange(0, 1640, 1.0)
jaw_y = lambda y, o: y + (o - 1) * 110 * np.clip((y - 645) / 90, 0, 1)
HOUT = [
    (1012, 395),
    (1100, 425),
    (1260, 405),
    (1400, 425),
    (1500, 445),
    (1455, 535),
    (1500, 650),
    (1445, 780),
    (1340, 808),
    (1250, 815),
    (1130, 785),
    (1015, 765),
    (1025, 650),
    (985, 622),
    (1035, 520),
]  # what the head hides


def warp_y(im, inv, wx):  # move rows: inv(y) gives the source row, wx how much it applies per column
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    return cv2.remap(im, xx, (yy + wx(xx) * (inv(yy) - yy)).astype(np.float32), cv2.INTER_CUBIC, borderValue=0).clip(
        0, 255
    )


def pmask(poly, blur=1.0):
    m = np.zeros((H, W), np.uint8)
    cv2.fillPoly(m, [np.array(poly, np.int32)], 255, cv2.LINE_AA)
    return cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), blur)[..., None]


_wx = lambda lo, hi: (lambda x: np.clip((x - lo) / 45, 0, 1) * np.clip((hi - x) / 45, 0, 1))


def parting(nose=20, drop=20):
    """calm head, lips just parting: the muzzle lifts, the chin drops, fang tips show between"""
    cut = 722
    up = warp_y(
        HEAD,
        lambda y: np.interp(y, [0, 520, 590 - nose, cut - nose, cut + 60, 1640], [0, 520, 590, cut, cut + 60, 1640]),
        _wx(1130, 1400),
    )
    lo = warp_y(
        HEAD,
        lambda y: np.interp(y, [0, cut, cut + drop, 812 + drop, 1640], [0, cut - 4, cut + 2, 812, 1640 - drop]),
        _wx(1105, 1400),
    )
    gap = [
        (1184, cut - 9),
        (1204, cut - nose + 1),
        (1250, cut - nose + 6),
        (1300, cut - nose + 3),
        (1344, cut - nose - 2),
        (1366, cut - 6),
        (1352, cut + drop - 6),
        (1326, cut + drop + 9),
        (1272, cut + drop + 15),
        (1222, cut + drop + 10),
        (1198, cut + drop - 5),
    ]
    below = pmask([(1085, cut), (1178, cut - 4), (1372, cut - 4), (1440, cut), (1440, 900), (1085, 900)])
    o = up * (1 - below) + lo * below
    o *= 1 - pmask(gap, 0.6)
    for x0, x1, y0, y1, X, Y, hh in (
        (1203, 1243, 642, 684, 1208, cut - nose - 4, 27),
        (1291, 1334, 640, 692, 1300, cut - nose - 4, 29),
        (1204, 1238, 720, 762, 1212, cut + drop - 8, 20),
        (1296, 1330, 722, 766, 1296, cut + drop - 8, 22),
    ):  # fang tips, from the roar drawing
        f = cv2.resize(ROAR[y0:y1, x0:x1], (x1 - x0 - 5, hh), interpolation=cv2.INTER_AREA)
        h, w = f.shape[:2]
        r = o[Y : Y + h, X : X + w]
        o[Y : Y + h, X : X + w] = f + r * (1 - f[..., 3:] / 255)
    return o, [(x, y + (drop if 1160 < x < 1360 and y > 780 else 0)) for x, y in HOUT]


def half(jaw=0.72):
    """calm ears, forehead and cheeks around the roar's muzzle"""
    b = warp_y(ROAR, lambda y: np.interp(y, jaw_y(JY, jaw), JY), _wx(1060, 1430))
    d = jaw_y(838.0, jaw) - 838
    m = pmask(
        [
            (1152, 553),
            (1384, 553),
            (1392, 690),
            (1384, 760 + d / 2),
            (1362, 812 + d),
            (1300, 842 + d),
            (1230, 842 + d),
            (1200, 812 + d),
            (1130, 794 + d),
            (1100, 770 + d / 2),
            (1104, 712 + d / 2),
            (1146, 690),
        ],
        0.7,
    )
    return HEAD * (1 - m) + b * m, [(x, y if not 1180 < x < 1360 or y < 600 else y + 28 + d) for x, y in HOUT]


FACES = {}
FILLED = False  # set once facefill has painted under the faces


def head(cv, pos, size, yaw, pitch, roll, jaw=None, face=None):
    if face and face not in FACES:
        FACES[face] = dict(parting=parting, half=half)[face]()
    g = (
        np.stack(
            np.meshgrid(np.arange(cv.c.shape[1]) / SS + cv.x0 + 0.25, np.arange(cv.c.shape[0]) / SS + cv.y0 + 0.25), -1
        ).astype(np.float32)
        - pos
    )
    c, s_ = np.cos(-roll), np.sin(-roll)
    q = np.stack([g[..., 0] * c - g[..., 1] * s_, g[..., 0] * s_ + g[..., 1] * c], -1) / size
    r2 = np.clip(1 - (q[..., 0] / 265) ** 2 - (q[..., 1] / 230) ** 2, 0, 1)
    z = 215 * r2**0.75  # bulge: muzzle nearest
    src = q - np.stack([z * np.sin(yaw), z * np.sin(pitch)], -1) + HC0
    h = np.array(FACES[face][1] if face else HOUT if jaw is None else ROUT, float)
    if jaw is not None:  # only the jaw slides; cheeks and ears stay
        wx = np.clip((src[..., 0] - 1070) / 60, 0, 1) * np.clip((1425 - src[..., 0]) / 60, 0, 1)
        y = src[..., 1]
        src = np.stack([src[..., 0], y + wx * (np.interp(y, jaw_y(JY, jaw), JY) - y)], -1)
        h[:, 1] = [jaw_y(y, jaw) if 1180 < x < 1360 else y for x, y in h]
    h = h - HC0
    h = h @ np.array([[np.cos(roll), np.sin(roll)], [-np.sin(roll), np.cos(roll)]]) * size + pos
    cv.cut(h, False)
    cv.over(
        cv2.remap(
            FACES[face][0] if face else HEAD if jaw is None else ROAR,
            src[..., 0].astype(np.float32) - 0.5 + 0.5,
            src[..., 1].astype(np.float32),
            cv2.INTER_CUBIC,
            borderValue=0,
        ).clip(0, 255)
    )


# ---- frame
STRIPES = False  # navy stripes on the body, like the face's
SURGE = 0.06  # depth: how much bigger/smaller the body gets as it steps in and the camera backs off
_sk = {
    0: -0.2,
    0.5: 0.6,
    1: 1.0,
    1.5: 0.65,
    2: -0.15,
    2.5: -0.8,
}  # quick push in as the paw reaches and lands, slower fall back; twice per cycle


def surge(p):
    k = sorted(_sk)
    x = np.array([a + 3 * n for n in (-2, -1, 0, 1, 2) for a in k])
    return float(PchipInterpolator(x, [_sk[a] for _ in range(5) for a in k])(p % 3))


SWAY, ROLL, HEADLAG = 32.0, 4.6, 0.35  # weight shift: px the shoulders travel, head tilt, phases the head trails
PUMP, BULGE = 42.0, 18.0  # px the loaded shoulder rises (the other sinks), px it pushes outward


def frame(p, seed=0, act=None):
    act = dict(dict(x=0, y=0, size=1.0, pitch=0, roll=0, jaw=None, face=None, chest=0), **(act or {}))
    cv = Canvas()
    sd = [seed * 1000]
    g_ = surge(p)
    zb = 1 + SURGE * g_
    zh = 1 + SURGE * 1.15 * (0.8 * g_ + 0.2 * surge(p - 0.25))
    wf = [zb]
    PV = np.array([CX, 1250.0])

    def S(P, w, col, again=True, **k):
        w = w * wf[0]
        sd[0] += 1
        cv.stroke(P, w, col, sd[0], **k)
        if (
            again and w > 44 and "tilt" not in k
        ):  # a second, narrower pass over part of the stroke, like the layered paint in the drawings
            r = np.random.default_rng(sd[0] - seed * 1000 + 7)
            c, _ = path(P, 60)
            a = int(r.uniform(0, 22))
            b = int(r.uniform(38, 60))
            off = r.choice([-1, 1]) * r.uniform(0.08, 0.2) * w
            k2 = dict(k)
            k2.pop("taper", None)
            k2["dry"] = k.get("dry", 0.24) + 0.2
            o2 = [OR, OY, OD] if col in (OR, OY, OD) else [PE, PL]
            cv.stroke(c[a:b:7] + [off, 0], w * r.uniform(0.5, 0.72), o2[r.integers(len(o2))], sd[0] + 500, **k2)

    fl = [seed * 1000 + 60000]

    def B(P, w, col, **k):
        fl[0] += 1
        cv.stroke(
            P, w * wf[0], col, fl[0], **dict(dict(dry=0.15), **k)
        )  # body fill: one flat pass, under the line strokes

    L = {
        s: dict(d=cyc(DEPTH, p + o), l=cyc(LIFT, p + o), x=cyc(XOFF, p + o) * s) for s, o in ((-1, 0), (1, 3))
    }  # -1 = screen-left leg
    # weight: body sinks when a paw lands (1,4), rises as the paws pass; shifts over the planted paw
    up = -13 * wave(p, 1.15, 3)
    lean = wave(p, 2.25, 6)
    sway = -SWAY * lean  # lean 1 = all weight on the screen-left paw
    fwd = {s: (1.6 - L[s]["d"]) / 0.7 for s in L}  # fwd: this shoulder is reaching at us
    bx, by = CX + sway, -up + act["chest"]

    def T(x, y):  # chest point (px about the midline, drawn height) on the rolling shoulders
        s = np.sign(x)
        k = min(abs(x) / 230, 1.1)
        f = fwd[s] if s else 0
        z = 1 + 0.055 * f * k
        drop = 16 * f * k * np.clip((y - 830) / 250, 0, 1)
        X_, Y_ = x * z, y + drop
        sh = np.interp(y, [780, 870, 970, 1090, 1220], [0.62, 1, 0.92, 0.32, 0.0])
        pu = np.interp(y, [780, 850, 960, 1080, 1200], [0.45, 1, 1, 0.4, 0.0])
        sd_ = np.clip(x / 175, -1, 1)
        X_ += sway * sh - abs(sd_) * lean * BULGE * pu
        Y_ += PUMP * lean * sd_ * pu  # all of it lives in the shoulders; the chest floor stays over the paws
        return PV + zb * (np.array([CX + X_, by + Y_]) - PV)

    TT = lambda P: [T(*q) for q in P]
    # -- chest fur, both sides, hanging in tufts
    cv.cut(
        TT(
            [
                (-150, 790),
                (150, 790),
                (205, 960),
                (262, 1130),
                (200, 1260),
                (0, 1290),
                (-200, 1260),
                (-262, 1130),
                (-205, 960),
            ]
        )
    )
    # fill under the chest strokes: peach down the middle, light orange toward the flanks, slivers left open
    CH, CS = (236, 164, 104), (228, 146, 82)
    for P, w, c in [
        ([(-96, 792), (-106, 880), (-100, 985)], 80, CH),
        ([(92, 792), (100, 880), (94, 980)], 80, CH),
        ([(-28, 930), (-32, 1010), (-14, 1085)], 76, CS),
        ([(40, 935), (36, 1010), (26, 1080)], 72, CH),
        ([(-150, 850), (-178, 960), (-200, 1060)], 84, FO),
        ([(156, 840), (182, 955), (200, 1060)], 84, FO),
        ([(-126, 990), (-138, 1090), (-152, 1190)], 86, CH),
        ([(116, 1000), (124, 1090), (134, 1185)], 82, CH),
        ([(-196, 1040), (-216, 1130), (-226, 1235)], 78, FO),
        ([(200, 1040), (214, 1130), (222, 1230)], 78, FO),
        ([(-74, 1085), (-66, 1150), (-56, 1235)], 80, CS),
        ([(64, 1105), (66, 1160), (64, 1235)], 78, CS),
        ([(0, 1120), (2, 1165), (4, 1245)], 66, FD),
    ]:
        B(TT(P), w, c)
    # inner peach first, orange hanks over it; each side drawn differently, as in drawings A and C
    S(TT([(-128, 800), (-150, 880), (-142, 960)]), 64, PE, dry=0.4)
    S(TT([(-160, 955), (-172, 1030), (-150, 1110)]), 60, PL, dry=0.45)
    S(TT([(-176, 1080), (-180, 1150), (-205, 1230)]), 56, PE, dry=0.4)
    S(TT([(112, 800), (136, 880), (122, 968)]), 66, PL, dry=0.45)
    S(TT([(120, 930), (158, 985), (172, 1040)]), 52, PE, dry=0.45)
    S(TT([(176, 1060), (158, 1130), (168, 1200)]), 60, PE, dry=0.35)
    S(TT([(-174, 775), (-200, 868), (-232, 962)]), 70, OY, taper=[0.9, 1.12])
    S(TT([(-196, 925), (-232, 1045), (-268, 1150)]), 74, OR, taper=[0.85, 1.15])
    S(TT([(-232, 1105), (-250, 1180), (-262, 1272)]), 66, OY, taper=[0.95, 1.1])
    S(TT([(172, 772), (190, 885), (226, 985)]), 66, OR, taper=[0.95, 1.1])
    S(TT([(202, 950), (226, 1030), (250, 1105)]), 62, OD, taper=[0.9, 1.1])
    S(TT([(222, 1070), (246, 1160), (264, 1250)]), 88, OR, taper=[0.75, 1.15])
    S(TT([(-70, 826), (-58, 892), (-24, 955)]), 70, PE, dry=0.3)
    S(TT([(64, 826), (46, 892), (14, 950)]), 72, PE, dry=0.3)
    S(TT([(2, 830), (-4, 948)]), 66, PL, dry=0.35)
    S(TT([(-112, 978), (-62, 1058), (8, 1128)]), 72, PE, dry=0.18)
    S(TT([(80, 968), (72, 1050), (40, 1140)]), 66, PL, dry=0.25)
    S(TT([(-30, 1112), (50, 1120), (96, 1160)]), 50, PE, dry=0.3, tilt=0.5)

    def Z(
        a, b, th, side, bow=10, two=True, clip=None
    ):  # stripe from the flank a toward the middle b: a blocky slit with flat ends plus a thinner, shorter second mark, like the navy on the face
        a, b = np.array(a, float), np.array(b, float)
        m = (a + b) / 2 + [0, bow]
        th *= wf[0]
        k = dict(dry=0.06, tilt=3.2 * side, clip=clip)
        fl[0] += 1
        cv.stroke([a, m, b], th / 3.2, NAVY, fl[0], taper=[1.12, 1.05, 0.8, 0.42], **k)
        if two:
            fl[0] += 1
            d = b - a
            cv.stroke(
                [
                    a + d * 0.28 + [0, th * 0.62],
                    a + d * 0.52 + [0, th * 0.62 + bow * 0.7],
                    a + d * 0.80 + [0, th * 0.45 + bow * 0.4],
                ],
                th * 0.5 / 3.2,
                NAVY,
                fl[0],
                taper=[1.0, 1.0, 0.6],
                **k,
            )

    if STRIPES:
        for a, b, t, w2 in [
            ((-236, 868), (-118, 912), 27, 1),
            ((-262, 972), (-104, 1030), 33, 1),
            ((-290, 1082), (-168, 1122), 28, 0),
        ]:
            Z(T(*a), T(*b), t, -1, two=w2)
        for a, b, t, w2 in [
            ((234, 832), (128, 880), 25, 0),
            ((258, 930), (104, 990), 33, 1),
            ((288, 1046), (150, 1096), 30, 1),
        ]:
            Z(T(*a), T(*b), t, 1, two=w2)
    # -- legs, far one first
    for s in sorted(L, key=lambda s: -L[s]["d"]):
        g = L[s]
        wf[0] = 1.0
        sz = F / g["d"] * (1 + 0.3 * SURGE * g_)
        x = CX + g["x"] + 0.55 * sway * min(g["l"] / 0.7, 1)
        yb = YH + HC * sz - g["l"] * sz
        near = np.clip((sz - 345) / 70, 0, 1)
        w = 40 + 0.034 * sz
        U = lambda u, v: np.array([x + s * u * sz, yb - v * sz])  # paw space: u outward, v up
        so, si = T(s * 252, 1150), T(s * (52 - 18 * near), 1165)  # where the leg leaves the chest
        hgt = 0.84 - 0.02 * g["l"]
        capy = yb - hgt * sz
        rd = min(g["l"] * 4, 1)
        cu, cv_ = 0.445 - 0.045 * rd, 0.02 + 0.025 * rd
        lo, li = U(0.462, 0.34), U(-0.462, 0.34)
        ko, ki = U(0.40, 0.62), U(-0.36, 0.62)
        dome = None
        if near > 0.02:  # foreshortened: the paw hides its own leg, a domed top shows
            tw = near
            dome = [
                U(0, -0.02),
                U(cu, cv_),
                lo,
                U(0.40, 0.62),
                U(0.20, hgt),
                U(-0.12, hgt + 0.02),
                U(-0.37, 0.62),
                li,
                U(-cu, cv_),
            ]
        leg = [so, (so + ko) / 2 * [1, 1] + [s * 6, 0], lo, U(cu, cv_), U(0, -0.02), U(-cu, cv_), li, ki, si]
        if ko[1] < so[1] + 40:
            leg = dome
        cv.cut(leg)
        mix = lambda a, b, t: tuple(np.array(a) * (1 - t) + np.array(b) * t)
        far = 1 - near
        up_ = mix(FO, FD, 0.8 * far)
        alt = mix((253, 188, 118), (238, 150, 82), far)
        toe = mix((246, 208, 166), (238, 180, 126), 0.7 * far)
        if leg is not dome:  # forearm: long strokes from shoulder to paw, curving with the leg
            e = capy + 0.16 * hgt * sz if near > 0.5 else yb - 0.27 * sz
            for t, c, d in ((0.12, up_, 0), (0.88, mix(up_, FD, 0.5), 14), (0.37, alt, 22), (0.64, up_, -6)):
                a, b = so * (1 - t) + si * t, ko * (1 - t) + ki * t
                c_ = lo * (1 - t) + li * t
                q, _ = path([a + [0, -34 + d], (a + b) / 2 + [s * 5, 0], b, c_], 40)
                q = q[q[:, 1] < e - d * 0.6]
                if len(q) > 6:
                    B(q[[0, len(q) // 3, 2 * len(q) // 3, -1]], np.hypot(*(ko - ki)) * 0.31 + 8, c, clip=leg)
        if near > 0.02:  # top of the paw: long strokes fanning over the dome, one or two slivers left open
            for u, c, e in (
                (-0.42, up_, 0.30),
                (0.43, up_, 0.34),
                (-0.27, alt, 0.27),
                (0.28, up_, 0.25),
                (0.15, alt, 0.33),
                (-0.12, up_, 0.29),
                (0.02, mix(alt, up_, 0.4), 0.24),
            ):
                vt = hgt * np.sqrt(max(1 - (u / 0.52) ** 2, 0)) + 0.03
                B([U(u * 0.62, vt), U(u * 0.90, vt * 0.62 + 0.16), U(u * 1.0, e - 0.10)], 0.163 * sz, c, clip=dome)
        if STRIPES and near > 0.02:
            for u in (-1, 1):
                B(
                    [U(u * 0.33, 0.76), U(u * 0.41, 0.60), U(u * 0.435, 0.36)], 0.12 * sz, up_, clip=dome
                )  # close the gap inside the outline so stripes don't join up
        for u, v0, c, b in (
            (-0.40, 0.27, toe, 0.04),
            (-0.27, 0.37, toe, 0.03),
            (-0.02, 0.41, toe, 0.0),
            (0.07, 0.36, mix(toe, FP, 0.3), 0.02),
            (0.27, 0.39, toe, 0.03),
            (0.39, 0.29, mix(toe, FP, 0.3), 0.05),
        ):
            B([U(u * 0.95, v0), U(u * 1.02, 0.18), U(u, b)], 0.135 * sz, c, clip=dome or leg)
        if near < 0.98 and ko[1] > so[1] + 30:
            S([so, (so * 0.5 + ko * 0.5) + [s * 5, 0], ko, lo], w, OY if s < 0 else OR)
            S([si, (si + ki) / 2, ki, li], w * 0.86, OD, dry=0.5)
            q = ko - so
            S(
                [so + [s * 4, -30], so + q * 0.22 + [s * 16, 0], so + q * 0.48 + [s * 26, 0]],
                w * 1.25,
                OR if s > 0 else OD,
                taper=[0.8, 1.15],
            )
            S(
                [so + q * 0.40, so + q * 0.62 + [s * 10, 0], so + q * 0.86 + [s * 12, 0]],
                w * 1.05,
                OY,
                taper=[0.85, 1.1],
            )
            S([si + [s * 26, -40], si + [s * 34, 40]], w * 1.0, PE, dry=0.4)
        if near >= 0.02:
            cut = near
            S([U(0.24 - 0.16 * (1 - cut), hgt - 0.015), U(0.36, 0.70), U(0.452, 0.46), lo], w, OY if s < 0 else OR)
            S([U(-0.20, hgt - 0.05), U(-0.34, 0.66), U(-0.44, 0.46), li], w, OR if s < 0 else OY, dry=0.45)
            if g["l"] < 0.1:
                S(
                    [U(0.27, hgt - 0.06), U(0.05, hgt + 0.015), U(-0.24, hgt - 0.07)],
                    w * 0.95,
                    OD if near > 0.6 else PE,
                    dry=0.35,
                )
            else:
                S([U(0.30, hgt - 0.06), U(0.17, hgt + 0.005), U(0.03, hgt + 0.02)], w * 0.95, OD, dry=0.4)
                S(
                    [U(-0.10, hgt + 0.0), U(-0.22, hgt - 0.10), U(-0.28, hgt - 0.20)], w * 0.8, OR, taper=[0.6, 1.1]
                )  # raised paw: shoulder and paw run together
            q0 = np.array([so[0] - s * 14, min(so[1] - 30, capy - 6)])
            S([q0, (q0 + U(0.38, 0.66)) / 2 + [s * 14, 0], U(0.40, 0.60)], w * 1.05, OR)
            S([U(0.22, hgt - 0.01), U(0.08, hgt + 0.05), U(-0.08, hgt + 0.035)], w * 0.8, PE, dry=0.45, tilt=0.45 * s)
        S([U(0.456, 0.43), U(0.47, 0.22), U(cu, cv_ + 0.03), U(0.27, 0.008)], w, OR if s < 0 else OY)
        S([U(-0.456, 0.43), U(-0.47, 0.22), U(-cu, cv_ + 0.03), U(-0.27, 0.008)], w, OY if s < 0 else OD)
        S([U(0.38, 0.018), U(0.12, -0.008), U(-0.12, -0.004), U(-0.38, 0.018)], w * 0.95, OY, tilt=-0.42)
        if STRIPES:
            if near < 0.5:
                for f, r, t, w2 in ((0.22, 0.62, 27, 1), (0.60, 0.50, 25, 0), (0.98, 0.58, 22, 0)):
                    a = so + (ko - so) * f
                    b = a + (si + (ki - si) * f - a) * r
                    if a[1] < yb - 0.42 * sz:
                        Z(a + [s * 34, -8], b + [0, 14], t, s, two=w2)
                a = si + (ki - si) * 0.55
                b = a + (so + (ko - so) * 0.55 - a) * 0.36
                if a[1] < yb - 0.42 * sz:
                    Z(a - [s * 22, 4], b + [0, 10], 18, -s, two=False)
            if near > 0.02:
                k_ = sz / 590
                for a, b, t, d_, w2 in [
                    (U(0.53, 0.56), U(0.17, 0.50), 40, s, 1),
                    (U(0.45, 0.75), U(0.15, 0.685), 33, s, 0),
                    (U(-0.53, 0.60), U(-0.20, 0.535), 37, -s, 0),
                    (U(-0.43, 0.78), U(-0.14, 0.72), 30, -s, 1),
                ]:
                    Z(a, b, t * k_, d_, bow=16 * k_, two=w2, clip=dome)
        for u, hh in ((0.16, 0.27), (-0.13, 0.32)):
            S(
                [U(u * 0.85, hh), U(u, 0.15), U(u * 1.05, 0.015)],
                w * 1.02,
                OD if u * s > 0 else OR,
                again=False,
                dry=0.4,
            )
    # -- head last: turns a little toward the reaching paw, dips as it lands
    rr = wave(p, 0.9, 6)
    head(
        cv,
        PV
        + zh
        * (np.array([CX + 4 - SWAY * 0.55 * wave(p, 2.25 + HEADLAG, 6) + act["x"], 606 - up * 1.25 + act["y"]]) - PV),
        zh * (1.0 + 0.02 * wave(p, 1, 3)) * act["size"],
        np.radians(-3.2 * rr),
        np.radians(-2.2 * wave(p, 2.6, 3) + act["pitch"]),
        np.radians(0.3 * ROLL * wave(p, 2.25 + HEADLAG, 6) + act["roll"]),
        act["jaw"],
        act["face"],
    )
    return cv.to_rgba()
