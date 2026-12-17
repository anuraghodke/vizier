"""`vizier-kit <command>`: every command writes a file and prints its path plus a short summary."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import imgio
from .views import TINTS


def _default_out(tool: str, source, suffix: str = "", ext: str = ".png", crop=None) -> str:
    """work/<tool>_<name>[_<crop>]<suffix><ext>, relative to the current folder."""
    tag = "" if crop is None else "_" + "_".join(str(int(v)) for v in crop)
    return str(Path("work") / f"{tool}_{Path(source).stem}{tag}{suffix}{ext}")


def _poly(text: str) -> list[list[float]]:
    """'x,y x,y x,y ...' -> [[x, y], ...]"""
    pts = [[float(v) for v in pair.split(",")] for pair in text.split()]
    if len(pts) < 3 or any(len(p) != 2 for p in pts):
        raise argparse.ArgumentTypeError(f"polygon needs at least 3 'x,y' points, got {text!r}")
    return pts


def _add_view_args(p) -> None:
    p.add_argument("--crop", nargs=4, type=int, metavar=("X0", "Y0", "X1", "Y1"), help="region in source pixels (default: whole image)")
    p.add_argument("--scale", type=float, help="zoom factor (default: fit the longest side to 1568px)")
    p.add_argument("--grid", type=int, help="grid step in source pixels; 0 for none (default: chosen from the scale)")
    p.add_argument("-o", "--out", help="output PNG (default: work/<command>_<name>.png)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vizier-kit", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest", help="describe an input frame: background, ink colors, stroke width, fills, stray marks")
    p.add_argument("png")
    p.add_argument("-o", "--out", help="default: work/ingest_<name>.json")
    p.add_argument("--style-out", help="also write a first-guess style.json here")

    p = sub.add_parser("layers", help="split a layered PSD into one full-canvas PNG per layer, plus an index and a contact sheet")
    p.add_argument("psd")
    p.add_argument("-o", "--out", help="output folder (default: work/layers_<name>)")

    p = sub.add_parser("psd", help="write frames as a layered PSD, one layer per frame, for Procreate or Photoshop")
    p.add_argument("frames", nargs="+", help="transparent PNGs in playing order")
    p.add_argument("--background", type=imgio.parse_color, help="r,g,b or #rrggbb: flat color on its own bottom layer")
    p.add_argument("--match", help="the artist's own PSD: copy its color profile and convert the frames to it")
    p.add_argument("--name", default="Frame", help="layer name, numbered: 'Tiger' gives Tiger 01, Tiger 02, ...")
    p.add_argument("-o", "--out", default="out/frames.psd")

    p = sub.add_parser("brush", help="paint flat chisel-brush strokes from a JSON list of marks")
    p.add_argument("marks")
    p.add_argument("-o", "--out", help="default: work/brush_<name>.png")

    p = sub.add_parser("view", help="gridded zoom with absolute coordinate labels")
    p.add_argument("png")
    _add_view_args(p)

    p = sub.add_parser("overlay", help="candidate tinted over base on a grid; the main alignment check")
    p.add_argument("base")
    p.add_argument("candidate")
    _add_view_args(p)
    p.add_argument("--tint", default="blue", choices=sorted(TINTS))
    p.add_argument("--base-tint", default="red", choices=sorted(TINTS))
    p.add_argument("--on", default="white", choices=["white", "original"],
                   help="white: both as tints, overlap turns dark (default). original: base in its own colors")

    p = sub.add_parser("onion", help="2-5 frames tinted differently in one view, earliest first")
    p.add_argument("frames", nargs="+")
    _add_view_args(p)

    p = sub.add_parser("measure", help="ink runs along rows or columns: exact line edges and centers")
    p.add_argument("png")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--rows", help="y values: '985,1000' or 'start:end:step'")
    g.add_argument("--cols", help="x values: '820,840' or 'start:end:step'")
    p.add_argument("--xrange", nargs=2, type=int, metavar=("A", "B"), help="with --rows: only look between these x")
    p.add_argument("--yrange", nargs=2, type=int, metavar=("A", "B"), help="with --cols: only look between these y")
    p.add_argument("--threshold", type=float, default=0.35, help="ink coverage that counts as ink (default 0.35)")
    p.add_argument("--min-run", type=int, default=2)
    p.add_argument("-o", "--out", help="also write the runs as JSON here")

    p = sub.add_parser("render", help="render a stroke document to a PNG")
    p.add_argument("frame")
    p.add_argument("-o", "--out", help="default: work/render_<name>.png")
    p.add_argument("--style", help="style.json to use instead of the one the frame names")
    p.add_argument("--removed-out", help="where to write the removed-ink view (default: work/removed_<name>.png)")

    p = sub.add_parser("validate", help="check a stroke document without rendering it")
    p.add_argument("frame")

    p = sub.add_parser("points", help="rendered frame with stroke control points and ids, on a grid")
    p.add_argument("frame")
    _add_view_args(p)
    p.add_argument("--only", nargs="+", help="only these stroke ids or part names")

    p = sub.add_parser("reuse", help="pull the unchanged parts of a key frame out as a raster layer")
    p.add_argument("key")
    p.add_argument("--keep", nargs=4, type=float, action="append", metavar=("X0", "Y0", "X1", "Y1"), help="rectangle to keep (repeatable)")
    p.add_argument("--keep-poly", type=_poly, action="append", help="polygon to keep: 'x,y x,y x,y ...' (repeatable)")
    p.add_argument("--erase", nargs=4, type=float, action="append", metavar=("X0", "Y0", "X1", "Y1"), help="rectangle to erase (repeatable)")
    p.add_argument("--erase-poly", type=_poly, action="append", help="polygon to erase (repeatable)")
    p.add_argument("--recolor", type=imgio.parse_color, help="r,g,b to repaint the kept ink in")
    p.add_argument("--min-component", type=int, help="drop ink specks smaller than this many pixels")
    p.add_argument("-o", "--out", help="default: work/reuse_<name>.png")

    p = sub.add_parser("preview", help="GIF of frames in order, with per-frame holds")
    p.add_argument("frames", nargs="+")
    p.add_argument("--durations", help="hold per frame in ms: one value, or one per frame, comma-separated (default 120)")
    p.add_argument("--width", type=int, default=800)
    p.add_argument("-o", "--out", default="out/preview.gif")

    p = sub.add_parser("sheet", help="contact sheet of frames side by side (for looking, not measuring)")
    p.add_argument("frames", nargs="+")
    p.add_argument("--cols", type=int)
    p.add_argument("--crop", nargs=4, type=int, metavar=("X0", "Y0", "X1", "Y1"))
    p.add_argument("-o", "--out", default="work/sheet.png")
    return parser


def run(args) -> str:
    cmd = args.command
    if cmd == "ingest":
        from .ingest import ingest
        return ingest(args.png, args.out or _default_out("ingest", args.png, ext=".json"), args.style_out)
    if cmd == "layers":
        from .layers import split_layers
        return split_layers(args.psd, args.out or _default_out("layers", args.psd, ext=""))
    if cmd == "psd":
        from .psd import write_psd
        return write_psd(args.frames, args.out, args.background, args.match, args.name)
    if cmd == "brush":
        from .brush import paint_file
        return paint_file(args.marks, args.out or _default_out("brush", args.marks))
    if cmd == "view":
        from .views import view
        return view(args.png, args.out or _default_out("view", args.png, crop=args.crop), args.crop, args.scale, args.grid)
    if cmd == "overlay":
        from .views import overlay
        out = args.out or _default_out("overlay", args.candidate, suffix=f"_on_{Path(args.base).stem}", crop=args.crop)
        return overlay(args.base, args.candidate, out, args.crop, args.scale, args.grid, args.tint, args.base_tint, args.on)
    if cmd == "onion":
        from .views import onion
        return onion(args.frames, args.out or _default_out("onion", args.frames[len(args.frames) // 2], crop=args.crop),
                     args.crop, args.scale, args.grid)
    if cmd == "measure":
        from .measure import measure, parse_positions
        rows = parse_positions(args.rows) if args.rows else None
        cols = parse_positions(args.cols) if args.cols else None
        text, results = measure(args.png, rows, cols, args.xrange if rows else args.yrange, args.threshold, args.min_run)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(results, indent=2) + "\n")
            text = f"{args.out}\n{text}"
        return text
    if cmd == "render":
        from .render import render_file
        removed = args.removed_out or _default_out("removed", args.frame)
        return render_file(args.frame, args.out or _default_out("render", args.frame), args.style, removed)
    if cmd == "validate":
        from .schema import load_frame
        doc = load_frame(args.frame)
        return f"{args.frame}: valid ({len(doc.get('layers', []))} layer(s), {len(doc.get('strokes', []))} stroke(s))"
    if cmd == "points":
        from .preview import points
        return points(args.frame, args.out or _default_out("points", args.frame, crop=args.crop), args.crop, args.scale, args.grid, args.only)
    if cmd == "reuse":
        return _reuse(args)
    if cmd == "preview":
        from .preview import preview
        durations = [int(v) for v in args.durations.split(",")] if args.durations else None
        return preview(args.frames, args.out, durations, args.width)
    if cmd == "sheet":
        from .views import sheet
        return sheet(args.frames, args.out, args.cols, crop=args.crop)
    raise ValueError(f"unknown command {cmd}")


def _reuse(args) -> str:
    import numpy as np
    from PIL import Image

    from .render import raster_layer

    arr = imgio.load_rgba(args.key)
    bg = imgio.detect_background(arr)
    spec = {"type": "raster", "source": args.key}
    for key, value in (("keep", args.keep), ("keep_polys", args.keep_poly), ("erase", args.erase),
                       ("erase_polys", args.erase_poly), ("min_component", args.min_component)):
        if value:
            spec[key] = value
    if args.recolor:
        spec["recolor"] = list(args.recolor)
    rgb, alpha, removed = raster_layer(spec, (arr.shape[1], arr.shape[0]), Path(args.key))
    out = args.out or _default_out("reuse", args.key)
    layer = np.concatenate([rgb, alpha[..., None] * 255], axis=-1)
    imgio.save_rgba(np.clip(layer + 0.5, 0, 255).astype(np.uint8), out, bg)
    removed_out = str(Path(out).with_name(Path(out).stem + "_removed.png"))
    cov = imgio.coverage(arr, bg)[..., None]
    shown = 255 * (1 - cov) + np.array([150, 150, 150]) * cov
    shown[removed] = [225, 30, 30]
    Image.fromarray(shown.astype(np.uint8)).save(removed_out)
    kept = int((alpha > 0.03).sum())
    return (
        f"{out}\n  kept {kept} px of ink, removed {int(removed.sum())} px\n"
        f"  removed-ink view (red = dropped; check that no wanted line was cut): {removed_out}\n"
        f"  raster layer for a frame's \"layers\" list:\n  {json.dumps(spec)}"
    )


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        print(run(args))
    except (ValueError, FileNotFoundError) as err:
        print(f"vizier-kit {args.command}: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
