"""Split a layered PSD (Photoshop, or Procreate's PSD export) into one full-canvas PNG per layer."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import imgio

THUMB = 320
# Alpha above this counts as a drawn pixel when measuring a layer's extent.
DRAWN = 8


def _pixels(layer, opacity: float, width: int, height: int) -> np.ndarray:
    """The layer on a full transparent canvas, with its own and its groups' opacity in the alpha."""
    canvas = np.zeros((height, width, 4), np.uint8)
    image = layer.topil()
    if image is None:  # an empty or adjustment layer
        return canvas
    art = np.array(image.convert("RGBA"))
    left, top = layer.left, layer.top
    x0, y0 = max(left, 0), max(top, 0)
    x1, y1 = min(left + art.shape[1], width), min(top + art.shape[0], height)
    if x1 <= x0 or y1 <= y0:
        return canvas
    art = art[y0 - top : y1 - top, x0 - left : x1 - left].copy()
    art[..., 3] = np.round(art[..., 3] * opacity)
    canvas[y0:y1, x0:x1] = art
    return canvas


def _unsupported(layer) -> list[str]:
    """Features of a layer that a plain PNG stack does not reproduce."""
    notes = []
    blend = getattr(layer.blend_mode, "name", str(layer.blend_mode)).lower()
    if blend not in ("normal", "pass_through"):
        notes.append(f"blend mode {blend}")
    if layer.has_mask():
        notes.append("layer mask")
    if getattr(layer, "clipping", False):
        notes.append("clipping mask")
    return notes


def _sheet(entries: list[dict], folder: Path, width: int, height: int, cols: int = 5) -> str:
    th = max(1, round(THUMB * height / width))
    rows = -(-len(entries) // cols)
    sheet = Image.new("RGB", (cols * (THUMB + 4), rows * (th + 22)), (200, 200, 200))
    draw = ImageDraw.Draw(sheet)
    for i, entry in enumerate(entries):
        x, y = (i % cols) * (THUMB + 4), (i // cols) * (th + 22)
        with Image.open(folder / entry["file"]) as im:
            small = im.resize((THUMB, th), Image.LANCZOS)
        sheet.paste((255, 255, 255), (x, y, x + THUMB, y + th))
        sheet.paste(small, (x, y), small)
        draw.text((x + 2, y + th + 4), entry["id"] + ("" if entry["visible"] else "  HIDDEN"), fill=(160, 0, 0))
    path = folder / "sheet.png"
    sheet.save(path)
    return str(path)


def split_layers(psd: str | Path, out: str | Path) -> str:
    """Write <out>/<id>.png for every layer, plus index.json and sheet.png. Returns a printed summary.

    An id is the layer's position in the file, outermost group first, counted from the
    back: "1_2_0" is the first layer of the third item of the second item. Names are not
    used as ids because artists reuse them ("Layer 4").
    """
    from psd_tools import PSDImage

    if not Path(psd).is_file():
        raise FileNotFoundError(f"no such file: {psd}")
    doc = PSDImage.open(psd)
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    entries: list[dict] = []

    def walk(group, path, names, visible, opacity, inherited):
        for i, layer in enumerate(group):
            here = [*path, i]
            shown = visible and layer.visible
            alpha = opacity * layer.opacity / 255
            notes = inherited + _unsupported(layer)
            if layer.is_group():
                walk(layer, here, [*names, layer.name], shown, alpha, notes)
                continue
            art = _pixels(layer, alpha, doc.width, doc.height)
            ident = "_".join(map(str, here))
            imgio.save_rgba(art, folder / f"{ident}.png")
            ys, xs = np.where(art[..., 3] > DRAWN)
            bbox = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1] if len(xs) else None
            entries.append(
                {
                    "id": ident,
                    "file": f"{ident}.png",
                    "name": layer.name,
                    "group": "/".join(names),
                    "visible": bool(shown),
                    "opacity": round(alpha, 3),
                    "bbox": bbox,
                    "unsupported": notes,
                }
            )

    walk(doc, [], [], True, 1.0, [])
    if not entries:
        raise ValueError(f"{psd} has no layers; export it as a layered PSD")
    index = {"source": Path(psd).name, "canvas": {"width": doc.width, "height": doc.height}, "layers": entries}
    (folder / "index.json").write_text(json.dumps(index, indent=2) + "\n")

    lines = [
        f"{folder / 'index.json'}",
        f"  {len(entries)} layers, {doc.width}x{doc.height}, listed back to front",
        f"  contact sheet: {_sheet(entries, folder, doc.width, doc.height)}",
    ]
    for e in entries:
        where = f"{e['group']}/{e['name']}" if e["group"] else e["name"]
        flags = ("" if e["visible"] else "  HIDDEN") + ("" if e["bbox"] else "  EMPTY")
        if e["unsupported"]:
            flags += f"  NOT REPRODUCED: {', '.join(e['unsupported'])}"
        lines.append(f"  {e['id']:<12} {where}  bbox {e['bbox']}{flags}")
    return "\n".join(lines)
