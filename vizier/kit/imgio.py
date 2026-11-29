"""Loading images and separating ink from background.

Artists' frames come in two forms: transparent PNGs (ink carried by the alpha
channel) and opaque exports on a flat background color. Everything in the kit
works on an RGBA array plus a `Background`, so both forms behave the same.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

# An opaque pixel counts as ink once it is this far (RGB distance) from the background.
OPAQUE_INK_TOL = 10.0
# Distance from the background at which an opaque pixel counts as fully covered.
OPAQUE_FULL_DIST = 80.0


@dataclass(frozen=True)
class Background:
    """`color` is None for a transparent image, else the flat RGB background."""

    color: tuple[int, int, int] | None

    @property
    def transparent(self) -> bool:
        return self.color is None

    def to_json(self):
        return None if self.color is None else list(self.color)

    @staticmethod
    def from_json(value) -> "Background":
        return Background(None if value is None else tuple(int(v) for v in value))


def load_rgba(path: str | Path) -> np.ndarray:
    """Load any image as an HxWx4 uint8 array."""
    with Image.open(path) as im:
        return np.array(im.convert("RGBA"))


def save_rgba(arr: np.ndarray, path: str | Path, background: Background | None = None) -> None:
    """Save an RGBA array as an RGBA PNG. With an opaque background the frame is
    flattened onto it first, so every pixel is fully opaque, as in the artist's export."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if background is not None and not background.transparent:
        rgb = flatten(arr, background.color)
        arr = np.dstack([rgb, np.full(rgb.shape[:2], 255, np.uint8)])
    Image.fromarray(arr, "RGBA").save(path)


def detect_background(arr: np.ndarray) -> Background:
    """Transparent if a meaningful share of pixels is see-through, else the dominant border color."""
    alpha = arr[..., 3]
    if (alpha < 250).mean() > 0.02:
        return Background(None)
    border = np.concatenate([arr[0, :, :3], arr[-1, :, :3], arr[:, 0, :3], arr[:, -1, :3]])
    colors, counts = np.unique(border, axis=0, return_counts=True)
    r, g, b = colors[counts.argmax()]
    return Background((int(r), int(g), int(b)))


def coverage(arr: np.ndarray, background: Background) -> np.ndarray:
    """Ink coverage per pixel in [0, 1]: alpha for transparent art, color distance for opaque."""
    if background.transparent:
        return arr[..., 3].astype(np.float32) / 255.0
    dist = np.linalg.norm(arr[..., :3].astype(np.float32) - np.array(background.color, np.float32), axis=-1)
    cov = (dist - OPAQUE_INK_TOL) / (OPAQUE_FULL_DIST - OPAQUE_INK_TOL)
    return np.clip(cov, 0.0, 1.0)


def ink_mask(arr: np.ndarray, background: Background, threshold: float = 0.35) -> np.ndarray:
    """Boolean mask of pixels that are solidly ink."""
    return coverage(arr, background) >= threshold


def flatten(arr: np.ndarray, color=(255, 255, 255)) -> np.ndarray:
    """Composite RGBA over a flat color, returning RGB uint8."""
    a = arr[..., 3:4].astype(np.float32) / 255.0
    rgb = arr[..., :3].astype(np.float32) * a + np.array(color, np.float32) * (1.0 - a)
    return np.clip(rgb + 0.5, 0, 255).astype(np.uint8)


def parse_color(text: str) -> tuple[int, int, int]:
    """Parse 'r,g,b' or '#rrggbb'."""
    text = text.strip()
    if text.startswith("#") and len(text) == 7:
        return tuple(int(text[i : i + 2], 16) for i in (1, 3, 5))
    parts = [int(p) for p in text.replace(" ", "").split(",")]
    if len(parts) != 3 or not all(0 <= p <= 255 for p in parts):
        raise ValueError(f"expected r,g,b or #rrggbb, got {text!r}")
    return tuple(parts)
