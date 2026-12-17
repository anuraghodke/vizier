"""Jointed chalk monkey. KEYS are Anura's poses read off her layers (full-canvas pixels)."""

import numpy as np, cv2
from scipy.interpolate import CubicSpline

#  s size, H head, hd facing (180=left), S shoulders, M middle, P hips, limbs (elbow/knee, hand/foot) near+far, T tail from hips
K = {
    "2": dict(
        s=1.2,
        H=(2298, 970),
        hd=180,
        S=(2318, 1006),
        M=(2348, 1048),
        P=(2388, 1092),
        an=[(2272, 1014), (2222, 988)],
        af=[(2288, 1036), (2252, 1022)],
        ln=[(2368, 1086), (2330, 1078)],
        lf=[(2405, 1118), (2372, 1106)],
        T=[(2410, 1080), (2440, 1055), (2452, 1015), (2445, 975), (2425, 950)],
    ),
    "5": dict(
        s=1.05,
        H=(2158, 898),
        hd=180,
        S=(2190, 930),
        M=(2238, 952),
        P=(2288, 985),
        an=[(2152, 936), (2108, 936)],
        af=[(2150, 925), (2096, 920)],
        ln=[(2240, 1002), (2212, 1044)],
        lf=[(2284, 1014), (2270, 1046)],
        T=[(2316, 1002), (2342, 985), (2346, 935), (2342, 890), (2356, 862)],
    ),
    "4": dict(
        s=1.0,
        H=(2000, 975),
        hd=182,
        S=(2030, 1002),
        M=(2066, 1004),
        P=(2102, 1004),
        an=[(2030, 1026), (2022, 1046)],
        af=[(2052, 1028), (2068, 1048)],
        ln=[(2098, 1028), (2104, 1046)],
        lf=[(2116, 1022), (2118, 1040)],
        T=[(2126, 988), (2150, 966), (2166, 928), (2192, 900), (2214, 918)],
    ),
    "6": dict(
        s=0.95,
        H=(1742, 878),
        hd=195,
        S=(1772, 914),
        M=(1790, 942),
        P=(1812, 960),
        an=[(1752, 932), (1744, 958)],
        af=[(1742, 916), (1722, 900)],
        ln=[(1786, 972), (1802, 984)],
        lf=[(1782, 958), (1770, 968)],
        T=[(1842, 962), (1886, 952), (1916, 905), (1930, 850), (1964, 813)],
    ),
    "6c": dict(
        s=0.95,
        H=(1742, 892),
        hd=180,
        S=(1764, 912),
        M=(1792, 922),
        P=(1818, 938),
        an=[(1740, 924), (1722, 930)],
        af=[(1736, 916), (1712, 916)],
        ln=[(1792, 950), (1776, 962)],
        lf=[(1806, 958), (1792, 972)],
        T=[(1846, 930), (1880, 900), (1902, 868), (1926, 850), (1948, 862)],
    ),
    "7": dict(
        s=1.0,
        H=(1532, 836),
        hd=182,
        S=(1574, 846),
        M=(1632, 846),
        P=(1690, 862),
        an=[(1496, 846), (1458, 834)],
        af=[(1540, 878), (1522, 900)],
        ln=[(1706, 892), (1698, 930)],
        lf=[(1716, 884), (1716, 912)],
        T=[(1728, 858), (1768, 872), (1804, 860), (1830, 828), (1868, 824)],
    ),
    "8": dict(
        s=0.97,
        H=(1384, 764),
        hd=190,
        S=(1412, 794),
        M=(1440, 824),
        P=(1468, 852),
        an=[(1392, 842), (1434, 902)],
        af=[(1346, 770), (1304, 756)],
        ln=[(1500, 890), (1508, 940)],
        lf=[(1530, 878), (1566, 914)],
        T=[(1512, 868), (1556, 848), (1572, 800), (1596, 750), (1638, 778)],
    ),
    "9": dict(
        s=0.8,
        H=(1064, 668),
        hd=182,
        S=(1094, 672),
        M=(1140, 672),
        P=(1184, 672),
        an=[(1070, 692), (1076, 698)],
        af=[(1044, 684), (1022, 679)],
        ln=[(1140, 704), (1096, 724)],
        lf=[(1176, 696), (1150, 704)],
        T=[(1210, 674), (1244, 680), (1264, 662), (1276, 643), (1298, 650)],
    ),
}


