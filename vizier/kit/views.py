"""Views the agent looks at: gridded zooms, overlays, onion skins, contact sheets.

Every view labels its grid in absolute source-image pixels, whatever the crop
or scale, and reports the crop offset and scale it used.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .imgio import Background, coverage, detect_background, flatten, load_rgba

# Longest side of a view written for the agent. Larger images get downscaled
# by the image reader, which blurs thin lines and small labels.
MAX_VIEW = 1568

TINTS = {
    "red": (225, 45, 45),
    "blue": (30, 95, 235),
    "green": (20, 150, 70),
    "orange": (235, 130, 20),
    "purple": (150, 50, 200),
    "black": (25, 25, 25),
}


def font(size: int = 13):
    return ImageFont.load_default(size=size)


def full_crop(arr: np.ndarray) -> tuple[int, int, int, int]:
    return (0, 0, arr.shape[1], arr.shape[0])


def clamp_crop(crop, width: int, height: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = (int(v) for v in crop)
    x0, x1 = max(0, min(x0, x1)), min(width, max(x0, x1))
    y0, y1 = max(0, min(y0, y1)), min(height, max(y0, y1))
    if x1 - x0 < 2 or y1 - y0 < 2:
        raise ValueError(f"crop {crop} is empty inside a {width}x{height} image")
    return x0, y0, x1, y1


def auto_scale(crop) -> float:
    x0, y0, x1, y1 = crop
    return round(min(4.0, MAX_VIEW / max(x1 - x0, y1 - y0)), 3)


def auto_grid(scale: float) -> int:
    """Smallest standard step whose lines land at least ~40 screen pixels apart."""
    for step in (10, 25, 50, 100, 200, 500):
        if step * scale >= 40:
            return step
    return 500


def crop_scale(rgb: np.ndarray, crop, scale: float) -> Image.Image:
    x0, y0, x1, y1 = crop
    im = Image.fromarray(rgb[y0:y1, x0:x1])
    size = (max(1, round((x1 - x0) * scale)), max(1, round((y1 - y0) * scale)))
    return im.resize(size, Image.LANCZOS if scale < 1 else Image.BICUBIC)


def draw_grid(im: Image.Image, crop, scale: float, step: int, dark_background: bool) -> None:
    """Draw grid lines every `step` source pixels, labelled with absolute coordinates."""
    x0, y0, x1, y1 = crop
    d = ImageDraw.Draw(im, "RGBA")
    f = font(13)
    if dark_background:
        minor, major, text, plate = (70, 110, 150, 110), (90, 170, 230, 170), (150, 230, 255), (0, 0, 0, 170)
    else:
        minor, major, text, plate = (120, 170, 230, 90), (0, 110, 240, 150), (0, 0, 200), (255, 255, 255, 190)
    major_step = step * 2 if step in (25, 50) else step * 5 if step == 10 else step
    label_all = step * scale >= 55

    def label(x, y, value):
        s = str(value)
        box = d.textbbox((x, y), s, font=f)
        d.rectangle((box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1), fill=plate)
        d.text((x, y), s, fill=text, font=f)

    first_x = -(-x0 // step) * step
    first_y = -(-y0 // step) * step
    for x in range(first_x, x1, step):
        X = (x - x0) * scale
        is_major = x % major_step == 0
        d.line([(X, 0), (X, im.height)], fill=major if is_major else minor, width=1)
    for y in range(first_y, y1, step):
        Y = (y - y0) * scale
        is_major = y % major_step == 0
        d.line([(0, Y), (im.width, Y)], fill=major if is_major else minor, width=1)
    # Labels go on last so no grid line crosses them; repeated on both edges for long views.
    for x in range(first_x, x1, step):
        if label_all or x % major_step == 0:
            X = (x - x0) * scale
            if X < 34:  # leave the corners to the y labels
                continue
            label(X + 2, 1, x)
            label(X + 2, im.height - 16, x)
    for y in range(first_y, y1, step):
        if label_all or y % major_step == 0:
            Y = (y - y0) * scale
            label(1, Y + 1, y)
            label(im.width - 8 * len(str(y)) - 3, Y + 1, y)


def caption(im: Image.Image, text: str, dark_background: bool) -> Image.Image:
    """Add a caption strip under the image (never over the artwork)."""
    f = font(14)
    strip = 22
    out = Image.new("RGB", (im.width, im.height + strip), (20, 20, 20) if dark_background else (245, 245, 245))
    out.paste(im, (0, 0))
    ImageDraw.Draw(out).text((6, im.height + 3), text, fill=(235, 235, 235) if dark_background else (20, 20, 20), font=f)
    return out


def is_dark(color) -> bool:
    r, g, b = color
    return 0.299 * r + 0.587 * g + 0.114 * b < 110


def describe(crop, scale: float, step: int) -> str:
    x0, y0, x1, y1 = crop
    return (
        f"crop offset=({x0},{y0}) size={x1 - x0}x{y1 - y0} scale={scale:g} grid={step}px; "
        f"labels are absolute source-image pixels"
    )


def view(path, out, crop=None, scale=None, grid=None) -> str:
    arr = load_rgba(path)
    bg = detect_background(arr)
    crop = clamp_crop(crop or full_crop(arr), arr.shape[1], arr.shape[0])
    scale = scale or auto_scale(crop)
    step = grid or auto_grid(scale)
    backdrop = (255, 255, 255) if bg.transparent else bg.color
    im = crop_scale(flatten(arr, backdrop), crop, scale)
    if step > 0:
        draw_grid(im, crop, scale, step, is_dark(backdrop))
    im = caption(im, f"{Path(path).name}  {describe(crop, scale, step)}", is_dark(backdrop))
    _save(im, out)
    return f"{out}\n  {describe(crop, scale, step)}\n  output {im.width}x{im.height}{_size_warning(im)}"


def _size_warning(im: Image.Image) -> str:
    if max(im.size) > 2000:
        return "  WARNING: over 2000px, will be downscaled when viewed; lower --scale or crop tighter"
    return ""


def _save(im: Image.Image, out) -> None:
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").save(out)


def _multiply(layers: list[tuple[np.ndarray, tuple[int, int, int]]]) -> np.ndarray:
    """Multiply-blend tinted coverage maps on white: overlapping ink turns dark."""
    h, w = layers[0][0].shape
    img = np.ones((h, w, 3), np.float32)
    for cov, tint in layers:
        img *= 1.0 - cov[..., None] * (1.0 - np.array(tint, np.float32) / 255.0)
    return np.clip(img * 255 + 0.5, 0, 255).astype(np.uint8)


def _load_cov(path) -> tuple[np.ndarray, np.ndarray, Background]:
    arr = load_rgba(path)
    bg = detect_background(arr)
    return arr, coverage(arr, bg), bg


def _same_size(arrays, paths) -> None:
    sizes = {a.shape[:2] for a in arrays}
    if len(sizes) > 1:
        detail = ", ".join(f"{Path(p).name}={a.shape[1]}x{a.shape[0]}" for a, p in zip(arrays, paths))
        raise ValueError(f"images differ in size: {detail}")


def mismatch(cov_a: np.ndarray, cov_b: np.ndarray, tol: int = 6) -> dict:
    """How much of each image's ink has no ink of the other within `tol` pixels."""
    a, b = cov_a >= 0.35, cov_b >= 0.35

    def far(src, other):
        if not src.any():
            return 0.0, None
        if not other.any():
            lonely = src
        else:
            dist = cv2.distanceTransform((~other).astype(np.uint8), cv2.DIST_L2, 3)
            lonely = src & (dist > tol)
        if not lonely.any():
            return 0.0, None
        ys, xs = np.nonzero(lonely)
        return float(lonely.sum() / src.sum()), [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]

    fa, box_a = far(a, b)
    fb, box_b = far(b, a)
    return {"tol": tol, "base_only": fa, "base_only_bbox": box_a, "candidate_only": fb, "candidate_only_bbox": box_b}


