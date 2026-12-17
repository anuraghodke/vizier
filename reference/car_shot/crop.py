import cv2, numpy as np
import os

U = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "fixtures", "car_shot", "input", "")
F = {k: f"frame_{k}" for k in range(1, 6)}
B = {1: (885, 815, 1265, 1010), 3: (250, 945, 790, 1215), 4: (2040, 815, 2340, 1005), 5: (40, 775, 515, 1025)}


def load(k):
    im = cv2.imread(U + F[k] + ".png", cv2.IMREAD_UNCHANGED)
    if im.ndim == 3 and im.shape[2] == 4:
        a = im[..., 3:] / 255.0
        im = (im[..., :3] * a + 255 * (1 - a)).astype(np.uint8)
    return im


if __name__ == "__main__":
    for k in F:
        print(k, load(k).shape)
    a, b = load(1), load(2)
    d = np.abs(a.astype(int) - b).max(2) > 25
    ys, xs = np.where(d)
    print("1v2 changed px", d.sum(), xs.min(), xs.max(), ys.min(), ys.max())
    for k, (x0, y0, x1, y1) in B.items():
        s = 1500 / (x1 - x0)
        im = cv2.resize(load(k)[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
        for x in range((x0 // 20 + 1) * 20, x1, 20):
            X = int((x - x0) * s)
            cv2.line(im, (X, 0), (X, im.shape[0]), (215, 180, 180) if x % 100 else (120, 60, 60), 1)
            cv2.putText(im, str(x), (X + 2, 12), 0, 0.42, (0, 0, 200), 1)
        for y in range((y0 // 20 + 1) * 20, y1, 20):
            Y = int((y - y0) * s)
            cv2.line(im, (0, Y), (im.shape[1], Y), (215, 180, 180) if y % 100 else (120, 60, 60), 1)
            cv2.putText(im, str(y), (2, Y - 2), 0, 0.42, (0, 0, 200), 1)
        cv2.imwrite(f"grid{k}.png", im)
