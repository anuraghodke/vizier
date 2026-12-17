"""Render a stroke document (frames/*.json) to a PNG in the artist's style.

A frame is a stack of items ordered by `z`:
  * raster layers: pixels reused from a key frame (masked, optionally recolored)
  * strokes: `line` (spline with width, taper, grain) or `fill` (closed shape)
A stroke can be hidden where it passes behind another stroke or a polygon.
All coordinates are source-image pixels.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from .imgio import OPAQUE_INK_TOL, Background, coverage, detect_background, load_rgba, parse_color, save_rgba

SUPERSAMPLE = 2

DEFAULT_STYLE = {
    "colors": {"ink": [30, 30, 30]},
    "color": "ink",
    "width": 12,
    "taper": [0.55, 0.55],
    "taper_length": 32,
    "edge_blur": 0.6,
    "fill_edge_blur": 1.2,
    "grain": {"lo": 0.78, "amt": 0.32, "blur": 0.7},
    "fill_grain": {"lo": 0.88, "amt": 0.14, "blur": 0.7},
    "edge_rough": 0.0,
    "wobble": 0.0,
    "seed": 7,
}


# ---------------------------------------------------------------- geometry

def _dedupe(points) -> np.ndarray:
    pts = np.asarray(points, np.float64)
    keep = [0] + [i for i in range(1, len(pts)) if np.linalg.norm(pts[i] - pts[i - 1]) > 1e-6]
    return pts[keep]


def catmull(points, closed: bool = False) -> np.ndarray:
    """Centripetal Catmull-Rom spline through the points, sampled about every 2px.

    Centripetal parameterization passes through every point without the loops
    and overshoot that the uniform form produces on unevenly spaced points.
    """
    pts = _dedupe(points)
    if closed and len(pts) > 2 and np.linalg.norm(pts[0] - pts[-1]) < 1e-6:
        pts = pts[:-1]
    n = len(pts)
    if n == 1:
        return pts.copy()
    if n == 2:
        k = max(2, int(np.linalg.norm(pts[1] - pts[0]) / 2))
        return np.linspace(pts[0], pts[1], k + 1)
    if closed:
        P = np.vstack([pts[-1], pts, pts[0], pts[1]])
        segments = n
    else:
        P = np.vstack([2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]])
        segments = n - 1
    out = []
    for i in range(segments):
        p0, p1, p2, p3 = P[i], P[i + 1], P[i + 2], P[i + 3]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0) ** 0.5, 1e-4)
        t2 = t1 + max(np.linalg.norm(p2 - p1) ** 0.5, 1e-4)
        t3 = t2 + max(np.linalg.norm(p3 - p2) ** 0.5, 1e-4)
        k = max(4, int(np.linalg.norm(p2 - p1) / 2))
        t = np.linspace(t1, t2, k, endpoint=False)[:, None]
        a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
        a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
        a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
        b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
        b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
        out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    out.append(pts[0][None] if closed else pts[-1][None])
    return np.vstack(out)


def centerline(stroke: dict) -> np.ndarray:
    """Dense centerline (or outline, for fills) of a stroke."""
    closed = stroke["kind"] == "fill" or stroke.get("closed", False)
    if stroke.get("smooth", True):
        return catmull(stroke["points"], closed=closed)
    pts = _dedupe(stroke["points"])
    return np.vstack([pts, pts[:1]]) if closed else pts


def _resample(curve: np.ndarray, step: float = 1.0):
    seg = np.linalg.norm(np.diff(curve, axis=0), axis=1)
    length = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(length[-1])
    s = np.arange(0.0, total + 1e-9, step) if total > 0 else np.array([0.0])
    return np.interp(s, length, curve[:, 0]), np.interp(s, length, curve[:, 1]), s, total


def _widths_along(stroke: dict, style: dict, s: np.ndarray, total: float) -> np.ndarray:
    """Width at each sample: base width (or per-point widths) times the end tapers."""
    if "widths" in stroke:
        pts = _dedupe(stroke["points"])
        chord = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        ws = np.asarray(stroke["widths"], np.float64)[: len(chord)]
        base = np.interp(s / max(total, 1e-9), chord / max(chord[-1], 1e-9), ws)
    else:
        base = np.full(len(s), float(stroke.get("width", style["width"])))
    if stroke.get("closed", False):
        return base
    t0, t1 = stroke.get("taper", style["taper"])
    run = float(stroke.get("taper_length", style["taper_length"]))
    run = max(1.0, min(run, total / 2 if total > 0 else 1.0))
    f = np.minimum(t0 + (1 - t0) * np.minimum(1, s / run), t1 + (1 - t1) * np.minimum(1, (total - s) / run))
    wobble = float(style.get("wobble", 0.0))
    if wobble:
        f = f * (1 + wobble * np.sin(s / 23.0))
    return base * f


# ---------------------------------------------------------------- masks

class Region:
    """A padded bounding box on the canvas; masks are computed only inside it."""

    def __init__(self, x0, y0, x1, y1, width, height):
        self.x0, self.y0 = max(0, int(np.floor(x0))), max(0, int(np.floor(y0)))
        self.x1, self.y1 = min(width, int(np.ceil(x1))), min(height, int(np.ceil(y1)))

    @property
    def empty(self) -> bool:
        return self.x1 <= self.x0 or self.y1 <= self.y0

    @property
    def shape(self):
        return (self.y1 - self.y0, self.x1 - self.x0)

    @property
    def slices(self):
        return (slice(self.y0, self.y1), slice(self.x0, self.x1))


def _downsample(mask_hi: np.ndarray, shape, blur: float) -> np.ndarray:
    m = cv2.resize(mask_hi, (shape[1], shape[0]), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    if blur > 0:
        m = cv2.GaussianBlur(m, (0, 0), blur)
    return m


def line_mask(stroke: dict, style: dict, size) -> tuple[Region, np.ndarray] | None:
    width, height = size
    xs, ys, s, total = _resample(centerline(stroke))
    w = _widths_along(stroke, style, s, total)
    pad = float(w.max()) / 2 + 4
    region = Region(xs.min() - pad, ys.min() - pad, xs.max() + pad, ys.max() + pad, width, height)
    if region.empty:
        return None
    S = SUPERSAMPLE
    hi = np.zeros((region.shape[0] * S, region.shape[1] * S), np.uint8)
    # A coordinate names a pixel center, as `measure` reports them. OpenCV also
    # addresses pixel centers, so shift by half a pixel on each side of the scaling.
    for x, y, wi in zip(xs, ys, w):
        r = max(0.5, wi / 2 * S - 0.5)
        cx, cy = (x - region.x0 + 0.5) * S - 0.5, (y - region.y0 + 0.5) * S - 0.5
        cv2.circle(hi, (int(round(cx * 8)), int(round(cy * 8))), int(round(r * 8)), 255, -1, cv2.LINE_8, 3)
    return region, _downsample(hi, region.shape, float(style["edge_blur"]))


def fill_mask(stroke: dict, style: dict, size) -> tuple[Region, np.ndarray] | None:
    width, height = size
    outline = centerline(stroke)
    pad = 6
    region = Region(outline[:, 0].min() - pad, outline[:, 1].min() - pad,
                    outline[:, 0].max() + pad, outline[:, 1].max() + pad, width, height)
    if region.empty:
        return None
    S = SUPERSAMPLE
    hi = np.zeros((region.shape[0] * S, region.shape[1] * S), np.uint8)
    poly = np.round(((outline - [region.x0, region.y0] + 0.5) * S - 0.5) * 8).astype(np.int32)
    cv2.fillPoly(hi, [poly], 255, cv2.LINE_8, 3)
    return region, _downsample(hi, region.shape, float(style["fill_edge_blur"]))


def roughen(mask: np.ndarray, noise: np.ndarray, rough: float) -> np.ndarray:
    """Break up a clean edge like a dry brush: soften it over `rough` pixels, then
    let fine noise decide, pixel by pixel, where the ink ends. The noise only moves
    the edge: it cannot add ink away from the stroke or open holes inside it."""
    soft = cv2.GaussianBlur(mask, (0, 0), rough)
    threshold = np.clip(0.5 + 0.4 * (noise - 0.5), 0.15, 0.85)
    return np.clip((soft - threshold) * 4.0 + 0.5, 0.0, 1.0)


def polygon_mask(poly, region: Region) -> np.ndarray:
    m = np.zeros(region.shape, np.uint8)
    pts = np.round(np.asarray(poly, np.float64) - [region.x0, region.y0]).astype(np.int32)
    cv2.fillPoly(m, [pts], 1)
    return m.astype(bool)


def hidden_mask(clip: dict, strokes_by_id: dict, region: Region) -> np.ndarray:
    """Pixels of `region` that a clip spec hides.

    {"id": <line stroke>, "side": left|right|above|below}: hide everything on
    that side of the line (the line is extended straight past its ends unless
    "extend" is false).
    {"id": <fill or closed stroke>} or {"poly": [[x, y], ...]}: hide what lies
    inside the shape ("side": "outside" hides everything outside it instead).
    """
    h, w = region.shape
    margin = float(clip.get("margin", 0))
    if "poly" in clip:
        outline, is_closed = np.asarray(clip["poly"], np.float64), True
    else:
        ref = strokes_by_id[clip["id"]]
        outline = centerline(ref)
        is_closed = ref["kind"] == "fill" or ref.get("closed", False)
    side = clip.get("side")
    if is_closed and side in (None, "inside", "outside"):
        inside = polygon_mask(outline, region)
        return ~inside if side == "outside" else inside
    if side not in ("left", "right", "above", "below"):
        raise ValueError(f"clip against line {clip.get('id')!r} needs side: left|right|above|below")
    extend = clip.get("extend", True)
    ys = np.arange(region.y0, region.y1, dtype=np.float64)
    xs = np.arange(region.x0, region.x1, dtype=np.float64)
    if side in ("left", "right"):
        order = np.argsort(outline[:, 1], kind="stable")
        line_x = np.interp(ys, outline[order, 1], outline[order, 0])
        hidden = xs[None, :] > line_x[:, None] - margin if side == "right" else xs[None, :] < line_x[:, None] + margin
        if not extend:
            hidden &= ((ys >= outline[:, 1].min()) & (ys <= outline[:, 1].max()))[:, None]
    else:
        order = np.argsort(outline[:, 0], kind="stable")
        line_y = np.interp(xs, outline[order, 0], outline[order, 1])
        hidden = ys[:, None] < line_y[None, :] + margin if side == "above" else ys[:, None] > line_y[None, :] - margin
        if not extend:
            hidden &= ((xs >= outline[:, 0].min()) & (xs <= outline[:, 0].max()))[None, :]
    return hidden


def normalize_clips(stroke: dict) -> list[dict]:
    """`clip_behind` may be an id, a {id|poly, side} object, or a list of either."""
    raw = stroke.get("clip_behind")
    if raw is None:
        return []
    items = raw if isinstance(raw, list) else [raw]
    out = []
    for item in items:
        clip = {"id": item} if isinstance(item, str) else dict(item)
        if "side" not in clip and "clip_side" in stroke:
            clip["side"] = stroke["clip_side"]
        out.append(clip)
    return out


# ---------------------------------------------------------------- raster layers

def _near_stroke_bodies(cov: np.ndarray, opts: dict) -> np.ndarray:
    """Pixels that belong to a real stroke or fill: within `reach` px of solid ink
    (coverage >= `solid`) that forms a body of at least `min_area` px. With
    `min_width`, solid ink thinner than that many px does not count as a body.
    Everything else is a faint construction line, a smudge or a speck."""
    solid = (cov >= float(opts.get("solid", 0.5))).astype(np.uint8)
    min_width = int(round(float(opts.get("min_width", 0))))
    if min_width > 1:
        solid = cv2.morphologyEx(solid, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (min_width, min_width)))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(solid, 8)
    min_area = float(opts.get("min_area", 200))
    body = np.isin(labels, [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= min_area])
    reach = int(round(float(opts.get("reach", 3)))) + (min_width // 2 if min_width > 1 else 0)
    if reach > 0:
        size = 2 * reach + 1
        body = cv2.dilate(body.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))).astype(bool)
    return body


def _gaps_in_fills(cov: np.ndarray, opts: dict) -> np.ndarray:
    """Pixels inside a filled area that the artist's fill left thin or bare:
    streaks and pinholes narrower than `max_width` px, in ink at least `min_body`
    px thick. The outer `margin` px of the fill keep the artist's own edge."""
    solid = (cov >= float(opts.get("solid", 0.5))).astype(np.uint8)
    ellipse = lambda d: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(1, int(round(d))),) * 2)
    closed = cv2.morphologyEx(solid, cv2.MORPH_CLOSE, ellipse(float(opts.get("max_width", 8)) + 1))
    body = cv2.morphologyEx(closed, cv2.MORPH_OPEN, ellipse(opts.get("min_body", 30)))
    margin = int(round(float(opts.get("margin", 2))))
    if margin > 0:
        body = cv2.erode(body, ellipse(2 * margin + 1))
    return body.astype(bool) & (cov < 1.0)


