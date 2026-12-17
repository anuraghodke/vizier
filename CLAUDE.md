# Vizier

An artist gives key frames; Vizier draws the in-between frames the way a good animator would: arcs, timing, overlapping action, occlusion, perspective, believable physics. Never a pixel blend.

There is no fixed pipeline. A Claude Code agent does the work with the `vizier-kit` image tools, a stroke-based frame format, and a written workflow.

## Running an in-betweening job

The workflow is the `inbetween` skill: [.claude/skills/inbetween/SKILL.md](.claude/skills/inbetween/SKILL.md). It is the single source for the steps, the tool reference and the stroke document format.

- In a Claude Code session in this repo: `/inbetween <key frames> "<instruction>"`.
- From a terminal: `python -m vizier.run --keys ... --instruction "..."`, which starts an agent with the same workflow.

If you were started inside a `jobs/<id>/` folder, or asked to in-between, clean up or restyle frames, follow that skill.

## Developing

- Python package `vizier/`: `vizier/kit/` (the `vizier-kit` tools), `vizier/run.py` (job runner), `vizier/propose.py` (proposes the agent's tool changes as pull requests), `vizier/eval.py` (fixture evaluation). The workflow lives in `.claude/skills/inbetween/SKILL.md`.
- The in-betweening agent is allowed to change `vizier/kit/`, `tests/` and the skill while it works a job (see the skill's "Improving the tools"). It proposes each change separately with `python -m vizier.propose <job folder> --title ... --why ...`, which sends the change to the repo as a `[kit-change]` issue carrying a patch; `.github/workflows/kit-change.yml` turns each issue into a pull request against `main`. Nothing is committed or pushed from the checkout, and nobody needs write access or a fork. `vizier.run` records the proposals in `run.json` and proposes anything the agent left.
- Setup: `uv venv && uv pip install -e ".[dev]"`. Tests: `.venv/bin/python -m pytest`.
- `fixtures/` holds Anura's original artwork plus the outputs of the hand-run session that proved the approach. They are for evaluation only, and the session outputs are a baseline to beat, not ground truth.
- `reference/` holds throwaway scripts from hand-run sessions. Read them for technique. `car_shot/`, `monkey_palm/` and `tiger_walk/` run and have READMEs; the older three don't run as-is.
- `docs/SHOT_METHODS.md` is what those shots taught: when to bend the artist's layer, when to use a 3D rig, how to walk a character in depth. Keep it general, since job agents read it.
- `docs/HANDOFF.md` is the v2 plan and milestone list; `docs/NOTES.md` has a demo note per milestone.
- Priorities, in order: correct, then reliable, then fast. Don't optimize speed or cost yet, and don't turn the workflow into a fixed graph.