def overlay(base, candidate, out, crop=None, scale=None, grid=None, tint="blue", base_tint="red", on="white") -> str:
    """Candidate ink tinted over base ink. On white, ink present in both turns dark."""
    arr_b, cov_b, bg_b = _load_cov(base)
    arr_c, cov_c, _ = _load_cov(candidate)
    _same_size([arr_b, arr_c], [base, candidate])
    crop = clamp_crop(crop or full_crop(arr_b), arr_b.shape[1], arr_b.shape[0])
    scale = scale or auto_scale(crop)
    step = grid or auto_grid(scale)
    x0, y0, x1, y1 = crop
    if on == "original":
        backdrop = (255, 255, 255) if bg_b.transparent else bg_b.color
        rgb = flatten(arr_b, backdrop).astype(np.float32)
        a = (cov_c * 0.8)[..., None]
        rgb = (rgb * (1 - a) + np.array(TINTS[tint], np.float32) * a).astype(np.uint8)
        legend = f"base={Path(base).name} (original colors)  candidate={Path(candidate).name} ({tint})"
        dark = is_dark(backdrop)
    else:
        rgb = _multiply([(cov_b, TINTS[base_tint]), (cov_c, TINTS[tint])])
        legend = f"base={Path(base).name} ({base_tint})  candidate={Path(candidate).name} ({tint})  both=dark"
        dark = False
    im = crop_scale(rgb, crop, scale)
    if step > 0:
        draw_grid(im, crop, scale, step, dark)
    im = caption(im, legend, dark)
    _save(im, out)
    m = mismatch(cov_b[y0:y1, x0:x1], cov_c[y0:y1, x0:x1])

    def shift(box):
        return None if box is None else [box[0] + x0, box[1] + y0, box[2] + x0, box[3] + y0]

    return (
        f"{out}\n  {legend}\n  {describe(crop, scale, step)}\n"
        f"  ink with no counterpart within {m['tol']}px (inside this crop):\n"
        f"    base only:      {m['base_only']:.1%}  bbox={shift(m['base_only_bbox'])}\n"
        f"    candidate only: {m['candidate_only']:.1%}  bbox={shift(m['candidate_only_bbox'])}"
        f"{_size_warning(im)}"
    )


