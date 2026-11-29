"""Validate stroke documents: JSON schema plus the checks a schema can't express."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import jsonschema

SCHEMA_PATH = Path(__file__).with_name("frame.schema.json")


class FrameError(ValueError):
    """A stroke document is invalid. The message lists every problem found."""


@lru_cache(maxsize=1)
def schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text())


def problems(doc) -> list[str]:
    """Every problem in a stroke document, as human-readable lines."""
    validator = jsonschema.Draft202012Validator(schema())
    found = []
    for err in sorted(validator.iter_errors(doc), key=lambda e: list(e.absolute_path)):
        where = "/".join(str(p) for p in err.absolute_path) or "(document)"
        found.append(f"{where}: {err.message}")
    if found:
        return found

    width, height = doc["canvas"]["width"], doc["canvas"]["height"]
    strokes = doc.get("strokes", [])
    ids = [s["id"] for s in strokes]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        found.append(f"strokes: id {dup!r} is used more than once")
    by_id = {s["id"]: s for s in strokes}
    for s in strokes:
        where = f"stroke {s['id']!r}"
        if s["kind"] == "fill" and len(s["points"]) < 3:
            found.append(f"{where}: a fill needs at least 3 points")
        if "widths" in s and len(s["widths"]) != len(s["points"]):
            found.append(f"{where}: widths has {len(s['widths'])} values for {len(s['points'])} points")
        xs = [p[0] for p in s["points"]]
        ys = [p[1] for p in s["points"]]
        if max(xs) < 0 or min(xs) > width or max(ys) < 0 or min(ys) > height:
            found.append(f"{where}: entirely outside the {width}x{height} canvas")
        raw = s.get("clip_behind")
        for clip in ([] if raw is None else raw if isinstance(raw, list) else [raw]):
            ref_id = clip if isinstance(clip, str) else clip.get("id")
            if ref_id is None:
                continue
            if ref_id == s["id"]:
                found.append(f"{where}: clip_behind refers to itself")
                continue
            ref = by_id.get(ref_id)
            if ref is None:
                found.append(f"{where}: clip_behind refers to unknown stroke {ref_id!r}")
                continue
            side = (clip.get("side") if isinstance(clip, dict) else None) or s.get("clip_side")
            is_closed = ref["kind"] == "fill" or ref.get("closed", False)
            if not is_closed and side not in ("left", "right", "above", "below"):
                found.append(
                    f"{where}: {ref_id!r} is an open line, so say which side of it hides this stroke: "
                    f'"clip_side": "left" | "right" | "above" | "below"'
                )
            if ref.get("z", 1) < s.get("z", 1):
                found.append(f"{where}: passes behind {ref_id!r} but has a higher z ({s.get('z', 1)} > {ref.get('z', 1)})")
    for i, layer in enumerate(doc.get("layers", [])):
        for key in ("keep", "erase"):
            for rect in layer.get(key, []):
                if rect[2] <= rect[0] or rect[3] <= rect[1]:
                    found.append(f"layer {i}: {key} rect {rect} is empty; use [x0, y0, x1, y1] with x1 > x0 and y1 > y0")
    return found


def validate(doc) -> None:
    found = problems(doc)
    if found:
        raise FrameError("invalid stroke document:\n  - " + "\n  - ".join(found))


def load_frame(path) -> dict:
    path = Path(path)
    try:
        doc = json.loads(path.read_text())
    except json.JSONDecodeError as err:
        raise FrameError(f"{path}: not valid JSON ({err})") from None
    found = problems(doc)
    if found:
        raise FrameError(f"{path}: invalid stroke document:\n  - " + "\n  - ".join(found))
    return doc
