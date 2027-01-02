"""How many exams were taken (P7.9): verdicts that used the exam days, counted from the registry.

What an exam is, and why every one counts: docs/spec/verdict-rule.md §4, D-033.
"""

from collections.abc import Iterable, Mapping
from typing import Any

from valain.data_guard.holdout import EXAM_START

_START = f"{EXAM_START:%Y-%m-%dT%H:%M:%SZ}"  # as the registry writes times, so text can be compared


def count_exams(trials: Iterable[Mapping[str, Any]], checks: Iterable[Mapping[str, Any]]) -> int:
    """The exams of all ideas, crashed ones too. trials, checks: from trials.jsonl and bias.jsonl.

    Every run and bias check of an exam carries its name under `exam`. So it counts from its first
    entry on, even if it crashed before any result.

    Runs from before D-033 have no name. Those that reach the exam days count as one exam as long
    as they follow each other as in a walk-forward: a test starts where its training ends, and the
    next search ends where that test ended. Anything else that reaches these days is a new one.

    A run of a forward test is never an exam: it has only days after the holdout (forward.md §1).
    """
    started = [e["body"] for e in trials if e["event"] == "start"]
    named = {
        b["exam"]
        for b in (*started, *(e["body"] for e in checks if e["event"] == "start"))
        if "exam" in b
    }
    older, counted = 0, False
    before: tuple[str, str, str] = ("", "", "")  # snapshot, kind and end of the run before
    for b in started:
        if {"exam", "first", "forward"} & b.keys():  # "first": a later epoch of the same search
            continue
        kind, (start, end) = b["kind"], b["timerange"]
        joint, follows = (start, "hyperopt") if kind == "backtest" else (end, "backtest")
        if before != (b["snapshot"], follows, joint):
            counted = False
        if end > _START and not counted:
            older, counted = older + 1, True
        before = (b["snapshot"], kind, end)
    return len(named) + older
