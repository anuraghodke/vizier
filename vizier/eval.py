"""Run fixtures through the agent and lay the results out for Anura to judge.

    python -m vizier.eval [--fixture yawning_cat_inbetween ...]

Each fixtures/<name>/job.json names the keys, the instruction and the earlier
session's output. For each fixture this runs a headless job, then writes
eval_out/<name>/comparison.png (inputs, session output and new output side by
side) and adds the cycle count and wall-clock time to eval_out/results.json.
The session outputs are a baseline to beat, not ground truth.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .kit.views import sheet
from .run import REPO, run_job, summarize

FIXTURES = REPO / "fixtures"


def load_fixture(name: str) -> dict:
    path = FIXTURES / name / "job.json"
    if not path.is_file():
        known = sorted(p.parent.name for p in FIXTURES.glob("*/job.json"))
        raise FileNotFoundError(f"no fixture {name!r}; known fixtures: {', '.join(known)}")
    spec = json.loads(path.read_text())
    spec["name"] = name
    spec["dir"] = path.parent
    return spec


def comparison(spec: dict, record: dict, out: Path) -> str:
    """Contact sheet of the inputs, then the session output, then the new output, each labelled."""
    base = spec["dir"]
    job = Path(record["job"])
    rows = [
        ("input", [base / p for p in spec["keys"]]),
        ("session", [base / p for p in spec.get("baseline", [])]),
        ("new", [job / "out" / name for name in record["outputs"]]),
    ]
    paths, labels = [], []
    for tag, row in rows:
        for p in row:
            if p.is_file():
                paths.append(p)
                labels.append(f"{tag}: {p.name}")
    return sheet(paths, out, cols=min(4, len(paths)), labels=labels)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m vizier.eval", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fixture", nargs="+", help="fixture names (default: every fixture with a job.json)")
    parser.add_argument("--out", default=str(REPO / "eval_out"))
    parser.add_argument("--model")
    parser.add_argument("--timeout-min", type=float, default=120)
    args = parser.parse_args(argv)
    names = args.fixture or sorted(p.parent.name for p in FIXTURES.glob("*/job.json"))
    out_dir = Path(args.out)
    results_path = out_dir / "results.json"
    results = json.loads(results_path.read_text()) if results_path.is_file() else []
    stamp = f"{datetime.now():%Y%m%d-%H%M%S}"
    failed = False
    for name in names:
        try:
            spec = load_fixture(name)
        except FileNotFoundError as err:
            print(f"vizier.eval: {err}", file=sys.stderr)
            return 2
        print(f"=== {name}", flush=True)
        record = run_job([spec["dir"] / k for k in spec["keys"]], spec["instruction"], spec.get("inbetweens"),
                         job_id=f"eval-{stamp}-{name}", model=args.model, timeout_min=args.timeout_min,
                         open_pr=False)  # an evaluation only measures; it never sends tool changes anywhere
        print(summarize(record))
        sheet_path = out_dir / name / f"comparison-{stamp}.png"
        if record["outputs"]:
            print(comparison(spec, record, sheet_path))
        results.append({
            "fixture": name, "run": stamp, "ok": record["ok"], "review_cycles": record["review_cycles"],
            "wall_clock_min": round(record["wall_clock_s"] / 60, 1), "agent_turns": record["agent_turns"],
            "job": record["job"], "comparison": str(sheet_path) if record["outputs"] else None,
            "pass_criteria": spec.get("pass_criteria"),
        })
        out_dir.mkdir(parents=True, exist_ok=True)
        results_path.write_text(json.dumps(results, indent=2) + "\n")
        failed |= not record["ok"]
    print(f"\nresults: {results_path}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
