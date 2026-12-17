import numpy as np, fit_car as F


def run(ks):
    err = {k: [] for k in ks}
    for k in ks:
        for n in list(F.OBS[k]):
            uv = F.OBS[k].pop(n)
            P, r, ps, cs, _ = F.solve(ks, True)
            F.OBS[k][n] = uv
            i = F.N.index(n[:-2])
            s = F.S[k] * (1 if n[-1] == "n" else -1)
            e = np.linalg.norm(F.proj(F.place((P[i] * [1, 1, s])[None], ps[k]), cs[k])[0] - uv) / F.width(k) * 100
            err[k].append((e, n))
    for k in ks:
        e = [x[0] for x in err[k]]
        print(
            ks,
            "frame",
            k,
            "held-out median %.1f%% worst" % np.median(e),
            [(n, round(x)) for x, n in sorted(err[k])[::-1][:3]],
        )


run([1])
run([3])
run([1, 3])
run([1, 3, 4, 5])
