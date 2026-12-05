"""Run one in-betweening job with a Claude Code agent.

    python -m vizier.run --keys A.png B.png --instruction "..." [--inbetweens 1] [--interactive]

Creates jobs/<job_id>/, copies the keys in, writes the task prompt, starts the
agent (headless by default) with Bash, Read, Write and Edit, and checks what it
delivered. The agent follows the `inbetween` skill (.claude/skills/inbetween/),
the same workflow `/inbetween` loads in a Claude Code session; the runner puts
its text in the prompt so nothing depends on skill discovery.

The agent may improve the kit while it works. The runner records which kit,
test and skill files changed during the run and whether the tests still pass.
The agent proposes each change as its own pull request against main (see
vizier.propose), and the runner proposes anything it left; --no-pr turns that off.

    python -m vizier.run --prepare --keys ... --instruction "..."

only creates the job folder and prints where it is (used by the skill).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO / ".claude" / "skills" / "inbetween"
SKILL = SKILL_DIR / "SKILL.md"
# What the agent is allowed to improve while it works; changes here are recorded per run.
TOOL_PATHS = ("vizier", "tests", ".claude/skills")
AGENT_TOOLS = "Bash,Read,Write,Edit,Glob,Grep"
REQUIRED = ("plan.md", "review.md", "summary.md")
# Written into each job folder when it is created: the state of the tool files before the agent touched them.
SNAPSHOT = ".tool_snapshot.json"
# Set in the agent's environment by --no-pr: vizier.propose then sends nothing.
NO_PR_ENV = "VIZIER_NO_PR"


def workflow_text() -> str:
    """The skill's body as the agent should read it when the runner starts it:
    frontmatter removed and the skill's placeholders filled in."""
    text = SKILL.read_text()
    if text.startswith("---"):
        text = text.split("---", 2)[2].lstrip("\n")
    text = text.replace("${CLAUDE_SKILL_DIR}/../../..", str(REPO)).replace("${CLAUDE_SKILL_DIR}", str(SKILL_DIR))
    return text.replace("$ARGUMENTS", "(not used: you were started by vizier.run; see the task above)")


def build_prompt(job: Path, keys: list[str], instruction: str, inbetweens: int | None, interactive: bool,
                 open_pr: bool = True) -> str:
    key_lines = "\n".join(f"  {i + 1}. input/{name}" for i, name in enumerate(keys))
    count = ""
    if inbetweens:
        count = (
            f"\nDraw {inbetweens} in-between frame{'s' if inbetweens != 1 else ''} between each consecutive pair of keys. "
            f"Name them out/inbetween_01.png, out/inbetween_02.png, ... in playback order.\n"
        )
    mode = (
        "The artist is here: ask them about real ambiguities with one short question each."
        if interactive else
        "This is a headless run: nobody can answer questions. Write ambiguities to questions.md, "
        "make the most reasonable choice, and say what you chose at the top of plan.md."
    )
    pull_request = (
        f"propose each change as soon as it is done, as the workflow describes, with "
        f"`{sys.executable} -m vizier.propose {job} --title \"...\" --why \"...\"`"
        if open_pr else
        "do not run vizier.propose, because proposals are turned off for this run"
    )
    return f"""You are running a Vizier in-betweening job, started by vizier.run.

Job folder (already created; it is the current folder): {job}
Vizier repo root: {REPO}

Key frames, in playback order:
{key_lines}

The artist's instruction:
{instruction}
{count}
{mode}

Rules for this run:
- Do not read other jobs, or the repo's fixtures/ and reference/ folders: they hold earlier answers and would spoil the result.
- `vizier-kit` is on PATH. Run every vizier-kit command from the job folder.
- You may improve the kit as the workflow's "Improving the tools" section describes: edit files under {REPO / 'vizier'}, {REPO / 'tests'} and {SKILL_DIR}, run the tests with `{sys.executable} -m pytest` from the repo root. Do not commit or push by hand; {pull_request}.
- Look at every view and render you make with the Read tool.
- In review.md, start each render-and-fix cycle with a heading `## Cycle N`.
- Deliver everything step 8 of the workflow lists: final PNGs and preview.gif in out/, plus plan.md, review.md and summary.md.

Follow this workflow exactly.

=== WORKFLOW (the `inbetween` skill, {SKILL}) ===

{workflow_text()}"""


