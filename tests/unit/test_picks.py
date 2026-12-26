"""P9.7: the place of each window's winner, next to a calculation by hand."""

import copy
import math
import random
from datetime import date, timedelta
from statistics import fmean, pstdev
from typing import Any

import pytest
from test_page import DOC, words

from valain.validation.page import page
from valain.validation.picks import Pick, average, picks, place

FIRST = date(2025, 1, 1)


def made(
    windows: list[tuple[int, dict[str, float]]],
    fixed: dict[float, list[float]],
    days: list[float],
    **other: Any,
) -> dict[str, Any]:
    """The JSON of a verdict on made-up data. windows: how many test days, and the values picked.
    fixed: for each p_n what it won or lost on each day. days: the same of the walk-forward."""
    found, start = [], FIRST
    for length, params in windows:
        end = start + timedelta(days=length - 1)
        test = [start.isoformat(), end.isoformat()]
        found.append({**DOC["windows"][0], "test": test, "params": params})
        start = end + timedelta(days=1)
    return {
        **copy.deepcopy(DOC),
        "made_up": True,
        "windows": found,
        "tested": [FIRST.isoformat(), (start - timedelta(days=1)).isoformat()],
        "days": [
            {"day": (FIRST + timedelta(days=i)).isoformat(), "normal": x, "double": x}
            for i, x in enumerate(days)
        ],
        "configurations": [
            {"params": {"p_n": n}, "profit": math.fsum(x), "days": x} for n, x in fixed.items()
        ],
        **other,
    }


def test_the_place_of_the_plan() -> None:
    """The example of docs/plan-from-video.md: two did worse, one is a tie."""
    assert place(0.10, [0.05, 0.10, 0.20, -0.10]) == 2.5 / 4 == 0.625
    assert place(1, [0, 0]) == 1 and place(0, [1, 1]) == 0 and place(0, [0, 0]) == 0.5


def swing(mean: float, days: int = 30) -> list[float]:
    """1 above and 1 below the mean in turn, so its Sharpe ratio per day is the mean."""
    return [mean + (1 if i % 2 else -1) for i in range(days)]


def test_a_small_verdict_by_hand() -> None:
    """Two windows of 30 days and one of 29, and four fixed settings. Sharpe ratios by hand:

    | n | window 1 | window 2 |
    |---|----------|----------|
    | 1 | 0.1      | 0.3      |
    | 2 | 0.2      | 0 (no trade) |
    | 3 | 0.3      | -0.2     |
    | 4 | -0.1     | 0.2      |

    In window 1 it picked n = 2, one of the four, and got 0.2: of the other three, 1 and 4 did
    worse. In window 2 it picked n = 9, which isn't one of them, and got 0: only 3 did worse, and
    2 is a tie.
    """
    last = [5.0 * (-1) ** i for i in range(29)]
    fixed = {
        1: swing(0.1) + swing(0.3) + last,
        2: swing(0.2) + [0.0] * 30 + last,
        3: swing(0.3) + swing(-0.2) + last,
        4: swing(-0.1) + swing(0.2) + last,
    }
    days = swing(0.2) + [0.0] * 30 + last
    windows = [(30, {"p_n": 2}), (30, {"p_n": 9}), (29, {"p_n": 1})]
    doc = made(windows, fixed, days)
    found, short = picks(doc)
    assert short == 1
    assert found == [
        Pick(("2025-01-01", "2025-01-30"), {"p_n": 2}, 3, pytest.approx(2 / 3)),
        Pick(("2025-01-31", "2025-03-01"), {"p_n": 9}, 4, pytest.approx(1.5 / 4)),
    ]
    text = words(page(doc))
    for part in (
        "Did the pick stay on top? For information. No check uses these numbers.",
        "it is compared with the 4 fixed settings of this verdict",
        "Left out: 1 with fewer days than a Sharpe ratio takes.",
        "With fewer than 5 such windows an average would say little, so there is none.",
        "2025-01-01 to 2025-01-30 n = 2 0.67 2025-01-31 to 2025-03-01 n = 9 0.38",
    ):
        assert part in text, (part, text)
    assert "Average of" not in text and "95%" not in text


