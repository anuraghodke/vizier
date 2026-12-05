"""Propose one tool change an in-betweening agent made, as a pull request against main.

    python -m vizier.propose <job folder> --title "..." --why "..." [--dry-run]

While it works a job the agent may improve the kit, the tests and the skill
(the skill's "Improving the tools"). It runs this command after each change.
The command takes everything that changed in those files since the job's last
proposal (or since the job folder was created) and sends it to the Vizier repo
as an issue that carries the patch. A workflow in the repo
(.github/workflows/kit-change.yml) turns the issue into a pull request against
main, which only the repo's owner can merge. So each change is its own pull
request.

Nothing is committed or pushed, and no fork is made: the checkout, its branch
and its uncommitted files stay exactly as they are. All it needs is the `gh`
CLI logged in to any GitHub account.

A change that builds on an earlier one from the same job (say both add a test
to the same file) cannot apply to main until the earlier one is merged. Its
issue waits, and its pull request opens when that happens.

Nothing is sent when the tests fail, when nothing changed, when the patch would
not apply to origin/main even after the job's earlier changes, when it is too
large for an issue, or when `git` or `gh` can't do the job. The reason is
printed and the change stays where it is, to be sent with the next proposal.

`vizier.run` calls this once more after a headless job, for anything the agent
changed and did not propose. --dry-run does everything except open the issue.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from vizier.run import NO_PR_ENV, REPO, SNAPSHOT, TOOL_PATHS, tests_pass, tool_tree

BASE = "main"
CHANGES_DIR = "tool_changes"  # in the job folder: one NN.patch and NN.json per proposal
# The issue format, read by .github/scripts/kit_change_to_pr.py. Change both together.
PREFIX = "[kit-change]"
PAYLOAD = "<!-- vizier-patch:payload -->"
BEGIN, END = "<!-- vizier-patch:begin -->", "<!-- vizier-patch:end -->"
MAX_BODY = 65000  # GitHub's limit for an issue body is 65536 characters
KINDS = {"A": "added", "D": "removed"}


class CannotPropose(Exception):
    """A reason nothing could be sent; the change stays where it is."""


def _run(cmd: list[str], cwd: Path, what: str) -> str:
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True)
    except FileNotFoundError:
        raise CannotPropose(f"`{cmd[0]}` is not installed") from None
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).decode(errors="replace").strip().splitlines()
        raise CannotPropose(f"{what}: {detail[-1] if detail else f'{cmd[0]} exited {proc.returncode}'}")
    return proc.stdout.decode(errors="replace").strip()


def tool_changes_section(job: Path) -> str:
    """The agent's own account of its changes: the "Tool changes" section of summary.md."""
    summary = job / "summary.md"
    if not summary.is_file():
        return ""
    match = re.search(r"^#+[ \t]*Tool changes[^\n]*\n(.*?)(?=^#|\Z)", summary.read_text(), flags=re.M | re.S | re.I)
    return match.group(1).strip() if match else ""


def proposals(job: Path) -> list[dict]:
    """What this job has proposed so far, in order."""
    return [json.loads(p.read_text()) for p in sorted((Path(job) / CHANGES_DIR).glob("[0-9]*.json"))]