def shift(k, dx, dy, s=None):
    o = {}
    for n, v in K[k].items():
        o[n] = (
            v
            if n in ("s", "hd")
            else ([(a + dx, b + dy) for a, b in v] if isinstance(v, list) else (v[0] + dx, v[1] + dy))
        )
    if s:
        o["s"] = s
    return o


# timing at 24 fps: (frame, pose, lift and foot-tuck of the bound that leads INTO this pose)
TL = [
    (0, "0", 0, 0),
    (7, "2", 6, 0.3),
    (14, "5", 10, 0.6),
    (21, "4", 14, 0.8),
    (24, "4", 0, 0),
    (32, "6", 18, 0.7),
    (35, "6", 0, 0),
    (41, "6c", 0, 0),
    (43, "6c", 0, 0),
    (49, "7", 4, 0),
    (55, "8", 20, 0.1),
    (60, "8", 0, 0),
    (67, "9", 10, 0.6),
    (73, "10", 8, 0.8),
    (78, "11", 4, 0.6),
]
K["0"] = shift("2", 190, 85)
K["10"] = shift("9", -130, 38, 0.76)
K["11"] = shift("9", -270, 110, 0.72)
INK = np.array([9, 22, 71.0])


def jj(k):
    k = K[k]
    return dict(
        s=k["s"],
        hd=k["hd"],
        **{n: np.array(k[n], float) for n in "HSMP"},
        **{n: np.array(k[n], float) for n in ("an", "af", "ln", "lf")},
        T=np.array(k["T"], float),
    )


def pol(v):
    return np.hypot(*v), np.arctan2(v[1], v[0])


def mixv(a, b, t):  # rotate-and-stretch between two bones instead of sliding through the middle
    (ra, ta), (rb, tb) = pol(a), pol(b)
    d = (tb - ta + np.pi) % (2 * np.pi) - np.pi
    r = ra + (rb - ra) * t
    an = ta + d * t
    return r * np.array([np.cos(an), np.sin(an)])


def blend(A, B, t, M, tuck=0.0, lift=0.0):
    """pose between A and B with the body's middle at M; tuck pulls the feet in mid-bound"""
    o = dict(s=A["s"] + (B["s"] - A["s"]) * t, hd=A["hd"] + (B["hd"] - A["hd"]) * t)
    o["M"] = np.array(M, float) - [0, lift]
    for n in "SP":
        o[n] = o["M"] + mixv(A[n] - A["M"], B[n] - B["M"], t)
    o["H"] = o["S"] + mixv(A["H"] - A["S"], B["H"] - B["S"], t)
    for n, r in (("an", "S"), ("af", "S"), ("ln", "P"), ("lf", "P")):
        e = mixv(A[n][0] - A[r], B[n][0] - B[r], t)
        h = mixv(A[n][1] - A[n][0], B[n][1] - B[n][0], t)
        o[n] = np.array([o[r] + e * (1 - 0.25 * tuck), o[r] + e * (1 - 0.25 * tuck) + h * (1 - 0.45 * tuck)])
    pa = np.vstack([A["P"], A["T"]])
    pb = np.vstack([B["P"], B["T"]])
    q = [o["P"]]
    for i in range(5):
        q.append(q[-1] + mixv(pa[i + 1] - pa[i], pb[i + 1] - pb[i], t))
    o["T"] = np.array(q[1:])
    return o


_m = None


def at_time(f):
    global _m
    from scipy.interpolate import PchipInterpolator

    if _m is None:
        _m = PchipInterpolator([t[0] for t in TL], [K[t[1]]["M"] for t in TL])
    f = min(max(f, 0), TL[-1][0])
    i = next(i for i in range(len(TL) - 1) if f <= TL[i + 1][0])
    a, b = TL[i], TL[i + 1]
    u = (f - a[0]) / (b[0] - a[0])
    e = 0.5 * u + 0.5 * u * u * (3 - 2 * u)
    w = np.sin(np.pi * u)
    o = blend(jj(a[1]), jj(b[1]), e, _m(f), b[3] * w, b[2] * w)
    sp = np.linspace(0, 1, 6)[1:]
    v = _m(min(f + 0.5, 78)) - _m(max(f - 0.5, 0))
    o["T"] = o["T"] - np.outer(sp**2, v) * 0.35 + np.outer(sp**1.5, [0, 5 * np.sin(f * 0.55)])
    return o  # the tail drags a little


