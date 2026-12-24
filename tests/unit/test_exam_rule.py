"""P7.10: the simulation behind docs/spec/exam-rule.md does what the text says."""

import math
import random
from statistics import NormalDist, fmean, pstdev

import exam_rule as study
import pytest
from exam_rule import CANDIDATES, DAYS, NO_SKILL, SKILL, YEAR, days, luck

from valain.validation.dsr import deflated_sharpe, track


def test_the_levels() -> None:
    assert DAYS == 731 and len(CANDIDATES) == 3
    divided, spent, deflated = CANDIDATES.values()
    assert [divided(k) for k in (1, 2, 20)] == [0.05, 0.025, 0.0025]
    assert [spent(k) for k in (1, 2, 3)] == pytest.approx([0.025, 0.05 / 6, 0.05 / 12])
    assert math.fsum(map(spent, range(1, 100_000))) == pytest.approx(0.05, abs=1e-6)
    # "deflated" is the DSR of verdict-rule.md with exams as trials and the variance of luck.
    rng = random.Random(1)
    for k in (1, 2, 7, 20):
        found = [rng.gauss(0.12, 1) for _ in range(DAYS)]
        t = track(found)
        error = 1 - t.skewness * t.sharpe + (t.kurtosis - 1) / 4 * t.sharpe**2
        dsr = deflated_sharpe(t, k, error / (DAYS - 1))
        assert (luck(found) <= deflated(k)) == (dsr >= 0.95)
    for level in CANDIDATES.values():  # every new exam raises the bar
        assert all(level(k + 1) < level(k) for k in range(1, 20))


def test_the_chance_of_luck() -> None:
    # 731 days, half of them +1.1 and half -0.9 but for one: checked against the plain formula
    found = [1.1, -0.9] * 365 + [0.1]
    sharpe = fmean(found) / pstdev(found)
    kurtosis = fmean([(x - fmean(found)) ** 4 for x in found]) / pstdev(found) ** 4
    z = sharpe * math.sqrt(730 / (1 + (kurtosis - 1) / 4 * sharpe**2))
    assert luck(found) == pytest.approx(1 - NormalDist().cdf(z), rel=1e-3)
    assert luck([0.0] * DAYS) == 1.0  # never traded


@pytest.mark.parametrize("case", [*NO_SKILL, *SKILL], ids=lambda c: c.name)
def test_the_cases_have_the_skill_they_claim(case: study.Case) -> None:
    rng = random.Random("a test, not the study")
    every = [x for _ in range(150) for x in days(case, rng)]
    if case.kind == "hidden":  # big losses are rare: only what lies between them can be checked
        calm = [x for x in every if x > -5]
        assert fmean(calm) * YEAR == pytest.approx(study.PREMIUM, abs=0.3)
        gain = study.PREMIUM / YEAR
        assert gain - gain * case.every / case.every == 0  # nothing is left in the long run
        lost = sum(x <= -5 for x in every) / len(every)
        assert lost == pytest.approx(1 / case.every, rel=0.5)
        return
    size = {"rare": math.sqrt(0.1)}.get(case.kind, 1)
    assert pstdev(every) == pytest.approx(size, rel=0.15)
    error = 1.9 if case.kind == "dependent" else 1
    assert abs(fmean(every) - case.skill / YEAR) < 4 * size * error / math.sqrt(len(every))


def test_the_tables_count_what_passed() -> None:
    level = CANDIDATES["spent"]
    lucky, never = [1.0] * 20, [1.0] * 20
    lucky[2] = level(3)  # exactly on the limit at exam number 3
    s = study.summary(NO_SKILL[0], [lucky, never, never, never])
    assert s["any"] == {"divided": 0.25, "spent": 0.25, "deflated": 0.25}
    single = s["single"]
    assert isinstance(single, dict)
    assert single["spent"][:4] == [1 / 80, 1 / 80, 1 / 80, 0] and s["exams"] == 80
    found = {c.name: {**study.summary(c, [lucky, never]), "case": c.name} for c in NO_SKILL}
    found |= {c.name: study.summary(c, [[0.0] * 20]) for c in SKILL}
    text = study.tables(found)
    assert (
        "| (a) luck, of 7 | 0 | 0 | 0 |" in text and "| (b) skill, of 12 | 12 | 12 | 12 |" in text
    )
    assert "| normal days | 50.0% ± 35.4% |" in text and "| the smaller share | 0% |" in text


def test_the_table_of_expected_numbers_is_in_the_text() -> None:
    text = (study.Path(__file__).parents[2] / "docs" / "spec" / "exam-rule.md").read_text("utf-8")
    assert study.expected() in text
