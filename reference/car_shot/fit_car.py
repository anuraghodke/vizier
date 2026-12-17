"""Fit ONE symmetric 3D car to hand-marked landmarks in several drawings.
Car axes: x forward, y up, z = car's left(+)/right(-). World: x right, z away from viewer, ground y=0.
Suffix n/f = side near/far from the viewer. S[k] = which side is near in drawing k."""

import numpy as np, json
from scipy.optimize import least_squares

W, H = 2360, 1640
T = {  # template: x,y,|z| for a 4-unit convertible
    "fw_c": (1.25, 0.35, 0.88),
    "rw_c": (-1.25, 0.35, 0.88),
    "front_bot": (1.85, 0.15, 0.75),
    "headlight": (1.7, 0.62, 0.62),
    "ws_base": (0.45, 0.92, 0.72),
    "ws_top": (-0.05, 1.32, 0.62),
    "door_top": (0.15, 0.88, 0.88),
    "door_bot": (0.3, 0.2, 0.88),
    "rear_bot": (-1.95, 0.3, 0.78),
    "rear_top": (-1.95, 0.92, 0.78),
    "pipe_bot": (-0.8, 0.2, 0.9),
    "pipe_top": (-1.6, 1.0, 0.85),
}
N = list(T)
P0 = np.array([T[n] for n in N])
S = {1: 1, 3: -1, 4: 1, 5: 1}
OBS = {
    1: {
        "front_bot_n": (1050, 980),
        "front_bot_f": (905, 965),
        "headlight_n": (1003, 923),
        "headlight_f": (928, 920),
        "ws_base_n": (1118, 884),
        "ws_base_f": (1012, 875),
        "ws_top_n": (1134, 848),
        "ws_top_f": (1040, 848),
        "door_top_n": (1134, 888),
        "door_bot_n": (1112, 968),
        "rear_bot_n": (1230, 953),
        "rear_top_n": (1236, 888),
        "pipe_bot_n": (1175, 962),
        "pipe_top_n": (1222, 876),
    },
    3: {
        "front_bot_n": (565, 1190),
        "front_bot_f": (765, 1145),
        "headlight_n": (645, 1120),
        "headlight_f": (753, 1091),
        "ws_base_n": (455, 1030),
        "ws_base_f": (605, 1008),
        "ws_top_n": (443, 977),
        "ws_top_f": (580, 975),
        "door_top_n": (455, 1046),
        "door_bot_n": (457, 1160),
        "rear_bot_n": (282, 1142),
        "rear_top_n": (278, 1045),
        "pipe_bot_n": (385, 1158),
        "pipe_top_n": (345, 1019),
    },
    4: {
        "rear_bot_n": (2165, 982),
        "rear_bot_f": (2296, 970),
        "rear_top_n": (2168, 902),
        "rear_top_f": (2290, 904),
        "pipe_bot_n": (2110, 930),
        "pipe_top_n": (2147, 886),
        "front_bot_n": (2064, 917),
        "ws_base_n": (2106, 866),
    },
    5: {
        "front_bot_n": (280, 1003),
        "front_bot_f": (72, 990),
        "headlight_n": (250, 928),
        "headlight_f": (105, 932),
        "ws_base_n": (318, 868),
        "ws_base_f": (165, 868),
        "ws_top_n": (328, 826),
        "ws_top_f": (200, 825),
        "pipe_bot_n": (385, 938),
        "pipe_top_n": (440, 862),
        "rear_top_n": (485, 862),
    },
}
WH = {
    1: {"fw": (1075, 915, 988), "rw": (1198, 920, 972)},
    3: {"fw": (543, 1116, 1195), "rw": (352, 1066, 1170)},
    4: {"fw": (2084, 893, 932), "rw": (2146, 903, 966)},
    5: {"fw": (343, 940, 997), "rw": (432, 902, 943)},
}  # x,top,bottom
YAW = {1: 145, 3: 35, 4: 230, 5: 140}


def place(Q, p):
    x, z, y = p
    c, s = np.cos(y), np.sin(y)
    return np.c_[c * Q[:, 0] + s * Q[:, 2] + x, Q[:, 1], -s * Q[:, 0] + c * Q[:, 2] + z]


