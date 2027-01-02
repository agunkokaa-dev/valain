"""L.6: the simulation behind docs/spec/forward-rule.md does what the text says."""

import math
import random
from statistics import NormalDist, fmean, pstdev

import forward_rule as study
import pytest
from exam_rule import YEAR
from forward_rule import BETS, DAYS, MARKS, NO_SKILL, PLAIN, SKILL, Bets


def test_the_marks_and_the_cases() -> None:
    assert len(MARKS) == 8 and MARKS[PLAIN] == study.Mark(0.025)
    for name, mark in MARKS.items():
        text = f"{mark.luck:.1%}".replace(".0", "") + (f", {mark.trades}" if mark.trades else "")
        assert name == text + (", stop" if mark.stop else "")
    assert len(NO_SKILL) == 56 and len(study.UNSEEN) == 2 and len(SKILL) == 20
    assert [c.name for c in study.ASKED] == [
        "normal days, 2", "fat tails, 2", "3:1, about 50 trades, 2", "1:1, about 50 trades, 2",
    ]  # fmt: skip
    assert len({c.name for c in (*NO_SKILL, *SKILL)}) == 76  # the name is the seed


def test_a_bet_without_skill_is_fair() -> None:
    for case in BETS:
        p = study.win_chance(case)
        assert p * case.target - (1 - p) * case.stop == pytest.approx(0, abs=1e-12)
        found, trades, stop = study.one_test(case, random.Random("a test, not the study"))
        assert len(found) == DAYS and trades == case.trades and stop == case.stop
        wins = (math.fsum(found) + trades * stop) / (case.target + stop)
        assert wins == pytest.approx(round(wins)) and 0 <= round(wins) <= trades


@pytest.mark.parametrize("case", [c for c in SKILL if isinstance(c, Bets)], ids=lambda c: c.name)
def test_a_bet_with_skill_has_the_sharpe_ratio_it_claims(case: Bets) -> None:
    rng = random.Random("a test, not the study")
    tests = [study.one_test(case, rng) for _ in range(300)]
    every = [x for found, _, _ in tests for x in found]
    assert fmean(every) / pstdev(every) * YEAR == pytest.approx(case.skill, abs=0.25)
    assert fmean(trades for _, trades, _ in tests) == pytest.approx(50, abs=2)


def test_days_are_cut_to_one_year_and_only_days_with_a_result_count_as_trades() -> None:
    rng = random.Random("a test, not the study")
    for case in study.DAILY:
        found, trades, stop = study.one_test(case, rng)
        assert len(found) == DAYS and trades == sum(x != 0 for x in found)
        assert (trades < 80) == (case.kind == "rare")
        assert stop == (pytest.approx(4.33, abs=0.01) if case.kind == "skewed" else 3)


def test_one_more_full_stop_loss() -> None:
    # Ten trades of 1 and no loss look like skill. With one loss of 10 more, nothing is left.
    found = [1.0] * 10 + [0.0] * 355
    plain, stopped = study.chances(found, 10)
    assert plain < 0.001 and stopped == pytest.approx(0.5)
    # Checked against the plain formula: 366 days, the last one lost 3
    found = [1.1, -0.9] * 182 + [0.1]
    more = [*found, -3.0]
    mean, size = fmean(more), pstdev(more)
    skew, kurt = (fmean(((x - mean) / size) ** k for x in more) for k in (3, 4))
    sharpe = mean / size
    z = sharpe * math.sqrt(365 / (1 - skew * sharpe + (kurt - 1) / 4 * sharpe**2))
    assert study.chances(found, 3)[1] == pytest.approx(1 - NormalDist().cdf(z))
    # 200 small wins against one wide stop: z is about 1.2, worked out by hand in the text
    plain, stopped = study.chances([1.0] * 200 + [0.0] * 165, 50)
    assert plain < 1e-9 and stopped == pytest.approx(1 - NormalDist().cdf(1.2), abs=0.02)
    assert study.chances([0.0] * DAYS, 1) == (1.0, 1.0)  # never traded


def test_what_passes() -> None:
    rows = [(29, 0.004, 0.02), (30, 0.004, 0.02), (50, 0.025, 0.026), (200, 0.026, 0.026)]
    assert list(study.shares(rows).values()) == [0.75, 0.5, 0.25, 0.25, 0.25, 0.5, 0.25, 0]


def test_the_tables_apply_the_criteria() -> None:
    lucky = dict.fromkeys(MARKS, 0.02)
    skilled = dict.fromkeys(MARKS, 0.5) | {"1%, 30": 0.39, "2.5%, 50": 0.40}
    found = {c.name: lucky for c in NO_SKILL} | {c.name: skilled for c in SKILL}
    found["normal days"] = {m: 0.03 if m == PLAIN else 0.02 for m in MARKS}
    found["fat tails"] = lucky | {"0.5%, 30": 0.0265, "2.5%, stop": 0.01}  # 0.0265 is noise
    for case in study.UNSEEN:
        found[case.name] = dict.fromkeys(MARKS, 0.9)  # reported, but doesn't count
    text = study.tables(found)
    assert "| normal days | **3.00%** | 2.00% |" in text
    assert "| (a) cases met, of 54 | 53 | 54 | 54 | 54 | 54 | 54 | 54 | 54 |" in text
    assert "| (b) cases met, of 4 | 4 | 4 | 4 | 0 | 4 | 4 | 4 | 4 |" in text
    assert "| Good enough | no | yes | yes | no | yes | yes | yes | yes |" in text
    assert "| Leads |  |  |  |  |  | **yes** |  |  |" in text  # the same worst case, less luck


def test_the_expected_numbers_are_in_the_text() -> None:
    text = (study.Path(__file__).parents[2] / "docs" / "spec" / "forward-rule.md").read_text(
        "utf-8"
    )
    assert all(table in text for table in study.expected().split("\n\n"))
