"""P9.4: the practice page, on made-up prices. The page's own script is looked at in a browser."""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from futures_data import lively, read
from test_dsl_parser import EXAMPLES

from valain.costs.fragility import Repriced
from valain.data_guard.holdout import EXAM_START
from valain.data_guard.snapshot import freeze
from valain.dsl.codegen import tuned
from valain.dsl.parser import Strategy, parse
from valain.engine.base import Config, Timerange, Trade
from valain.validation import practice
from valain.validation.lines import lines, values
from valain.validation.practice import Part, chart, page, save, trades

START, HOUR, DAY = datetime(2025, 3, 1, tzinfo=UTC), timedelta(hours=1), timedelta(days=1)
DAYS = Timerange(START + 10 * DAY, START + 20 * DAY)
S = parse(EXAMPLES["quiet_reversion"])
BOTH = """dsl 1
strategy both
timeframe 1h
let n = ??(2..9, default 3)
long when close > sma(close, n)
short when close < sma(close, n)
stoploss 2%
take_profit 4%
max_hold 6h
"""
MIXED = """dsl 1
strategy mixed
timeframe 5m
let n = ??(100..200, default 100)
long when close > ema(max(close, sma(close@1h, 5)), n)
stoploss 2%
max_hold 6h
"""


HONEST = {
    "result": 1.0, "holding": {"problem": "x"}, "trades": 2, "losing_streak": 0,
    "deepest_fall": 0.0, "deepest_fall_share": 0.0, "words": ["In short."],
    "stops": {"loss": 0.0, "share": 0.0, "trades": 0, "when": None},
}  # fmt: skip


def snapshot(folder: Path, start: datetime = START, days: int = 25, made_up: bool = True) -> Path:
    for coin in ("A", "B"):
        raw = folder / "raw" / "futures"
        lively(raw, f"{coin}_USDT_USDT", days, int(start.timestamp() * 1000))
    return freeze(folder / "raw", ["AUSDT", "BUSDT"], folder / "snapshots", made_up=made_up)


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return snapshot(tmp_path_factory.mktemp("practice"))


def config(data: Path, timeframe: str = "5m") -> Config:
    return Config(data, ("AUSDT", "BUSDT"), timeframe, 2, 100.0, 1000.0)


def trade(hours: float, held: float, pair: str = "AUSDT", **other: Any) -> Repriced:
    opened = DAYS.start + hours * HOUR
    t = Trade(pair, False, opened, opened + held * HOUR, 100.0, 101.0, 1.0, 1.0, 0.0005, 0.0005,
              0.0, 0.9, "exit_signal")  # fmt: skip
    return Repriced(replace(t, **other), t.close_time, 0.5, "")


def doc(done: list[Repriced], s: Strategy = S, **other: Any) -> dict[str, Any]:
    return {
        "format": 1, "kind": "backtest", "saved": "2026-01-01T00:00:00Z",
        "strategy": {"name": s.name, "source": s.source}, "made_up": True,
        "days": ["2025-03-11", "2025-03-20"], "answer": None, "report": None,
        "settings": {"wallet": 1000.0, "pairs": ["AUSDT", "BUSDT"]}, "honest": HONEST,
        "hashes": {"snapshot": "5" * 64}, "engine": "engine 1",
        "trials": 7, "trades": trades(done, s),
        "costs": [{"name": "After real costs", "trades": 2, "profit": 1.0, "sharpe": None}],
        **other,
    }  # fmt: skip


