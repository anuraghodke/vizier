# Car shot

A convertible revs, launches, whips around in a loop and passes close to the camera. Built from Anura's eight drawings in `fixtures/car_shot/input/`; the approved cut is in `fixtures/car_shot/session_output/` (52 drawings: 4.5 s on ones, 5 s on twos, holds in `timing.csv`).

The general method is in [docs/SHOT_METHODS.md](../../docs/SHOT_METHODS.md). The numbers in this code belong to this one car.

## Run it

From the repo root. The scripts write into the current folder, so run them from a scratch one. About 5 minutes.

```bash
uv pip install -e ".[shots]"
mkdir -p build/car && cd build/car
../../.venv/bin/python ../../reference/car_shot/make_styled.py   # launch to the end; run first
../../.venv/bin/python ../../reference/car_shot/make_rev.py      # the rev, then final_frames/ and the GIFs
```

| File | Role |
|---|---|
| `crop.py` | Loads the drawings, makes gridded views |
| `fit_car.py` | Points marked by hand, and the solver: one symmetric car, one camera, four poses |
| `check_fit.py`, `make_rig_check.py` | Hidden-point test; the overlay in `rig_check.png` |
| `make_whip.py` | Ground path, drift, lean, spacing |
| `render_rig.py`, `styled.py` | Depth buffer and guide car; the car in the artist's style |
| `make_styled.py`, `closeup.py` | Smoke and everything from the launch on; the close pass |
| `make_rev.py` | Bends drawings 1 and 2 for the rev, then assembles the cut |
| `car_rig_test.py` | Synthetic test: rig against plain 2D interpolation |

## The drawings

1 and 3 are finished and show opposite sides of the car. 2 is 1 with fire and smoke. 4 is a rough **rear** view, 5 a rough larger front view. 6 to 8 are close-ups of the driver, used only to place the close pass.

## How well the rig fits

Median point error as a share of car width, all four drawings fitted together:

| Drawing | 1 | 3 | 4 | 5 |
|---|---|---|---|---|
| Fitted | 1.9% | 2.3% | 2.4% | 6.2% |
| Point hidden, then predicted | 3.1% | 4.0% | 6.6% | 7.6% |

Drawing 5 has stronger perspective than one shared car allows.

## What Anura asked for, and where it lives

| Request | Setting |
|---|---|
| Super snappy, whipping around | `SPACING`, `DRIFT`, `LEAN` in `make_whip.py` (23 in-betweens cut to 8) |
| Rev up first, rocking side to side | `REV` in `make_rev.py` |
| Less stretch while revving | `STRETCH` in `make_rev.py` (cut to 42%) |
| No wheel pattern | Plain wheels in `styled.py` |
| See-through smoke nearly fills the screen | `GROW`, `SEE` in `make_styled.py` |
| Circle right in front of the camera, car only | `SH` in `closeup.py` |

## Known flaws

- The look shifts when the cut moves between the artist's drawings and the generated car, whose lines are cleaner and more even.
- The cockpit is invented, and large flat areas look plain up close.
- The last four drawings (driving off into smoke) are an addition Anura hasn't confirmed.
- Points are marked by hand. Nothing finds them automatically yet.
