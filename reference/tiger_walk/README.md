# Tiger walk

A tiger strolls at a floor-level camera that backs away in front of it, and roars once. Built from Anura's three quick drawings and their mirror images. 48 drawings at 12 fps, looping every 4 seconds: one plain walk cycle, then one with the roar.

The general lessons are in [docs/SHOT_METHODS.md](../../docs/SHOT_METHODS.md). The coordinates here belong to this one tiger.

## Run it

It needs Anura's PSD, `Untitled_Artwork_3.psd`, which is **not in the repo**. The faces are her own painted pixels, so nothing renders without it. About 5 minutes on two cores.

```bash
uv pip install -e .
mkdir -p build/tiger && cd build/tiger
../../.venv/bin/vizier-kit layers <path to the PSD> -o layers
../../.venv/bin/python ../../reference/tiger_walk/animate.py --layers layers --out frames
../../.venv/bin/vizier-kit psd frames/tiger_*.png --background "#000286" --match <path to the PSD> --name Tiger -o tiger.psd
```

| File | Role |
|---|---|
| `fit_camera.py` | Camera height from the paws: every planted paw fits one floor-level camera to within 2 px |
| `tiger.py` | The rig, the body strokes, and the heads (calm, roar, and two transition faces made from them) |
| `facefill.py` | Paints body colors into the gaps of the calm and roaring faces |
| `animate.py` | Timing, the roar, rendering |

| To change | Edit |
|---|---|
| How far the shoulders travel, rise and push out | `SWAY`, `PUMP`, `BULGE` in `tiger.py` |
| How much the body grows on each step | `SURGE` in `tiger.py` |
| Paw distance and lift over the step | `DEPTH`, `LIFT` in `tiger.py` |
| Pace | `N` (drawings per cycle) in `animate.py`; `ACT` is keyed by drawing number, so move it too |
| The roar | `ACT` in `animate.py` |
| Navy stripes on the body (a look she turned down) | `STRIPES` in `tiger.py` |

## What Anura asked for

- Keep the face from the first tiger drawing on every frame, because the others were rushed.
- One roar, from the open-mouth drawing, eased in with transition faces and with whites as solid as the calm face's.
- The body moves with the steps. Too much side-to-side read as swaying; the weight had to switch in the shoulders.
- The head and body grow a little as it steps in and shrink as the camera backs off.
- A lazy stroll, at half the first version's speed.
- The body colored in, and the face filled to match.
