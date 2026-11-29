"""Exact ink positions along rows or columns, for landing strokes on existing lines."""
from __future__ import annotations

import numpy as np

from .imgio import coverage, detect_background, load_rgba


def parse_positions(text: str) -> list[int]:
    """'985,1000,1050' or 'a:b:step' (inclusive start, exclusive end), or a mix."""
    out: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" in part:
            bits = [int(b) for b in part.split(":")]
            if len(bits) not in (2, 3) or (len(bits) == 3 and bits[2] <= 0):
                raise ValueError(f"bad range {part!r}; use start:end or start:end:step")
            out.extend(range(bits[0], bits[1], bits[2] if len(bits) == 3 else 1))
        else:
            out.append(int(part))
    return out


def runs(line: np.ndarray, min_run: int) -> list[tuple[int, int]]:
    """(start, end) of each run of True, both inclusive."""
    padded = np.concatenate([[False], line, [False]])
    edges = np.flatnonzero(padded[1:] != padded[:-1])
    return [(int(a), int(b) - 1) for a, b in zip(edges[::2], edges[1::2]) if b - a >= min_run]


def measure(path, rows=None, cols=None, span=None, threshold: float = 0.35, min_run: int = 2) -> tuple[str, list[dict]]:
    arr = load_rgba(path)
    height, width = arr.shape[:2]
    cov = coverage(arr, detect_background(arr))
    ink = cov >= threshold
    results, lines = [], []
    axis, positions = ("row", rows) if rows else ("col", cols)
    limit, extent = (height, width) if axis == "row" else (width, height)
    lo, hi = (0, extent) if span is None else (max(0, int(span[0])), min(extent, int(span[1])))
    along, across = ("y", "x") if axis == "row" else ("x", "y")
    lines.append(f"{path}: ink runs per {axis} ({across} from {lo} to {hi}, coverage >= {threshold}); ends are inclusive")
    for pos in positions:
        if not 0 <= pos < limit:
            lines.append(f"  {along}={pos}: outside the image")
            continue
        line = ink[pos, lo:hi] if axis == "row" else ink[lo:hi, pos]
        found = []
        for a, b in runs(line, min_run):
            a, b = a + lo, b + lo
            px = arr[pos, a:b + 1, :3] if axis == "row" else arr[a:b + 1, pos, :3]
            found.append({"start": a, "end": b, "center": round((a + b) / 2, 1), "width": b - a + 1,
                          "rgb": [int(v) for v in px.mean(axis=0).round()]})
        results.append({along: pos, "runs": found})
        if not found:
            lines.append(f"  {along}={pos}: no ink")
        else:
            lines.append(f"  {along}={pos}: " + "  ".join(
                f"{across}={r['start']}-{r['end']} (center {r['center']:g}, width {r['width']}, rgb {tuple(r['rgb'])})" for r in found))
    return "\n".join(lines), results
