"""Open a pull request against main with the tool changes a job's agent made.

    python -m vizier.propose <job folder> [--title "..."] [--dry-run]

While it works a job the agent may improve the kit, the tests and the skill
(the skill's "Improving the tools"). This command finds the files that changed
since the job folder was created, puts just those changes on a new branch cut
from origin/main, pushes it and opens a pull request. It works in a temporary
git worktree, so your checkout, your current branch and your uncommitted files
are left exactly as they are.

`vizier.run` calls this after a headless job; an agent working interactively
runs it itself at the end of the job. Running it again for the same job prints
the pull request that is already open.

No pull request is opened when the tests fail, when nothing changed, or when
`git` or `gh` can't do the job (not installed, not logged in, the change doesn't
apply onto origin/main). The reason is printed and the changes stay uncommitted.

The branch is pushed to the repo itself, never to a fork, so you need write
access: ask the repo owner to add you as a collaborator. Without it no pull
request is opened. Collaborators can push branches but not merge: main only
takes pull requests the owner has approved.

--dry-run builds the branch locally and stops: nothing is pushed.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from vizier.run import REPO, SNAPSHOT, TOOL_PATHS, tests_pass, tool_changes, tool_snapshot

BASE = "main"
PR_RECORD = "tool_pr.json"
CAN_PUSH = ("ADMIN", "MAINTAIN", "WRITE")


class CannotPropose(Exception):
    """A reason no pull request could be opened; the changes stay where they are."""


def _run(cmd: list[str], cwd: Path, what: str, stdin: bytes | None = None) -> str:
    try:
        proc = subprocess.run(cmd, cwd=cwd, input=stdin, capture_output=True)
    except FileNotFoundError:
        raise CannotPropose(f"`{cmd[0]}` is not installed") from None
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).decode(errors="replace").strip().splitlines()
        raise CannotPropose(f"{what}: {detail[-1] if detail else f'{cmd[0]} exited {proc.returncode}'}")
    return proc.stdout.decode(errors="replace").strip()


def _ok(cmd: list[str], cwd: Path) -> bool:
    return subprocess.run(cmd, cwd=cwd, capture_output=True).returncode == 0


def tool_changes_section(job: Path) -> str:
    """The agent's own account of its changes: the "Tool changes" section of summary.md."""
    summary = job / "summary.md"
    if not summary.is_file():
        return ""
    match = re.search(r"^#+[ \t]*Tool changes[^\n]*\n(.*?)(?=^#|\Z)", summary.read_text(), flags=re.M | re.S | re.I)
    return match.group(1).strip() if match else ""


def pr_body(job: Path, changes: list[str], tests_line: str, already_dirty: list[str]) -> str:
    parts = [f"Tool changes the in-betweening agent made while working job `{job.name}`."]
    section = tool_changes_section(job)
    if section:
        parts.append(f"## What changed and why\n\n{section}")
    parts.append("## Files\n\n" + "\n".join(f"- {c}" for c in changes))
    parts.append(f"## Tests\n\n`{tests_line or 'pass'}`")
    if already_dirty:
        parts.append("**Note:** these files already had uncommitted edits before the job started, and those edits "
                     "are part of this pull request too:\n\n" + "\n".join(f"- {p}" for p in already_dirty))
    parts.append("Opened by `python -m vizier.propose`.")
    return "\n\n".join(parts) + "\n"


