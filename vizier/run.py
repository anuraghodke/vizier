"""Run one in-betweening job with a Claude Code agent.

    python -m vizier.run --keys A.png B.png --instruction "..." [--inbetweens 1] [--interactive]

Creates jobs/<job_id>/, copies the keys in, writes the task prompt, starts the
agent (headless by default) with Bash, Read, Write and Edit, and checks what it
delivered. The agent follows the workflow in the repo's CLAUDE.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORKFLOW = REPO / "CLAUDE.md"
AGENT_TOOLS = "Bash,Read,Write,Edit,Glob,Grep"
REQUIRED = ("plan.md", "review.md", "summary.md")


def build_prompt(keys: list[str], instruction: str, inbetweens: int | None, interactive: bool) -> str:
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
    return f"""You are running a Vizier in-betweening job. The current folder is the job folder.

Follow "The in-betweening workflow" in {WORKFLOW} exactly (read that file first if it is not already in your context). The animation references it names are in {REPO / 'docs'}.

Key frames, in playback order:
{key_lines}

The artist's instruction:
{instruction}
{count}
{mode}

Rules for this run:
- Work only inside this job folder. Do not read other jobs, or the repo's fixtures/ and reference/ folders: they hold earlier answers and would spoil the result.
- `vizier-kit` is on PATH. Run every command from this folder.
- Look at every view and render you make with the Read tool.
- In review.md, start each render-and-fix cycle with a heading `## Cycle N`.
- Deliver everything step 8 of the workflow lists: final PNGs and preview.gif in out/, plus plan.md, review.md and summary.md.
"""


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
    return job, names


def agent_env() -> dict:
    """The agent's environment, with this interpreter's bin folder (where vizier-kit lives) on PATH."""
    env = dict(os.environ)
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', '')}"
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


def run_headless(job: Path, prompt: str, model: str | None, timeout_min: float, quiet: bool) -> dict:
    cmd = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
           "--allowedTools", AGENT_TOOLS, "--add-dir", str(REPO)]
    if model:
        cmd += ["--model", model]
    result: dict = {}
    deadline = time.monotonic() + timeout_min * 60
    with open(job / "agent_log.jsonl", "w") as log, open(job / "agent_stderr.log", "w") as err:
        proc = subprocess.Popen(cmd, cwd=job, env=agent_env(), stdout=subprocess.PIPE, stderr=err, text=True)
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
            model: str | None = None, timeout_min: float = 120, quiet: bool = False) -> dict:
    """Run a headless job to completion. Returns the run record (also written to run.json)."""
    job, names = create_job([Path(k) for k in keys], Path(jobs_dir), job_id)
    prompt = build_prompt(names, instruction, inbetweens, interactive=False)
    (job / "task.md").write_text(prompt)
    if not quiet:
        print(f"job folder: {job}\nagent running (log: {job / 'agent_log.jsonl'})", flush=True)
    started = time.monotonic()
    result = run_headless(job, prompt, model, timeout_min, quiet)
    record = {
        "job": str(job),
        "instruction": instruction,
        "inbetweens": inbetweens,
        "wall_clock_s": round(time.monotonic() - started, 1),
        "agent_error": bool(result.get("is_error")),
        "agent_turns": result.get("num_turns"),
        "agent_cost_usd": result.get("total_cost_usd"),
        "agent_final_message": result.get("result"),
        **collect(job, names),
    }
    record["ok"] = not record["agent_error"] and not record["missing"]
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
    parser.add_argument("--job-id", help="folder name under the jobs folder (default: timestamp + first key name)")
    parser.add_argument("--jobs-dir", default=str(REPO / "jobs"))
    parser.add_argument("--model", help="model alias or id to pass to claude")
    parser.add_argument("--timeout-min", type=float, default=120, help="stop a headless run after this long (default 120)")
    args = parser.parse_args(argv)
    if shutil.which("claude") is None:
        print("the `claude` CLI is not on PATH; install Claude Code and log in first", file=sys.stderr)
        return 2
    try:
        if args.interactive:
            job, names = create_job([Path(k) for k in args.keys], Path(args.jobs_dir), args.job_id)
            prompt = build_prompt(names, args.instruction, args.inbetweens, interactive=True)
            (job / "task.md").write_text(prompt)
            print(f"job folder: {job}")
            os.chdir(job)
            cmd = ["claude", prompt, "--add-dir", str(REPO)] + (["--model", args.model] if args.model else [])
            os.execvpe("claude", cmd, agent_env())
        record = run_job(args.keys, args.instruction, args.inbetweens, args.jobs_dir, args.job_id, args.model, args.timeout_min)
    except (FileNotFoundError, FileExistsError, ValueError) as err:
        print(f"vizier.run: {err}", file=sys.stderr)
        return 2
    print("\n" + summarize(record))
    return 0 if record["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