def tool_snapshot(repo: Path = REPO) -> dict[str, str]:
    """Content hash of every kit, test and skill file, to see what a run changed."""
    snap = {}
    for root in TOOL_PATHS:
        for path in sorted((repo / root).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                snap[str(path.relative_to(repo))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return snap


def save_snapshot(job: Path, repo: Path = REPO) -> dict[str, str]:
    """Record the tool files as they are now, and which of them already have uncommitted edits,
    so vizier.propose can tell later what this job changed."""
    files = tool_snapshot(repo)
    status = subprocess.run(["git", "status", "--porcelain", "--", *TOOL_PATHS], cwd=repo, capture_output=True, text=True)
    dirty = sorted(line[3:].strip() for line in status.stdout.splitlines()) if status.returncode == 0 else []
    (job / SNAPSHOT).write_text(json.dumps({"files": files, "dirty": dirty, "tree": tool_tree(repo)}, indent=2) + "\n")
    return files


def tool_tree(repo: Path = REPO) -> str | None:
    """The tool files as they are on disk right now, stored as a git tree object (ignored files left out).
    Returns its id, or None when `repo` is not a git checkout. Two of these can be diffed into a patch,
    which is how vizier.propose separates one change from the next. The checkout's own index is not touched."""
    paths = [p for p in TOOL_PATHS if (repo / p).exists()]
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        try:
            add = subprocess.run(["git", "add", "-A", "--", *paths], cwd=repo, env=env, capture_output=True)
            tree = subprocess.run(["git", "write-tree"], cwd=repo, env=env, capture_output=True, text=True)
        except FileNotFoundError:
            return None
    return tree.stdout.strip() if add.returncode == 0 and tree.returncode == 0 else None


def tool_changes(before: dict[str, str], after: dict[str, str]) -> list[str]:
    changed = [f"modified {p}" for p in after if p in before and after[p] != before[p]]
    changed += [f"added {p}" for p in after if p not in before]
    changed += [f"removed {p}" for p in before if p not in after]
    return sorted(changed)


def tests_pass(repo: Path = REPO) -> tuple[bool, str]:
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=repo, capture_output=True, text=True)
    lines = (proc.stdout or proc.stderr).strip().splitlines()
    return proc.returncode == 0, lines[-1] if lines else ""


def create_job(keys: list[Path], jobs_dir: Path, job_id: str | None) -> tuple[Path, list[str]]:
    for key in keys:
        if not key.is_file():
            raise FileNotFoundError(f"key frame not found: {key}")
    names = [key.name for key in keys]
    if len(set(names)) != len(names):
        raise ValueError(f"key frames must have distinct file names, got {names}")
    job_id = job_id or f"{datetime.now():%Y%m%d-%H%M%S}-{re.sub(r'[^A-Za-z0-9]+', '-', keys[0].stem).strip('-').lower()}"
    job = (jobs_dir / job_id).resolve()
    if job.exists():
        raise FileExistsError(f"{job} already exists; pick another --job-id")
    for sub in ("input", "work", "frames", "out"):
        (job / sub).mkdir(parents=True)
    for key in keys:
        dest = job / "input" / key.name
        shutil.copyfile(key, dest)
        dest.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)  # the keys are the artist's: read-only
    save_snapshot(job)
    return job, names


def agent_env(open_pr: bool = True) -> dict:
    """The agent's environment, with this interpreter's bin folder (where vizier-kit lives) on PATH."""
    env = dict(os.environ)
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', '')}"
    if not open_pr:
        env[NO_PR_ENV] = "1"
    return env


def _progress(event: dict) -> str | None:
    """One short line for an agent event, or None to stay quiet."""
    if event.get("type") != "assistant":
        return None
    parts = []
    for block in event.get("message", {}).get("content", []):
        if block.get("type") == "text" and block.get("text", "").strip():
            parts.append(block["text"].strip().splitlines()[0][:160])
        elif block.get("type") == "tool_use":
            arg = block.get("input", {})
            detail = arg.get("command") or arg.get("file_path") or arg.get("pattern") or ""
            parts.append(f"[{block.get('name')}] {str(detail).splitlines()[0][:140] if detail else ''}")
    return "\n".join(f"  {p}" for p in parts) or None


