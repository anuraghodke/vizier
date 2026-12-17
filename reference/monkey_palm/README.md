# Monkey and palm shot

A monkey scrambles along a branch, leaps into a palm and vanishes, and the palm keeps rustling. Every branch, frond and leaf is the artist's own layer, moved by springs. 125 frames at 24 fps, looping.

| `--monkey smooth` | `--monkey original` |
|---|---|
| ![smooth](preview/smooth.gif) | ![original](preview/original.gif) |
| Redrawn on a jointed body, interpolated | The artist's own drawings, held |

The general method is in [docs/SHOT_METHODS.md](../../docs/SHOT_METHODS.md). The coordinates and layer ids here belong to this one drawing.

## Run it

It needs Anura's layered file, `Untitled_Artwork_2.psd`, which is **not in the repo** (42 MB). Each version takes a few minutes and about 500 MB of frames.

```bash
uv pip install -e ".[shots]"
mkdir -p build/monkey && cd build/monkey
../../.venv/bin/vizier-kit layers <path to the PSD> -o layers
../../.venv/bin/python ../../reference/monkey_palm/animate.py --layers layers --monkey smooth
```

| File | Role |
|---|---|
| `animate.py` | Fronds, branches, leaves, timing and compositing |
| `rig_monkey.py` | The jointed chalk monkey: poses read off the artist's drawings (`K`), timing (`TL`) |

| To change | Edit in `animate.py` |
|---|---|
| Pace of the smooth version | `NEW` (frame in this cut for each time in `OLD`) |
| Holds in the original version | `SHOTS` |
| How hard he lands, how much the branch sags | `HIT`, `BAMP` |
| The rustle | `KICKS`, `RUSTLE` |

## What Anura asked for

- The vines don't squash, stretch or shake. They are stuck to the trunk, so trunk, coconuts and vines share one rigid movement.
- Branches move with the monkey, and the palm rustles after he disappears.
- Snappier than the first smooth pass. The original poses use the same timing.
