"""P9.7: the place of each window's winner, next to a calculation by hand."""

import copy
import json
import math
import random
import re
from collections.abc import Generator
from datetime import date, timedelta
from pathlib import Path
from statistics import fmean, pstdev
from typing import Any

import futures_data
import pytest
from test_page import DOC, words
from test_verdict import DAY, DAY_MS, H, Scripted, fast, judge, margins  # noqa: F401  (a fixture)

from valain.data_guard.snapshot import freeze
from valain.engine.base import Config, Epoch, Result, Timerange, Trade
from valain.validation import page as page_module
from valain.validation import verdict as module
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
        "problems": [],
        "trials": {**DOC["trials"], "variance_measured": 0.01},
        "coins": {"AUSDT": {"first": "2024-01-01T00:00Z", "last": "2027-01-01T00:00Z", "gaps": {}}},
        "days": [
            {"day": (FIRST + timedelta(days=i)).isoformat(), "normal": x, "double": -3 * x - i}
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
        "it is compared with the 4 random combinations of this verdict, on the test days after",
        "If it is one of them itself, that one isn't counted.",
        "Left out: 1 without a Sharpe ratio, which takes 30 days that aren't all the same.",
        "With fewer than 5 such windows an average would say little, so there is none.",
        "2025-01-01 to 2025-01-30 n = 2 0.67 2025-01-31 to 2025-03-01 n = 9 0.38",
    ):
        assert part in text, (part, text)
    assert "Average of" not in text and "95%" not in text and "*" not in text
    # The bars are as long as the places, and the line is in the middle.
    part = page(doc).partition("Did the pick stay on top?")[2]
    assert re.findall(r'class="meter"><i style="width:([\d.]+)%"></i><u style="left:50%">', part)[
        :2
    ] == ["66.67", "37.50"]


def test_a_coin_that_only_the_random_combinations_could_trade() -> None:
    """B's first day is the last one of window 1. The pick may trade it from window 3 on. C is gone
    after window 1. D was listed too late for any window, so nothing trades it."""
    fixed = {1: swing(0.1, 90), 2: swing(0.2, 90)}
    doc = made([(30, {"p_n": 1})] * 3, fixed, swing(0.1, 90))
    lives = {
        "B": ("2025-01-30", "2026-01-01"),
        "C": ("2024-01-01", "2025-01-30"),
        "D": ("2025-01-20", "2026-01-01"),
    }
    for pair, (a, b) in lives.items():
        doc["coins"][f"{pair}<USDT"] = {"first": f"{a}T05:00Z", "last": f"{b}T00:00Z", "gaps": {}}
    for w, others in zip(doc["windows"], ("C", "", "B"), strict=True):
        w["pairs"] = ["AUSDT", *(f"{pair}<USDT" for pair in others)]
    assert [p.new for p in picks(doc)[0]] == [("B<USDT",), ("B<USDT",), ()]
    text = words(page(doc))
    assert "2025-01-01 to 2025-01-30 * n = 1" in text and "2025-03-02 to 2025-03-31 n = 1" in text
    assert "* In these days the random combinations could already trade B&lt;USDT, but the" in text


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
    # With 9 others in one window and 10 in five, their variances are added up.
    mixed = average([*some(1, 9), *some(5, 10)]) or (0, 0)
    assert mixed[1] == pytest.approx(1.96 * math.sqrt(11 / 108 + 5 * 12 / 120) / 6, rel=1e-12)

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
    trials = {**doc["trials"], "variance_measured": None}
    ended = {"problems": ["Docker\nis <gone>.", "PBO: no"], "trials": trials}
    broke = "Not known: it takes a complete test, and this one had a problem: Docker is &lt;gone"
    for change, why in (
        ({**ended, "configurations": []}, broke),
        ({**ended, "configurations": doc["configurations"][:1]}, broke),  # one of many had run
        ({**ended, "windows": doc["windows"][:1], "days": doc["days"][:30]}, broke),
        ({**ended, "days": [], "windows": [], "configurations": [], "trades": []}, broke),
        ({"configurations": [{"profit": 1.0}]}, "It could not be worked out: KeyError: "),
    ):
        text = words(page({**doc, **change}))
        assert f"Did the pick stay on top? {why}" in text, text
        assert "Values picked" not in text
    # A missing PBO is a problem too, but all settings have run.
    assert "Values picked" in words(page({**doc, "problems": ["PBO: too few"]}))
    few = made([(29, {"p_n": 1})], {1: swing(0.1, 29), 2: swing(0.2, 29)}, swing(0.1, 29))
    assert "No window has a Sharpe ratio for all settings: it takes 30 days" in words(page(few))
    # The same result on every day of window 1, of one setting: that window is left out.
    odd = {1: swing(0.1, 60), 2: [1.5] * 30 + swing(0.2)}
    found, short = picks(made([(30, {"p_n": 1}), (30, {"p_n": 2})], odd, swing(0.1, 60)))
    assert [p.test[0] for p in found] == ["2025-01-31"] and short == 1


