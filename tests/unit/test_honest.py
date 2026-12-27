"""P9.5 and P9.6: every number next to a calculation by hand, on made-up prices."""

import json
import random
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from futures_data import H, M, save
from test_page import words
from test_practice import BOTH

from valain.costs.fragility import Repriced
from valain.data_guard.snapshot import freeze
from valain.dsl.parser import parse
from valain.engine.base import Config, Timerange, Trade
from valain.validation import honest, page, practice

START, HOUR, DAY = datetime(2025, 3, 1, tzinfo=UTC), timedelta(hours=1), timedelta(days=1)
DAYS = Timerange(START + DAY, START + 4 * DAY)
S = parse(BOTH)  # stop 2%, take-profit 4%, at most 6 hours


@pytest.fixture(scope="module")
def config(tmp_path_factory: pytest.TempPathFactory) -> Config:
    """Five days. A costs 100, and 110 from the third day at noon on. B costs 50, and 40 from the
    fourth day on. Every 8 hours, holders of A pay 0.01% and holders of B get 0.02%."""
    raw = tmp_path_factory.mktemp("honest") / "raw"
    first = int(START.timestamp() * 1000)
    for coin, old, new, change, rate in (
        ("A", 100.0, 110.0, 2.5, 0.0001),
        ("B", 50.0, 40.0, 3, -0.0002),
    ):
        prices = [old if i < change * 1440 else new for i in range(5 * 1440)]
        one = pl.DataFrame({"date": [first + i * M for i in range(5 * 1440)]}).with_columns(
            *(pl.Series(k, prices) for k in ("open", "high", "low", "close")), volume=pl.lit(1.0)
        )
        funding = pl.DataFrame({"date": range(first, first + 120 * H, 8 * H)})
        save(raw / "futures", f"{coin}_USDT_USDT", one, funding.with_columns(funding_rate=rate))
    snapshot = freeze(raw, ["AUSDT", "BUSDT"], raw.with_name("snapshots"), made_up=True)
    return Config(snapshot, ("AUSDT", "BUSDT"), "1h", 3, 300.0, 1000.0)


def trade(hour: float, held: float, profit: float = 1.0, amount: float = 1.0, **o: Any) -> Repriced:
    opened = DAYS.start + hour * HOUR
    t = Trade("AUSDT", False, opened, opened + held * HOUR, 100.0, 101.0, amount, 1.0, 0.0005,
              0.0005, 0.0, 0.9, "exit_signal")  # fmt: skip
    t = replace(t, **o)
    return Repriced(t, t.close_time, profit, "")


def test_simply_holding(config: Config) -> None:
    held = honest.holding(config, {"AUSDT": DAYS, "BUSDT": DAYS}, fee=0.0005)
    assert held["money"] == 600  # 300 a trade, for two coins: a third trade is never open
    a, b = held["coins"]["AUSDT"], held["coins"]["BUSDT"]
    assert (a["from"], a["to"], a["bought"], a["sold"]) == ("2025-03-02", "2025-03-04", 100, 110)
    # A: 300 / 100 = 3 coins. Nine payments, the one at the very start included: 5 at a price of
    # 100 and 4 at 110. The one at the very end belongs to the next day.
    assert a["fees"] == pytest.approx(3 * 210 * 0.0005) == pytest.approx(0.315)
    assert a["funding"] == pytest.approx(-3 * 940 * 0.0001) == pytest.approx(-0.282)
    assert a["profit"] == pytest.approx(30 - 0.315 - 0.282)
    # B: 300 / 50 = 6 coins. Eight payments received, without those at the start and the end
    # (D-019): 5 at a price of 50 and 3 at 40.
    assert b["fees"] == pytest.approx(6 * 90 * 0.0005) == pytest.approx(0.27)
    assert b["funding"] == pytest.approx(6 * 370 * 0.0002) == pytest.approx(0.444)
    assert b["profit"] == pytest.approx(-60 - 0.27 + 0.444)
    assert held["profit"] == pytest.approx(29.403 - 59.826) == pytest.approx(-30.423)
    assert held["with_wallet"] == pytest.approx(-30.423 * 1000 / 600) == pytest.approx(-50.705)

    # Each coin in its own days, as in a walk-forward that a coin joins later; one trade at a time.
    late = {"AUSDT": Timerange(START + 3 * DAY, DAYS.end), "BUSDT": DAYS}
    held = honest.holding(replace(config, max_open_trades=1), late, fee=0.0)
    assert held["money"] == 300 and held["coins"]["AUSDT"]["bought"] == 110
    assert held["coins"]["AUSDT"]["profit"] == pytest.approx(-150 / 110 * 3 * 110 * 0.0001)
    assert held["coins"]["BUSDT"]["profit"] == pytest.approx(3 * (-10 + 370 * 0.0002))


