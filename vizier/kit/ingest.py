"""Understand an input frame: background, ink colors, stroke width, fills, stray marks.

Writes ingest.json and a first-guess style.json. The guesses are a starting
point for the agent to tune against the artist's pixels, not ground truth.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
from skimage.morphology import skeletonize

from .imgio import Background, coverage, detect_background, load_rgba


def color_name(rgb) -> str:
    r, g, b = (int(v) for v in rgb)
    mx, mn = max(r, g, b), min(r, g, b)
    if mx < 70:
        return "black"
    if mx - mn < 28:
        return "white" if mx > 215 else "grey"
    hsv = cv2.cvtColor(np.uint8([[[r, g, b]]]), cv2.COLOR_RGB2HSV)[0, 0]
    hue = int(hsv[0]) * 2
    for limit, name in ((15, "red"), (42, "orange"), (70, "yellow"), (165, "green"), (200, "cyan"),
                        (255, "blue"), (305, "purple"), (345, "pink"), (361, "red")):
        if hue < limit:
            return name
    return "red"


def palette(rgb_pixels: np.ndarray, max_colors: int = 6, merge_dist: float = 30.0) -> list[dict]:
    """Dominant ink colors with their share of the sampled pixels, most common first."""
    if len(rgb_pixels) == 0:
        return []
    rng = np.random.default_rng(0)
    sample = rgb_pixels if len(rgb_pixels) <= 60000 else rgb_pixels[rng.choice(len(rgb_pixels), 60000, replace=False)]
    sample = sample.astype(np.float32)
    k = min(max_colors, len(np.unique(sample.astype(np.uint8), axis=0)))
    if k <= 1:
        return [{"rgb": [int(v) for v in sample.mean(axis=0).round()], "share": 1.0}]
    cv2.setRNGSeed(0)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.5)
    _, labels, centers = cv2.kmeans(sample, k, None, criteria, 4, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.ravel(), minlength=k).astype(np.float64)
    groups: list[list[int]] = []
    for i in np.argsort(-counts):
        for group in groups:
            if np.linalg.norm(centers[i] - centers[group[0]]) < merge_dist:
                group.append(i)
                break
        else:
            groups.append([i])
    out = []
    for group in groups:
        weight = counts[group].sum()
        mean = (centers[group] * counts[group][:, None]).sum(axis=0) / weight
        if weight / counts.sum() >= 0.004:
            out.append({"rgb": [int(v) for v in mean.round()], "share": round(float(weight / counts.sum()), 4)})
    return sorted(out, key=lambda c: -c["share"])


def _drop_background_blends(colors: list[dict], background) -> list[dict]:
    """On opaque art, soft edges and grain give colors partway between an ink and the
    background. They are not inks: fold each into the ink it is a blend of."""
    bg = np.array(background, np.float32)
    kept: list[dict] = []
    for c in colors:  # most common first
        rgb = np.array(c["rgb"], np.float32)
        for k in kept:
            ink = np.array(k["rgb"], np.float32) - bg
            t = float((rgb - bg) @ ink / max(float(ink @ ink), 1e-6))
            if 0.0 < t < 0.92 and np.linalg.norm(rgb - (bg + t * ink)) < 22:
                k["share"] = round(k["share"] + c["share"], 4)
                break
        else:
            kept.append(dict(c))
    return kept


def _bbox(mask: np.ndarray):
    if not mask.any():
        return None
    ys, xs = np.nonzero(mask)
    return [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]


def analyze(path) -> dict:
    arr = load_rgba(path)
    height, width = arr.shape[:2]
    bg = detect_background(arr)
    cov = coverage(arr, bg)
    ink = cov >= 0.35
    info: dict = {
        "file": str(path),
        "width": width,
        "height": height,
        "background": {"type": "transparent" if bg.transparent else "opaque", "color": bg.to_json()},
        "ink_bbox": _bbox(ink),
        "ink_fraction": round(float(ink.mean()), 5),
    }
    if not ink.any():
        info["warning"] = "no ink found"
        return info

    dist = cv2.distanceTransform(ink.astype(np.uint8), cv2.DIST_L2, 5)
    skeleton = skeletonize(ink)
    widths = 2.0 * dist[skeleton] - 1.0
    stroke_width = float(np.median(widths))
    # Filled shapes are far thicker than a line. Find them, then re-measure lines without them.
    thick = dist > 1.25 * stroke_width
    n, labels, stats, _ = cv2.connectedComponentsWithStats(thick.astype(np.uint8), 8)
    fills = []
    fill_region = np.zeros_like(ink)
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] < 4 * stroke_width**2:
            continue
        grow = int(np.ceil(dist[labels == i].max())) + 2
        blob = cv2.dilate((labels == i).astype(np.uint8), np.ones((3, 3), np.uint8), iterations=grow).astype(bool) & ink
        fill_region |= blob
        fills.append({"bbox": _bbox(blob), "area": int(blob.sum()),
                      "rgb": [int(v) for v in arr[..., :3][labels == i].mean(axis=0).round()]})
    line_widths = 2.0 * dist[skeleton & ~fill_region] - 1.0
    if len(line_widths) > 50:
        stroke_width = float(np.median(line_widths))
    info["stroke_width"] = round(stroke_width, 1)
    info["stroke_width_range"] = [round(float(np.percentile(line_widths, q)), 1) for q in (10, 90)] if len(line_widths) > 50 else None
    info["fills"] = sorted(fills, key=lambda f: -f["area"])[:20]

    core = dist >= max(1.5, 0.3 * stroke_width)
    colors = palette(arr[..., :3][core if core.any() else ink])
    if not bg.transparent:
        colors = _drop_background_blends(colors, bg.color)
    used: dict[str, int] = {}
    for c in colors:
        base = color_name(c["rgb"])
        used[base] = used.get(base, 0) + 1
        c["name"] = base if used[base] == 1 else f"{base}{used[base]}"
    info["ink_colors"] = colors

    # Line character: how solid the ink is inside a stroke, and how much it varies (grain).
    if bg.transparent:
        density = cov[core]
    else:
        main = np.array(colors[0]["rgb"], np.float32) - np.array(bg.color, np.float32)
        rel = arr[..., :3][core].astype(np.float32) - np.array(bg.color, np.float32)
        density = np.clip(rel @ main / max(float(main @ main), 1e-6), 0, 1.5)
    info["ink_density"] = {"mean": round(float(density.mean()), 3), "std": round(float(density.std()), 3)}

    # Faint ink: construction lines and rough passes that are lighter than the main line.
    faint = (cov > 0.06) & (cov < 0.35)
    near_solid = cv2.dilate(ink.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    faint_alone = faint & ~near_solid
    info["faint_ink"] = {
        "fraction_of_ink": round(float(faint_alone.sum() / max(1, ink.sum())), 4),
        "bbox": _bbox(faint_alone),
        "note": "light marks away from solid lines: construction lines, rough passes or smudges",
    }

    # Stray marks: small isolated specks, and marks whose color is off the palette.
    anything = cov > 0.06
    n, labels, stats, _ = cv2.connectedComponentsWithStats(anything.astype(np.uint8), 8)
    main_colors = np.array([c["rgb"] for c in colors if c["share"] >= 0.03] or [colors[0]["rgb"]], np.float32)
    strays = []
    speck_area = max(30.0, 1.5 * stroke_width**2)
    for i in range(1, n):
        area = int(stats[i, cv2.CC_STAT_AREA])
        x, y, w, h = (int(stats[i, k]) for k in (cv2.CC_STAT_LEFT, cv2.CC_STAT_TOP, cv2.CC_STAT_WIDTH, cv2.CC_STAT_HEIGHT))
        component = labels[y:y + h, x:x + w] == i
        mean_rgb = arr[y:y + h, x:x + w, :3][component].mean(axis=0)
        off_palette = float(np.linalg.norm(main_colors - mean_rgb, axis=1).min()) > 70 and bg.transparent
        if area < speck_area or (off_palette and area < 0.02 * anything.sum()):
            strays.append({"bbox": [x, y, x + w, y + h], "area": area, "rgb": [int(v) for v in mean_rgb.round()],
                           "why": "off-palette color" if off_palette and area >= speck_area else "small speck"})
    info["stray_marks"] = {"count": len(strays), "items": sorted(strays, key=lambda s: -s["area"])[:25]}
    return info


def estimate_style(info: dict) -> dict:
    """A first-guess style.json from an ingest result."""
    colors = {}
    for c in info.get("ink_colors", []):
        colors[c["name"]] = c["rgb"]
    if not colors:
        colors = {"ink": [30, 30, 30]}
    main = next(iter(colors))
    density = info.get("ink_density", {"mean": 0.9, "std": 0.1})
    amt = float(np.clip(2 * density["std"], 0.06, 0.6))
    lo = float(np.clip(min(density["mean"], 1.0) - amt / 2, 0.3, 1.0 - amt / 2))
    return {
        "source": info["file"],
        "background": info["background"]["color"],
        "colors": colors,
        "color": main,
        "width": round(info.get("stroke_width", 12)),
        "taper": [0.55, 0.55],
        "taper_length": round(2 * info.get("stroke_width", 12)),
        "edge_blur": 0.6,
        "fill_edge_blur": 1.2,
        "grain": {"lo": round(lo, 2), "amt": round(amt, 2), "blur": 0.7},
        "fill_grain": {"lo": round(min(0.95, lo + 0.1), 2), "amt": round(amt / 2, 2), "blur": 0.7},
        "wobble": 0.0,
        "seed": 7,
    }


def ingest(path, out, style_out=None) -> str:
    info = analyze(path)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(info, indent=2) + "\n")
    lines = [str(out)]
    bg = info["background"]
    lines.append(f"  {info['width']}x{info['height']}, background {bg['type']}" + (f" {tuple(bg['color'])}" if bg["color"] else ""))
    if "warning" in info:
        lines.append(f"  WARNING: {info['warning']}")
        return "\n".join(lines)
    lines.append(f"  ink bbox {info['ink_bbox']}, stroke width ~{info['stroke_width']}px (10-90%: {info['stroke_width_range']})")
    lines.append("  ink colors: " + ", ".join(f"{c['name']} {tuple(c['rgb'])} {c['share']:.0%}" for c in info["ink_colors"]))
    lines.append(f"  fills: {len(info['fills'])}" + "".join(f"\n    bbox {f['bbox']} area {f['area']} rgb {tuple(f['rgb'])}" for f in info["fills"][:8]))
    lines.append(f"  ink density mean {info['ink_density']['mean']} std {info['ink_density']['std']}")
    lines.append(f"  faint ink away from solid lines: {info['faint_ink']['fraction_of_ink']:.1%} of ink, bbox {info['faint_ink']['bbox']}")
    lines.append(f"  stray marks: {info['stray_marks']['count']}" + "".join(
        f"\n    {s['why']}: bbox {s['bbox']} area {s['area']} rgb {tuple(s['rgb'])}" for s in info["stray_marks"]["items"][:6]))
    if style_out:
        Path(style_out).parent.mkdir(parents=True, exist_ok=True)
        Path(style_out).write_text(json.dumps(estimate_style(info), indent=2) + "\n")
        lines.append(f"  style estimate: {style_out} (a first guess: tune width, grain and colors against the key)")
    return "\n".join(lines)
