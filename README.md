# Vizier

Vizier draws the in-between frames of hand-drawn 2D animation. An artist gives two (or more) key frames, and Vizier draws what goes between them the way a good animator would: arcs, timing, overlapping action, occlusion, perspective and believable physics, in the artist's own line.

## Animation philosophy

Vizier is built for **classic cel animation**, the eccentric, boundary-pushing kind exemplified by Richard Williams' *The Thief and the Cobbler*.

- **Objects move, they don't fade.** An in-between is never a crossfade or a pixel warp of two drawings. Every line is a decision about where that part is at that moment.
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

Either way, results land in `jobs/<job_id>/`; start with `summary.md` and `out/preview.gif`. If the agent changed any tool, `summary.md` lists the changes under "Tool changes", and a `vizier.run` job also records them in `run.json` along with whether the tests still pass. When the tests pass, the changes are also opened as a pull request against `main` (`python -m vizier.propose <job folder>`; `vizier.run` does it for a headless job, the agent does it in a session, and `--no-pr` turns it off). This needs the `gh` CLI, logged in, and write access to the repo: the branch is pushed to the repo itself, never to a fork, so ask the owner to add you as a collaborator. Collaborators can push branches but `main` only takes pull requests the owner has approved. Your checkout is not touched: the changes stay uncommitted there, so discard them once the pull request is merged.

## The tools on their own

```bash
vizier-kit ingest key.png --style-out style.json   # background, ink colors, stroke width, stray marks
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
docs/          animation references, the v2 plan (HANDOFF.md), milestone notes (NOTES.md)
fixtures/      evaluation artwork and baselines
reference/     scripts from the original hand-run session (for technique; they don't run as-is)
tests/         tool tests
```

## Status

v2 is a rebuild from scratch; the earlier system lives only in git history. Milestones are in [docs/HANDOFF.md](docs/HANDOFF.md), progress in [docs/NOTES.md](docs/NOTES.md).