def run_headless(job: Path, prompt: str, model: str | None, timeout_min: float, quiet: bool, open_pr: bool = True) -> dict:
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--allowedTools", AGENT_TOOLS, "--add-dir", str(REPO)]
    if model:
        cmd += ["--model", model]
    result: dict = {}
    deadline = time.monotonic() + timeout_min * 60
    with open(job / "agent_log.jsonl", "w") as log, open(job / "agent_stderr.log", "w") as err:
        proc = subprocess.Popen(cmd, cwd=job, env=agent_env(open_pr), stdout=subprocess.PIPE, stderr=err, text=True)
        try:
            for line in proc.stdout:
                log.write(line)
                log.flush()
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "result":
                    result = event
                elif not quiet and (text := _progress(event)):
                    print(text, flush=True)
                if time.monotonic() > deadline:
                    proc.kill()
                    result = {"is_error": True, "result": f"timed out after {timeout_min:g} minutes"}
                    break
            proc.wait()
        finally:
            if proc.poll() is None:
                proc.kill()
    if not result:
        tail = (job / "agent_stderr.log").read_text()[-600:]
        result = {"is_error": True, "result": f"the agent exited (code {proc.returncode}) without a result. {tail}".strip()}
    return result


def collect(job: Path, key_names: list[str]) -> dict:
    """What the agent delivered, and what is missing."""
    outputs = sorted(p.name for p in (job / "out").glob("*.png"))
    missing = [name for name in REQUIRED if not (job / name).is_file()]
    if not outputs:
        missing.append("out/*.png")
    if not (job / "out" / "preview.gif").is_file():
        missing.append("out/preview.gif")
    if not list((job / "frames").glob("*.json")):
        missing.append("frames/*.json")
    review = (job / "review.md").read_text() if (job / "review.md").is_file() else ""
    cycles = len(re.findall(r"^#+\s*Cycle\b", review, flags=re.MULTILINE | re.IGNORECASE))
    questions = job / "questions.md"
    return {
        "outputs": outputs,
        "missing": missing,
        "review_cycles": cycles,
        "has_questions": questions.is_file() and bool(questions.read_text().strip()),
        "keys": key_names,
    }