def applies(repo: Path, patch: bytes, earlier: list[bytes]) -> tuple[bool, bool]:
    """Does `patch` apply to origin/main as it is, and does it once the job's `earlier` patches are in?
    Works in a scratch index: no file in the checkout is touched."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def start_over():
            subprocess.run(["git", "read-tree", f"origin/{BASE}"], cwd=repo, env=env, check=True, capture_output=True)

        def apply(p: bytes) -> bool:
            return subprocess.run(["git", "apply", "--cached", "-"], cwd=repo, env=env, input=p, capture_output=True).returncode == 0

        start_over()
        alone = apply(patch)
        if alone or not earlier:
            return alone, alone
        start_over()
        for p in earlier:
            apply(p)  # one that is merged already no longer applies, and is not needed
        return False, apply(patch)


def issue_body(why: str, changes: list[str], tests_line: str, earlier: list[dict], alone: bool, patch: bytes) -> str:
    parts = [why.strip()] if why.strip() else []
    parts.append("**Files**\n\n" + "\n".join(f"- {c}" for c in changes))
    parts.append(f"**Tests:** `{tests_line or 'pass'}`")
    if earlier:
        refs = ", ".join("#" + e["url"].rstrip("/").rsplit("/", 1)[-1] for e in earlier)
        parts.append(f"Earlier changes from the same in-betweening job: {refs}."
                     + ("" if alone else " This one builds on them: its pull request opens once they are merged."))
    parts.append("Sent by `python -m vizier.propose`. A workflow in this repo turns this issue into a pull request.")
    encoded = base64.b64encode(gzip.compress(patch, mtime=0)).decode()
    lines = "\n".join(encoded[i:i + 76] for i in range(0, len(encoded), 76))
    parts.append(f"{PAYLOAD}\n<details><summary>Patch (gzip + base64, applied by the workflow)</summary>\n\n"
                 f"{BEGIN}\n```\n{lines}\n```\n{END}\n\n</details>")
    return "\n\n".join(parts) + "\n"


def open_issue(repo: Path, title: str, body: str) -> str:
    """Open the issue on the repo this checkout was cloned from. Returns its URL."""
    target = json.loads(_run(["gh", "repo", "view", "--json", "nameWithOwner"], repo,
                             "could not read the GitHub repo (is `gh` logged in? try `gh auth login`)"))["nameWithOwner"]
    with tempfile.TemporaryDirectory() as tmp:
        body_file = Path(tmp) / "body.md"
        body_file.write_text(body)
        out = _run(["gh", "issue", "create", "--repo", target, "--title", f"{PREFIX} {title}",
                    "--body-file", str(body_file)], repo, "could not open the issue")
    return out.splitlines()[-1].strip()


def propose(job: Path, title: str | None = None, why: str | None = None, dry_run: bool = False,
            repo: Path = REPO, tests: tuple[bool, str] | None = None) -> dict:
    """Send the tool changes made since the job's last proposal as one issue.

    Returns {"status", "changes", ...}: status is "opened" (with "url", "title", "waits"), "dry_run" (with "patch"),
    "no_changes", or "skipped" (with "reason"). Never raises for an ordinary failure.
    """
    job = Path(job).resolve()
    if os.environ.get(NO_PR_ENV):
        return {"status": "skipped", "changes": [], "reason": "proposals are turned off for this run"}
    if not (job / SNAPSHOT).is_file():
        return {"status": "skipped", "changes": [], "reason": f"{job} has no {SNAPSHOT}; was it created by vizier.run?"}
    state = json.loads((job / SNAPSHOT).read_text())
    before, now = state.get("tree"), tool_tree(repo)
    if not before or not now:
        return {"status": "skipped", "changes": [], "reason": f"{repo} is not a git checkout, so there is nothing to compare against"}
    result: dict = {"status": "skipped", "changes": []}
    try:
        status = _run(["git", "diff", "--name-status", "--no-renames", before, now], repo, "could not compare the tool files")
        changes = sorted(f"{KINDS.get(line[0], 'modified')} {line.split(None, 1)[1]}" for line in status.splitlines() if line.strip())
        if not changes:
            return {"status": "no_changes", "changes": []}
        result["changes"] = changes
        tests_ok, tests_line = tests or tests_pass(repo)
        if not tests_ok:
            raise CannotPropose(f"the tests fail ({tests_line}); fix or undo the change first")
        patch = subprocess.run(["git", "diff", "--binary", "--full-index", "--no-renames", before, now],
                               cwd=repo, capture_output=True, check=True).stdout
        earlier = proposals(job)
        _run(["git", "fetch", "-q", "origin", BASE], repo, f"could not fetch origin/{BASE}")
        alone, after_earlier = applies(repo, patch, [(job / CHANGES_DIR / e["patch"]).read_bytes() for e in earlier])
        if not (alone or after_earlier):
            raise CannotPropose(f"the change does not apply onto origin/{BASE}; this checkout is behind it or had "
                                f"other uncommitted edits to the same lines when the job started")
        title = " ".join((title or "Tool changes from an in-betweening job").split())
        body = issue_body(why if why is not None else tool_changes_section(job), changes, tests_line, earlier, alone, patch)
        if len(body) > MAX_BODY:
            raise CannotPropose(f"the change is too large to send as an issue ({len(body)} characters, limit {MAX_BODY})")
        (job / CHANGES_DIR).mkdir(exist_ok=True)
        if dry_run:
            (job / CHANGES_DIR / "dry-run.patch").write_bytes(patch)
            return {"status": "dry_run", "changes": changes, "patch": str(job / CHANGES_DIR / "dry-run.patch")}
        url = open_issue(repo, title, body)
        name = f"{len(earlier) + 1:02d}"
        (job / CHANGES_DIR / f"{name}.patch").write_bytes(patch)
        result = {"status": "opened", "changes": changes, "url": url, "title": title, "waits": not alone, "patch": f"{name}.patch"}
        (job / CHANGES_DIR / f"{name}.json").write_text(json.dumps(result, indent=2) + "\n")
        # The next proposal starts from here.
        (job / SNAPSHOT).write_text(json.dumps({**state, "tree": now}, indent=2) + "\n")
        return result
    except CannotPropose as err:
        return {**result, "reason": str(err)}


def describe(result: dict) -> str:
    """A line or two for a person: what happened to the change."""
    status = result["status"]
    if status == "opened":
        when = "once the job's earlier changes are merged" if result.get("waits") else "within a minute or two"
        return f"proposed: {result['url']}\nA pull request against {BASE} opens from that issue {when}."
    if status == "dry_run":
        return f"dry run: {len(result['changes'])} file(s) would be proposed; the patch is at {result['patch']}"
    if status == "no_changes":
        return "nothing to propose: no kit, test or skill file changed since the last proposal"
    return f"not proposed: {result['reason']}. The change is left uncommitted."


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vizier.propose", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", help="the job folder (jobs/<id>)")
    parser.add_argument("--title", help="what the change does, in one line; it becomes the pull request title")
    parser.add_argument("--why", help="what was wrong or missing and which test covers it; it becomes the description "
                                      "(default: the \"Tool changes\" section of the job's summary.md)")
    parser.add_argument("--dry-run", action="store_true", help="do everything except open the issue")
    args = parser.parse_args(argv)
    if not Path(args.job).is_dir():
        print(f"vizier.propose: no such job folder: {args.job}", file=sys.stderr)
        return 2
    result = propose(Path(args.job), args.title, args.why, args.dry_run)
    print(describe(result))
    return 1 if result["status"] == "skipped" else 0


if __name__ == "__main__":
    sys.exit(main())