def build_branch(repo: Path, tree: Path, branch: str, changes: list[str], title: str) -> bool:
    """Commit `changes` onto a new `branch` cut from origin/main, in the worktree `tree`.
    False when origin/main already has them."""
    _run(["git", "fetch", "-q", "origin", BASE], repo, f"could not fetch origin/{BASE}")
    _run(["git", "worktree", "add", "-q", "-B", branch, str(tree), f"origin/{BASE}"], repo, "could not create a worktree")
    for change in changes:
        kind, path = change.split(" ", 1)
        if kind == "removed":
            if (tree / path).exists():
                _run(["git", "rm", "-q", "--", path], tree, f"could not remove {path}")
        elif kind == "added" or not _ok(["git", "cat-file", "-e", f"HEAD:{path}"], repo):
            (tree / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(repo / path, tree / path)
            _run(["git", "add", "--", path], tree, f"could not add {path}")
        else:
            # Only this checkout's edits to the file, so a checkout that is behind main doesn't undo newer work.
            patch = subprocess.run(["git", "diff", "--binary", "HEAD", "--", path], cwd=repo, capture_output=True).stdout
            if patch.strip():
                _run(["git", "apply", "--3way", "--index", "-"], tree,
                     f"the change to {path} does not apply onto origin/{BASE} (update your checkout and try again)", stdin=patch)
    if _ok(["git", "diff", "--cached", "--quiet"], tree):
        return False
    _run(["git", "commit", "-q", "-m", title], tree, "could not commit")
    return True


def push_and_open(repo: Path, tree: Path, branch: str, title: str, body: str) -> str:
    """Push `branch` to origin and open the pull request. Returns its URL. Never forks: without write
    access to the repo there is no pull request."""
    info = json.loads(_run(["gh", "repo", "view", "--json", "nameWithOwner,viewerPermission"], repo,
                           "could not read the GitHub repo (is `gh` logged in? try `gh auth login`)"))
    target = info["nameWithOwner"]
    if info.get("viewerPermission") not in CAN_PUSH:
        raise CannotPropose(f"you don't have write access to {target}; ask its owner to add you as a collaborator, "
                            f"then run `python -m vizier.propose` on this job again")
    _run(["git", "push", "-q", "origin", f"{branch}:{branch}"], tree, "could not push the branch")
    body_file = tree.parent / "body.md"
    body_file.write_text(body)
    out = _run(["gh", "pr", "create", "--repo", target, "--base", BASE, "--head", branch,
                "--title", title, "--body-file", str(body_file)], tree, "could not open the pull request")
    return out.splitlines()[-1].strip()


def propose(job: Path, title: str | None = None, dry_run: bool = False, repo: Path = REPO,
            tests: tuple[bool, str] | None = None) -> dict:
    """Open a pull request for the tool changes made since `job` was created.

    Returns {"status", "changes", ...}: status is "opened" (with "url" and "branch"), "dry_run" (with "branch"),
    "no_changes", or "skipped" (with "reason"). Never raises for an ordinary failure.
    """
    job = Path(job).resolve()
    record_file = job / PR_RECORD
    if record_file.is_file() and not dry_run:
        return json.loads(record_file.read_text())
    if not (job / SNAPSHOT).is_file():
        return {"status": "skipped", "changes": [], "reason": f"{job} has no {SNAPSHOT}; was it created by vizier.run?"}
    snapshot = json.loads((job / SNAPSHOT).read_text())
    changes = tool_changes(snapshot["files"], tool_snapshot(repo))
    changes = [c for c in changes if not _ok(["git", "check-ignore", "-q", "--", c.split(" ", 1)[1]], repo)]
    if not changes:
        return {"status": "no_changes", "changes": []}
    result: dict = {"status": "skipped", "changes": changes}
    tests_ok, tests_line = tests or tests_pass(repo)
    if not tests_ok:
        return {**result, "reason": f"the tests fail ({tests_line}); fix or undo the tool changes first"}

    title = title or f"Kit changes from in-betweening job {job.name}"
    branch = f"kit/{re.sub(r'[^A-Za-z0-9._-]+', '-', job.name).strip('-.')}"
    already_dirty = sorted(set(snapshot.get("dirty", [])) & {c.split(" ", 1)[1] for c in changes})
    scratch = Path(tempfile.mkdtemp(prefix="vizier-propose-"))
    tree = scratch / "tree"
    pushed = False
    try:
        if not build_branch(repo, tree, branch, changes, title):
            return {"status": "no_changes", "changes": changes, "reason": f"origin/{BASE} already has these changes"}
        if dry_run:
            return {"status": "dry_run", "changes": changes, "branch": branch}
        url = push_and_open(repo, tree, branch, title, pr_body(job, changes, tests_line, already_dirty))
        pushed = True
        result = {"status": "opened", "changes": changes, "url": url, "branch": branch}
        record_file.write_text(json.dumps(result, indent=2) + "\n")
        return result
    except CannotPropose as err:
        return {**result, "reason": str(err)}
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(tree)], cwd=repo, capture_output=True)
        subprocess.run(["git", "worktree", "prune"], cwd=repo, capture_output=True)
        if not dry_run or pushed:
            # The branch lives on GitHub now (or was never finished); don't leave a local copy behind.
            subprocess.run(["git", "branch", "-D", branch], cwd=repo, capture_output=True)
        shutil.rmtree(scratch, ignore_errors=True)


def describe(result: dict) -> str:
    """One or two lines for a person: what happened to the tool changes."""
    status = result["status"]
    if status == "opened":
        return (f"pull request: {result['url']}\n"
                f"The changes are still uncommitted in your checkout. Once the pull request is merged, "
                f"discard them (`git checkout -- {' '.join(TOOL_PATHS)}`) before you pull.")
    if status == "dry_run":
        return f"dry run: branch {result['branch']} is built locally and nothing was pushed"
    if status == "no_changes":
        return f"no pull request: {result.get('reason', 'no kit, test or skill file changed during this job')}"
    return f"no pull request: {result['reason']}. The changes are left uncommitted."


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vizier.propose", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", help="the job folder (jobs/<id>)")
    parser.add_argument("--title", help="pull request title (default: names the job)")
    parser.add_argument("--dry-run", action="store_true", help="build the branch locally; push nothing, open nothing")
    args = parser.parse_args(argv)
    if not Path(args.job).is_dir():
        print(f"vizier.propose: no such job folder: {args.job}", file=sys.stderr)
        return 2
    result = propose(Path(args.job), args.title, args.dry_run)
    print(describe(result))
    return 1 if result["status"] == "skipped" else 0


if __name__ == "__main__":
    sys.exit(main())
