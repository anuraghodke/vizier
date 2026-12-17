"""One ground camera + one paw size explaining all paws. Marks by eye: (screen width, bottom y, planted?)"""

import numpy as np
from scipy.optimize import least_squares

#            frame/foot       width bottom planted
M = {
    "A near": (520, 1515, 0),
    "A far": (240, 1618, 1),
    "B near": (590, 1612, 1),
    "C near": (490, 1610, 1),
    "C far": (235, 1445, 0),
}
pl = [k for k in M if M[k][2]]


def res(v):
    return [(v[0] + v[1] * M[k][0] - M[k][1]) / 8 for k in pl] + [
        (v[1] - 0.3) / 1.0
    ]  # weak prior: camera a little above the floor


s = least_squares(res, [1400, 0.3])
yh, hc = s.x
print("horizon y %.0f, camera height %.3f paw widths" % (yh, hc))
for k, (w, b, p) in M.items():
    print(
        f"{k:7} depth {520/w:.2f}  ground at {yh+hc*w:.0f}  drawn {b}  -> "
        + ("off by %.0f px" % (b - yh - hc * w) if p else "lifted %.2f paw widths" % ((yh + hc * w - b) / w))
    )