def raster_layer(spec: dict, size, source_path: Path):
    """Pixels reused from a key frame.

    Returns (rgb float HxWx3, alpha float HxW, removed bool HxW) where `removed`
    marks source ink that the masks and filters dropped.
    """
    width, height = size
    arr = load_rgba(source_path)
    if arr.shape[1] != width or arr.shape[0] != height:
        raise ValueError(f"raster source {source_path} is {arr.shape[1]}x{arr.shape[0]}, canvas is {width}x{height}")
    bg = detect_background(arr)
    rgb = arr[..., :3].astype(np.float32)
    if bg.transparent:
        alpha = arr[..., 3].astype(np.float32) / 255.0
    else:
        # Opaque art is copied exactly: the pixel's own color at full alpha
        # wherever it differs from the background. Edge pixels already hold the
        # artist's blend with the background, so the copy is seamless on it.
        dist = np.linalg.norm(rgb - np.array(bg.color, np.float32), axis=-1)
        alpha = (dist > OPAQUE_INK_TOL).astype(np.float32)
    original = alpha > 0.03

    if spec.get("min_component"):
        n, labels, stats, _ = cv2.connectedComponentsWithStats(original.astype(np.uint8), 8)
        small = np.isin(labels, [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] < spec["min_component"]])
        alpha[small] = 0
    if spec.get("drop_faint"):
        alpha[~_near_stroke_bodies(coverage(arr, bg), spec["drop_faint"])] = 0
    if spec.get("fill_gaps"):
        gaps = _gaps_in_fills(coverage(arr, bg), spec["fill_gaps"])
        if gaps.any():
            # Each gap pixel takes the color of the nearest solid ink.
            solid = coverage(arr, bg) >= float(spec["fill_gaps"].get("solid", 0.5))
            _, nearest = cv2.distanceTransformWithLabels((~solid).astype(np.uint8), cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
            ys, xs = np.nonzero(solid)
            lookup = np.zeros((nearest.max() + 1, 3), np.float32)
            lookup[nearest[ys, xs]] = rgb[ys, xs]
            rgb[gaps] = lookup[nearest[gaps]]
            alpha[gaps] = 1.0
    if spec.get("only_color"):
        target = np.array(spec["only_color"]["color"], np.float32)
        tol = float(spec["only_color"].get("tol", 60))
        alpha[np.linalg.norm(rgb - target, axis=-1) > tol] = 0

    whole = Region(0, 0, width, height, width, height)
    keep_rects, keep_polys = spec.get("keep") or [], spec.get("keep_polys") or []
    if keep_rects or keep_polys:
        keep = np.zeros((height, width), bool)
        for x0, y0, x1, y1 in keep_rects:
            keep[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)] = True
        for poly in keep_polys:
            keep |= polygon_mask(poly, whole)
        alpha[~keep] = 0
    for x0, y0, x1, y1 in spec.get("erase") or []:
        alpha[max(0, int(y0)):int(y1), max(0, int(x0)):int(x1)] = 0
    for poly in spec.get("erase_polys") or []:
        alpha[polygon_mask(poly, whole)] = 0

    if spec.get("recolor") is not None:
        if not bg.transparent:
            # Recoloring opaque art needs real coverage, not the exact-copy alpha.
            alpha = np.where(alpha > 0, coverage(arr, bg), 0.0).astype(np.float32)
        rgb = np.broadcast_to(np.array(spec["recolor"], np.float32), rgb.shape).copy()
    alpha = alpha * float(spec.get("opacity", 1.0))
    removed = original & (alpha <= 0.03)
    return rgb, alpha, removed