def proj(Q, cam):
    f, h, p = cam
    c, s = np.cos(p), np.sin(p)
    Y = Q[:, 1] - h
    y = c * Y + s * Q[:, 2]
    z = np.maximum(-s * Y + c * Q[:, 2], 0.3)
    return np.c_[W / 2 + f * W * Q[:, 0] / z, H / 2 - f * W * y / z]


def obs3d(k, P, r):
    q = []
    o = []
    lab = []
    for n, uv in OBS[k].items():
        i = N.index(n[:-2])
        s = S[k] * (1 if n[-1] == "n" else -1)
        q.append(P[i] * [1, 1, s])
        o.append(uv)
        lab.append(n)
    for w, (x, t, b) in WH[k].items():
        i = N.index(w + "_c")
        for y, v, l in ((2 * r, t, "top"), (0, b, "bot")):
            q.append([P[i, 0], y, S[k] * P[i, 2]])
            o.append((x, v))
            lab.append(w + "_" + l)
    return np.array(q), np.array(o, float), lab


SIG = np.array([0.22, 0.16, 0.14])


def width(k):
    o = np.array(list(OBS[k].values()))
    return np.ptp(o[:, 0])


def solve(ks, shared=True):
    n = len(P0) * 3 + 1
    cam0 = [1.0, 2.2, 0.12]
    x0 = list(P0.ravel()) + [0.35]
    for k in ks:
        o = np.array(list(OBS[k].values()))
        c = o.mean(0)
        z = W * 3.0 / width(k)
        x0 += [(c[0] - W / 2) * z / W, z, np.radians(YAW[k])]
    nc = 1 if shared else len(ks)
    x0 += cam0 * nc
    x0 = np.array(x0)

    def un(v):
        P = v[: n - 1].reshape(-1, 3)
        ps = {k: v[n + 3 * i : n + 3 * i + 3] for i, k in enumerate(ks)}
        c = v[n + 3 * len(ks) :].reshape(nc, 3)
        return P, v[n - 1], ps, {k: c[0 if shared else i] for i, k in enumerate(ks)}

    def res(v):
        P, r, ps, cs = un(v)
        R = []
        for k in ks:
            q, o, _ = obs3d(k, P, r)
            R.append(((proj(place(q, ps[k]), cs[k]) - o) / (width(k) * 0.02)).ravel())
        R += [((P - P0) / SIG).ravel(), [(r - 0.35) / 0.06]]
        for c in {id(c): c for c in cs.values()}.values():
            R.append((c - cam0) / np.array([0.5, 2.0, 0.2]))
        return np.concatenate(R)

    s = least_squares(res, x0, loss="soft_l1", x_scale=np.maximum(abs(x0), 0.2), max_nfev=600)
    return (*un(s.x), s.cost)


def report(ks, shared):
    P, r, ps, cs, c = solve(ks, shared)
    out = {}
    for k in ks:
        q, o, l = obs3d(k, P, r)
        e = np.linalg.norm(proj(place(q, ps[k]), cs[k]) - o, axis=1) / width(k) * 100
        w = np.argsort(-e)[:4]
        out[k] = e
        print(
            f"  frame {k}: median {np.median(e):4.1f}%  mean {e.mean():4.1f}%  yaw {np.degrees(ps[k][2])%360:5.0f}  ground({ps[k][0]:.1f},{ps[k][1]:.1f}) worst:",
            ", ".join(f"{l[i]} {e[i]:.0f}%" for i in w),
        )
    return P, r, ps, cs, out


if __name__ == "__main__":
    for ks in ([1], [3], [4], [5]):
        print("alone", ks)
        report(ks, True)
    print("finished pair, fixed camera")
    report([1, 3], True)
    print("all, fixed camera")
    P, r, ps, cs, _ = report([1, 3, 4, 5], True)
    print(" cam", cs[1].round(2), " wheel r", round(r, 2))
    print(dict(zip(N, P.round(2).tolist())))
    print("all, camera free per frame")
    P, r, ps, cs, _ = report([1, 3, 4, 5], False)
    print({k: c.round(2).tolist() for k, c in cs.items()})