def rows(runs: list[dict[str, Any]], step: int) -> list[tuple[Any, ...]]:
    """What the page's script makes of the packed numbers: time, open, high, low, close, lines."""
    found = []
    for run in runs:
        lasts, close = [0] * len(run["l"]), 0
        for i in range(len(run["c"]) // 4):
            a, high, low, body = run["c"][4 * i : 4 * i + 4]
            opened, close = close + a, close + a + body
            now = [line[i] for line in run["l"]]
            lasts = [x if d is None else x + d for x, d in zip(lasts, now, strict=True)]
            shown = [None if d is None else x for x, d in zip(lasts, now, strict=True)]
            top, bottom = max(opened, close) + high, min(opened, close) - low
            found.append((run["t"] + i * step, opened, top, bottom, close, *shown))
    return found


def test_what_is_told_of_each_trade() -> None:
    s = parse(BOTH)
    long, short, late, stopped = trades(
        [
            trade(0, 2, exit_reason="roi"),
            replace(trade(1, 2, is_short=True, exit_reason="roi"), change="liquidated"),
            trade(0, 6, exit_reason="roi"),
            trade(0, 6, exit_reason="stop_loss"),
        ],
        s,
    )
    assert long == {
        "pair": "AUSDT", "side": "long", "opened": "2025-03-11T00:00Z",
        "closed": "2025-03-11T02:00Z", "amount": 1.0, "open_price": 100.0, "close_price": 101.0,
        "stop": 98.0, "take_profit": pytest.approx(104 * 1.0005 / 0.9995), "exit": "take-profit",
        "profit": 0.5, "flag": "",
    }  # fmt: skip
    assert (short["side"], short["stop"], short["flag"]) == ("short", 102.0, "liquidated")
    assert short["take_profit"] == pytest.approx(96 * 0.9995 / 1.0005)
    assert (late["exit"], stopped["exit"]) == ("longest time", "stop")
    assert trades([trade(0, 1)], S)[0]["take_profit"] is None


@pytest.mark.parametrize(
    ("s", "small", "large"),
    [(S, 2.0, 3.0), (parse(BOTH), 2.0, 3.0), (parse(MIXED), 100.0, 200.0)],
    ids=["5m", "1h", "1h inside 5m"],
)
def test_every_candle_and_line_is_there(
    data: Path, s: Strategy, small: float, large: float
) -> None:
    """Two windows with other values, as in a verdict: each has lines with its own."""
    timeframe, name = s.timeframe, s.lets[0][0]
    middle = DAYS.start + 4 * DAY
    parts = [
        Part(Timerange(a, b), tuned(s, {f"p_{name}": x}), {f"p_{name}": x})
        for a, b, x in ((DAYS.start, middle, small), (middle, DAYS.end, large))
    ]
    found = chart(config(data, timeframe), parts, [])
    step = 5 if timeframe == "5m" else 60
    assert found["step"] == step and found["rough"] == 0 and found["left_out"] == []
    assert found["parts"][1] == [int(middle.timestamp()) // 60, f"{name} = {large:.0f}"]
    assert [c["pair"] for c in found["coins"]] == ["AUSDT", "BUSDT"]
    (coin, _), trees = found["coins"], lines(s)
    assert coin["digits"] == 3 and len(found["lines"]) == len(trees) > 0
    frames = [
        read(data / "futures" / f"A_USDT_USDT-{k}-futures.feather").rename({"date": "time"})
        for k in (timeframe, "1h")
    ]
    whole = [values(trees, p.strategy, *frames) for p in parts]  # from the first candle on
    want = []
    for i, (t, *prices) in enumerate(
        frames[0].select("time", "open", "high", "low", "close").iter_rows()
    ):
        if DAYS.start.timestamp() * 1000 <= t < DAYS.end.timestamp() * 1000:
            own = whole[t >= middle.timestamp() * 1000]
            want.append((t // 60_000, *(round(x * 1000) for x in [*prices, *(v[i] for v in own)])))
    got = rows(coin["fine"], step)
    assert len(got) == 10 * 1440 // step
    # An average that starts later may differ in the last digit.
    assert all(a == pytest.approx(b, abs=1) for a, b in zip(got, want, strict=True))
    assert not any(None in row for row in got)


def test_with_too_many_candles_they_are_there_around_the_trades(data: Path) -> None:
    done = trades([trade(30, 2), trade(31, 1, "BUSDT"), trade(33, 1), trade(100, 50)], S)
    part = Part(DAYS, S, {})
    everything = {c["pair"]: c for c in chart(config(data), [part], done)["coins"]}
    found = chart(config(data), [part], done, room=9000)
    assert found["rough"] == 60
    assert found["left_out"] == [
        "The 5m candles are only there around the trades: 60 before and after each entry and exit. "
        "In between there are 1-hour candles."
    ]
    first = int(DAYS.start.timestamp()) // 60
    for coin in found["coins"]:
        all_of_them = {r[0]: r for r in rows(everything[coin["pair"]]["fine"], 5)}
        fine, rough = rows(coin["fine"], 5), rows(coin["rough"], 60)
        assert all(all_of_them[r[0]] == r for r in fine)
        assert [r[0] for r in rough] == [first + 60 * i for i in range(240)]
        for t, opened, high, low, close, *last in rough:
            hour = [all_of_them[t + 5 * i] for i in range(12)]
            assert (opened, close, last) == (hour[0][1], hour[-1][4], [*hour[-1][5:]])
            assert (high, low) == (max(r[2] for r in hour), min(r[3] for r in hour))
        hours = {(r[0] - first) // 60 for r in fine}
        assert len(fine) == 12 * len(hours)  # whole hours, so that both sizes fit together
        held = {
            "AUSDT": [*range(25, 40), *range(95, 106), *range(145, 156)],
            "BUSDT": range(26, 38),
        }
        assert hours == set(
            held[coin["pair"]]
        )  # 5 hours before and after; no middle of the long one

    # What is left out is counted: only the first trade has its own candles, two times 4 hours.
    one = chart(config(data), [part], done, room=1700)
    assert one["left_out"][0].endswith("The last 3 of 4 trades only have those.")
    assert [len(rows(c["fine"], 5)) for c in one["coins"]] == [96, 0]

    few = chart(config(data), [part], done, room=6800)
    assert "30 before and after" in few["left_out"][0]
    none = chart(config(data), [part], done, room=100)
    assert none["rough"] == 1440 and "daily candles" in none["left_out"][0]
    assert none["left_out"][0].endswith("The last 4 of 4 trades only have those.")
    assert all(len(rows(c["rough"], 1440)) == 10 for c in none["coins"])


def test_a_pause_in_the_data_stays_a_pause() -> None:
    names = ["time", "open", "high", "low", "close", "l0"]
    table = [(0, 5, 9, 4, 8, None), (5, 8, 8, 7, 7, 6), (60, 7, 9, 7, 9, 7)]
    packed = practice._packed(pl.DataFrame(table, schema=names, orient="row"), 5)
    assert [run["t"] for run in packed] == [0, 60]
    assert rows(packed, 5) == table
    assert practice._packed(pl.DataFrame(table[:0], schema=names, orient="row"), 5) == []


def test_lines_go_on_through_a_pause_as_in_the_engine(
    data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Freqtrade fills a pause with candles at the last close. They count, but aren't drawn."""
    first = int(DAYS.start.timestamp()) * 1000
    table = {"time": [first + i * 3_600_000 for i in (0, 1, 2, 5, 6)]}
    table |= {k: [10.0, 20.0, 30.0, 60.0, 90.0] for k in ("open", "high", "low", "close")}
    monkeypatch.setattr(practice, "read", lambda *_: pl.DataFrame(table))
    tree = ("sma", "close", "3")
    found = practice._candles(config(data, "1h"), "AUSDT", [Part(DAYS, parse(BOTH), {})], (tree,))
    # 10, 20, 30, then twice 30 again, 60, 90
    assert found["time"].to_list() == table["time"]
    assert found["l0"].to_list() == [None, None, 20, 40, 60]


def test_no_exam_day_of_real_data_is_ever_drawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refused before a price is read, also in a second window, and nothing is written."""
    real = snapshot(tmp_path, EXAM_START - 15 * DAY, 25, made_up=False)
    asked: list[object] = []
    original: Callable[..., pl.DataFrame] = practice.read
    monkeypatch.setattr(practice, "read", lambda *a: asked.append(a) or original(*a))
    allowed = Timerange(EXAM_START - 4 * DAY, EXAM_START)
    holdout = datetime(2026, 1, 1, tzinfo=UTC)
    for days in (
        [Timerange(EXAM_START - DAY, EXAM_START + HOUR * 24)],
        [allowed, Timerange(EXAM_START, EXAM_START + DAY)],
        [Timerange(EXAM_START + DAY, EXAM_START + 2 * DAY)],
        [Timerange(holdout, holdout + DAY)],
    ):
        parts = [Part(d, S, {}) for d in days]
        with pytest.raises(ValueError, match="no candles of real data from 2024-01-01 on are"):
            chart(config(real), parts, [])
        with pytest.raises(ValueError, match="exam days, and then comes the holdout"):
            save(doc([]), config(real), parts, tmp_path / "practice", "x")
    assert asked == [] and not (tmp_path / "practice").exists()

    # The days are allowed, but one of the trades isn't.
    late = doc([trade(0, 1, open_time=allowed.start, close_time=EXAM_START + 3 * DAY)])
    with pytest.raises(ValueError, match="a trade ends after 2024-01-01 00:00, when these days"):
        save(late, config(real), [Part(allowed, S, {})], tmp_path / "practice", "x")
    assert asked == [] and not (tmp_path / "practice").exists()

    found = chart(config(real), [Part(allowed, S, {})], [])
    last = max(r[0] for c in found["coins"] for r in rows(c["fine"], 5))
    assert last == int(EXAM_START.timestamp()) // 60 - 5 and asked


def test_the_page(data: Path, tmp_path: Path) -> None:
    done = [trade(30, 2), replace(trade(31, 1, "BUSDT"), change="liquidated")]
    evil = EXAMPLES["quiet_reversion"] + "# </script><img src=x onerror=alert(1)>\r# <b>\n"
    result = doc(done, parse(evil))
    path = save(result, config(data), [Part(DAYS, S, {"p_k": 2.0})], tmp_path / "new", "name")
    assert path == tmp_path / "new" / "name.html"
    assert json.loads(path.with_suffix(".json").read_text("utf-8")) == result
    overview = practice.overview(path.parent).read_text("utf-8")
    assert 'href="name.html">quiet_reversion</a>' in overview
    html = path.read_text("utf-8")
    assert "<img" not in html and "alert(1)&gt;# &lt;b&gt;" in html and "\r" not in html
    for part in (
        "<title>Made-up data: Practice: backtest of quiet_reversion</title>",
        "content=\"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'\"",
        "<b>Made-up data.</b> A test run.",
        "2025-03-11 to 2025-03-20, 5m candles, AUSDT, BUSDT",
        'var(--l0)">mid - band</span>',
        "Nothing was left out: every candle and trade of these days is here.",
        "<td>Attempts counted so far</td><td>7</td>",
        '<p class="note">In short.</p>',
    ):
        assert part in html, part
    assert html.count("<script") == html.count("</script>") == 2
    assert not re.search(r"https?:|<link|@import|url\(|\bfetch\(|<iframe|<form", html)
    shown = json.loads(re.search(r'id="data">(.*?)</script>', html)[1])  # type: ignore[index]
    minute = int((DAYS.start + 30 * HOUR).timestamp()) // 60
    assert shown["trades"][0] == [0, 0, minute, minute + 120, 100.0, 101.0, 98.5, None, 0, 0.5, 0]
    assert shown["trades"][1][0] == 1 and shown["flags"][shown["trades"][1][-1]] == "liquidated"
    with pytest.raises(FileExistsError):
        save(result, config(data), [Part(DAYS, S, {})], tmp_path / "new", "name")

    real = doc(done, made_up=False, answer="PRACTICE", report="../verdicts/a.html", kind="verdict")
    text = page(real, chart(config(data), [Part(DAYS, S, {})], real["trades"]))
    assert "<b>Practice.</b> An idea may be changed on practice days" in text
    assert 'PRACTICE. The checks are in <a href="../verdicts/a.html">its report</a>' in text


def test_a_page_stays_small(data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    done, part = doc([trade(30, 2), trade(60, 1), trade(61, 1)]), Part(DAYS, S, {})
    monkeypatch.setattr(practice, "MAX_TRADES", 2)
    big = save(done, config(data), [part], tmp_path, "big").stat().st_size
    monkeypatch.setattr(practice, "MAX_BYTES", big - 1)
    small = save(done, config(data), [part], tmp_path, "small")
    assert small.stat().st_size < big
    text = small.read_text("utf-8")
    assert "The 5m candles are only there around the trades" in text
    assert "The first 2 of 3 trades are on this page. The JSON file next to it has all." in text
    assert len(json.loads(small.with_suffix(".json").read_text("utf-8"))["trades"]) == 3
    monkeypatch.setattr(practice, "MAX_BYTES", 1000)
    with pytest.raises(ValueError, match="even with daily candles the page is over 1,000 bytes"):
        save(done, config(data), [part], tmp_path, "none")
    # The trades themselves are kept, and listed.
    assert practice.overview(tmp_path).read_text("utf-8").count("quiet_reversion") == 3
    assert (tmp_path / "none.json").exists() and not (tmp_path / "none.html").exists()


def test_not_more_lines_than_colours(data: Path) -> None:
    rule = " and ".join(f"close > sma(close, {n})" for n in range(2, 10))
    s = parse(f"dsl 1\nstrategy many\ntimeframe 5m\nlong when {rule}\nstoploss 5%\nmax_hold 1h\n")
    found = chart(config(data), [Part(DAYS, s, {})], [])
    assert found["lines"] == [f"sma(close, {n})" for n in range(2, 8)]
    assert found["left_out"] == [
        "Only 6 price lines are drawn. Not drawn: sma(close, 8), sma(close, 9)."
    ]