# ---------------------------------------------------------------- compositing

class Canvas:
    """Premultiplied RGBA float canvas."""

    def __init__(self, width: int, height: int, background: Background, seed: int):
        self.width, self.height, self.background = width, height, background
        self.rgb = np.zeros((height, width, 3), np.float32)
        self.alpha = np.zeros((height, width), np.float32)
        if not background.transparent:
            self.rgb[:] = np.array(background.color, np.float32)
            self.alpha[:] = 1.0
        self._seed = seed
        self._noise: dict[float, np.ndarray] = {}

    def noise(self, blur: float) -> np.ndarray:
        """Canvas-sized grain field with mean 0.5 and std 0.5, fixed by the seed."""
        key = round(float(blur), 3)
        if key not in self._noise:
            g = np.random.default_rng(self._seed).random((self.height, self.width)).astype(np.float32)
            if key > 0:
                g = cv2.GaussianBlur(g, (0, 0), key)
            self._noise[key] = (g - g.mean()) / max(float(g.std()), 1e-6) * 0.5 + 0.5
        return self._noise[key]

    def paint(self, slices, color, alpha: np.ndarray) -> None:
        """Source-over a flat color (or an rgb array) with per-pixel alpha."""
        a = np.clip(alpha, 0.0, 1.0)
        src = np.asarray(color, np.float32)
        self.rgb[slices] = src * a[..., None] + self.rgb[slices] * (1.0 - a[..., None])
        self.alpha[slices] = a + self.alpha[slices] * (1.0 - a)

    def to_rgba(self) -> np.ndarray:
        a = self.alpha[..., None]
        rgb = np.where(a > 1e-6, self.rgb / np.maximum(a, 1e-6), 0.0)
        out = np.concatenate([rgb, a * 255.0], axis=-1)
        return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def resolve_color(value, style: dict) -> tuple[int, int, int]:
    if value is None:
        value = style["color"]
    if isinstance(value, str):
        if value in style["colors"]:
            return tuple(int(v) for v in style["colors"][value])
        try:
            return parse_color(value)
        except ValueError:
            raise ValueError(f"unknown color {value!r}; style defines {sorted(style['colors'])}") from None
    return tuple(int(v) for v in value)


