# Vizier v2 — Agent-Harness In-Betweening: Handoff Plan

**For:** the Claude Code agent working in the `vizier` repo
**From:** an exploratory session with Anura (repo owner), Nov 2026
**Status:** proof of concept done by hand; nothing in this plan is built yet

---

## 0. TL;DR

Vizier's goal: an artist gives two key frames, and Vizier draws the in-between frames the way a good animator would. That means using arcs, timing, overlapping action, occlusion, perspective and believable physics, not just blending pixels.

The old repo used a fixed LangGraph pipeline (analyze, choose principles, plan, generate with RIFE plus a whole-frame arc warp, then validate and refine). It doesn't work for this. Claude's understanding gets squeezed into a few plan parameters (`arc_type`, easing, frame count) and handed to a pixel interpolator that knows nothing about body parts or occlusion.

In a recent session, Claude worked as an open-ended agent with file and shell tools and hand-made three animation tests that Anura judged successful.

**Anura has decided to start over from scratch.** Your first job is to **delete the entire old system**: the LangGraph "Telekinesis" pipeline, all of its services, tests, phase docs, frontend, Docker setup and dependencies (exact list in §3.1). Only the two animation-principles docs survive.

Then turn the manual process into a reusable harness: pre-built tools, a stroke-based frame format, and a written workflow for a Claude Code agent to follow, plus a runner and an evaluation set.

**Priorities, in order: correct, then reliable, then fast.** Several minutes and several revisions per frame is fine for now. Don't optimize for speed or cost yet.

---

## 1. What's in this handoff folder

```
handoff/
  HANDOFF.md                  ← this file
  reference/                  ← the exact scripts used in the session (messy but proven)
    cheetah_cleanup/          ← stroke renderer + per-frame hand-traced stroke lists
    yawning_cat_inbetween/    ← chalk-style renderer + the in-between frame script
    punching_cat_restyle/     ← stroke library + 3 redrawn frames reusing key-frame pixels
  fixtures/                   ← Anura's drawings (inputs) + what the session produced
    cheetah_cleanup/{input,session_output}
    yawning_cat_inbetween/{input,session_output}
    punching_cat_restyle/{input,session_output}
```

Move `reference/` and `fixtures/` into the repo at `reference/` and `fixtures/` (top level), and keep `HANDOFF.md` at `docs/HANDOFF.md`. The reference scripts use hard-coded relative paths such as `src4.png`, `A.png` and `f4.png`, so read them for technique and don't expect to run them as-is. The fixtures are Anura's original artwork; keep them in the repo for evaluation only.

---

## 2. Evidence: the three tests and what made them work

| Test | Input | Task | What it needed |
|---|---|---|---|
| **Cheetah cleanup** | 7 run-cycle frames: 3 inked, 4 rough with construction circles | Ink the rough frames in the style of the inked ones | Pick the intended line out of many sketch passes; tell construction circles from contours; work out which leg is which in a tangle |
| **Yawning cat in-between** | 2 keys: head upright with tail left, then head tipped back with tail right | Draw the single in-between | Head **rotates** in perspective (nose moves about 55–60% of the way, not 50%; eyes squeeze toward the brow; ear tips follow an outward **arc**); tail must pass **behind** the body, so in the middle frame only the **trailing tip** shows (overlapping action), clipped behind the neck line |
| **Punching cat** | 5 frames: calm orange cat to hissing red cat with paw raised; frames 1–3 off-style | Redraw frames 1–3 in the style of 4–5 and fix the paw motion | Style transfer to the artist's preferred style; paw path as a smooth arc (lift with bent wrist, elbow leads out, then cocked) with slow-fast-slow spacing; ears and brows building gradually; tail hiding behind the body; orange-to-red color progression; **reuse the body pixels from frame 4** so frame 3 to 4 doesn't jitter |

Why these worked, and what the harness has to keep:

