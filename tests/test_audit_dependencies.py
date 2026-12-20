"""The dependency check fails on what can be acted on, and only on that."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "audit_dependencies", Path(__file__).resolve().parents[1] / "scripts" / "audit_dependencies.py"
)
assert _SPEC is not None and _SPEC.loader is not None
audit = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(audit)


@pytest.mark.parametrize(
    ("fixed_in", "accepted", "fails"),
    [
        ([], {}, True),  # a new fault, fix or no fix
        (["2.0"], {}, True),
        ([], {"F-1": "why"}, False),  # accepted, and nothing to update to
        (["1.0"], {"F-1": "why"}, False),  # the "fix" is what is installed already
        (["2.0"], {"F-1": "why"}, True),  # the fix is out: the acceptance ends
    ],
)
def test_only_a_fault_that_can_be_acted_on_fails(
    fixed_in: list[str], accepted: dict[str, str], fails: bool
) -> None:
    report = {
        "dependencies": [
            {"name": "p", "version": "1.0", "vulns": [{"id": "F-1", "fix_versions": fixed_in}]}
        ]
    }
    problems, _ = audit.judge(report, accepted)
    assert bool(problems) is fails


def test_an_entry_that_matches_nothing_is_named() -> None:
    _, notes = audit.judge(
        {"dependencies": [{"name": "skipped", "skip_reason": "not on PyPI"}]}, {"F-9": "why"}
    )
    assert "F-9 matches nothing any more" in notes[0]


def test_every_entry_has_a_reason() -> None:
    import tomllib

    for entry in tomllib.loads(audit.ACCEPTED.read_text())["accepted"]:
        assert entry["faults"] and len(entry["why"]) > 20