def resolve_path(path: str, doc_path: Path | None) -> Path:
    """Paths in a frame are relative to the job folder (cwd), else to the frame file."""
    tried = [Path(path)]
    if doc_path is not None:
        tried += [doc_path.parent / path, doc_path.parent.parent / path]
    for candidate in tried:
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"{path!r} not found; tried {[str(t) for t in tried]}")


def load_style(doc: dict, doc_path: Path | None, override: str | None = None) -> dict:
    style = json.loads(json.dumps(DEFAULT_STYLE))
    source = override if override is not None else doc.get("style")
    loaded = {}
    if isinstance(source, dict):
        loaded = source
    elif isinstance(source, str):
        loaded = json.loads(resolve_path(source, doc_path).read_text())
    for key, value in loaded.items():
        if isinstance(value, dict) and isinstance(style.get(key), dict) and key != "colors":
            style[key].update(value)
        else:
            style[key] = value
    if style["color"] not in style["colors"]:
        style["color"] = next(iter(style["colors"]))
    return style


def render_doc(doc: dict, doc_path: Path | None = None, style_override: str | None = None):
    """Render a validated stroke document. Returns (rgba uint8, Background, report dict)."""
    style = load_style(doc, doc_path, style_override)
    width, height = int(doc["canvas"]["width"]), int(doc["canvas"]["height"])
    background = Background.from_json(doc["canvas"].get("background"))
    canvas = Canvas(width, height, background, int(style.get("seed", 7)))
    strokes = doc.get("strokes", [])
    by_id = {s["id"]: s for s in strokes}
    items = [(float(l.get("z", 0)), i, "layer", l) for i, l in enumerate(doc.get("layers", []))]
    items += [(float(s.get("z", 1)), len(items) + i, "stroke", s) for i, s in enumerate(strokes)]
    report = {"layers": 0, "strokes": 0, "empty": [], "removed_ink": np.zeros((height, width), bool)}
    by_source: dict[str, list[np.ndarray]] = {}

    for _, _, kind, item in sorted(items, key=lambda t: (t[0], t[1])):
        if kind == "layer":
            source = resolve_path(item["source"], doc_path)
            rgb, alpha, removed = raster_layer(item, (width, height), source)
            canvas.paint((slice(None), slice(None)), rgb, alpha)
            # Ink is removed only if no layer reusing the same key kept it.
            dropped, kept = by_source.setdefault(str(source), [np.zeros((height, width), bool), np.zeros((height, width), bool)])
            dropped |= removed
            kept |= alpha > 0.03
            report["layers"] += 1
            continue
        made = fill_mask(item, style, (width, height)) if item["kind"] == "fill" else line_mask(item, style, (width, height))
        if made is None:
            report["empty"].append(item["id"])
            continue
        region, mask = made
        for clip in normalize_clips(item):
            mask = np.where(hidden_mask(clip, by_id, region), 0.0, mask)
        rough = float(item.get("edge_rough", style.get("edge_rough", 0.0)))
        if rough > 0:
            mask = roughen(mask, canvas.noise(0.6)[region.slices], rough)
        grain = dict(style["fill_grain"] if item["kind"] == "fill" else style["grain"])
        grain.update(item.get("grain") or {})
        noise = canvas.noise(grain["blur"])[region.slices]
        alpha = mask * np.clip(grain["lo"] + grain["amt"] * noise, 0.0, 1.0) * float(item.get("opacity", 1.0))
        if alpha.max() <= 0.02:
            report["empty"].append(item["id"])
        canvas.paint(region.slices, resolve_color(item.get("color"), style), alpha)
        report["strokes"] += 1
    for dropped, kept in by_source.values():
        report["removed_ink"] |= dropped & ~kept
    return canvas.to_rgba(), background, report


