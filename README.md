# Vizier

Vizier draws the in-between frames of hand-drawn 2D animation. An artist gives two (or more) key frames, and Vizier draws what goes between them the way a good animator would: arcs, timing, overlapping action, occlusion, perspective and believable physics, in the artist's own line.

## Animation philosophy

Vizier is built for **classic cel animation**, the eccentric, boundary-pushing kind exemplified by Richard Williams' *The Thief and the Cobbler*.

- **Objects move, they don't fade.** An in-between is never a crossfade or a pixel warp of two drawings. Every line is a decision about where that part is at that moment.
- **Bending one drawing is allowed.** A frond can sway by moving the artist's own layer, part by part. That is different from blending two drawings.
- **Each part has its own motion.** A head rotates about the neck, ears swing around the skull, a tail lags behind the body and may pass behind it.
- **The artist's pixels are respected.** Parts that don't move are reused exactly from the nearest key, so nothing jitters and the line texture stays theirs.

More in [docs/ANIMATION_STYLE.md](docs/ANIMATION_STYLE.md) and [docs/ANIMATION_PRINCIPLES_KNOWLEDGE_BASE.md](docs/ANIMATION_PRINCIPLES_KNOWLEDGE_BASE.md).

## How it works

There is no fixed pipeline. A Claude Code agent does the in-betweening as open-ended work, with three things from this repo:

1. **`vizier-kit`**: image tools it calls from the shell. Gridded zooms, overlays, onion skins, exact line measurement, a stroke renderer, key-frame pixel reuse, GIF previews.
2. **A stroke document per frame** (`frames/*.json`): raster layers reused from the keys plus named strokes with explicit points, widths, z-order and occlusion clips. The agent edits strokes, never pixels.
3. **A written workflow**, the [`inbetween` skill](.claude/skills/inbetween/SKILL.md): take in the keys, measure, match parts, write a motion plan, draw, then verify by overlay and fix, usually over 3-5 cycles.

The agent may also improve the kit while it works: fix a tool that misled it, or add one it needed. Those changes must stay general, keep the tests passing, and are sent to you as a pull request against `main`.

```
artist keys + instruction
        │
        ▼
Claude Code agent ── follows the inbetween skill, calls vizier-kit,
        │            may write ad-hoc scripts and improve the kit
        │
        ▼
jobs/<job_id>/
  input/        key frames (read-only)
  work/         views, overlays, scratch scripts
  plan.md       written motion plan
  frames/*.json stroke documents (the editable truth)
  out/*.png     rendered frames + preview.gif
  review.md     self-review: issues found and fixed, per cycle
  questions.md  open questions for the artist
  summary.md    what was delivered and why
```

## Setup

Requires Python 3.10+, [uv](https://docs.astral.sh/uv/) and the [Claude Code](https://claude.com/claude-code) CLI, logged in.

```bash
uv venv
uv pip install -e ".[dev]"
source .venv/bin/activate
```

## Run a job

There are two ways in, and both follow the same workflow.

**As a skill, inside Claude Code.** Start `claude` in this repo and type:

```
/inbetween fixtures/yawning_cat_inbetween/input/Yawning_Cat_3.png fixtures/yawning_cat_inbetween/input/Yawning_Cat_4.png "Two keys of my cat yawning. Draw the one in-between, in my style."
```

The agent creates the job folder, works in your session, and can ask you questions as it goes.

**From a terminal.**

```bash
python -m vizier.run \
  --keys fixtures/yawning_cat_inbetween/input/Yawning_Cat_3.png \
         fixtures/yawning_cat_inbetween/input/Yawning_Cat_4.png \
  --instruction "Two keys of my cat yawning. Draw the one in-between, in my style." \
  --inbetweens 1
```

This runs headless and takes several minutes (correctness comes before speed for now). Add `--interactive` to open a Claude Code session on the job instead.

Either way, results land in `jobs/<job_id>/`; start with `summary.md` and `out/preview.gif`. If the agent changed any tool, `summary.md` lists the changes under "Tool changes", and a `vizier.run` job also records them in `run.json` along with whether the tests still pass. The agent also proposes each tool change as its own pull request against `main`: `python -m vizier.propose` sends the change to this repo as a `[kit-change]` issue under your GitHub account, and a workflow here turns the issue into a pull request that the repo's owner reviews and merges. That needs the `gh` CLI, logged in; it needs no write access and makes no fork. `--no-pr` on `vizier.run` turns it off. Your checkout is not touched: the changes stay uncommitted there, so discard them before you pull once they are merged.

## The tools on their own

```bash
vizier-kit ingest key.png --style-out style.json   # background, ink colors, stroke width, stray marks
vizier-kit layers art.psd -o work/layers            # layered PSD -> one PNG per layer, index, contact sheet
vizier-kit psd out/*.png --match art.psd -o out/walk.psd   # frames -> layered PSD for Procreate
vizier-kit brush marks.json -o work/paint.png      # flat chisel-brush strokes
vizier-kit view key.png --crop 700 100 1500 800    # gridded zoom, labels in absolute pixels
vizier-kit overlay key.png out/frame.png           # base red, candidate blue, overlap dark
vizier-kit onion a.png mid.png b.png               # three frames in three tints
vizier-kit measure key.png --rows 985,1100:1201:50 # exact ink edges and centers per row
vizier-kit render frames/mid.json -o out/mid.png   # stroke document -> PNG
vizier-kit points frames/mid.json                  # control points and stroke ids on a grid
vizier-kit preview a.png out/mid.png b.png --durations 600,150,600
```

`vizier-kit <command> -h` lists every option. The stroke document format is described in the [skill](.claude/skills/inbetween/SKILL.md) and defined in [vizier/kit/frame.schema.json](vizier/kit/frame.schema.json).

## Evaluation

`fixtures/` holds original artwork by Anura Ghodke with the outputs of the hand-run session that proved this approach. They are in the repo for evaluation only.

```bash
make eval                                   # every fixture that has a job.json
python -m vizier.eval --fixture yawning_cat_inbetween
```

Each run writes a side-by-side sheet (inputs, session output, new output) to `eval_out/` and records review cycles and wall-clock time in `eval_out/results.json`. The session outputs are a baseline to beat, not ground truth; Anura judges.

## Repository

```
vizier/kit/    vizier-kit tools and the stroke document schema
vizier/run.py  job runner
vizier/eval.py fixture evaluation
.claude/skills/inbetween/  the in-betweening workflow the agent follows (also `/inbetween`)
CLAUDE.md      project notes for anyone working in the repo
docs/          animation references, shot methods (SHOT_METHODS.md), the v2 plan (HANDOFF.md), milestone notes (NOTES.md)
fixtures/      evaluation artwork and baselines
reference/     scripts from hand-run sessions, for technique. car_shot/, monkey_palm/ and tiger_walk/ run; the older ones don't as-is
tests/         tool tests
```

## Status

v2 is a rebuild from scratch; the earlier system lives only in git history. Milestones are in [docs/HANDOFF.md](docs/HANDOFF.md), progress in [docs/NOTES.md](docs/NOTES.md).