def run_job(keys, instruction: str, inbetweens: int | None = None, jobs_dir=REPO / "jobs", job_id: str | None = None,
            model: str | None = None, timeout_min: float = 120, quiet: bool = False, open_pr: bool = True) -> dict:
    """Run a headless job to completion. Returns the run record (also written to run.json)."""
    job, names = create_job([Path(k) for k in keys], Path(jobs_dir), job_id)
    prompt = build_prompt(job, names, instruction, inbetweens, interactive=False, open_pr=open_pr)
    (job / "task.md").write_text(prompt)
    if not quiet:
        print(f"job folder: {job}\nagent running (log: {job / 'agent_log.jsonl'})", flush=True)
    before = json.loads((job / SNAPSHOT).read_text())["files"]
    started = time.monotonic()
    result = run_headless(job, prompt, model, timeout_min, quiet, open_pr)
    changes = tool_changes(before, tool_snapshot())
    tests_ok, tests_line = tests_pass() if changes else (None, "")
    from vizier import propose  # imported here: vizier.propose imports this module
    leftover = None
    if changes and open_pr:
        # Whatever the agent changed and did not propose itself goes out as one last proposal.
        leftover = propose.propose(job, tests=(tests_ok, tests_line))
    record = {
        "job": str(job),
        "instruction": instruction,
        "inbetweens": inbetweens,
        "wall_clock_s": round(time.monotonic() - started, 1),
        "agent_error": bool(result.get("is_error")),
        "agent_turns": result.get("num_turns"),
        "agent_cost_usd": result.get("total_cost_usd"),
        "agent_final_message": result.get("result"),
        "tool_changes": changes,
        "tests_pass_after_tool_changes": tests_ok,
        "tests_summary": tests_line,
        "tool_proposals": propose.proposals(job),
        "tool_changes_not_proposed": leftover["reason"] if leftover and leftover["status"] == "skipped" else None,
        **collect(job, names),
    }
    record["ok"] = not record["agent_error"] and not record["missing"] and tests_ok is not False
    (job / "run.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def summarize(record: dict) -> str:
    lines = [
        f"job:           {record['job']}",
        f"status:        {'ok' if record['ok'] else 'INCOMPLETE'}",
        f"wall clock:    {record['wall_clock_s'] / 60:.1f} min, {record['agent_turns']} agent turns",
        f"review cycles: {record['review_cycles']}",
        f"outputs:       {', '.join(record['outputs']) or 'none'}",
    ]
    if record["missing"]:
        lines.append(f"missing:       {', '.join(record['missing'])}")
    if record["agent_error"]:
        lines.append(f"agent error:   {record['agent_final_message']}")
    if record.get("tool_changes"):
        verdict = "tests pass" if record["tests_pass_after_tool_changes"] else f"TESTS FAIL: {record['tests_summary']}"
        lines.append(f"tool changes:  {len(record['tool_changes'])} file(s), uncommitted, {verdict}")
        lines += [f"                 {c}" for c in record["tool_changes"]]
        for proposal in record.get("tool_proposals") or []:
            lines.append(f"proposed:      {proposal['title']}: {proposal['url']}")
        if record.get("tool_proposals"):
            lines.append("                 each issue becomes a pull request against main; the changes stay uncommitted here,")
            lines.append(f"                 so discard them before you pull once merged: git checkout -- {' '.join(TOOL_PATHS)}")
        if record.get("tool_changes_not_proposed"):
            lines.append(f"not proposed:  {record['tool_changes_not_proposed']}")
    if record["has_questions"]:
        lines.append(f"questions for the artist: {Path(record['job']) / 'questions.md'}")
    lines.append(f"read next:     {Path(record['job']) / 'summary.md'}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vizier.run", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--keys", nargs="+", required=True, help="key frames, in playback order")
    parser.add_argument("--instruction", required=True, help="what the artist wants, in their words")
    parser.add_argument("--inbetweens", type=int, help="in-betweens to draw between each pair of keys")
    parser.add_argument("--interactive", action="store_true", help="open an interactive Claude Code session instead of running headless")
    parser.add_argument("--prepare", action="store_true", help="only create the job folder and print where it is; start no agent")
    parser.add_argument("--job-id", help="folder name under the jobs folder (default: timestamp + first key name)")
    parser.add_argument("--jobs-dir", default=str(REPO / "jobs"))
    parser.add_argument("--model", help="model alias or id to pass to claude")
    parser.add_argument("--no-pr", action="store_true", help="don't propose the agent's tool changes as pull requests")
    parser.add_argument("--timeout-min", type=float, default=120, help="stop a headless run after this long (default 120)")
    args = parser.parse_args(argv)
    if not args.prepare and shutil.which("claude") is None:
        print("the `claude` CLI is not on PATH; install Claude Code and log in first", file=sys.stderr)
        return 2
    try:
        if args.prepare:
            job, names = create_job([Path(k) for k in args.keys], Path(args.jobs_dir), args.job_id)
            (job / "task.md").write_text(
                f"Key frames, in playback order:\n" + "".join(f"  {i + 1}. input/{n}\n" for i, n in enumerate(names))
                + f"\nThe artist's instruction:\n{args.instruction}\n"
                + (f"\nIn-betweens between each pair of keys: {args.inbetweens}\n" if args.inbetweens else ""))
            print(f"job folder: {job}\nkeys:       {', '.join('input/' + n for n in names)}\n"
                  f"vizier-kit: {Path(sys.executable).parent / 'vizier-kit'}\ntask:       {job / 'task.md'}")
            return 0
        if args.interactive:
            job, names = create_job([Path(k) for k in args.keys], Path(args.jobs_dir), args.job_id)
            prompt = build_prompt(job, names, args.instruction, args.inbetweens, interactive=True, open_pr=not args.no_pr)
            (job / "task.md").write_text(prompt)
            print(f"job folder: {job}")
            os.chdir(job)
            cmd = ["claude", prompt, "--add-dir", str(REPO)] + (["--model", args.model] if args.model else [])
            os.execvpe("claude", cmd, agent_env(not args.no_pr))
        record = run_job(args.keys, args.instruction, args.inbetweens, args.jobs_dir, args.job_id, args.model, args.timeout_min,
                         open_pr=not args.no_pr)
    except (FileNotFoundError, FileExistsError, ValueError) as err:
        print(f"vizier.run: {err}", file=sys.stderr)
        return 2
    print("\n" + summarize(record))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
