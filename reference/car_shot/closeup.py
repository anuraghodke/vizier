"""The pass right in front of the camera. Poses 6, 7, 8 are matched by eye to Anura's rough frames 6-8 (car only)."""

import numpy as np

CL = (1.03, 1.35, 0.08)  # low, close camera
rad = np.radians
#  name            x     z     yaw    camera                lean vel        close frames(ones,twos)
SH = [
    ("swing_in_a", -5.1, 15.5, 86, (1.10, 3.4, 0.095), 0.12, (-0.3, 1), False, 1, 2, (0, 0)),
    ("swing_in_b", -2.5, 7.4, 60, (1.06, 2.35, 0.09), 0.15, (0.4, 1), False, 1, 2, (0, 0)),
    ("swing_in_c", -1.0, 3.5, 27, (1.04, 1.65, 0.083), 0.12, (1, 0.5), False, 1, 2, (0, 0)),
    ("close_6", 0.54, 1.70, 0, CL, 0.02, (1, 0), True, 2, 2, (-478, 42)),
    ("close_6b", 0.54, 1.70, 0, CL, 0.01, (1, 0), True, 2, 2, (-220, 18)),
    ("close_7", 0.54, 1.70, 0, CL, 0.0, (1, 0), True, 3, 3, (0, 0)),
    ("close_7b", 0.54, 1.70, 0, CL, 0.01, (1, 0), True, 2, 2, (340, -16)),
    ("close_8", 0.54, 1.70, 0, CL, 0.02, (1, 0), True, 2, 2, (690, -34)),
    ("exit_a", 1.8, 1.8, -4, CL, 0.05, (1, -0.1), True, 1, 2, (0, 0)),
    ("exit_b", 2.95, 2.4, -16, CL, 0.08, (1, -0.2), True, 1, 2, (0, 0)),
]
# frames held, from the first launch drawing to the end (24 fps)
ONES = [1, 1, 2, 1, 1, 1, 4, 1, 1, 1, 2] + [s[8] for s in SH] + [3, 12]
TWOS = [2, 2, 2, 2, 2, 2, 4, 2, 2, 2, 2] + [s[9] for s in SH] + [3, 12]


def cust(s):
    return dict(
        pose=np.array([s[1], s[2], rad(s[3])]), cam=np.array(s[4]), sc=1.0, off=s[10], lean=s[5], vel=s[6], close=s[7]
    )


if __name__ == "__main__":
    import cv2, styled as S, fit_car as F, time
    from render_rig import stamp

    S.SS = 2
    o = []
    for i, s in enumerate(SH):
        t0 = time.time()
        r, (bx,), _, _, u = S.draw_car(4, 5, 1.0, 500 + i * 13, cust=cust(s))
        im = stamp(np.full((F.H, F.W, 3), 255, np.uint8), r, bx)
        print(s[0], round(u), bx, round(time.time() - t0, 1))
        cv2.imwrite(f"close_{i+1}_{s[0]}.png", im)
        o.append(
            cv2.copyMakeBorder(
                cv2.resize(im, (708, 492), interpolation=cv2.INTER_AREA), 1, 1, 1, 1, 0, value=(190,) * 3
            )
        )
    o += [np.full_like(o[0], 255)] * (-len(o) % 3)
    cv2.imwrite("close_sheet.png", np.vstack([np.hstack(o[i : i + 3]) for i in range(0, len(o), 3)]))
