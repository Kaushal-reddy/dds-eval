"""Tests of the report helpers. No simulator needed."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from analysis.report import DOCS_DIR, check_up_to_date, functional_rows, issue_rows

PLAN = "| ID | Test | Purpose | Result |\n|---|---|---|---|\n| FT-01 | `test_a` | Works | PASS |\n"


def test_functional_result_comes_from_simulation() -> None:
    """A failing simulation shows as FAIL although the plan says PASS."""
    rows = functional_rows(PLAN, {"test_functional.test_a": "FAIL"})
    assert rows == [("FT-01", "`test_a`", "Works", "FAIL")]


def test_plan_and_simulation_must_list_the_same_tests() -> None:
    """A test missing from either side is an error."""
    with pytest.raises(RuntimeError, match="different tests"):
        functional_rows(PLAN, {"test_a": "PASS", "test_b": "PASS"})


def test_every_issue_is_read() -> None:
    """All entries of docs/issues.md are found, and a malformed one is an error."""
    text = (DOCS_DIR / "issues.md").read_text(encoding="utf-8")
    assert [row[0] for row in issue_rows(text)][:2] == ["OBS-1", "OBS-2"]
    with pytest.raises(RuntimeError, match="every entry"):
        issue_rows(text + "\n## OBS-99: No status line\n")


def test_old_or_missing_results_are_rejected(tmp_path: Path) -> None:
    """A result must exist and be newer than its inputs."""
    source, result = tmp_path / "rtl.v", tmp_path / "results.xml"
    source.touch()
    with pytest.raises(RuntimeError, match="not found"):
        check_up_to_date(result, [source], "make")
    result.touch()
    os.utime(source, (1000, 1000))
    check_up_to_date(result, [source], "make")
    os.utime(result, (500, 500))
    with pytest.raises(RuntimeError, match="older than"):
        check_up_to_date(result, [source], "make")