def render_file(frame_path, out_path, style_override: str | None = None, removed_out=None) -> str:
    from .schema import load_frame

    frame_path = Path(frame_path)
    doc = load_frame(frame_path)
    rgba, background, report = render_doc(doc, frame_path, style_override)
    save_rgba(rgba, out_path, background)
    lines = [
        str(out_path),
        f"  {rgba.shape[1]}x{rgba.shape[0]} {'transparent' if background.transparent else 'opaque ' + str(background.color)}; "
        f"{report['layers']} raster layer(s), {report['strokes']} stroke(s)",
    ]
    if report["empty"]:
        lines.append(f"  WARNING: nothing visible drawn for: {', '.join(report['empty'])} (off canvas or fully clipped)")
    if removed_out and report["layers"]:
        _save_removed(doc, frame_path, report["removed_ink"], removed_out)
        lines.append(f"  removed-ink view: {removed_out} ({int(report['removed_ink'].sum())} px of key-frame ink dropped, shown in red)")
    return "\n".join(lines)


def _save_removed(doc: dict, frame_path: Path, removed: np.ndarray, out) -> None:
    """Show what the raster masks dropped: kept key ink in grey, removed ink in red."""
    from PIL import Image

    height, width = removed.shape
    img = np.full((height, width, 3), 255, np.float32)
    for layer in doc.get("layers", []):
        arr = load_rgba(resolve_path(layer["source"], frame_path))
        cov = coverage(arr, detect_background(arr))[..., None]
        img = img * (1 - cov) + np.array([150, 150, 150], np.float32) * cov
    img[removed] = [225, 30, 30]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img.astype(np.uint8)).save(out)