def onion(paths, out, crop=None, scale=None, grid=None, tints=None) -> str:
    """Several frames in one view, each in its own tint, earliest first."""
    if not 2 <= len(paths) <= 5:
        raise ValueError("onion takes 2 to 5 frames")
    default = {2: ["red", "blue"], 3: ["red", "black", "blue"], 4: ["red", "orange", "green", "blue"],
               5: ["red", "orange", "black", "green", "blue"]}[len(paths)]
    tints = tints or default
    if len(tints) != len(paths):
        raise ValueError("give one tint per frame")
    loaded = [_load_cov(p) for p in paths]
    _same_size([l[0] for l in loaded], paths)
    arr0 = loaded[0][0]
    crop = clamp_crop(crop or full_crop(arr0), arr0.shape[1], arr0.shape[0])
    scale = scale or auto_scale(crop)
    step = grid or auto_grid(scale)
    rgb = _multiply([(cov, TINTS[t]) for (_, cov, _), t in zip(loaded, tints)])
    im = crop_scale(rgb, crop, scale)
    if step > 0:
        draw_grid(im, crop, scale, step, False)
    legend = "  ".join(f"{Path(p).name}={t}" for p, t in zip(paths, tints))
    im = caption(im, legend, False)
    _save(im, out)
    return f"{out}\n  {legend}\n  {describe(crop, scale, step)}{_size_warning(im)}"


def sheet(paths, out, cols=None, cell_width=None, labels=None, crop=None) -> str:
    """Contact sheet: frames side by side, each on its own background, labelled."""
    if not paths:
        raise ValueError("sheet needs at least one frame")
    cols = cols or min(len(paths), 4)
    rows = -(-len(paths) // cols)
    cell_width = cell_width or MAX_VIEW // cols
    labels = labels or [Path(p).name for p in paths]
    cells = []
    for p in paths:
        arr = load_rgba(p)
        bg = detect_background(arr)
        backdrop = (255, 255, 255) if bg.transparent else bg.color
        rgb = flatten(arr, backdrop)
        if crop:
            x0, y0, x1, y1 = clamp_crop(crop, arr.shape[1], arr.shape[0])
            rgb = rgb[y0:y1, x0:x1]
        im = Image.fromarray(rgb)
        cells.append(im.resize((cell_width, max(1, round(im.height * cell_width / im.width))), Image.LANCZOS))
    cell_h = max(c.height for c in cells)
    strip, gap = 20, 4
    sheet_im = Image.new("RGB", (cols * cell_width + (cols - 1) * gap, rows * (cell_h + strip) + (rows - 1) * gap), (128, 128, 128))
    d = ImageDraw.Draw(sheet_im)
    f = font(13)
    for i, (cell, name) in enumerate(zip(cells, labels)):
        x = (i % cols) * (cell_width + gap)
        y = (i // cols) * (cell_h + strip + gap)
        d.rectangle((x, y, x + cell_width - 1, y + strip - 1), fill=(245, 245, 245))
        d.text((x + 4, y + 3), name, fill=(20, 20, 20), font=f)
        sheet_im.paste(cell, (x, y + strip))
    _save(sheet_im, out)
    return f"{out}\n  {len(paths)} frames, {cols} per row, cell {cell_width}px wide (not to scale: do not read coordinates from a sheet)"
