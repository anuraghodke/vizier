"""Animated previews, and an annotated view of a frame's stroke control points."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import views
from .imgio import detect_background, flatten, load_rgba
from .render import centerline, render_doc
from .schema import load_frame


def preview(paths, out, durations=None, width: int = 800, background=None) -> str:
    """GIF of the frames in order. `durations` is one hold per frame in ms, or a single value."""
    if not paths:
        raise ValueError("preview needs at least one frame")
    durations = durations or [120]
    if len(durations) == 1:
        durations = durations * len(paths)
    if len(durations) != len(paths):
        raise ValueError(f"{len(durations)} durations for {len(paths)} frames; give one per frame or a single value")
    frames = []
    first_size = None
    for p in paths:
        arr = load_rgba(p)
        if first_size is None:
            first_size = arr.shape[:2]
        elif arr.shape[:2] != first_size:
            raise ValueError(f"{p} is {arr.shape[1]}x{arr.shape[0]}, the first frame is {first_size[1]}x{first_size[0]}")
        bg = detect_background(arr)
        backdrop = background or ((255, 255, 255) if bg.transparent else bg.color)
        im = Image.fromarray(flatten(arr, backdrop))
        frames.append(im.resize((width, max(1, round(im.height * width / im.width))), Image.LANCZOS))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, disposal=1, optimize=False)
    return f"{out}\n  {len(frames)} frames, holds {durations} ms, {frames[0].width}x{frames[0].height}"


def points(frame_path, out, crop=None, scale=None, grid=None, only=None) -> str:
    """The rendered frame with every stroke's control points and id drawn on a grid."""
    frame_path = Path(frame_path)
    doc = load_frame(frame_path)
    rgba, background, _ = render_doc(doc, frame_path)
    backdrop = (255, 255, 255) if background.transparent else background.color
    crop = views.clamp_crop(crop or views.full_crop(rgba), rgba.shape[1], rgba.shape[0])
    scale = scale or views.auto_scale(crop)
    step = grid or views.auto_grid(scale)
    x0, y0, x1, y1 = crop
    dark = views.is_dark(backdrop)
    # Dim the artwork so the markers read clearly on top of it.
    rgb = flatten(rgba, backdrop).astype(np.float32)
    rgb = (rgb * 0.55 + np.array(backdrop, np.float32) * 0.45).astype(np.uint8)
    im = views.crop_scale(rgb, crop, scale)
    if step > 0:
        views.draw_grid(im, crop, scale, step, dark)
    d = ImageDraw.Draw(im, "RGBA")
    f = views.font(12)
    palette = [(255, 80, 60), (40, 170, 255), (60, 200, 90), (255, 190, 30), (220, 90, 255), (0, 210, 200)]
    shown = 0
    for i, stroke in enumerate(doc.get("strokes", [])):
        if only and stroke["id"] not in only and stroke.get("part") not in only:
            continue
        pts = np.asarray(stroke["points"], float)
        if pts[:, 0].max() < x0 or pts[:, 0].min() > x1 or pts[:, 1].max() < y0 or pts[:, 1].min() > y1:
            continue
        color = palette[i % len(palette)]
        curve = (centerline(stroke) - [x0, y0]) * scale
        d.line([tuple(p) for p in curve], fill=color + (230,), width=1)
        for j, (x, y) in enumerate((pts - [x0, y0]) * scale):
            r = 4 if j == 0 else 3
            d.ellipse((x - r, y - r, x + r, y + r), outline=color + (255,), fill=color + (255,) if j == 0 else None, width=2)
        lx, ly = (pts[0] - [x0, y0]) * scale
        box = d.textbbox((lx + 6, ly - 14), stroke["id"], font=f)
        d.rectangle((box[0] - 1, box[1] - 1, box[2] + 1, box[3] + 1), fill=(0, 0, 0, 190) if dark else (255, 255, 255, 215))
        d.text((lx + 6, ly - 14), stroke["id"], fill=color, font=f)
        shown += 1
    im = views.caption(im, f"{frame_path.name}: control points (filled dot = first point)", dark)
    views._save(im, out)
    return f"{out}\n  {shown} stroke(s) shown\n  {views.describe(crop, scale, step)}{views._size_warning(im)}"
