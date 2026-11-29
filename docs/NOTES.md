# Milestone notes

Short demo notes for Anura, one per milestone in [HANDOFF.md](HANDOFF.md).

## M0: Orientation and teardown

Branch `v2-agent-harness`.

- **Teardown** is its own commit (`v2: remove LangGraph pipeline and old stack`): `backend/`, `frontend/`, `tests/`, `scripts/`, the phase and plan docs, Docker files, `.env.example`, and the old `pyproject.toml` and `README.md`. Nothing was archived; it is all in git history on `main`.
- **Kept and edited:** `docs/ANIMATION_PRINCIPLES_KNOWLEDGE_BASE.md` and `docs/ANIMATION_STYLE.md`. The old-pipeline notes are gone; the principle content stays, and the knowledge base gained the session's rules of thumb and a review checklist.
- **Moved in:** `docs/HANDOFF.md`, `reference/`, `fixtures/`.
- **Check from §3.1:** the only file mentioning the old stack's names is `docs/HANDOFF.md`.
- New `pyproject.toml` (Pillow, NumPy, OpenCV, scikit-image, jsonschema), `README.md`, `.gitignore`.

## M1: Core tools and one in-between, end to end

**Built**

- `vizier-kit`: `ingest`, `view`, `overlay`, `onion`, `measure`, `render`, `validate`, `points`, `reuse`, `preview`, `sheet`. `points` is an addition to the handoff list: it draws a frame's control points and stroke ids on the grid, for precise edits.
- Stroke document schema (`vizier/kit/frame.schema.json`) and validator, with the checks a schema can't express (duplicate ids, clip references, clip side, z-order of occluders).
- Workflow in the root `CLAUDE.md`. `vizier.run` runs the agent through the `claude` CLI (headless, or `--interactive`), so there is no SDK dependency. `vizier.eval` runs fixtures and writes comparison sheets.
- 14 tool tests (`make test`).

**Acceptance run: `yawning_cat_inbetween`** (29 Nov 2026, `python -m vizier.eval --fixture yawning_cat_inbetween`)

| | |
|---|---|
| Result | completed, all deliverables present |
| Fix cycles | 4, each with real fixes (see the job's `review.md`) |
| Wall clock | 6.5 min, 36 agent turns |

What the agent did, briefly: reused key 3's body pixels below y=806 and re-inked the 90px of body line the erased tail had touched; drew the head as a tilt about the neck with the face 0.55-0.6 of the way up; swung the ears halfway out on an arc and flattened the forehead patches; kept only the lagging tail tip, clipped behind the body line. Its cycle fixes were a tail that read as "a fat fin glued to the neck", ear outlines that bowed like horns instead of kinking like the keys', and ink grain that was too speckled.

Where to look (these folders are git-ignored; they are on Anura's machine):

- `eval_out/yawning_cat_inbetween/comparison-20261129-180535.png`: keys, session output, new output.
- `eval_out/yawning_cat_inbetween/head_comparison.png`: the same, zoomed on the head.
- `jobs/eval-20261129-180535-yawning_cat_inbetween/`: `summary.md`, `plan.md`, `review.md`, `questions.md`, `frames/inbetween_01.json`, `out/`.

**My read against the pass criteria** (Anura judges):

- Head reads as a rotation partway, not a crossfade: yes. Ears swung out, eyes pushed up under the patches, mouth wider, tongue growing.
- Body lines unchanged and seamless: yes, key 3's pixels with one repaired stretch.
- Tail: only the lagging tip shows, clipped behind the body, but more of it shows than in the session output. Whether that is "mostly hidden" enough is Anura's call (the agent raised it in `questions.md`).
- Weaker than the keys: the white whiskers and teeth are a little more speckled than the artist's chalk.

**Changed after the run, from what it showed**

- The agent reported its edges were cleaner than the artist's dry-brush edge and that it could not fix that with points. Added an `edge_rough` style option (ragged edge without specks or holes). `eval_out/yawning_cat_inbetween/inbetween_01_edge_rough2.png` is the agent's frame re-rendered with `edge_rough: 2`; no agent run has used the option yet.
- `render` wrote RGB for opaque frames while the keys are RGBA; the agent had to convert by hand. It now writes RGBA.

**Known gaps going into M2**

- `ingest` underestimates stroke width on art with mixed line weights (cheetah, punching cat), and does not flag the grey smudges in punching cat frame 5. Its style is a first guess the agent tunes.
- `ingest` does not estimate `edge_rough`.
- `check`, multi-frame jobs, restyle and color progression are M2; only the yawning cat has a `job.json`.

**Outcome:** Anura judged the yawning-cat in-between a pass (29 Nov 2026).

**Decisions on the handoff's open questions (§9), confirmed by Anura**

1. Inputs: transparent and opaque PNGs, any canvas size.
2. Output: PNG sequence only; no layered files for Procreate.
3. Interaction: headless by default, with `--interactive` available.
4. Style: a matching procedural texture is acceptable; no sampling of the artist's strokes.
5. Scope: the artist says how many in-betweens; the agent does not decide timing passes.