def test_not_more_money_than_the_idea_could_use(config: Config) -> None:
    both, middle = {"AUSDT": DAYS, "BUSDT": DAYS}, DAYS.start + DAY
    apart = {"AUSDT": Timerange(DAYS.start, middle), "BUSDT": Timerange(middle, DAYS.end)}
    for days, stake, money in (
        (both, 300.0, 600),
        (both, 495.0, 990),  # Freqtrade keeps 1% of the 1,000 back
        (both, 600.0, 600),
        (apart, 300.0, 300),  # two coins, but never on the same day
    ):
        held = honest.holding(replace(config, stake_amount=stake), days, 0.0)
        assert held["money"] == pytest.approx(money)


def test_the_longest_losing_streak_goes_by_the_end_of_the_trades() -> None:
    # in the order they ended: a win, three losses, no loss, a loss
    done = [trade(h, 1, p) for h, p in ((0, 5), (2, -1), (4, -1), (8, 0), (9, -1))]
    done.insert(0, trade(1, 5, -1))  # opened second, ended fourth
    assert honest.losing_streak(done, S) == 3
    assert honest.losing_streak(done[::-1], S) == 3
    assert honest.losing_streak([], S) == honest.losing_streak([trade(0, 1)], S) == 0
    # All three end in the candle of 5 o'clock, but the stop is hit after its open.
    done = [trade(0, 5, -1, exit_reason="stop_loss"), trade(1, 4, 1), trade(2, 3, -1)]
    assert honest.losing_streak(done, S) == 2
    # A stop inside the candle of 7 o'clock comes before an exit at the open of 8 o'clock.
    done = [trade(5, 2, -1, exit_reason="stop_loss"), trade(1, 7, 1), trade(6, 3, -1)]
    assert honest.losing_streak(done, S) == 1


def test_all_open_stops_hit_at_once(config: Config) -> None:
    long = 2 + 100 * 0.0005 + 98 * 0.0005  # per coin: the way to the stop, and both fees
    short = 2 + 100 * 0.0005 + 102 * 0.0005
    first = [trade(0, 4), trade(2, 2, amount=2, is_short=True)]
    found = honest.all_stops(first, S, config)
    assert found["loss"] == pytest.approx(long + 2 * short) == pytest.approx(6.301)
    assert (found["trades"], found["when"]) == (2, "2025-03-02T02:00Z")
    assert found["share"] == pytest.approx(0.006301)
    # At 4 o'clock both had ended at the open, so the third trade isn't open together with them.
    # It is stopped inside the candle of 7 o'clock, so it is still open when the fourth one starts.
    more = [*first, trade(4, 3, amount=3, exit_reason="stop_loss"), trade(7, 1)]
    found = honest.all_stops(more, S, config)
    assert found["loss"] == pytest.approx(4 * long) == pytest.approx(8.396)
    assert (found["trades"], found["when"]) == (2, "2025-03-02T07:00Z")
    # The longest time ends at the open, a take-profit inside the candle.
    for held, together in ((6, 1), (5, 2)):
        pair = [trade(0, held, exit_reason="roi"), trade(held, 1)]
        assert honest.all_stops(pair, S, config)["trades"] == together
    assert honest.all_stops([], S, config) == {"loss": 0, "share": 0, "trades": 0, "when": None}


def limits(found: dict[str, Any]) -> dict[int, tuple[int, int | None]]:
    """For each limit: how many starts hit it, and the days until the quickest one did."""
    return {row["limit"]: (row["hit"], row["quickest"]) for row in found["limits"]}


