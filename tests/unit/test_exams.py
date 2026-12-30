"""P7.9: exams are counted from the registry, in the format that it has always had."""

from collections.abc import Iterable
from datetime import UTC, date, timedelta
from pathlib import Path
from typing import Any

from valain.data_guard.holdout import EXAM_START, HOLDOUT_START
from valain.registry.exams import count_exams
from valain.registry.trials import SCHEME, Registry

Run = tuple[str, str, str]


def entries(runs: Iterable[Run], **more: Any) -> list[dict[str, Any]]:
    """As the engine interface logs them: a hyperopt has several epochs."""
    found = []
    for kind, start, end in runs:
        body = {
            "kind": kind,
            "snapshot": "s",
            "timerange": [f"{d}T00:00:00Z" for d in (start, end)],
        }
        found.append({"event": "start", "body": {**body, **more}})
        if kind == "hyperopt":
            found += [{"event": "start", "body": {**body, **more, "first": 7}}] * 2
        found.append({"event": "finish", "body": {"trial": 0, "status": "ok", "result": {}}})
    return found


def walk(first: str = "2019-12-24", last: str = "2026-01-01") -> list[Run]:
    """The runs of the first verdict on real data: 21 windows, then the random configurations."""
    day, end, runs = date.fromisoformat(first) + timedelta(365), date.fromisoformat(last), []
    tested = day
    while day < end:
        until = min(day + timedelta(90), end)
        runs.append(("hyperopt", f"{day - timedelta(365)}", f"{day}"))
        runs.append(("backtest", f"{day}", f"{until}"))
        day = until
    return [*runs, ("hyperopt", f"{tested}", last)]


def test_the_dates_are_those_of_d033() -> None:
    assert f"{EXAM_START:%Y-%m-%d}" == "2024-01-01" and f"{HOLDOUT_START:%Y-%m-%d}" == "2026-01-01"
    assert EXAM_START.tzinfo is UTC


def test_verdicts_from_before_the_exams_count_once_each() -> None:
    old = walk()
    assert len(old) == 2 * 21 + 1
    assert count_exams([], []) == 0
    assert count_exams(entries(old), []) == 1  # the first verdict on real data
    assert count_exams(entries(old + old), []) == 2
    # Two that crashed: one after a training that reached the exam days, one before any did.
    reached = next(i for i, (*_, end) in enumerate(old) if end > "2024-01-01")
    assert old[reached][0] == "backtest"
    assert count_exams(entries(old[: reached + 1] + old), []) == 2
    assert count_exams(entries(old[:reached] + old), []) == 1
    # A look at the exam days by hand is one too, each time.
    look = ("backtest", "2024-02-01", "2025-01-01")
    assert count_exams(entries([look]), []) == 1
    assert count_exams(entries([look, look, *old, look, ("hyperopt", *look[1:])]), []) == 4
    assert count_exams(entries([look]) + entries([look], snapshot="other"), []) == 2


def test_practice_never_counts() -> None:
    practice = walk(last="2024-01-01")
    assert practice[-1][-1] == "2024-01-01"
    assert count_exams(entries(practice * 3), entries([("bias-check", *practice[0][1:])])) == 0
    assert count_exams(entries(practice + walk()), []) == 1


def test_a_forward_test_is_no_exam() -> None:
    look = ("backtest", "2027-01-02", "2027-02-01")
    forward = entries([look], snapshot="new", forward=1)
    assert count_exams(entries([look], snapshot="new"), []) == 1  # what it would be without it
    assert count_exams(forward * 3, []) == 0
    old = entries(walk())
    assert count_exams([*forward, *old[:40], *forward, *old[40:], *forward], []) == 1


def test_an_exam_counts_from_its_first_entry_on() -> None:
    old = entries(walk())
    first = entries([("bias-check", "2019-12-24", "2020-12-23")], exam="a")
    assert count_exams(old, first) == 2  # it crashed in the first bias check
    whole = entries(walk(), exam="a")
    assert count_exams([*old, *whole], first) == 2  # the same one in both files
    again = entries(walk()[:1], exam="b")  # it crashed in its first training
    assert count_exams([*old, *whole, *again], first) == 3


def test_the_format_of_the_registry_has_not_changed(tmp_path: Path) -> None:
    log = Registry(tmp_path / "trials.jsonl")
    body = entries([("backtest", "2024-01-01", "2024-02-01")], exam="a")[0]["body"]
    log.finish(log.start({**body, "strategy": {}, "config": {}}), "ok", {})
    found = Registry(log.path).verify()
    assert SCHEME == "valain-registry-v1" == found[0]["scheme"] and count_exams(found, []) == 1
