#!/usr/bin/env python3
"""Check the installed packages for known faults, and fail only on one that can be acted on.

A fault without a released fix kept this check red for weeks, and a check that is always red tells nobody about the next
fault. So a fault may be accepted in ``accepted-faults.toml`` with the reason it does not matter here. The check fails on:

* a fault that is not accepted;
* an accepted fault once a release newer than the installed one fixes it: update, and remove the entry.

    python scripts/audit_dependencies.py      # in the environment to check; needs pip-audit
"""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

ACCEPTED = Path(__file__).resolve().parent.parent / "accepted-faults.toml"


def judge(report: dict[str, Any], accepted: dict[str, str]) -> tuple[list[str], list[str]]:
    """The faults to act on, and the notes: accepted faults still open, and entries that match nothing any more."""
    from packaging.version import Version

    problems, notes, seen = [], [], set()
    for package in report["dependencies"]:
        for fault in package.get("vulns", []):
            name = f"{package['name']} {package['version']}: {fault['id']}"
            newer = [v for v in fault["fix_versions"] if Version(v) > Version(package["version"])]
            if fault["id"] not in accepted:
                problems.append(f"{name} is new; fixed in {', '.join(newer) or 'no release yet'}")
                continue
            seen.add(fault["id"])
            if newer:
                problems.append(
                    f"{name} was accepted, and {', '.join(newer)} fixes it: update and remove the entry"
                )
            else:
                notes.append(f"{name} accepted: {accepted[fault['id']]}")
    notes += [
        f"{fault} matches nothing any more: remove it from {ACCEPTED.name}"
        for fault in accepted
        if fault not in seen
    ]
    return problems, notes


def main() -> int:
    accepted = {
        f: e["why"] for e in tomllib.loads(ACCEPTED.read_text())["accepted"] for f in e["faults"]
    }
    run = subprocess.run(
        ["pip-audit", "--format", "json", "--progress-spinner", "off"],
        capture_output=True,
        text=True,
    )
    if (
        not run.stdout.strip()
    ):  # pip-audit answers 1 both for "faults found" and for "could not check"
        print(run.stderr, file=sys.stderr)
        return 2
    problems, notes = judge(json.loads(run.stdout), accepted)
    print("\n".join([*notes, *(f"FAIL {p}" for p in problems)]) or "no known faults")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