1. **Edit strokes, not pixels.** Every new line was an explicit list of named points (e.g. "tail tip", "left ear outer edge"). That made changes precise and local.
2. **Reason about each part separately.** The head, ears, tail and paw each got their own path, timing and occlusion rule. A single global warp can't do that.
3. **Reuse unchanged pixels exactly.** Body parts that don't move were copied from the **nearest** key frame and recolored, not redrawn. This avoids jitter and keeps the artist's line texture.
4. **Check by overlay, then fix.** Each render was laid over the source key frames in a contrasting color on a labelled coordinate grid, looked at, and corrected. This caught every real bug:
   - lines about 15px off;
   - a tail drawn in front of the neck when it should be behind;
   - leftover pixels from an erased tail;
   - frame 4's legs sitting 20–40px off from frame 5's.
5. **Write throwaway code when a shot needs it.** Examples: an erase polygon for the old tail, measuring a line's position row by row so a repair stroke lands exactly on it, and switching which key frame's body to reuse. The harness must keep this open-endedness. **Don't turn the workflow into a fixed graph.**

Measured cost of the manual approach: about 4–5 render-and-fix cycles per test, several minutes per frame. That's acceptable for now.

---

## 3. Architecture decision

**Build a harness around a Claude Code agent, not a pipeline of fixed nodes.**

```
artist keys + instruction
        │
        ▼
┌───────────────────────────────────────────────┐
│ Claude Code agent (headless or interactive)    │
│  • follows the in-betweening workflow (§5)     │
│  • calls vizier-kit CLI tools via Bash (§4)    │
│  • may write ad-hoc scripts in the job folder  │
│  • asks the artist about ambiguities           │
└───────────────────────────────────────────────┘
        │ reads/writes
        ▼
jobs/<job_id>/
  input/        key frames (read-only)
  work/         views, overlays, scratch scripts
  plan.md       written motion plan (required)
  frames/*.json stroke documents (the editable truth)
  out/*.png     rendered frames + preview.gif
  review.md     self-review: issues found and fixed
  questions.md  open questions for the artist
```

- **Start from a clean repo.** Do the teardown in §3.1 first, as its own commit, then build the new system as a Python package named `vizier/` at the repo root. Work on a new branch (suggested `v2-agent-harness`) and merge to main once M1 passes. The old code stays reachable in git history; don't keep compatibility shims, adapters or "legacy" folders.
- **How to run the agent:** use the Claude Agent SDK or Claude Code's headless mode. **Check the current docs** for exact APIs and flags rather than relying on memory. MVP entry point:
  `python -m vizier.run --keys A.png B.png --instruction "..." [--inbetweens 1] [--interactive]`
  It creates the job folder, writes a task prompt that points at the workflow, starts the agent with Bash, Read, Write and Edit, and collects the outputs.
