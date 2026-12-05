#!/usr/bin/env python3
"""Turn every open "[kit-change]" issue into a pull request against main.

Run by .github/workflows/kit-change.yml from a checkout of main. Standard library only.

An issue carries a patch (gzip + base64, between two markers) written by `python -m vizier.propose`.
For each issue, oldest first:

- the patch applies to main: commit it on the branch kit/issue-<number>, open a pull request and
  close the issue with a link to it;
- it does not apply: say so once and leave the issue open; it is tried again on the next run;
- it is not a usable patch, or touches a file outside ALLOWED: say why and close the issue.

Everything in an issue is untrusted. The patch is applied to a git index and never checked out or
executed, and the issue's text only ever reaches git and gh as an argument or a file.
"""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

PREFIX = "[kit-change]"
PAYLOAD = "<!-- vizier-patch:payload -->"
BEGIN, END = "<!-- vizier-patch:begin -->", "<!-- vizier-patch:end -->"
WAITING = "<!-- kit-change:waiting -->"
# The only files an in-betweening agent may change, so the only files a patch may touch.
ALLOWED = ("vizier/", "tests/", ".claude/skills/")
MAX_PATCH_BYTES = 2_000_000
MAX_ISSUES = 30
BASE = "main"


class Reject(Exception):
    """The issue can never become a pull request; the message says why."""


def extract_patch(body: str) -> bytes:
    """The patch an issue carries."""
    match = re.search(re.escape(BEGIN) + r"(.*?)" + re.escape(END), body or "", flags=re.S)
    if not match:
        raise Reject("it carries no patch (was it written by `python -m vizier.propose`?)")
    encoded = re.sub(r"[^A-Za-z0-9+/=]", "", match.group(1))
    try:
        unzip = zlib.decompressobj(wbits=31)
        patch = unzip.decompress(base64.b64decode(encoded, validate=True), MAX_PATCH_BYTES + 1)
    except (binascii.Error, zlib.error):
        raise Reject("its patch could not be decoded") from None
    if len(patch) > MAX_PATCH_BYTES or not unzip.eof:
        raise Reject(f"its patch is larger than {MAX_PATCH_BYTES // 1000} kB")
    for line in patch.decode(errors="replace").splitlines():
        if line.startswith("diff --git "):
            paths = re.fullmatch(r"diff --git a/(\S+) b/(\S+)", line)
            if not paths or not all(p.startswith(ALLOWED) for p in paths.groups()):
                raise Reject(f"its patch touches files outside {', '.join(ALLOWED)}")
    if b"diff --git " not in patch:
        raise Reject("its patch is empty")
    return patch


def git(*args: str, cwd=None, env=None, stdin: bytes | None = None, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, env=env, input=stdin, capture_output=True, check=check)


def apply_patch(base: str, patch: bytes, cwd=None) -> str | None:
    """The tree that results from applying `patch` to the commit `base`, or None when it does not apply.
    Works in a scratch index: no file in the checkout is touched."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git("read-tree", base, cwd=cwd, env=env)
        if git("apply", "--cached", "-", cwd=cwd, env=env, stdin=patch, check=False).returncode != 0:
            return None
        # Check what the patch really did, not what its headers claim.
        raw = git("diff", "--cached", "--raw", "-z", "--no-renames", base, cwd=cwd, env=env).stdout.decode(errors="replace")
        fields = [f for f in raw.split("\0") if f]
        if not fields:
            raise Reject("its patch changes nothing")
        for meta, path in zip(fields[0::2], fields[1::2]):
            if not path.startswith(ALLOWED):
                raise Reject(f"its patch touches `{path}`, outside {', '.join(ALLOWED)}")
            if meta.split()[1] in ("120000", "160000"):
                raise Reject(f"its patch makes `{path}` a symlink or a submodule")
        return git("write-tree", cwd=cwd, env=env).stdout.decode().strip()


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout.strip()


def handle(issue: dict, repo: str, base: str) -> str:
    number, login = issue["number"], (issue.get("author") or {}).get("login") or "unknown"
    title = " ".join(issue["title"][len(PREFIX):].split())[:200] or "Kit change"
    body = issue.get("body") or ""
    tree = apply_patch(base, extract_patch(body))
    if tree is None:
        if not any(WAITING in (c.get("body") or "") for c in issue.get("comments") or []):
            gh("issue", "comment", str(number), "--repo", repo, "--body",
               f"{WAITING}\nThis patch does not apply to `{BASE}` yet, most likely because it builds on an earlier "
               f"change that is not merged. It is tried again every time `{BASE}` changes. Close the issue to drop it.")
        return "waiting"
    who = {"GIT_AUTHOR_NAME": login, "GIT_AUTHOR_EMAIL": f"{login}@users.noreply.github.com",
           "GIT_COMMITTER_NAME": "github-actions[bot]",
           "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}
    commit = git("commit-tree", tree, "-p", base, "-m", title, env={**os.environ, **who}).stdout.decode().strip()
    branch = f"kit/issue-{number}"
    git("push", "--force", "origin", f"{commit}:refs/heads/{branch}")
    open_prs = json.loads(gh("pr", "list", "--repo", repo, "--head", branch, "--state", "open", "--json", "url"))
    if open_prs:
        url = open_prs[0]["url"]
    else:
        text = body.split(PAYLOAD)[0].split(BEGIN)[0].strip()
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as handle_:
            handle_.write(f"{text}\n\nProposed in #{number}.\n")
        url = gh("pr", "create", "--repo", repo, "--base", BASE, "--head", branch, "--title", title,
                 "--body-file", handle_.name).splitlines()[-1]
    gh("issue", "close", str(number), "--repo", repo, "--comment", f"Opened as {url}. Review happens there.")
    return url


def main() -> int:
    repo = os.environ["GITHUB_REPOSITORY"]
    base = git("rev-parse", "HEAD").stdout.decode().strip()
    issues = json.loads(gh("issue", "list", "--repo", repo, "--state", "open", "--search", f'"{PREFIX}" in:title',
                           "--limit", str(MAX_ISSUES), "--json", "number,title,body,author,comments"))
    failed = 0
    for issue in sorted(issues, key=lambda i: i["number"]):
        if not issue["title"].startswith(PREFIX):
            continue
        try:
            print(f"#{issue['number']}: {handle(issue, repo, base)}", flush=True)
        except Reject as reason:
            print(f"#{issue['number']}: rejected, {reason}", flush=True)
            gh("issue", "close", str(issue["number"]), "--repo", repo, "--reason", "not planned",
               "--comment", f"No pull request was opened for this issue: {reason}.")
        except subprocess.CalledProcessError as err:
            failed += 1
            detail = err.stderr.decode(errors="replace") if isinstance(err.stderr, bytes) else (err.stderr or "")
            print(f"#{issue['number']}: failed, {' '.join(err.cmd[:3])}: {detail.strip()}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