def test_survival_as_in_the_plan() -> None:
    """The example of docs/plan-from-video.md."""
    daily = [100.0, -50.0, -200.0, 100.0, 150.0, 300.0]
    # 1,100, 1,050, 850: 250 of 1,100. 950, 750, 850: 250 of 1,000. 800, 900, 1,050: 200 of 1,000.
    falls = [max(honest.fall_shares(daily[i : i + 3], 1000.0)) for i in range(4)]
    assert falls == pytest.approx([250 / 1100, 0.25, 0.2, 0])
    found = honest.survival(daily, range(6), wallet=1000.0, watched=3)
    assert found["starts"] == 4  # the last two have fewer than three days
    by_limit = limits(found)
    assert list(by_limit) == list(range(2, 41))
    assert {k: by_limit[k] for k in (18, 20, 22, 23, 25, 26)} == {
        18: (3, 1), 20: (3, 1), 22: (2, 2), 23: (1, 2), 25: (1, 2), 26: (0, None),
    }  # fmt: skip
    assert found["worst"] == {"start": 1, "share": 0.25}


def test_exactly_at_the_limit_is_hit() -> None:
    for percent in range(2, 40):  # 29 goes wrong with `share * 100 >= limit`
        by_limit = limits(honest.survival([-10.0 * percent], [0], wallet=1000.0, watched=1))
        assert (by_limit[percent], by_limit[percent + 1]) == ((1, 1), (0, None)), percent
    # These three add up to 99.99999999999989.
    by_limit = limits(honest.survival([-33.3, -33.3, -33.4], [0], wallet=1000.0, watched=3))
    assert (by_limit[10], by_limit[11]) == ((1, 3), (0, None))


def test_a_higher_limit_never_gives_more_hits() -> None:
    rng = random.Random(1)
    for swing in (5, 15, 40):
        daily = [rng.gauss(0, swing) for _ in range(400)]
        starts = sorted(rng.sample(range(400), 20))
        found = honest.survival(daily, starts, wallet=1000.0, watched=90)
        rows = found["limits"]
        assert found["starts"] == sum(i + 90 <= 400 for i in starts) > 0
        for low, high in pairwise(rows):
            assert low["hit"] >= high["hit"]
            assert high["quickest"] is None or low["quickest"] <= high["quickest"]
        for row in rows:  # the slow way: each day against every day before it
            days = []
            for i in starts[: found["starts"]]:
                balance = [1000 + sum(daily[i : i + d]) for d in range(91)]
                days += [
                    next(d for d in range(91) if fallen[d])
                    for fallen in [[max(balance[: d + 1]) - b >= row["limit"] / 100 *
                                    max(balance[: d + 1]) for d, b in enumerate(balance)]]
                    if any(fallen)
                ]  # fmt: skip
            assert (row["hit"], row["quickest"]) == (len(days), min(days, default=None))


def since(day: datetime, daily: list[float], config: Config, **other: Any) -> dict[str, Any]:
    """numbers() for these days from `day` on. There are no prices for them."""
    days = {"AUSDT": Timerange(day, day + len(daily) * DAY)}
    return honest.numbers(S, config, days, [], daily, **other)


def test_the_largest_fall_in_percent(config: Config) -> None:
    found = since(START, [-250.0, 1250.0, -300.0], config)  # 1,000, 750, 2,000, 1,700
    assert (found["deepest_fall"], found["deepest_fall_share"]) == (300, 0.15)
    assert found["worst_fall_share"] == 0.25
    text = words("".join(page.honest({"honest": found})))
    assert (
        "The deepest fall is 15.0% of the highest balance before it, at the end of a day. The "
        "largest fall in percent is 25.00%. That is another one, from a time when the account was "
        "smaller. If every trade" in text
    )
    # The table below says "never" at 20%, so 20.0% alone would not go with it.
    found = since(START, [0.0, -199.6, *[0.0] * 200], config)
    text = words("".join(page.honest({"honest": found})))
    assert (
        "at the end of a day. It is also the largest fall in percent: 19.96%. If every trade"
        in text
    )
    assert "20% 0 of 1 never" in text
    assert "it fell 19.96%." in text
    assert since(START, [5.0], config)["worst_fall_share"] == 0


