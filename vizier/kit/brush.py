"""A flat chisel brush: wide on downstrokes, thin along the nib, streaky, with flat ends.

For artists who paint with a wide marker or dry brush, where the line renderer's round strokes look wrong.
Use it from a JSON list of marks (`vizier-kit brush`) or from a script through `ChiselCanvas`.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from . import imgio

MARK_KEYS = {"stroke", "width", "color", "dry", "tilt", "taper", "seed", "clip", "smooth", "solid"}
CUT_KEYS = {"cut", "smooth"}


def _noise(rng, rows: int, cols: int, along: float, across: float) -> np.ndarray:
    """Smooth random values in about [0, 1], stretched `along` the stroke and `across` it."""
    small = rng.random((int(rows / along) + 3, int(cols / across) + 3)).astype(np.float32)
    return cv2.resize(small, (cols, rows), interpolation=cv2.INTER_CUBIC)


def curve(points, n: int, smooth: bool = True) -> tuple[np.ndarray, float]:
    """`n` evenly spaced points through `points`, and the curve's length."""
    from scipy.interpolate import splev, splprep

    p = np.array(points, float)
    if len(p) > 2 and smooth:
        tck, _ = splprep(p.T, s=0, k=min(3, len(p) - 1))
        p = np.array(splev(np.linspace(0, 1, 200), tck)).T
    t = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T) + 1e-6)]
    q = np.linspace(0, t[-1], n)
    return np.c_[np.interp(q, t, p[:, 0]), np.interp(q, t, p[:, 1])], float(t[-1])


class ChiselCanvas:
    """Transparent canvas to paint on. `box` (x0, y0, x1, y1) limits the painted area to save time and memory."""

    def __init__(self, width: int, height: int, box=None, supersample: int = 2):
        self.width, self.height, self.ss = width, height, supersample
        self.x0, self.y0, self.x1, self.y1 = box or (0, 0, width, height)
        shape = ((self.y1 - self.y0) * supersample, (self.x1 - self.x0) * supersample, 4)
        self.c = np.zeros(shape, np.float32)  # premultiplied RGB, then alpha, all 0-255

    def stroke(self, points, width, color, seed, dry=0.24, tilt=-0.30, smooth=True, taper=None, clip=None, solid=False):
        """Drag the nib along `points`.

        width: horizontal extent of the nib in px. tilt: its slope; -0.3 rises to the right. A stroke running
        along the nib gets very thin, so flip the sign for those. dry: 0 is solid paint, 0.5 is streaky.
        taper: width multipliers spread along the stroke. clip: polygon to stay inside. solid: exact color, no variation.
        The same seed gives the same texture; change it per drawing for a hand-drawn flicker.
        """
        rng = np.random.default_rng(seed)
        tilt = tilt + rng.normal(0, 0.07)
        points = np.array(points, float)
        points = points + rng.normal(0, 1.6, (len(points), 2))
        _, length = curve(points, 10, smooth)
        reach = np.hypot(1, tilt) if abs(tilt) > 1 else 1
        nu, nv = max(int(length / 0.4), 8), max(int(width * reach * 1.06 / 0.36), 8)
        center, _ = curve(points, nu, smooth)
        v = np.linspace(-0.5, 0.5, nv)
        w = np.full(nu, float(width))
        if taper:
            w *= np.interp(np.linspace(0, 1, nu), np.linspace(0, 1, len(taper)), taper)
        edge = (_noise(rng, nu, 2, 10, 1) - 0.5) * 2.2 + (_noise(rng, nu, 2, 240, 1) - 0.5) * 9
        x = center[:, 0:1] + w[:, None] * v[None]
        y = center[:, 1:2] + w[:, None] * v[None] * tilt
        x += np.where(v[None] < 0, edge[:, :1], edge[:, 1:]) * (np.abs(v)[None] ** 6 * 64)

        # Paint thickness: long streaks along the stroke, small pits, and dry patches mostly at the ends.
        streak = 0.5 * _noise(rng, nu, nv, 700, 7) + 0.5 * _noise(rng, nu, nv, 420, 26)
        band, pits = _noise(rng, nu, 1, 330, 1), _noise(rng, nu, nv, 7, 5)
        alpha = 1.02 - dry * (0.62 * streak + 0.55 * band)
        alpha = np.where(pits > 0.93 - 0.25 * dry * streak, alpha * 0.8, alpha)
        u = np.linspace(0, 1, nu)[:, None]
        start, stop = rng.uniform(0, 1, 2) * [0.10, 0.22]
        ends = np.clip(1 - u / 0.22, 0, 1) * start + np.clip((u - 0.72) / 0.28, 0, 1) * stop
        skips = _noise(rng, nu, nv, 22, 5) * 0.5 + _noise(rng, nu, nv, 170, 12) * 0.5
        alpha = np.clip(alpha * (1 - np.clip((skips - 0.84 + ends) * 7, 0, 0.8)), 0.1, 1)

        rgb = np.array(color, np.float32) * (1 + 0.05 * (streak[..., None] - 0.5))
        rgb = rgb + (_noise(rng, nu, nv, 300, 14)[..., None] - 0.5) * np.array([4, 22, 20.0])
        rgb += np.clip((_noise(rng, nu, nv, 12, 5) - 0.88) * 8, 0, 1)[..., None] * np.array([8, 14, 40.0])
        rgb = np.clip(rgb, 0, 255)
        if solid:
            rgb = np.broadcast_to(np.array(color, np.float32), rgb.shape)

        layer = np.zeros_like(self.c)
        ix, iy = np.round((x - self.x0) * self.ss).astype(int), np.round((y - self.y0) * self.ss).astype(int)
        ok = (ix >= 0) & (iy >= 0) & (ix < layer.shape[1]) & (iy < layer.shape[0])
        layer[iy[ok], ix[ok]] = np.concatenate([rgb * alpha[..., None], alpha[..., None] * 255], -1)[ok]
        if clip is not None:
            layer *= self.mask(clip)
        self.over(layer)

    def mask(self, polygon, smooth: bool = True) -> np.ndarray:
        outline, _ = curve([*polygon, polygon[0]], 300, smooth)
        m = np.zeros(self.c.shape[:2], np.uint8)
        pts = np.round((outline - [self.x0, self.y0]) * self.ss).astype(np.int32)
        cv2.fillPoly(m, [pts], 255, cv2.LINE_AA)
        return m[..., None].astype(np.float32) / 255

    def over(self, layer: np.ndarray) -> None:
        """Lay a premultiplied layer of the canvas's own size on top."""
        self.c = layer + self.c * (1 - layer[..., 3:] / 255)

    def cut(self, polygon, smooth: bool = True) -> None:
        """Erase what is already painted inside `polygon`, so a nearer part hides what is behind it."""
        self.c *= 1 - self.mask(polygon, smooth)

    def to_rgba(self) -> np.ndarray:
        small = cv2.resize(self.c, None, fx=1 / self.ss, fy=1 / self.ss, interpolation=cv2.INTER_AREA)
        a = small[..., 3:]
        out = np.zeros((self.height, self.width, 4), np.uint8)
        rgba = np.concatenate([small[..., :3] * 255 / np.maximum(a, 1), a], -1)
        out[self.y0 : self.y1, self.x0 : self.x1] = np.clip(rgba + 0.5, 0, 255)
        return out


