---
name: inbetween
description: Draw the in-between frames between an artist's key frames the way an animator would (arcs, spacing, overlapping action, occlusion), or clean up or restyle animation frames, as editable strokes in the artist's style. Use when asked to in-between, inbetween, tween, clean up, ink or restyle hand-drawn animation frames.
argument-hint: <key frames in playback order> "<what you want>" [number of in-betweens]
---

# In-betweening

An artist gives key frames; you draw the frames between them the way a good animator would: arcs, timing, overlapping action, occlusion, perspective, believable physics. Never a pixel blend. There is no fixed pipeline: you do the work with the `vizier-kit` image tools, a stroke-based frame format, and the workflow below. You may also improve the tools as you go (see [Improving the tools](#improving-the-tools)).

The Vizier repo root is `${CLAUDE_SKILL_DIR}/../../..`. The animation references this skill names are in its `docs/` folder.

## Starting a job

**If you were started by `vizier.run`**, the task message names the job folder, the keys and the instruction. Go to step 1.

**If this skill was invoked directly**, the request is: $ARGUMENTS

1. Work out the key frames (in playback order), the instruction, and how many in-betweens are wanted. If no key frames were given, ask for them. If the count is missing and the task is plain in-betweening, assume one between each pair of keys and say so.
2. Create the job folder. From the repo root:
   ```bash
   .venv/bin/python -m vizier.run --prepare --keys <A.png> <B.png> --instruction "<the artist's words>" [--inbetweens N]
   ```
   It copies the keys in read-only and prints the job folder and the full path of `vizier-kit`. If `.venv` is missing, create it first: `uv venv && uv pip install -e ".[dev]"`.
3. `cd` into the job folder and stay there. If `vizier-kit` is not on PATH, call it by the full path that was printed.
4. The artist is here: ask about real ambiguities with one short question each, and still record them and their answers in `questions.md`.
5. In-between frames are named `out/inbetween_01.png`, `out/inbetween_02.png`, ... in playback order, unless the task calls for other names (a cleaned-up or restyled frame keeps its key's name).

## Ground rules

1. **Edit strokes, not pixels.** Every new line is a named stroke with explicit points in `frames/*.json`. Fix a problem by moving points, not by repainting.
2. **Reason about each part separately.** Head, each ear, tail, each paw get their own path, spacing and occlusion rule. Nothing is a global warp.
3. **Reuse unchanged pixels exactly.** Parts that don't move are copied from the **temporally nearest** key frame as a raster layer, not redrawn. "Static" parts often differ by 20-40px between the artist's keys, so mixing keys or redrawing causes jitter.
4. **Look at everything you make.** Open every view and render with the Read tool. A frame you have not looked at is not done.
5. **Never average two drawings.** Every line in an in-between is a deliberate position on that part's path.
6. **Write throwaway code when a shot needs it** (put it in `work/`), and fix or extend the kit itself when the gap is general. The tools are a kit, not a cage.
7. **Don't guess silently.** Ambiguity goes to the artist (interactive) or into `questions.md` (headless), with the choice you made.
8. **The keys are the artist's.** `input/` is read-only. Never modify or re-render a key.

## Choosing a method

Strokes are the default. Some motion needs more: pick per part, and say which method and why in `plan.md`. Read `docs/SHOT_METHODS.md` before using any of these.

- **The pose barely changes** (idle, sway, rustle, a branch taking weight), especially in layered art: bend the artist's own layer with springs, part by part. This is the one exception to rule 1. It moves one drawing and never blends two, so rules 2 and 5 still hold.
- **A rigid object turns more than about 30 degrees, or moves in depth** (a car, a box): fit a simple 3D model to points marked in the keys, move that, and redraw the object over it in the artist's style.
- **A character walks toward or away from the viewer:** see "Walk in depth" there, for the feet, shoulders and body.
- **The artist paints with a flat marker or dry brush:** draw those parts with `vizier-kit brush` and bring the PNG in as a raster layer.

If the keys come as a layered PSD, start with `vizier-kit layers`. If parts overlap and you only have flat frames, ask whether a layered file exists.

## Job folder

```
input/        key frames (read-only)
work/         views, overlays, ingest results, scratch scripts
style.json    the artist's line: colors, width, taper, grain (estimated by ingest, tuned by you)
plan.md       written motion plan (required, before any drawing)
frames/*.json stroke documents: the editable truth
out/*.png     final frames + preview.gif
review.md     self-review log: one section per render-and-fix cycle
questions.md  open questions for the artist
summary.md    what you delivered and why
```

Run every `vizier-kit` command from the job folder. All coordinates everywhere are **source-image pixels**; a coordinate names a pixel center.

## Steps

Do these in order for every job.

**1. Take in the inputs.** `vizier-kit ingest` every key (write `style.json` from the key whose style is the target), and `vizier-kit sheet` the keys together. Look at the sheet. Note background, ink colors, stroke width, line character, fills, stray marks, and which frames show the target style if the artist named one.

**2. Measure.** Make a gridded `view` of the whole figure in each key, then zoomed views of every region that changes. Write down coordinates for each part in each key. Grid reading drifts by 10-15px; where a new stroke must meet an existing line, use `measure` for exact edges and centers.

**3. Identify parts and match them between keys:** head, each ear, eyes, nose, mouth, each leg, paws, tail, and so on. Use `onion` on the keys to see what moves. Mark each part:
- **static**: reuse pixels from the nearest key
- **moving**: redraw as strokes
- **appearing / disappearing**: occlusion or turning away

**4. Write `plan.md` before drawing anything.** For each moving part:
- **Path:** an arc, not a straight line. Say which way it bows and why (rotation about which pivot, gravity, the joint chain).
- **Spacing:** what fraction of the way it is in this in-between, and why (slow-in/slow-out, ease). Rotation seen in perspective isn't linear: features turning away from the viewer move more than halfway by the middle frame (about 0.55-0.6 for a face on a head tilting back).
- **Overlapping action and follow-through:** what leads, what drags. Tail tips, ears and loose parts lag.
- **Occlusion:** what passes behind what, and what is hidden or showing in this frame.
- **Perspective and foreshortening:** what shortens, flattens or curves as it turns.
- **Style:** the artist's line weight and texture. If there's a target style, off-style frames move toward it.
- **Ambiguities:** list them. Interactive: ask the artist, one short question each. Headless: write them to `questions.md`, make the most reasonable choice, and state the choices at the top of `plan.md`.

Give target coordinates for the main landmarks of each moving part (derived from its positions in the keys and the path and spacing you chose), so the drawing step is execution, not improvisation.

**5. Draw.** Write `frames/<name>.json`: raster layers for the static parts plus strokes for the moving parts. Then `vizier-kit render`. Use `vizier-kit points` to see control points and stroke ids on a grid when adjusting.

**6. Verify. Required; never skip it.**
- `overlay` the render against **each** neighboring key: whole figure, plus a zoom on each changed region.
- View the render alone, whole and zoomed on each changed region (artifacts hide in overlays).
- `onion` previous key, render, next key: the motion must read as continuous, each part between its two key positions on a believable path.
- Open the removed-ink view that `render` writes: nothing wanted may be cut, nothing unwanted left behind.
- Compare line weight, fill density and texture with the key side by side at the same zoom.
- Append a section headed `## Cycle N` to `review.md`: a numbered list of concrete problems ("tail drawn in front of neck"; "body line off by 15px at y=1100"; "erase left a seam at (900,1110)"), each marked blocking or minor.

**7. Fix and repeat** until a cycle finds no blocking issues. Expect 3-5 cycles. A first render with nothing to fix means you have not looked closely enough: zoom in. Cap at about 8 cycles, then stop and report what is still wrong.

**8. Deliver.**
- Final PNGs in `out/`, same size and format as the source (transparent stays transparent, opaque stays opaque).
- `out/preview.gif`: hold the keys, play through the in-betweens (`vizier-kit preview`).
- `summary.md`: the animation reasoning per part, what the artist should check, open questions, how many fix cycles it took, and any tool changes.

## vizier-kit

Every command writes a file and prints its path plus a summary. Default outputs go to `work/`. `vizier-kit <command> -h` shows all options.

| Command | Use |
|---|---|
| `ingest <png> [--style-out style.json]` | Background, ink colors, stroke width, fills, stray marks. Writes a first-guess style. |
| `layers <art.psd> [-o folder]` | Split a layered PSD into one full-canvas PNG per layer, with `index.json` and a contact sheet. Reports hidden layers and anything it can't reproduce (blend modes, masks). |
| `psd <frames...> [--background c] [--match art.psd] [--name Tiger] [-o file]` | Write transparent frames as a layered PSD, one layer per frame, which Procreate opens as an animation. `--match` converts colors to the artist's own profile. Reads the file back to check it. |
| `brush <marks.json> [-o png]` | Paint flat chisel-brush strokes: wide down, thin along the nib, streaky, flat ends. Marks are `{"stroke": [[x,y],...], "width", "color"}`, with optional `dry`, `tilt`, `taper`, `clip`, `seed`, `solid`, or `{"cut": [[x,y],...]}` to hide what is behind. The top level is `{"canvas": {"width", "height"}, "marks": [...]}`. |
| `view <png> [--crop x0 y0 x1 y1] [--scale s] [--grid n]` | Gridded zoom. Labels are absolute source pixels whatever the crop. |
| `overlay <base> <candidate> [--crop ...] [--on white\|original]` | Base in red, candidate in blue, overlap dark. Prints how much ink has no counterpart within 6px. **The main alignment check.** |
| `onion <a> <b> [<c> ...] [--crop ...]` | 2-5 frames tinted differently in one view, earliest first. |
| `measure <png> --rows y1,y2 \| --cols x1,x2 [--xrange a b]` | Ink runs per row or column: exact edges and centers. Ranges: `start:end:step`. |
| `render <frame.json> [-o out.png]` | Render a stroke document. Also writes a removed-ink view. |
| `validate <frame.json>` | Check a stroke document without rendering. |
| `points <frame.json> [--crop ...] [--only id ...]` | Render with control points and stroke ids drawn on a grid. |
| `reuse <key.png> --keep/--keep-poly/--erase/--erase-poly [--recolor r,g,b]` | Try out a raster mask; prints the layer JSON and a removed-ink view. |
| `preview <frames...> --durations ms,ms,... [-o out/preview.gif]` | GIF with per-frame holds. |
| `sheet <frames...>` | Contact sheet. For looking, not for reading coordinates. |

Views are scaled to fit 1568px. Read coordinates only from the grid labels, never from where something sits in the picture.

## Stroke document

```json
{
  "canvas": {"width": 2360, "height": 1640, "background": null},
  "style": "style.json",
  "layers": [
    {"type": "raster", "source": "input/key_A.png",
     "keep": [[0, 1040, 1150, 1640], [1150, 960, 2360, 1640]],
     "erase_polys": [[[992, 1040], [1131, 1040], [1131, 1392], [992, 1392]]],
     "recolor": [209, 72, 40]}
  ],
  "strokes": [
    {"id": "tail_tip", "part": "tail", "kind": "line",
     "points": [[1000, 802], [950, 792], [898, 772], [856, 738], [832, 700], [830, 662]],
     "width": 98, "taper": [1.0, 0.6], "z": 1,
     "clip_behind": "neck_left", "clip_side": "right"},
    {"id": "neck_left", "part": "neck", "kind": "line",
     "points": [[900, 485], [942, 628], [985, 752], [990, 830]], "width": 17, "z": 2},
    {"id": "nose", "part": "head", "kind": "fill",
     "points": [[1085, 490], [1176, 512], [1128, 546]], "color": "pink", "z": 3}
  ]
}
```

- `canvas.background`: `null` for transparent art, `[r, g, b]` for opaque. Match the keys.
- **Raster layer:** `source` key; `keep` rectangles and `keep_polys` (omit both to keep everything); `erase` rectangles and `erase_polys`; optional `recolor`, `opacity`, `min_component` (drop specks under N px), `drop_faint` `{solid, min_area, reach, min_width}` (keep only ink within `reach` px of a solid stroke body; drops faint construction lines, smudges and specks; `min_width` also drops solid hairlines thinner than that), `fill_gaps` `{max_width, min_body, margin}` (make filled areas solid: closes streaks and pinholes narrower than `max_width` inside ink at least `min_body` px thick; lines are left alone), `z` (default 0). Pixels are copied exactly.
- **Stroke:** `id` (unique), `part` (same names in every frame), `kind` `line` or `fill`, `points`. A spline passes through every point; `"smooth": false` gives straight segments.
  - line: `width` or per-point `widths`; `taper` `[start, end]` width factors (1 = blunt); `taper_length`; `closed`.
  - `color`: a name from `style.json`, `[r, g, b]` or `"#rrggbb"`. `opacity`, `grain` `{lo, amt, blur}` override the style.
  - `z`: draw order, higher in front (default 1).
- **Occlusion:** `clip_behind` hides the part of a stroke that passes behind something.
  - Behind an open line: name the line and say which side of it is hidden: `"clip_behind": "neck_left", "clip_side": "right"` hides everything right of the neck line. Sides: `left`, `right`, `above`, `below`. The occluding line needs a `z` at least as high so it covers the cut edge.
  - Behind a shape: `"clip_behind": "body_fill"` (a fill or closed stroke) or `{"poly": [[x, y], ...]}` hides what lies inside it; `"side": "outside"` keeps only what lies inside.
  - A list applies several clips.
- **style.json:** `colors` (named), `color` (default name), `width`, `taper`, `taper_length`, `edge_blur`, `fill_edge_blur`, `grain` and `fill_grain` `{lo, amt, blur}` (ink density is `lo + amt * noise`; raise `lo` if strokes look washed out next to the artist's), `edge_rough` (raggedness of the edge in pixels: 0 is a clean edge, about 2 gives a dry chalk edge; can also be set per stroke), `wobble`, `seed`.

## Improving the tools

The kit is yours to improve while you work. It is installed in editable mode, so a change to the code takes effect on the next command.

**When to change the kit** (in `vizier/kit/` under the repo root), rather than write a throwaway script in `work/`:
- a tool gave a wrong or misleading result;
- you needed something any later job would need too (a new view, a new measurement, a new stroke or style option);
- you are about to write the same helper a second time.

Anything specific to this one shot stays a throwaway script in `work/`.

**Rules for a kit change:**
1. **Keep it general.** No coordinates, colors or file names from this job in the kit.
2. **Don't change what existing frames mean.** Add options that default to the old behavior. A frame from an earlier job must still render the same.
3. **Test it.** Add or update a test in `tests/test_kit.py`, then run `.venv/bin/python -m pytest` from the repo root. It must pass before you rely on the change. If you can't get it to pass, undo your change and work around the problem in `work/`.
4. **Keep the docs true.** If you add a command or a stroke or style field, update the tables and format notes in this file (`.claude/skills/inbetween/SKILL.md`) and `vizier/kit/frame.schema.json`.
5. **Re-verify.** After a kit change, re-render and run the verify step again; never assume the frame is unchanged.
6. **Propose each change on its own, as soon as it is done.** One change is one fix or one addition, together with its test and its doc lines. When its test passes, and before you start another kit change, run this from the repo root:
   ```bash
   .venv/bin/python -m vizier.propose <job folder> --title "<what the change does, one line>" --why "<what was wrong or missing, and which test covers it>"
   ```
   It sends everything that changed in the kit, the tests and the skill since your last proposal to the Vizier repo, where it becomes its own pull request against `main`, and prints a link. Two changes proposed together become one pull request, so don't batch them. It commits nothing and pushes nothing; never commit or push by hand.
   - The title and the why are public, and their reader has not seen this job. Describe the tool problem in general terms; keep the artist's instruction, file names and artwork out.
   - If it prints a reason instead of a link, carry on with the job and leave the change in place; it goes out with your next proposal. Report the reason in `summary.md`. Don't work around it.
   - If the task says proposals are turned off for this run, skip the command.
7. **List it in `summary.md`** under a "Tool changes" heading: for each change, what changed, why, which test covers it, and the link the command printed. Tell the artist the changes are still uncommitted in their checkout, and that once a pull request is merged they should discard them before pulling.

You may add a line to [Known pitfalls](#known-pitfalls) when you learn something that would have saved you a cycle. Don't rewrite the ground rules or the steps; if you think one is wrong, say so in `summary.md`.

Never edit the keys in `input/`, anything in `fixtures/` or `reference/`, or another job's folder.

## Known pitfalls

- **Grid reading drifts 10-15px.** Confirm with `overlay` before calling anything aligned.
- **Static parts aren't exactly static between keys.** Reuse the nearest key's pixels only.
- **Erasing next to a line leaves seams or flat cut edges.** `measure` the line row by row and draw a short overlapping stroke along its exact centerline.
- **Things drawn in front that should be behind.** Use `clip_behind` and `z`.
- **A new fill under a reused line shows a dark dotted seam** (opaque art). The reused line's soft edge pixels are copied at full strength, so they don't blend with what is beneath. Put the fill above the raster layer, clip it at the line's centerline, and draw a covering stroke on top.
- **Washed-out fills and strokes.** Match the artist's ink density, not just the color.
- **Edges too clean.** A dry or chalky brush has a ragged edge. Compare edges with the key at 2-4x zoom and set `edge_rough` to match; don't try to fake it with heavy grain, which turns the ink salt-and-pepper.
- **Stray non-ink pixels in the inputs** (smudges, specks). `ingest` lists them; drop them with `min_component`, `drop_faint` (also takes faint sketch lines that touch nothing solid) or an erase.
- **Over-strict cleanup cuts real lines.** Always open the removed-ink view.
- **Rough keys misread as the wrong view.** Say whether each key shows the front or the rear, and which side, with the evidence, before planning a turn.
- **Ambiguous anatomy in rough sketches.** Record it or ask; don't guess silently.

## Animation rules of thumb

Full reference: `docs/ANIMATION_PRINCIPLES_KNOWLEDGE_BASE.md` and `docs/ANIMATION_STYLE.md`.

- **Rotation, not translation.** A head tilting back moves on an arc about the neck. Facial features foreshorten. Ears swing back and out around the skull.
- **Weight shift before a lift.** A cat lifting a paw shifts its weight away first; the paw lifts with a bent wrist, hanging, close to the chest; then the elbow leads up and out; then the paw cocks.
- **Arrival = cushion.** When two keys are nearly the same, the gap is a hold or settle, not new motion.
- **Hidden parts must still move believably.** If a part is hidden in one key, work out where it physically is and whether any of it would show.
- **Loose parts lag.** In a middle frame the body may be halfway while the tail tip is a third of the way.