class Market(Scripted):
    """What a setting earns on a day depends on its value and the day, as in a real market."""

    alike = False  # every value gives the same trades
    stop = 99  # the search over all days breaks off after so many

    def _trades(self, n: float, config: Config, days: Timerange, fee: float) -> Result:
        found = []
        for i in range((days.end - days.start) // DAY):
            opened = days.start + i * DAY + 17 * H
            profit = random.Random(f"{0 if self.alike else n} {opened}").gauss(0.1, 1) - fee * 100
            found.append(
                Trade(
                    *("AUSDT", False, opened, opened + 6 * H, 100.0, 100.0, 0.01, 1, fee, fee),
                    *(0.0, profit, "exit_signal"),
                )
            )
        return Result(self._name(), tuple(found), {"loss": n})

    def _hyperopt(
        self, path: Path, config: Config, days: Timerange, epochs: int, seed: int
    ) -> Generator[Epoch]:
        """The same values first in every search, as in Freqtrade."""
        for i, n in enumerate(random.Random(seed).sample(range(2, 41), 39)[:epochs]):
            if epochs == module.CONFIGURATIONS and i == self.stop:
                raise ValueError("AUSDT has no mark price at 1735776000000 (ms), so no equity")
            yield Epoch({"p_n": n, "p_k": 0.5}, self._trades(n, config, days, 0.0005))


@pytest.fixture(scope="module")
def prices(tmp_path_factory: pytest.TempPathFactory) -> Path:
    raw = tmp_path_factory.mktemp("picks") / "raw"
    first = (FIRST - date(1970, 1, 1)).days * DAY_MS
    futures_data.clean(raw / "futures", "A_USDT_USDT", 180, first)
    return freeze(raw, ["AUSDT"], raw.parent / "snapshots", made_up=True)


def judged(engine: Market, prices: Path, folder: Path, wallet: float = 10000.0) -> dict[str, Any]:
    folder.mkdir()
    config, month = Config(prices, ("AUSDT",), "1h", 1, 1.0, wallet), 30 * DAY
    v = judge(engine, config, margins(folder), train=month, test=month)
    doc: dict[str, Any] = json.loads(json.dumps(module.results(v)))
    return doc


def test_the_places_of_a_real_verdict(
    prices: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "CONFIGURATIONS", 6)
    monkeypatch.setattr(module, "pbo", lambda _: 0.5)
    doc = judged(Market(), prices, tmp_path / "a")
    found, short = picks(doc)
    assert (len(found), short, len(doc["configurations"])) == (5, 0, 6)
    assert {p.others for p in found} == {5}  # the winners are among the six

    def by_hand(changes: list[float]) -> float:
        return fmean(changes) / pstdev(changes)

    for i, p in enumerate(found):
        month = slice(30 * i, 30 * i + 30)
        own = by_hand([d["normal"] for d in doc["days"]][month])
        rest = [c for c in doc["configurations"] if c["params"] != p.params]
        assert p.place == sum(by_hand(c["days"][month]) < own for c in rest) / 5
    assert len({p.place for p in found}) > 1

    # Values that change nothing are ties, whatever the wallet makes of the last digits.
    for wallet in (10000.0, 7777.0):
        engine = Market()
        engine.alike = True
        doc = judged(engine, prices, tmp_path / f"{wallet}", wallet)
        assert [p.place for p in picks(doc)[0]] == [0.5] * 5
        normal = [d["normal"] for d in doc["days"]]
        assert normal == pytest.approx(doc["configurations"][0]["days"], abs=1e-9)
    assert "The average place is 0.50." in words(page(doc))

    # If this part breaks, the verdict is the same, and the page only misses this part.
    def broken(_: object) -> None:
        raise ZeroDivisionError("oh")

    monkeypatch.setattr(page_module, "picks", broken)
    engine = Market()
    engine.alike = True
    again = judged(engine, prices, tmp_path / "again", 7777.0)
    assert {**again, "hashes": 0} == {**doc, "hashes": 0}  # the log has the time of each run
    assert "stay on top? It could not be worked out: ZeroDivisionError: oh." in words(page(again))
    monkeypatch.undo()

    # The search over all days breaks off after two of its settings: no place against only those.
    monkeypatch.setattr(module, "CONFIGURATIONS", 6)
    engine = Market()
    engine.stop = 2
    doc = judged(engine, prices, tmp_path / "broke")
    assert len(doc["configurations"]) == 2 and len(doc["days"]) == 150
    text = words(page(doc))
    assert "Not known: it takes a complete test, and this one had a problem: AUSDT has no" in text
    assert "Values picked" not in text