def paint(doc: dict) -> np.ndarray:
    """Paint {"canvas": {"width", "height"}, "marks": [...]} back to front. A mark is a stroke or a cut."""
    try:
        canvas = ChiselCanvas(int(doc["canvas"]["width"]), int(doc["canvas"]["height"]))
        marks = doc["marks"]
    except (KeyError, TypeError) as err:
        raise ValueError('expected {"canvas": {"width": .., "height": ..}, "marks": [..]}') from err
    for i, mark in enumerate(marks):
        allowed = CUT_KEYS if "cut" in mark else MARK_KEYS
        unknown = set(mark) - allowed
        if unknown:
            raise ValueError(f"mark {i}: unknown {sorted(unknown)}; allowed {sorted(allowed)}")
        if "cut" in mark:
            if len(mark["cut"]) < 3:
                raise ValueError(f"mark {i}: a cut needs at least 3 points")
            canvas.cut(mark["cut"], mark.get("smooth", True))
            continue
        missing = {"stroke", "width", "color"} - set(mark)
        if missing:
            raise ValueError(f"mark {i}: missing {sorted(missing)}")
        if len(mark["stroke"]) < 2:
            raise ValueError(f"mark {i}: a stroke needs at least 2 points")
        options = {k: v for k, v in mark.items() if k not in ("stroke", "width", "color", "seed")}
        color = imgio.parse_color(mark["color"]) if isinstance(mark["color"], str) else mark["color"]
        canvas.stroke(mark["stroke"], mark["width"], color, mark.get("seed", i + 1), **options)
    return canvas.to_rgba()


def paint_file(path: str | Path, out: str | Path) -> str:
    doc = json.loads(Path(path).read_text())
    rgba = paint(doc)
    imgio.save_rgba(rgba, out)
    cuts = sum("cut" in m for m in doc["marks"])
    return f"{out}\n  {len(doc['marks']) - cuts} strokes, {cuts} cuts, {rgba.shape[1]}x{rgba.shape[0]}, transparent background"