def draw(o, seed, SS=3):
    """returns premultiplied BGRA patch and its x0,y0"""
    s = o["s"]
    A = np.vstack([o["H"], o["S"], o["M"], o["P"], o["an"], o["af"], o["ln"], o["lf"], o["T"]])
    x0, y0 = np.floor(A.min(0) - 50).astype(int)
    x1, y1 = np.ceil(A.max(0) + 50).astype(int)
    h, w = (y1 - y0) * SS, (x1 - x0) * SS
    m = np.zeros((h, w), np.uint8)

    def dot(p, r):
        cv2.circle(
            m,
            tuple(int(v) for v in np.round((np.asarray(p) - [x0, y0]) * SS * 8)),
            int(r * SS * 8),
            255,
            -1,
            cv2.LINE_AA,
            3,
        )

    def tube(P, R, n=40):
        P = np.array(P, float)
        t = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1) + 1e-6)]
        q = np.linspace(0, t[-1], n)
        X = CubicSpline(t, P)(q) if len(P) > 2 else np.stack([np.interp(q, t, P[:, i]) for i in (0, 1)], 1)
        Rr = np.interp(q / t[-1], np.linspace(0, 1, len(R)), R)
        for p, r in zip(X, Rr):
            dot(p, r)

    for n, r, wd in (
        ("af", "S", (12, 8.5, 8)),
        ("lf", "P", (15, 10, 8)),
        ("ln", "P", (17, 11, 8.5)),
        ("an", "S", (13, 9.5, 8.5)),
    ):
        tube([o[r], *o[n]], [v * s for v in wd])
        dot(o[n][1], 9.5 * s)
    tube([o["S"], o["M"], o["P"]], [23 * s, 26 * s, 25 * s])
    tube([o["S"], o["H"]], [19 * s, 18 * s])
    dot(o["H"], 25 * s)
    tube([o["P"], *o["T"]], [10 * s, 7.5 * s, 7.5 * s, 8 * s, 8.5 * s], 90)
    f = np.radians(o["hd"])
    d = lambda a, r: o["H"] + s * r * np.array([np.cos(f + np.radians(a)), np.sin(f + np.radians(a))])
    dot(d(-12, 17), 14 * s)
    dot(d(50, 27), 10.5 * s)
    dot(d(122, 27), 10.5 * s)
    b = cv2.GaussianBlur(m, (0, 0), 2.2 * SS).astype(np.float32) / 255
    r = np.random.default_rng(seed)
    nz = lambda c: cv2.resize(
        r.random((int(h / c) + 2, int(w / c) + 2)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC
    )
    n1 = 0.6 * nz(1.6 * SS) + 0.4 * nz(3.5 * SS)
    a = np.clip((b - 0.5 + (n1 - 0.5) * 0.42) * 5 + 0.5, 0, 1)
    sp = np.clip((0.55 * nz(1.3 * SS) + 0.45 * nz(9 * SS) - 0.82) * 9, 0, 0.4)
    a = a * (1 - sp)
    lt = np.clip((nz(5 * SS) - 0.5) * 1.2, -0.5, 0.5)[..., None]
    c = INK * (1 + 0.14 * lt) + np.array([3, 4, 8]) * np.clip(lt, 0, 1)
    im = np.concatenate([c * a[..., None], a[..., None] * 255], -1).astype(np.float32)
    return cv2.resize(im, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA), x0, y0


def put(dst, p):
    im, x0, y0 = p
    h, w = im.shape[:2]
    H, W = dst.shape[:2]
    X0, Y0, X1, Y1 = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if X1 > X0 and Y1 > Y0:
        s = (slice(Y0, Y1), slice(X0, X1))
        q = im[Y0 - y0 : Y1 - y0, X0 - x0 : X1 - x0]
        dst[s] = dst[s] * (1 - q[..., 3:] / 255) + (q if dst.shape[2] == 4 else q[..., :3])