- **Instructions:** put the workflow (§5) in a skill or a root `CLAUDE.md` that the agent loads (this replaces the old `docs/CLAUDE.md`, which is deleted). Point it at `docs/ANIMATION_PRINCIPLES_KNOWLEDGE_BASE.md` and `docs/ANIMATION_STYLE.md`. They're the only old files kept; strip their Telekinesis/RIFE/LangGraph-specific notes but keep the principle content.
- **Viewing images:** the agent must *look* at its renders (Claude Code's Read tool shows images). Every tool that produces a view must write a PNG the agent can open.

### 3.1 Teardown: delete all of this (first commit on the branch)

Delete outright. Don't archive or move to a `legacy/` folder; git history is the archive.

- `backend/`: everything (FastAPI app, `telekinesis/` LangGraph agents, graph and state, all `services/` including RIFE, frame generator, Claude vision/principles/validation, routers, workers, models, Dockerfile)
- `frontend/`: everything (old Vite/React UI; it is not being replaced, see M4)
- `tests/`: all existing tests (they test the old pipeline)
- `scripts/`: all (`generate_test_images.py`, `multi_frame_interpolation.py`, README)
- `docs/`: `CLAUDE.md`, `TELEKINESIS_PLAN.md`, `PHASE_0_TELEKINESIS_SUMMARY.md`, `PHASE_1_TELEKINESIS_SUMMARY.md`, `PHASE_2_TELEKINESIS_SUMMARY.md`, `PHASE_3_PLAN.md`, `PHASE_3_TELEKINESIS_SUMMARY.md`, plus any `docs/film/` remnants
- `docker-compose.yml`, `.env.example` (recreate only if the new code needs one)
- `pyproject.toml`: rewrite from scratch. Drop LangGraph, LangChain, LangSmith, TensorFlow, Celery, Redis, FastAPI/uvicorn and RIFE. Start with only what M1 needs (Pillow, NumPy, OpenCV, scikit-image, plus the Agent SDK if the runner uses it).
- `README.md`: rewrite for v2. Keep the project name and the animation-philosophy intro; drop everything about the old stack.

**Keep:** `docs/ANIMATION_PRINCIPLES_KNOWLEDGE_BASE.md`, `docs/ANIMATION_STYLE.md` (edited as described above), `.gitignore` (update it), and the license if there is one.

**Check after teardown:** `git ls-files` shows only the kept files plus the handoff material, and `grep -ri "langgraph\|langchain\|telekinesis\|rife" .` finds nothing outside `docs/HANDOFF.md`.

---

## 4. Tools to build: the `vizier-kit` CLI

These are the utilities the session kept rewriting. Build them once as a Python package with a CLI (`vizier-kit <command>`), each writing a file and printing its path plus a short summary. Use Pillow, NumPy, OpenCV and scikit-image. Reference implementations are in `handoff/reference/`.

### 4.1 `ingest <png>`: understand the input
- Handle both **transparent** PNGs (cheetah, punching cat) and **opaque** backgrounds (the yawning cat is on navy `#010515`).
- Detect the background, ink color(s), filled regions vs strokes, and estimated stroke width.
  - The session measured these values: cheetah ink `(37,0,25)` about 9px; yawning cat purple `(175,35,192)`, pink `(212,71,229)` and white about 17px; punching cat a per-frame gradient from `(216,121,67)` to `(206,16,16)` about 17px.
- Flag stray marks: e.g. grey smudges in punching cat frame 5, and the faint construction lines in the cheetah frames.
- Output `ingest.json`.

### 4.2 `view <png> --crop x0 y0 x1 y1 --scale s [--grid 25|50]`: gridded zoom
Labelled coordinate grid in **source-image pixels**. Labels must show absolute image coordinates.

> **Pitfall seen in the session:** coordinates were misread once by exactly the crop offset (80px). Every view should print its crop offset and scale, and labels must be absolute.

### 4.3 `overlay <base.png> <candidate.png> [--crop ...] [--tint blue]`
Candidate tinted on top of the base, both on white or both on the original background, with the grid. This is the single most important verification tool. Also add `onion <a> <b> <c>` to show three frames tinted differently in one view.

### 4.4 `measure <png> --rows y1,y2,... | --cols ... [--xrange a b]`
Print the ink runs per row or column (start and end x), which gives exact line centerlines. The session used this to repair a body line under an erased tail and to join new strokes onto reused key-frame pixels with no seam.

### 4.5 `render <frame.json> -o out.png [--style style.json]`
Render a stroke document in the artist's style:
- Draw a Catmull-Rom spline through the points, with variable width and tapered ends.
- Closed fills (ears, nose, tongue, solid tail).
- Grain texture: alpha noise; see the `comp()` and `grain()` functions in `reference/yawning_cat_inbetween/draw.py`.
- **Occlusion clipping:** a stroke can be clipped behind a named stroke or polygon. Example: the tail tip clipped by the neck line.
- Z-order, and keeping the background transparent or opaque to match the input.
- **Raster layers:** pixels reused from a key frame (masked or erased regions, recolored), so new strokes and reused pixels combine in one frame.
- Style parameters (color, width, taper, grain, edge softness) come from `style.json`, which is first estimated by `ingest` and then tuned.
- Stretch goal: take the grain and texture from the artist's own strokes.

### 4.6 `reuse <key.png> --keep-poly ... --erase-poly ... [--recolor r,g,b]`
Pull out the unchanged parts of a key frame as a raster layer. Rectangle-plus-polygon masks are enough for the MVP. Always reuse from the **temporally nearest key frame** (lesson from the punching cat).

### 4.7 `vectorize <png> [--region ...]`: candidate strokes from raster lines
Skeletonize the ink into polylines with an average width and darkness. Return **candidates**, not truth. The agent chooses, labels and cleans them up, because rough sketches contain several passes and construction circles. This replaces the slowest manual step (reading coordinates off grids). It's in milestone M3; it isn't needed for M1.

### 4.8 `preview <frames...> --durations ... -o preview.gif` and `sheet <frames...> -o sheet.png`
A GIF with per-frame holds, and a contact sheet of frames side by side.

### 4.9 `check <frame.json|png> --against <keys...>`: automated sanity checks
These are cheap checks to back up the agent's visual review, not to replace it:
- leftover ink from erased regions;
- seams where a stroke meets a reused layer (a break in a line);
- in regions marked static, how far the line is from the nearest key;
- the frame being the wrong size, mode or background.

Write `check.json`.

### Stroke document format (the core representation)

```json
{
  "canvas": {"width": 2360, "height": 1640, "background": null},
  "style": "style.json",
  "layers": [
    {"type": "raster", "source": "input/key_A.png",
     "keep": [[0,1040,1150,1640], [1150,960,2360,1640]],
     "erase_polys": [[[992,1040],[1131,1040],[1131,1392],[992,1392]]],
     "recolor": [209,72,40]}
  ],
  "strokes": [
    {"id": "tail_tip", "part": "tail", "kind": "line",
     "points": [[1000,802],[950,792],[898,772],[856,738],[832,700],[830,662]],
     "width": 98, "taper": [1.0, 0.6], "z": 1,
     "clip_behind": "neck_left"},
    {"id": "neck_left", "part": "neck", "kind": "line",
     "points": [[900,485],[942,628],[985,752],[990,830]], "width": 17, "z": 2},
    {"id": "nose", "part": "head", "kind": "fill",
     "points": [[1085,490],[1176,512],[1128,546]], "color": "pink", "z": 3}
  ]
}
```

Rules:
- Coordinates are always in source-image pixels.
- `part` names should stay the same across frames, so the plan, the check and later automation can match parts between frames.
- Keep it to plain JSON for the MVP. A schema file plus validation is enough.

---

## 5. The agent workflow (put this in the skill or CLAUDE.md)

Follow these steps for every job, in order. Write the artifacts down; they're how Anura reviews the work.

1. **Take in the inputs.** Run `ingest` on every key frame and `sheet` the keys together. Note the background, ink colors, stroke width and line character, and which frames show the "target style" if the artist names one.
2. **Measure.** Make gridded `view`s of the whole figure and zoomed views of each changing region. Note coordinates for every part in every key.
3. **Identify parts and match them** between keys: head, each ear, eyes, muzzle, each leg, paws, tail, and so on. Mark each part **static** (reuse pixels from the nearest key), **moving** (redraw) or **appearing/disappearing** (occlusion or turning away).
4. **Write `plan.md` before drawing anything.** For each moving part, cover:
   - **Path:** an arc, not a straight line. State which way it bows and why: rotation about a pivot, gravity, the joint chain.
   - **Spacing:** what fraction of the way it is in this in-between. Use slow-in/slow-out or ease and say which. For rotation seen in perspective, the visible movement isn't linear: features turning away from the viewer move more than halfway by the middle frame (the session used about 0.55–0.6 for the face on a head tilting back).
   - **Overlapping action and follow-through:** what leads and what drags. Tail tips, ears and loose parts lag behind the motion.
   - **Occlusion:** what passes behind what, and what is hidden or showing in this frame. Example: the tail sweeping behind the body shows only its trailing tip.
   - **Perspective and foreshortening:** what shortens, flattens or curves as it turns.
   - **Style:** keep the artist's line weight and texture. If there's a target style, move off-style frames toward it.
   - **Ambiguities:** list them. If interactive, ask the artist (one short question each). If headless, write them to `questions.md`, make the most reasonable choice, and say so at the top of `plan.md`.
5. **Draw.** Write `frames/*.json` with reuse layers plus new strokes, then `render`. Ad-hoc helper scripts in `work/` are allowed.
6. **Verify. This is required and must not be skipped.**
   - `overlay` the render against **each** neighboring key (whole figure plus a zoom on each changed region).
   - View the render alone at full size (artifacts hide in overlays).
   - `onion` previous key, render and next key to check the motion reads as continuous.
   - Run `check`.
   - Write `review.md`: a numbered list of concrete problems ("tail drawn in front of neck"; "body line off by 15px at y=1100"; "erase left a seam at (900,1110)").
7. **Fix and repeat** until `review.md` has no blocking issues. Expect 3–5 cycles. Cap at about 8 cycles, then stop and report what's still wrong.
8. **Deliver.** Copy the final PNGs to `out/` at the source size and format (transparent stays transparent), plus `preview.gif` (holds the keys, plays through the in-betweens) and a short summary. The summary should give the animation reasoning per part, what to check, and any open questions.

**Principles reference:** `docs/ANIMATION_PRINCIPLES_KNOWLEDGE_BASE.md` (already in the repo). The session's working rules of thumb, worth adding to that document or the skill:
- **Rotation, not translation.** A head tilting back moves on an arc about the neck. Facial features foreshorten. Ears swing back and out around the skull.
- **Weight shift before a lift.** A cat lifting a paw shifts its weight away first. The paw lifts with a bent wrist, hanging down, close to the chest; then the elbow leads up and out; then the paw cocks.
- **Arrival = cushion.** When two keys are nearly the same, treat the gap as a hold or settle, not new motion.
- **Hidden parts must still move believably.** If a part is hidden in one key, work out where it physically is and whether any of it would show.
- **Never average two drawings.** Averaging gives ghosting and mush. Every line in an in-between is drawn as a deliberate position on that part's path.

---

## 6. Evaluation

### Fixtures (in `handoff/fixtures/`)

Each fixture has the artist's inputs and the session's output. **The session outputs are a baseline to beat, not ground truth.**

| Fixture | Pass criteria (judged by Anura; the agent should self-check against them first) |
|---|---|
| `yawning_cat_inbetween` | One in-between. Head reads as a halfway *rotation* (eyes squeezed toward the brow, ears swung out, mouth wider), not a crossfade. Tail is mostly hidden, with only the lagging tip showing, clipped behind the neck. Body lines unchanged and seamless. |
| `cheetah_cleanup` | Frames 4–7 inked as single clean contours with no construction circles. Legs anatomically plausible and consistent with the run cycle. Placement and line weight match frames 1–3. The GIF plays without wobble. |
| `punching_cat_restyle` | Frames 1–3 in the frame 4–5 style with a smooth color progression. Paw follows a slow-fast-slow arc. Expression builds gradually. Frame 3 to 4 has no leg jitter (reuse frame 4's body). Tail moves continuously and is hidden by frame 4. |

### Harness-level checks
- A `make eval` (or `python -m vizier.eval`) runs each fixture headless and writes a contact sheet that puts the inputs, session output and new output side by side for Anura.
- Count cycles per fixture and record the wall-clock time. Report these but don't optimize them yet.
- Later, not now: a blind comparison against a working animator's in-betweens.

---

## 7. Milestones

Build these one at a time. Each ends with a short demo note for Anura in `docs/NOTES.md`.

**M0: Orientation (short)**
- Read this file, `docs/ANIMATION_PRINCIPLES_KNOWLEDGE_BASE.md`, `docs/ANIMATION_STYLE.md` and the reference scripts.
- Look at the fixtures.
- Create the branch and **do the full teardown in §3.1** as one commit (`v2: remove LangGraph pipeline and old stack`).
- Add the handoff material, a fresh `pyproject.toml`, the `vizier/` package skeleton and a rewritten `README.md`.

**M1: Core tools and one in-between, end to end**
- Build `ingest`, `view`, `overlay`, `onion`, `measure`, `render` (strokes, fills, clipping, raster reuse layers), `reuse`, `preview` and `sheet`.
- Build the stroke JSON schema and validator.
- Write the workflow skill or CLAUDE.md and the `vizier.run` runner.
- **Acceptance:** the agent, run through `vizier.run` on `yawning_cat_inbetween`, produces an in-between at least as good as the session output. It must write `plan.md` and `review.md` and go through at least one real fix cycle.

**M2: Multi-frame and style jobs**
- Support several in-betweens between two keys, and sequences of more than 2 keys.
- Add per-frame color progression and "restyle to target frame".
- Build `check`.
- **Acceptance:** `punching_cat_restyle` passes, and `cheetah_cleanup` frames 4–7 pass.

**M3: Vectorize to cut manual coordinate work**
- Build `vectorize`. The agent starts from candidate strokes instead of reading grids.
- **Acceptance:** same fixture quality with fewer fix cycles or less hand-placed coordinate work. Report the before/after numbers.

**M4: Artist loop**
- Interactive questions (AskUserQuestion when run interactively; `questions.md` plus resume when headless).
- No web UI or API. Decided by Anura on 29 Nov 2026: the `inbetween` Claude skill (and `vizier.run` in a terminal) is the interface. Reviewing frames and answering the agent's questions happen in the Claude Code session and the job folder.
- Let the artist nudge stroke points and re-render.

**Not in scope until Anura says otherwise:** speed and cost work, RIFE or optical-flow tuning, shaded or colored-fill art beyond flat fills, deployment, Docker.

---

## 8. Known pitfalls (from the session)

- **Reading coordinates off a grid drifts by ±10–15px.** Always confirm with `overlay` before calling something aligned.
- **Crop offset and scale confusion.** Make tool labels absolute.
- **Static parts aren't exactly static between the artist's keys.** For example, punching cat frames 4 and 5 have legs 20–40px apart. Reuse the nearest key's pixels, or you'll get jitter.
- **Erasing next to a line leaves seams or flat cut edges.** Measure the line row by row and redraw a short overlapping stroke along its exact centerline.
- **Things drawn in front that should be behind** (the tail over the neck). Needs explicit clipping and z-order.
- **Wrong fill opacity and grain.** First renders came out washed out next to the artist's solid fills. Match fill density, not just color.
- **Stray non-ink pixels** in the inputs (grey smudges). Filter them out in `ingest` or `reuse`.
- **Clean-up thresholds that are too strict** cut real lines; the first cheetah cleanup put gaps in the artist's lines. Always show what was *removed* (save a "removed ink" image) and check it.
- **Ambiguous anatomy in rough sketches** (cheetah frames 4–5, tangled legs). Don't guess silently; record or ask.

---

## 9. Open questions for Anura (ask before or during M1)

1. **Inputs:** always transparent PNGs from Procreate, or also opaque exports (like the yawning cat)? What canvas sizes?
2. **Output format:** PNG sequence only, or also layered files (e.g. strokes separate from reused pixels) that can go back into Procreate?
3. **Interaction:** for the MVP, CLI plus Claude Code interactive, or headless jobs with a review step?
4. **Style:** should new strokes copy the artist's exact brush texture (sampled), or is a matching procedural chalk texture acceptable?
5. **Scope of "in-between":** only single frames between two keys, or also full timing passes (deciding how many in-betweens and their spacing)?
