"""Lazy stroll with one roar: 24 drawings per cycle at 12 fps. Cycle 1 is the plain walk, cycle 2 has the roar.

vizier-kit layers <tiger.psd> -o layers
python animate.py --layers layers --out frames          # 48 transparent frames; they loop
"""

import argparse
import os
from multiprocessing import Pool

# drawing number -> how the head and chest differ from the plain walk: dip, lips part, half open, roar, and back
N = 24
O = lambda y, size, jaw, x=0, roll=0, pitch=3, chest=-5: dict(
    x=x, y=y, size=size, jaw=jaw, roll=roll, pitch=pitch, chest=chest
)
ACT = {
    24: dict(y=6, size=0.995, pitch=-1.5, chest=3),
    25: dict(y=14, size=0.985, pitch=-3.5, chest=6),
    26: dict(y=15, size=0.99, pitch=-3, face="parting", chest=5),
    27: dict(y=6, size=1.05, pitch=-1, face="half"),
    28: O(-10, 1.10, 1.22),
    29: O(-14, 1.125, 1.34, -3, -1),
    30: O(-14, 1.13, 1.36, 3, 1),
    31: O(-13, 1.13, 1.34, -4, -1.2),
    32: O(-13, 1.125, 1.32, 3, 0.9),
    33: O(-12, 1.12, 1.30, -3, -0.8),
    34: O(-10, 1.115, 1.26, 2, 0.6),
    35: O(-8, 1.105, 1.2, -2, -0.4, 2, -4),
    36: O(-5, 1.09, 1.1, 1, 0.2, 2, -3),
    37: O(-1, 1.07, 0.95, 0, 0, 1, -1),
    38: dict(y=6, size=1.045, face="half", chest=1),
    39: dict(y=9, size=1.03, face="half", pitch=-1, chest=2),
    40: dict(y=11, size=1.02, face="parting", pitch=-2, chest=3),
    41: dict(y=10, size=1.01, face="parting", pitch=-2, chest=3),
    42: dict(y=7, size=1.005, pitch=-2, chest=2),
    43: dict(y=3, pitch=-1, chest=1),
}


def draw(job):
    i, out = job
    import facefill
    import tiger
    from PIL import Image

    if not tiger.FILLED:
        facefill.install()
        tiger.FILLED = True
    Image.fromarray(tiger.frame((i % N) * 6 / N, i % N + 1, ACT.get(i))).save(f"{out}/tiger_{i+1:02d}.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--layers", default="layers")
    ap.add_argument("--out", default="frames")
    ap.add_argument("--only", type=int, nargs="+", help="drawing numbers from 1, to check a few")
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    os.environ["TIGER_LAYERS"] = a.layers
    os.makedirs(a.out, exist_ok=True)
    with Pool(a.jobs) as pool:
        pool.map(draw, [(n - 1, a.out) for n in (a.only or range(1, 2 * N + 1))], chunksize=1)
    print(f"{a.out}: {len(a.only or range(2 * N))} drawings")
