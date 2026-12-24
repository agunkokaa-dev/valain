"""P7.6: the simulation behind docs/spec/second-check.md does what it says."""

import importlib
import math
import random
from dataclasses import replace
from pathlib import Path

import pytest
import second_check as study
from pbo_options import loss

from valain.validation.pbo import pbo
from valain.validation.verdict import MIN_EARNED


@pytest.mark.parametrize(("shift", "earn"), [(0.08, True), (-0.02, False)])
def test_the_fast_splits_are_the_same(shift: float, earn: bool) -> None:
    rng = random.Random(3)
    first = [rng.gauss(0, 1) for _ in range(500)]
    trials = [[0.7 * x + rng.gauss(shift, 0.7) for x in first] for _ in range(14)]
    trials.append(list(trials[0]))  # the same twice: a shared first place
    earned = [t for t in trials if sum(t) > 0]
    odds, bad = study.splits(trials, 12)
    assert bad == pytest.approx(loss(trials, 12), abs=1e-12) and 0 < bad < 1
    assert (len(earned) >= MIN_EARNED) == earn
    assert odds == pytest.approx(pbo(earned, 12), abs=1e-12) if earn else math.isnan(odds)


@pytest.fixture
def small(monkeypatch: pytest.MonkeyPatch) -> None:
    """A walk-forward that takes milliseconds: 3 windows of 30 days, 8 configurations, 4 drawn."""
    for name, value in {"TRAIN": 40, "TEST": 30, "TESTED": 90, "VALUES": 8}.items():
        monkeypatch.setattr(study, name, value)
    monkeypatch.setattr(study, "STARTS", range(0, 90, 30))
    monkeypatch.setattr(study.rule, "CONFIGURATIONS", 4)


@pytest.mark.parametrize("hidden", [1, 20])
def test_lucky_histories_are_like_those_one_would_wait_for(small: None, hidden: int) -> None:
    """Drawn with luck and weighed, they agree with plain ones that happened to be lucky."""
    plain, limit, n = study.Case("plain", 0.9), 2.0, 6000

    def figures(case: study.Case) -> tuple[float, float]:
        """How often the walk-forward is above the limit, and then the mean of the others."""
        found = []
        for i in range(n):
            weight, joined, drawn = study.history(case, random.Random(i))
            z = sum(joined) / math.sqrt(90)
            if z > limit:
                found.append((weight, sum(map(sum, drawn)) / 4 / math.sqrt(90)))
        total = sum(w for w, _ in found)
        return total / n, sum(w * x for w, x in found) / total

    lucky = figures(replace(plain, tilt=2.0, hidden=hidden))
    exact = 1 - study.NORMAL.cdf(limit) ** hidden
    assert lucky[0] == pytest.approx(exact, rel=0.08)
    if hidden == 1:
        often, others = figures(plain)
        assert often == pytest.approx(exact, rel=0.25)
        assert lucky[1] == pytest.approx(others, abs=0.15) and others > 1


def test_big_losses_take_all_the_gains_on_average(small: None) -> None:
    case = study.Case("losses", 0.9, every=30)
    found = [study.history(case, random.Random(i)) for i in range(4000)]
    assert sum(w for w, *_ in found) / 4000 == pytest.approx(1, abs=0.1)
    mean = sum(w * sum(joined) for w, joined, _ in found) / 4000 / 90
    gain = study.PREMIUM / study.YEAR  # per day without a loss
    assert abs(mean) < 0.15 * gain
    # A loss takes 30 days of gains, so a calm history earns, and one with a loss mostly doesn't.
    calm = [sum(joined) / 90 for _, joined, _ in found if min(joined) > -4]
    assert sum(calm) / len(calm) == pytest.approx(gain, rel=0.1)


def test_fat_tails(small: None) -> None:
    def largest(fat: bool) -> float:
        case = study.Case("tails", 0.9, fat=fat)
        rows = [study.history(case, random.Random(i))[1] for i in range(300)]
        return sum(max(map(abs, r)) / math.sqrt(sum(x * x for x in r) / 90) for r in rows) / 300

    assert largest(False) == pytest.approx(2.8, abs=0.2) and largest(True) > 4


def test_what_each_configuration_is_worth() -> None:
    def ends(kind: str, skill: float = 0) -> list[float]:
        case = study.Case("x", 0.9, skill, kind)
        return [study.edge(case, i) for i in (0, 20, 40, 41, 80)]

    assert ends("everywhere", 2.5) == [2.5] * 5
    assert ends("middle", 2.5) == [0, 1.25, 2.5, 2.4375, 0]
    assert ends("costs") == [0, -0.25, -0.5, -0.5125, -1]
    assert ends("half") == [0, 0, 0, -1, -1] and ends("most") == [0, -1, -1, -1, -1]


def test_shares_are_weighed() -> None:
    # Two of four histories pass the DSR, with weights 3 and 1; the candidate takes the first.
    yes, no = (True,), (False,)
    s = study.share([(3, yes), (1, no), (5, None), (7, None)], 0)
    assert (s.passed, s.accepted, s.size) == (1, 0.75, 1.6)
    assert s.error == pytest.approx(math.sqrt((3 * 0.25) ** 2 + (1 * 0.75) ** 2) / 4)
    assert math.isnan(study.share([(1, None)], 0).accepted)


def test_who_meets_what() -> None:
    luck, skill = study.Case("luck", 0.9), study.Case("skill", 0.9, 2.5)
    few, many = 999.0, 1000.0

    def judged(case: study.Case, *share: float) -> tuple[bool, bool]:
        s = study.Share(*share)
        return study.met(case, s, False), study.met(case, s, True)

    assert judged(luck, 0.5, 0.01, 0, many) == (True, True)
    assert judged(luck, 0.5, 0.02, 0, many) == (False, True)  # 1% of all, but 2% of those past it
    assert judged(luck, 0.5, 0.03, 0, many) == (False, False)
    assert judged(luck, 0.5, 0.0, 0, few) == (False, False)  # undecided
    assert judged(skill, 0.5, 0.8, 0, 400) == (True, True)
    assert judged(skill, 0.5, 0.79, 0, 400) == judged(skill, 0.5, 1, 0, 399) == (False, False)
    row = [study.Share(0.5, x, 0, many) for x in (0.0, 0.02, 1.0, 0.8)]
    table = [(luck, row), (luck, row), (skill, row)]
    assert study.tally(table, False) == [(2, 0), (0, 0), (0, 1), (0, 1)]
    assert study.tally(table, True) == [(2, 0), (2, 0), (0, 1), (0, 1)]
    assert study.cell(row[0]) == "0% (below 0.3%)" and study.cell(row[1]) == "2.0% ± 0.0%"
    assert study.cell(study.share([(1, None)], 0)) == "none passed"


def test_a_table_fitted_in_hindsight_gets_past_every_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """The strongest attack: prices without any pattern, and a rule read off the tested days."""
    monkeypatch.syspath_prepend(str(Path(study.__file__).parent / "second_check_attacks"))
    attack = importlib.import_module("a2_market")
    dsr, mix, pbo_rule, *_, tested, untouched = attack.one(((3, 5, 5, 4), "shaped", 0))
    assert dsr and mix and pbo_rule
    assert tested > 3 and untouched < 1  # yearly Sharpe ratios: the days it was read off, others


def test_the_design_and_the_code_agree() -> None:
    assert study.RUNS == 1752 and len(study.STARTS) == 21 and len(study.CANDIDATES) == 4
    assert len(study.NO_SKILL) == 9 and len(study.SKILL) == 8 == len(set(study.SKILL))