def test_the_same_numbers_by_another_way() -> None:
    """Random results, and the Sharpe ratio from the standard library."""
    rng = random.Random(3)
    fixed = {n: [rng.gauss(0, 5) for _ in range(6 * 45)] for n in range(12)}
    days = [rng.gauss(0, 5) for _ in range(6 * 45)]
    doc = made([(45, {"p_n": 2 * i}) for i in range(6)], fixed, days)
    found, short = picks(doc)
    assert short == 0 and len(found) == 6
    for i, p in enumerate(found):
        own, *others = (
            fmean(x) / pstdev(x)
            for x in [
                days[i * 45 : i * 45 + 45],
                *(x[i * 45 : i * 45 + 45] for n, x in fixed.items() if n != 2 * i),
            ]
        )
        assert p.others == 11 and p.place == pytest.approx(sum(x < own for x in others) / 11)
    mean, spread = average(found) or (0, 0)
    assert mean == pytest.approx(fmean(p.place for p in found))
    assert spread == pytest.approx(1.96 * math.sqrt(13 / (12 * 11 * 6)))
    text = words(page(doc))
    assert f"The average place is {mean:.2f}. If picking helped nothing, it would be between " in (
        text
    )
    assert f"{0.5 - spread:.2f} and {0.5 + spread:.2f} in 95% of the cases." in text
    assert f"Average of 6 {mean:.2f}" in text and "Left out" not in text


def test_what_luck_alone_gives() -> None:
    """The range of the plan for 12 windows and 30 others; and 400 verdicts on nothing but luck."""

    def some(windows: int, others: int) -> list[Pick]:
        return [Pick(("", ""), {}, others, 0.5) for _ in range(windows)]

    mean, spread = average(some(12, 30)) or (0, 0)
    assert mean == 0.5 and (f"{0.5 - spread:.2f}", f"{0.5 + spread:.2f}") == ("0.33", "0.67")
    assert average(some(4, 30)) is None and average(some(5, 30)) is not None

    rng, means, inside = random.Random(7), [], 0
    for _ in range(400):
        fixed = {n: [rng.gauss(0, 1) for _ in range(5 * 30)] for n in range(10)}
        # What was picked on other days is any of them, or one that isn't among them.
        chosen = [rng.randrange(14) for _ in range(5)]
        days = [
            fixed[n][i * 30 + d] if n in fixed else rng.gauss(0, 1)
            for i, n in enumerate(chosen)
            for d in range(30)
        ]
        found, _ = picks(made([(30, {"p_n": n}) for n in chosen], fixed, days))
        assert [p.others for p in found] == [10 - (n in fixed) for n in chosen]
        mean, spread = average(found) or (0, 0)
        means.append(mean)
        inside += abs(mean - 0.5) <= spread
    assert fmean(means) == pytest.approx(0.5, abs=0.02)  # its own error is 0.007
    assert 0.92 <= inside / 400 <= 0.98


def test_nothing_of_an_exam_and_of_an_older_file() -> None:
    doc = made([(30, {"p_n": 1})], {1: swing(0.1), 2: swing(0.2)}, swing(0.1))
    title = "Did the pick stay on top?"
    assert title in page(doc) and title in page({**doc, "made_up": False, "practice": True})
    for hidden in ({"practice": False, "exam": 3}, {}):  # no such keys: from before P7.9
        assert title not in page({**doc, "made_up": False, **hidden})


def test_when_there_is_nothing_to_compare() -> None:
    fixed = {1: swing(0.1, 60), 2: swing(0.2, 60)}
    doc = made([(30, {"p_n": 1}), (30, {"p_n": 2})], fixed, swing(0.1, 60))
    broke = "The test broke off before the fixed settings had run, so there is nothing to compare"
    for change, why in (
        ({"configurations": []}, broke),
        ({"days": doc["days"][:30], "windows": doc["windows"][:1], "configurations": []}, broke),
        ({"days": [], "windows": [], "configurations": [], "trades": [], "coins": {}}, broke),
        ({"configurations": doc["configurations"][:1]}, "The rules have only one setting"),
        ({"configurations": [{"profit": 1.0}]}, "It could not be worked out: KeyError: "),
    ):
        text = words(page({**doc, **change}))
        assert f"Did the pick stay on top? {why}" in text, text
        assert "Values picked" not in text
    few = made([(29, {"p_n": 1})], {1: swing(0.1, 29), 2: swing(0.2, 29)}, swing(0.1, 29))
    assert "No window has the 30 days that a Sharpe ratio takes." in words(page(few))