def test_a_start_on_the_first_day_and_in_every_month(config: Config) -> None:
    """BTC's tested practice days: starts from 2020-12-23, and from January 2021 to July 2023."""
    first, end = datetime(2020, 12, 23, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)
    daily = [0.0] * ((end - first) // DAY)
    last = (datetime(2023, 7, 1, tzinfo=UTC) - first) // DAY
    daily[last + 179] = -100.0  # the last day on which the last start is watched
    daily[last + 180] = -900.0  # nobody is there to see it
    double = [x - 0.5 for x in daily]
    survival = since(first, daily, config, double=double)["survival"]
    assert (survival["starts"], survival["watched"], survival["tested"]) == (32, 180, 1104)
    assert (survival["wallet"], survival["stake"]) == (1000, 300)
    assert limits(survival)[10] == (1, 180) and limits(survival)[11] == (0, None)
    assert survival["worst"] == {"start": "2023-07-01", "share": 0.1}
    # At double fees everybody loses 90 in 180 days, and the last start 100 more.
    twice = survival["double"]
    assert twice["starts"] == 32 and twice["worst"]["start"] == "2023-07-01"
    assert limits(twice)[9] == (32, 180) and limits(twice)[19] == (1, 180)
    # A run at double fees that broke off would have fewer starts, so it isn't there.
    assert since(first, daily, config, double=double[:-1])["survival"]["double"] is None
    # Neither is one with a day that has no number, and the normal numbers stay.
    broken = since(first, daily, config, double=[*double[:-1], float("nan")])
    assert broken["survival"] == {**survival, "double": None}
    # The first tested day is a first of a month itself: that is one start, not two.
    assert since(START, [0.0] * 220, config)["survival"]["starts"] == 2  # March and April


def test_survival_on_the_page(config: Config) -> None:
    # From March 2025 on, so two starts: the loss is on day 101 of March's, on day 70 of April's.
    # At double fees April's has 1,000 - 70 - 200 = 730 then, and 700 on its day 100.
    daily = [0.0] * 100 + [-200.0] + [0.0] * 110
    found = since(START, daily, config, double=[x - 1 for x in daily])
    text = words("".join(page.honest({"honest": found})))
    for part in (
        "Account survival What if you had started in another month? A fresh account of 1,000.00 "
        "USDT starts on the first tested day",
        "and one on the first day of each month after it. Each is watched for 180 days. Starts "
        "with fewer days left aren't counted, and that leaves 2. An account hits a limit",
        "Limit Starts that hit it Quickest Starts that hit it at double fees Quickest at double "
        "fees",
        "15% 2 of 2 70 days 2 of 2 70 days",
        "25% 0 of 2 never 2 of 2 70 days 30% 0 of 2 never 2 of 2 100 days",
        "The worst start was 2025-03-01: it fell 20.00%. The worst start at double fees was "
        "2025-03-01: it fell 38.00%. The JSON file next to this page has every whole percent from "
        "2% to 40%.",
        "The starts overlap, so 2 starts are not 2 separate proofs. Even an idea without skill "
        "can show 0: this describes pain, not skill.",
        "the 300.00 USDT per trade: with a larger wallet and the same money per trade, every fall "
        "looks smaller.",
    ):
        assert part in text, (part, text)
    # A backtest has no survival at double fees, and here only one start has enough days.
    text = words("".join(page.honest({"honest": since(START, [-200.0] + [0.0] * 180, config)})))
    assert "20% 1 of 1 1 day 25%" in text and "and that leaves 1." in text
    assert "double fees" not in text and "overlap" not in text and "another month" not in text
    # Just under a limit isn't at it. And without a fall there is no worst start.
    nearly = since(START, [-199.6] + [0.0] * 210, config, double=[0.0] * 211)
    text = words("".join(page.honest({"honest": nearly})))
    assert "20% 0 of 2 never 0 of 2 never" in text and "it fell 19.96%." in text
    assert "No start at double fees fell below its highest balance." in text


def test_too_few_days_for_survival(config: Config) -> None:
    found = since(START, [-400.0] * 2 + [0.0] * 177, config)
    assert found["survival"]["starts"] == 0 and found["survival"]["limits"] == []
    assert found["survival"]["worst"] is None and found["worst_fall_share"] == 0.8
    text = words("".join(page.honest({"honest": found})))
    assert (
        "Account survival Not known: each account is watched for 180 days, and only 179 days were "
        "tested." in text
    )
    assert "Starts that hit it" not in text and "survival" not in " ".join(found["words"])
    text = words("".join(page.honest({"honest": since(START, [1.0], config)})))
    assert "watched for 180 days, and only 1 day was tested." in text


def test_nothing_new_for_an_exam(config: Config) -> None:
    daily = [-250.0, 1250.0, -300.0] + [0.0] * 300
    known, exam = (since(START, daily, config, double=daily, exam=x) for x in (False, True))
    assert known.keys() - exam.keys() == {"worst_fall_share", "survival"}
    assert exam == {k: v for k, v in known.items() if k in exam}
    text = words("".join(page.honest({"honest": exam})))
    assert "Account survival" not in text and "in percent" not in text
    assert (
        "The deepest fall is 15.0% of the highest balance before it, at the end of a day. If "
        in (text)
    )


def test_a_day_without_a_number_is_said(config: Config) -> None:
    found = since(START, [1.0, float("nan"), *[0.0] * 200], config)
    assert "survival" not in found and "worst_fall_share" not in found
    assert found["words"][-1] == (
        "The survival of the account could not be calculated: the result of a day is not a number."
    )


def test_the_numbers_and_their_words(config: Config) -> None:
    days = {"AUSDT": DAYS, "BUSDT": DAYS}
    daily = [100.0, -50.0, -10.0, 5.0, -20.0]  # 1,100, 1,050, 1,040, 1,045, 1,025
    found = honest.numbers(S, config, days, [trade(0, 1, -20), trade(2, 1, -20)], daily)
    assert found["result"] == -40 and found["trades"] == found["losing_streak"] == 2
    assert found["deepest_fall"] == 75 and found["deepest_fall_share"] == pytest.approx(75 / 1100)
    assert found["words"] == [
        "The idea did worse than simply holding the coins: -40.00 USDT against -30.42 USDT.",
        "Warning: only 2 trades. With fewer than 30, one lucky or unlucky trade can change the "
        "whole result.",
    ]
    many = [trade(h, 1, -1) for h in range(0, 60, 2)]
    (better,) = honest.numbers(S, config, days, many, daily)["words"]  # 30 trades are enough
    assert better.startswith(
        "The idea did not do worse than simply holding the coins: -30.00 USDT against -30.42 USDT."
        " It lost money all the same. That alone proves nothing"
    )
    json.dumps(found)  # it goes into the JSON file as it is


@pytest.mark.parametrize(("target", "warned"), [("0.4%", False), ("0.39%", True), (None, False)])
def test_a_stop_far_wider_than_the_target(config: Config, target: str | None, warned: bool) -> None:
    line = f"take_profit {target}\n" if target else ""
    s = parse(BOTH.replace("take_profit 4%\n", line))
    many = [trade(h, 1) for h in range(0, 60, 2)]
    found = honest.numbers(s, config, {"AUSDT": DAYS}, many, [30.0])["words"][1:]
    warning = (
        "Warning: the stop (2%) is 5.1 times the take-profit (0.39%). One stop costs more than 5 "
        "wins bring in, so many small wins can hide a large loss."
    )
    assert found == [warning] * warned


def test_without_trades_or_prices(config: Config) -> None:
    found = honest.numbers(S, config, {"AUSDT": DAYS}, [], [0.0, 0.0])
    fees = 300 / 100 * 210 * honest.FEE  # the engine's own, as no trade says it
    assert found["holding"]["coins"]["AUSDT"]["fees"] == pytest.approx(fees)
    assert found["result"] == 0 and "only 0 trades" in found["words"][1]
    later = Timerange(START + 9 * DAY, START + 10 * DAY)
    for days, why in (({"AUSDT": later}, "AUSDT has no candles in these"), ({}, "no days were")):
        found = honest.numbers(S, config, days, [], [])
        assert why in found["holding"]["problem"] and why in found["words"][0]
        assert "not known" in words("".join(page.honest({"honest": found})))


def test_both_pages_show_them(config: Config) -> None:
    done = [trade(0, 4, -20, amount=2), trade(2, 1, -20)]
    found = honest.numbers(S, config, {"AUSDT": DAYS}, done, [-20.0, -20.0])
    text = words("".join(page.honest({"honest": found})))
    for part in (
        "For information. No check uses these numbers.",
        "The idea did worse than simply holding the coins: -40.00 USDT against 29.40 USDT.",
        "Warning: only 2 trades.",
        "USDT, the idea after real costs -40.00 USDT, simply holding 29.40 Trades 2",
        "Losing trades in a row, at most 2 USDT, deepest fall -40.00",
        "USDT, if all open stops were hit -6.30",
        "Holding means: 300.00 USDT in equal parts",
        "With the whole wallet of 1,000.00 USDT it would have been 98.01 USDT. Market impact "
        "isn't in it",
        "AUSDT 2025-03-02 2025-03-04 100 110 -0.32 -0.28 29.40",
        "The deepest fall is 4.0% of the highest balance",
        "about 6.30 USDT would have been lost at once, 0.6% of the wallet. That was on 2025-03-02, "
        "with 2 open.",
    ):
        assert part in text, (part, text)
    assert page.honest({}) == []  # a verdict from before P9.5


@pytest.mark.parametrize(
    "broken",
    ["holding", "losing_streak", "all_stops", "deepest_fall", "fall_shares", "survival"],
)
@pytest.mark.parametrize("error", [OSError, MemoryError, ZeroDivisionError, AttributeError])
def test_no_error_costs_a_result(
    config: Config, monkeypatch: pytest.MonkeyPatch, broken: str, error: type[Exception]
) -> None:
    def fails(*_: object) -> None:
        raise error("oh no")

    monkeypatch.setattr(honest, broken, fails)
    found = honest.numbers(S, config, {"AUSDT": DAYS}, [trade(0, 1)], [1.0])
    assert found["result"] == found["trades"] == 1
    text = words("".join(page.honest({"honest": found})))
    assert f"could not be calculated: {error.__name__}: oh no." in " ".join(found["words"])
    new = broken in ("fall_shares", "survival")  # an error there leaves all others as they are
    assert "oh no" in text and ("Losing trades" in text) == (broken == "holding" or new)
    assert ("Account survival" in text) == ("survival" in found) == (broken == "holding")
    assert ("simply holding the coins: 1.00 USDT against" in text) == (broken != "holding")
    assert "Warning: only 1 trade. With" in text
    json.dumps(found)


def test_the_overview(tmp_path: Path) -> None:
    def result(name: str, saved: str, profit: float, **other: Any) -> None:
        h = {"trades": 3, "result": profit, "holding": {"profit": 7.5}}
        doc = {
            "saved": saved, "kind": "backtest", "answer": None, "made_up": True, "trials": 1234,
            "strategy": {"name": f"idea_{name}"}, "days": ["2025-01-01", "2025-01-31"],
            "settings": {"pairs": ["AUSDT", "BUSDT"]}, "honest": h, **other,
        }  # fmt: skip
        (tmp_path / f"{name}.json").write_text(json.dumps(doc))
        if name != "c":  # its page couldn't be drawn
            (tmp_path / f"{name}.html").touch()

    result("a", "2026-01-02T10:00:00Z", 5)
    result("b", "2026-01-03T10:00:00Z", -1, kind="verdict", answer="PRACTICE", made_up=False)
    result("c", "2026-01-01T10:00:00Z", 99999, strategy={"name": "<b>evil"})
    (tmp_path / "d.json").write_text("{")
    result("f", "2026-01-01T10:00:00Z", 0, honest={"trades": 1, "result": 1, "holding": "text"})
    result("g", "2026-01-01T09:00:00Z", 0, strategy={"name": "half \ud800 a letter"})
    path = practice.overview(tmp_path)
    html = path.read_text("utf-8")
    text = words(html)
    assert path == tmp_path / "index.html"
    places = [text.index(x) for x in ("idea_b", "idea_a", "&lt;b&gt;evil")]
    assert places == sorted(places)  # newest first, whatever they earned
    assert (
        "2026-01-03 10:00 idea_b , verdict: PRACTICE 2025-01-01 to 2025-01-31 AUSDT, BUSDT real 3 "
        "-1.00 7.50 1,234 2026-01-02 10:00 idea_a , backtest" in text
    )
    assert (
        'href="a.html"' in html
        and 'href="c.html"' not in html
        and "Could not be read: d.json, f.json" in text
    )
    assert "best" not in text.lower() and "<b>evil" not in html
    result("e", "2026-01-04T10:00:00Z", 0)
    assert "idea_e" in practice.overview(tmp_path).read_text("utf-8")  # it is written anew
    assert not list(tmp_path.glob("*.part"))
