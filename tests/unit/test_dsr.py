"""P7.2: the Deflated Sharpe Ratio, against the example in the paper and by hand.

The paper: D. H. Bailey and M. Lopez de Prado, "The Deflated Sharpe Ratio: Correcting for Selection
Bias, Backtest Overfitting and Non-Normality", Journal of Portfolio Management, 2014. Page numbers
are those of the authors' version of July 31, 2014:
https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf
"""

import math
from dataclasses import replace
from pathlib import Path

import polars as pl
import pytest
from test_equity import LONG, D, H, config

from valain.costs.equity import equity
from valain.costs.fragility import Repriced
from valain.data_guard.quality import DAY
from valain.engine.base import Config, Timerange
from valain.registry.trials import Registry
from valain.validation.dsr import (
    MIN_DAYS,
    Track,
    count_trials,
    daily_changes,
    deflated_sharpe,
    expected_best,
    track,
)

__all__ = ["config"]  # a fixture of test_equity

# "A numerical example", page 9: a yearly Sharpe ratio of 2.5 over 5 years of daily data, N = 100
# trials, V = 1/2 (yearly), T = 1250, skewness -3, kurtosis 10. Page 10 uses 250 days per year.
PAPER = Track(days=1250, sharpe=2.5 / math.sqrt(250), skewness=-3, kurtosis=10)
VARIANCE = 1 / 2 / 250


def test_the_papers_numerical_example() -> None:
    # Page 10: "SR0 = ... ≈ 0.1132, non-annualized", "DSR ≈ ... = 0.9004 < 0.95"
    assert expected_best(100, VARIANCE) == pytest.approx(0.1132, abs=5e-5)
    assert deflated_sharpe(PAPER, 100, VARIANCE) == pytest.approx(0.9004, abs=5e-5)
    # Page 10: "after running only N=46 independent trials ... DSR would have been 0.9505"
    assert deflated_sharpe(PAPER, 46, VARIANCE) == pytest.approx(0.9505, abs=5e-5)
    # Page 10: "Normal returns (skewness 0, kurtosis 3), DSR = 0.9505 after N=88"
    normal = replace(PAPER, skewness=0, kurtosis=3)
    assert deflated_sharpe(normal, 88, VARIANCE) == pytest.approx(0.9505, abs=5e-5)


def test_more_trials_lower_the_score() -> None:
    scores = [deflated_sharpe(PAPER, n, VARIANCE) for n in (1, 2, 3, 10, 100, 2_121, 1_000_000)]
    assert scores == sorted(scores, reverse=True) and len(set(scores)) == len(scores)
    # A wider spread between the trials does the same.
    assert deflated_sharpe(PAPER, 100, 2 * VARIANCE) < deflated_sharpe(PAPER, 100, VARIANCE)
    assert expected_best(1, VARIANCE) == 0  # one try isn't a choice


def test_track_by_hand() -> None:
    # 1 four times and -4 once, over and over: mean 0, plus 1 on every day.
    t = track([2, 2, 2, 2, -3] * 10)
    # Squares 1, 1, 1, 1, 16 -> 4. Cubes 4 - 64 -> -12. Fourth powers 4 + 256 -> 52.
    assert t == Track(50, pytest.approx(1 / 2), pytest.approx(-12 / 8), pytest.approx(52 / 16))
    assert track([20, 20, 20, 20, -30] * 10) == t  # the size of the account doesn't matter


def test_errors() -> None:
    ups = [1.0, 2.0] * MIN_DAYS
    assert track(ups[:MIN_DAYS]).days == MIN_DAYS
    with pytest.raises(ValueError, match="29 days are too few"):
        track(ups[: MIN_DAYS - 1])
    with pytest.raises(ValueError, match="0 days are too few"):
        track([])
    for flat in (0.0, 0.1):  # no trades at all, or no risk at all
        with pytest.raises(ValueError, match="the same amount every day"):
            track([flat] * 100)
    curve = pl.DataFrame({"time": [i * DAY for i in range(99)]})
    drift = curve.with_columns(equity=1000 + 0.1 * pl.col("time") / DAY)  # equal but for rounding
    with pytest.raises(ValueError, match="the same amount every day"):
        track(daily_changes(drift))
    for bad in (None, math.nan, math.inf):
        broken = curve.with_columns(equity=pl.Series([*range(98), bad], dtype=pl.Float64))
        with pytest.raises(ValueError, match="missing or not a number"):
            track(daily_changes(broken))
    with pytest.raises(ValueError, match="whole days"):
        daily_changes(drift.filter(pl.col("time") != 5 * DAY))  # a day is missing
    with pytest.raises(ValueError, match="no DSR"):  # only two values, Sharpe x skewness = 2
        deflated_sharpe(track([1.25] * 27 + [11.25] * 3), 100, VARIANCE)
    for variance in (0.0, -1.0, math.nan, math.inf):
        with pytest.raises(ValueError, match="variance of the trials' Sharpe ratios"):
            deflated_sharpe(PAPER, 100, variance)
    for missing in (0, -1, None):
        with pytest.raises(ValueError, match="trial count is missing"):
            deflated_sharpe(PAPER, missing, VARIANCE)  # type: ignore[arg-type]


def test_every_run_in_the_registry_counts(tmp_path: Path) -> None:
    assert count_trials(Registry(tmp_path / "none.jsonl").verify()) == 0  # refused, see above
    log = Registry(tmp_path / "trials.jsonl")
    run = {"kind": "backtest", "strategy": {}, "config": {}, "snapshot": "", "timerange": []}
    log.finish(log.start(run), "ok", {})
    log.finish(log.start(run), "failed", {})
    log.start(run)  # aborted: it never finished
    for epoch in (1, 2):
        log.finish(log.start({**run, "kind": "hyperopt", "epoch": epoch}), "ok", {})
    assert count_trials(log.verify()) == 5


def test_every_sharpe_ratio_is_per_day_and_after_real_costs(config: Config) -> None:
    # The curve after real costs from test_equity, by hand: 1000, 1000, 1096, 1144, 1017, 1017.
    days = Timerange(D, D + 120 * H)
    curve = equity([Repriced(LONG, LONG.close_time, 17, "")], config, days)
    assert daily_changes(curve) == [0, 96, 48, -127, 0]  # 17 in all, not the engine's 20
    with pytest.raises(ValueError, match="whole days"):
        daily_changes(equity([], config, Timerange(D + 6 * H, D + 120 * H)))


def test_windows_are_joined_by_their_changes(config: Config) -> None:
    # Two test windows, day 1 to 3 and day 4 to 5. The second curve starts at the wallet again.
    first = equity([Repriced(LONG, LONG.close_time, 17, "")], config, Timerange(D, D + 96 * H))
    second = equity([], config, Timerange(D + 96 * H, D + 120 * H))
    assert daily_changes(first) + daily_changes(second) == [0, 96, 48, -127, 0]
