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

## After M1: the workflow as a skill, and tools the agent can improve

Asked for by Anura on 29 Nov 2026.

- **The workflow is now the `inbetween` skill** (`.claude/skills/inbetween/SKILL.md`). In a Claude Code session in the repo, `/inbetween <key frames> "<instruction>"` creates a job folder (through `python -m vizier.run --prepare`) and does the job in that session. `vizier.run` still starts an agent from the terminal and puts the same skill text in its prompt, so there is one source for both. The root `CLAUDE.md` is now a pointer plus developer notes.
- **The agent may improve the kit while it works** (the skill's "Improving the tools"): edit `vizier/kit/`, `tests/` and the skill. The rules: keep changes general, don't change how existing frames render, add a test and keep the tests passing, keep the docs true, re-verify the frame, leave the changes uncommitted and list them in `summary.md`. It may add to "Known pitfalls" but not rewrite the ground rules or steps.
- **`vizier.run` records tool changes**: `run.json` lists every kit, test and skill file that changed during the run and whether the tests pass afterwards. A failing test marks the job incomplete.

**Checked**

- `claude -p "/inbetween ..."` loads the skill with the repo path filled in.
- A headless agent started in a job folder can write files under the repo.
- A full run of `yawning_cat_inbetween` through the updated runner: completed, 4 fix cycles, 7.1 min, 50 turns (`jobs/eval-20261129-184012-yawning_cat_inbetween/`).

**Not yet seen**

- That run changed no tools, so no run has yet exercised the improve-the-kit path, and no full job has been run through `/inbetween` itself.
- The agent did suggest a pitfall (a dark seam when a new fill sits under a reused line on opaque art) without adding it; it is now in the skill.
- Two jobs running at once could edit the kit at the same time. Nothing guards against that.

**No frontend** (Anura, 29 Nov 2026): the `inbetween` skill is the interface, so no web UI or API will be built. The old `frontend/` was already removed in the teardown and nothing replaces it; M4 in `HANDOFF.md` is updated to say so.
