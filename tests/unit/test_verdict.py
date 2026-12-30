"""P7.4: the decision, and the whole path to it with a made-up engine."""

import hashlib
import json
import math
import random
import shutil
from collections.abc import Generator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from statistics import variance

import futures_data
import polars as pl
import pytest

from valain.costs import equity as equity_module
from valain.costs import funding, impact
from valain.costs.equity import equity
from valain.costs.fragility import Repriced, reprice
from valain.data_guard.quality import DAY as DAY_MS
from valain.data_guard.snapshot import freeze
from valain.data_guard.universe import Period
from valain.dsl.codegen import tuned
from valain.dsl.parser import parse
from valain.engine.base import (
    BiasCheck,
    Config,
    Engine,
    Epoch,
    Result,
    Timerange,
    Trade,
)
from valain.registry.trials import Registry
from valain.validation import verdict as module
from valain.validation.dsr import daily_changes, deflated_sharpe, track
from valain.validation.page import page
from valain.validation.pbo import pbo
from valain.validation.verdict import Verdict, report, results, save, verdict

DAY, H = timedelta(days=1), timedelta(hours=1)
START = datetime(2025, 9, 1, tzinfo=UTC)
GONE = START + 65 * DAY + 12 * H  # B is delisted
TRAIN, TEST = 30 * DAY, 20 * DAY
STRATEGY = parse("""dsl 1
strategy made_up
timeframe 1h
# let n = ??(2..40, default 7)
let n = ??(2..40, default 9)   # default 3
let k = ??(-1.50..3.00, default - 0.25)
long when rsi(close, n) > k
exit long when rsi(close, 5) < 20
stoploss 90%
""")


class Scripted(Engine):
    """Buys at 17 and sells at 23 o'clock every day. The larger p_n, the more a trade earns."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, tuple[str, ...], Timerange]] = []
        self.findings: dict[str, str] = {}  # by name of the strategy file
        self.compared: list[list[list[float]]] = []  # what went into the PBO
        self.scored: list[Repriced] = []  # and into the share of flagged trades
        self.edge = -0.6

    def _name(self) -> str:
        return "scripted 1"

    def _trades(self, n: float, config: Config, days: Timerange, fee: float) -> Result:
        rng, found = random.Random(n), []
        for i in range((days.end - days.start) // DAY):
            for pair in config.pairs:
                opened = days.start + i * DAY + 17 * H
                if pair == "BUSDT" and opened > GONE:
                    continue
                profit = rng.gauss(self.edge + n / 20, 1) - fee * 100
                found.append(
                    Trade(
                        *(pair, False, opened, opened + 6 * H, 100.0, 100.0, 0.01, 1, fee, fee),
                        *(0.0, profit, "exit_signal"),
                    )
                )
        return Result(self._name(), tuple(found), {"loss": n})  # its own score is misleading

    def _run(self, path: Path, config: Config, days: Timerange, fee: float | None) -> Result:
        if fee is None:
            self.calls.append(("run", path.stem, config.pairs, days))
        n = next(int(x.split("default=")[1].split(",")[0]) for x in path.read_text().splitlines()
                 if x.strip().startswith("p_n"))  # fmt: skip
        return self._trades(n, config, days, 0.0005 if fee is None else fee)

    def _hyperopt(
        self, path: Path, config: Config, days: Timerange, epochs: int, seed: int
    ) -> Generator[Epoch]:
        self.calls.append((f"hyperopt {epochs} {seed}", path.stem, config.pairs, days))
        rng = random.Random(f"{seed} {days}")
        for n in rng.sample(range(2, 41), min(epochs, 39)):
            yield Epoch({"p_n": n, "p_k": 0.5}, self._trades(n, config, days, 0.0005))

    def _check_bias(self, path: Path, config: Config, days: Timerange) -> BiasCheck:
        self.calls.append(("bias", path.stem, config.pairs, days))
        if (found := self.findings.get(path.stem)) == "too few":
            raise ValueError("the look-ahead check needs more than 10 trades in the time range")
        return BiasCheck(self._name(), (found,) if found else (), {})


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A: all 90 days. B: listed on day 10, delisted on day 65 at noon."""
    raw = tmp_path_factory.mktemp("verdict") / "raw"
    start = int(START.timestamp() * 1000)
    futures_data.clean(raw / "futures", "A_USDT_USDT", 90, start)
    futures_data.clean(raw / "futures", "B_USDT_USDT", 56, start + 10 * DAY_MS)
    end = int(GONE.timestamp() * 1000)
    for path in (raw / "futures").glob("B_*"):
        futures_data.write(path, futures_data.read(path).filter(pl.col("date") < end))
    return freeze(raw, ["AUSDT", "BUSDT"], raw.parent / "snapshots", made_up=True)


@pytest.fixture(autouse=True, scope="module")
def fast() -> Generator[None]:
    """The costs check the snapshot five times per result. Their own tests cover that."""
    with pytest.MonkeyPatch.context() as patch:
        for part in (equity_module, funding, impact, module.honest):
            patch.setattr(part, "verify_snapshot", lambda _: None)
        yield


@pytest.fixture(scope="module")
def config(data: Path) -> Config:
    return Config(data, ("AUSDT", "BUSDT"), "1h", 2, 1.0, 1000.0)


def margins(folder: Path) -> Path:
    tier = [{"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}]
    (folder / "tiers.json").write_text(json.dumps({"A/USDT:USDT": tier, "B/USDT:USDT": tier}))
    return folder / "tiers.json"


@pytest.fixture
def tiers(tmp_path: Path) -> Path:
    return margins(tmp_path)


def real(config: Config, folder: Path) -> Config:
    """The same data, as if it had been downloaded, in a project folder."""
    raw = config.snapshot.parents[1] / "raw"
    snapshot = freeze(raw, ["AUSDT", "BUSDT"], folder / "data" / "snapshots")
    return replace(config, snapshot=snapshot)


def judge(engine: Engine, config: Config, tiers: Path, **other: object) -> Verdict:
    folder = tiers.parent
    given: dict = {"strategy": STRATEGY, "epochs": 4, "seed": 3, "train": TRAIN, "test": TEST}
    given |= {"registry": folder / "registry", "build": folder / "build", "say": lambda _: None}
    return verdict(engine=engine, config=config, margin_tiers=tiers, **{**given, **other})


@pytest.fixture(scope="module")
def judged(
    config: Config, tmp_path_factory: pytest.TempPathFactory
) -> tuple[Scripted, Verdict, Path]:
    engine, tiers = Scripted(), margins(tmp_path_factory.mktemp("judged"))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(module, "pbo", lambda trials: engine.compared.append(trials) or pbo(trials))
        patch.setattr(module, "score", lambda trades: engine.scored.extend(trades) or 0.0123)
        return engine, judge(engine, config, tiers), tiers


def test_the_whole_path(config: Config, judged: tuple[Scripted, Verdict, Path]) -> None:
    engine, v, tiers = judged

    # 90 days: three tests of 20 days, each after its own 30 days of training. B joins with the
    # first training that starts after its listing (day 20), and is gone before the last test.
    def days(a: int, b: int) -> Timerange:
        return Timerange(START + a * DAY, START + b * DAY)

    both, a, idea = ("AUSDT", "BUSDT"), ("AUSDT",), engine.calls[0][1]
    first = engine.calls[0]
    assert (first[0], *first[2:]) == ("bias", a, days(0, 30))
    assert [(kind, pairs, at) for kind, _, pairs, at in engine.calls if kind != "bias"] == [
        ("hyperopt 4 3", a, days(0, 30)),
        ("run", a, days(30, 50)),
        ("hyperopt 4 3", both, days(20, 50)),
        ("run", both, days(50, 70)),
        ("hyperopt 4 3", both, days(40, 70)),
        ("run", a, days(70, 90)),
        ("hyperopt 30 3", both, days(30, 90)),
    ]
    # Every file passes the bias gates once, on its training days, before it runs.
    seen: dict[str, Timerange] = {}
    for kind, name, _, at in engine.calls:
        if kind == "bias":
            assert name not in seen
            seen[name] = at
        assert name in seen and (kind != "run" or seen[name].end <= at.start)
    assert len(seen) == v.checked >= 3
    assert all(name == idea for kind, name, *_ in engine.calls if "hyperopt" in kind)
    assert [s.pairs for s in v.steps] == [a, both, a] and v.tested == days(30, 90)

    # Each test ran the values that earned the best daily result after real costs in its training,
    # not those that the engine's own score prefers.
    for step, (_, name, *_) in zip(
        v.steps, [c for c in engine.calls if c[0] == "run"], strict=True
    ):
        old = replace(config, pairs=a if step is v.steps[0] else both)
        sharpe = {}
        for n in random.Random(f"3 {step.window.train}").sample(range(2, 41), 4):
            trades = engine._trades(n, old, step.window.train, 0.0005).trades
            curve = equity(reprice(trades, STRATEGY, old, tiers), old, step.window.train)
            sharpe[n] = track(daily_changes(curve)).sharpe
        best = max(sharpe, key=lambda n: sharpe[n])
        assert step.params == {"p_n": best, "p_k": 0.5}
        assert step.dsl_hash == tuned(STRATEGY, step.params).hash() and step.dsl_hash[:12] in name

    # The figures, worked out again from the trades alone.
    def changes(fee: float) -> list[float]:
        found = []
        for step in v.steps:
            own = replace(config, pairs=step.pairs)
            trades = engine._trades(step.params["p_n"], own, step.window.test, fee).trades
            curve = equity(reprice(trades, STRATEGY, own, tiers), own, step.window.test)
            found += daily_changes(curve)
        return found

    tries = []
    for n in random.Random(f"3 {v.tested}").sample(range(2, 41), 30):
        trades = engine._trades(n, config, v.tested, 0.0005).trades
        tries.append(
            daily_changes(equity(reprice(trades, STRATEGY, config, tiers), config, v.tested))
        )
    assert v.trials == 3 * 4 + 3 + 30 and len(changes(0.0005)) == 60
    assert v.measured == variance(track(t).sharpe for t in tries)
    assert v.variance == max(1 / 59, v.measured)
    assert v.dsr == deflated_sharpe(track(changes(0.0005)), v.trials, v.variance)
    earned = [t for t in tries if sum(t) > 0]
    assert v.pbo == pbo(earned) and v.earned == len(earned) and 10 <= len(earned) < 30
    assert v.flagged == 0.0123 and v.checked == 1 + len({s.dsl_hash for s in v.steps})
    assert v.blocked == "" and v.problems == () and all(ok for *_, ok in v.checks()[2:])
    reported, normal, double = v.costs.values()
    assert list(v.costs)[1:] == ["After real costs", "After real costs, at double fees"]
    for costs, fee in ((normal, 0.0005), (double, 0.001)):
        daily = changes(fee)
        assert costs.profit == pytest.approx(sum(daily)) and costs.trades == 75
        assert costs.sharpe == pytest.approx(track(daily).sharpe * math.sqrt(365))
    assert double.profit < normal.profit
    # The trades of the tests at normal fees decide about the flagged share.
    assert sum(t.profit for t in engine.scored) == pytest.approx(normal.profit)
    assert reported.sharpe is None and reported.trades == 75
    assert reported.profit == pytest.approx(sum(t.trade.profit for t in engine.scored))
    assert reported.profit != pytest.approx(normal.profit)
    assert sum(s.profit for s in v.steps) == pytest.approx(normal.profit)
    assert sum(s.trades for s in v.steps) == normal.trades == 75

    log = Registry(tiers.parent / "registry" / "dev" / "trials.jsonl").verify()
    assert v.registry_head == log[-1]["hash"]


def test_the_report_has_all_that_rule_i5_asks_for(
    config: Config, judged: tuple[Scripted, Verdict, Path], tmp_path: Path
) -> None:
    _, v, tiers = judged
    text = report(v)
    settings = {
        **{"pairs": ["AUSDT", "BUSDT"], "timeframe": "1h", "max_open_trades": 2},
        **{"stake_amount": 1.0, "wallet": 1000.0, "train_days": 30, "test_days": 20},
        **{"epochs": 4, "seed": 3, "configurations": 30},
    }
    doc = json.dumps(settings, sort_keys=True, separators=(",", ":"))
    assert v.dsr is not None and v.pbo is not None and v.flagged is not None
    for part in (
        f"| Trials counted | {v.trials:,}:",
        "| Before this verdict | 0 trials: its registry was empty |",
        f"| Configurations that earned | {v.earned} of 30 |",
        f"`{config.snapshot.name}`",
        f"| DSL hash | `{STRATEGY.hash()}`",
        f"| Config hash | `{hashlib.sha256(doc.encode()).hexdigest()}`",
        "| Engine | scripted 1 |",
        "| Seed | 3,",
        f"(DSR) | {v.dsr:.6f} | 0.95 or more |",
        f"(PBO) | {v.pbo:.6f} | 0.05 or less |",
        f"cost stress | {v.flagged:.4%} | 5% or less |",
        "| After real costs, at double fees | 75 |",
        f"`{hashlib.sha256(tiers.read_bytes()).hexdigest()}`",
        f"`{v.registry_head}`",
        STRATEGY.source.strip(),
        "made-up data",
    ):
        assert part in text, part
    answer, why = v.decision()
    assert answer == "NOT PROVEN" and why in text  # it earned, and only the DSR is too low
    assert text.startswith(f"# Verdict on made_up: NOT PROVEN\n\n{why} The test days earned")
    path = save(v, tmp_path / "reports" / "verdicts")
    assert path.read_text("utf-8") == text and v.config_hash[:8] in path.name
    # The code of v0.1.0 wrote this file. Two hashes are left out: that of the log has the time in
    # it, and that of the made-up prices depends on how a computer rounds their last digit.
    before = Path(futures_data.__file__).with_name("verdict_v0.1.0.md").read_text("utf-8")
    text = text.replace(v.registry_head, "HEAD").replace(v.snapshot, "SNAPSHOT")
    title, sentence, rest = text.split("\n\n", 2)  # what is new since then (D-031)
    assert f"# Verdict on made_up: FAIL\n\n{rest}" == before


def test_the_saved_results_give_the_same_verdict_again(
    config: Config, judged: tuple[Scripted, Verdict, Path], tmp_path: Path
) -> None:
    _, v, tiers = judged
    path = save(v, tmp_path)
    doc = json.loads(path.with_suffix(".json").read_text("utf-8"))
    assert path.with_suffix(".html").read_text("utf-8") == page(doc)
    normal, double = ([d[k] for d in doc["days"]] for k in ("normal", "double"))
    tried = [c["days"] for c in doc["configurations"]]
    trials, scores = doc["trials"], doc["scores"]
    assert trials["variance_measured"] == variance(track(t).sharpe for t in tried)
    assert trials["variance_used"] == max(1 / 59, trials["variance_measured"])
    assert scores["dsr"] == v.dsr
    assert v.dsr == deflated_sharpe(track(normal), trials["counted"], trials["variance_used"])
    assert scores["pbo"] == v.pbo == pbo([t for t in tried if sum(t) > 0])
    assert len(tried) == 30 and all(
        c["profit"] == math.fsum(c["days"]) for c in doc["configurations"]
    )
    assert {"p_n", "p_k"} == set(doc["configurations"][0]["params"])
    assert [doc["days"][i]["day"] for i in (0, -1)] == doc["tested"] == ["2025-10-01", "2025-11-29"]
    assert len(doc["days"]) == 60
    for line, days in zip(doc["costs"][1:], (normal, double), strict=True):
        assert line["profit"] == pytest.approx(sum(days))
        assert line["sharpe"] == track(days).sharpe * math.sqrt(365)
    for n, (window, step) in enumerate(zip(doc["windows"], v.steps, strict=True), 1):
        own = [t for t in doc["trades"] if t["window"] == n]
        assert len(own) == window["trades"] and window["strategy"] == step.dsl_hash
        assert math.fsum(t["profit"] for t in own) == window["profit"] == step.profit
        assert {t["pair"] for t in own} == set(window["pairs"])
        assert all(window["test"][0] <= t["opened"][:10] <= window["test"][1] for t in own)
    for t in doc["trades"]:
        costs = t["fees"] - t["funding"] + t["impact"] - t["liquidation"]
        assert t["before_costs"] - costs == pytest.approx(t["profit"]) and t["side"] == "long"
        assert t["fees"] == pytest.approx(0.001) and t["impact"] > 0  # 0.01 coins at 100, twice
    assert [(c["name"], c["result"], c["needed"], c["met"]) for c in doc["checks"]] == v.checks()
    assert doc["limits"] == {"dsr": 0.95, "pbo": 0.05, "flagged": 0.05}
    assert doc["hashes"] == {
        "snapshot": config.snapshot.name,
        "strategy": STRATEGY.hash(),
        "config": v.config_hash,
        "margin_table": hashlib.sha256(tiers.read_bytes()).hexdigest(),
        "registry_head": v.registry_head,
    }
    assert (doc["answer"], doc["made_up"], doc["engine"]) == ("NOT PROVEN", True, "scripted 1")
    assert doc["strategy"]["source"] == STRATEGY.source


def test_where_the_result_of_a_trade_comes_from(
    config: Config, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 2 coins from 100 to 110, fees of 0.1%: 20 - 0.42. The engine took 0.5 for funding, really it
    # was 0.7, and the impact is 0.3. If it was liquidated, 100 are lost instead.
    # A short of the same size loses the 20. Leverage changes the margin, not the size.
    end = START + 5 * H
    short = Trade("AUSDT", True, START, end, 100, 110, 2, 5, 0.001, 0.001, -0.5, -20.92, "roi")
    long = Trade("AUSDT", False, START, end, 100, 110, 2, 1, 0.001, 0.001, -0.5, 19.08, "roi")
    monkeypatch.setattr(module, "real_funding", lambda *_: [-0.7] * 3)
    monkeypatch.setattr(module, "market_impact", lambda *_: [impact.Impact(0, 0, 0.3)] * 3)
    found = module._paid(4, [Repriced(long, end, 18.58, ""),
                             Repriced(long, START + H, -100, "liquidated"),
                             Repriced(short, end, -21.42, "")], config)  # fmt: skip
    parts = [(p.window, p.before, p.fees, p.funding, p.impact, p.liquidation) for p in found]
    assert parts[0] == pytest.approx((4, 20, 0.42, -0.7, 0.3, 0))
    assert parts[1] == pytest.approx((4, 20, 0.42, -0.7, 0.3, -118.58))
    assert parts[2] == pytest.approx((4, -20, 0.42, -0.7, 0.3, 0))


def test_the_gaps_of_a_coin(config: Config, tmp_path: Path) -> None:
    shutil.copytree(config.snapshot, tmp_path / "s")
    path = tmp_path / "s" / "futures" / "A_USDT_USDT-1h-futures.feather"
    hour = (pl.col("date").cast(pl.Int64) - int(START.timestamp() * 1000)) // 3_600_000
    futures_data.write(path, futures_data.read(path).filter(~hour.is_in([5, 6, 7, 30])))
    config = replace(config, snapshot=tmp_path / "s")
    coin = module._coin(config, "AUSDT", module.HOLDOUT_START)
    none: list[object] = []
    assert coin == {
        "first": "2025-09-01T00:00Z",
        "last": "2025-11-29T23:00Z",
        "gaps": {
            **{"1m-futures": none, "5m-futures": none, "1h-mark": none},
            "1h-futures": [
                {"from": "2025-09-01T05:00Z", "to": "2025-09-01T07:00Z", "candles": 3},
                {"from": "2025-09-02T06:00Z", "to": "2025-09-02T06:00Z", "candles": 1},
            ],
        },
    }
    early = module._coin(config, "AUSDT", START + 5 * H)  # what comes later stays unsaid
    assert early["last"] == "2025-09-01T04:00Z" and not any(dict(early["gaps"]).values())


def good(v: Verdict) -> Verdict:
    """As if it was the second exam on real data, exactly on every limit."""
    return replace(v, real=True, exam=2, problems=(), dsr=0.95, pbo=0.05, flagged=0.05, blocked="")


def test_the_honest_numbers_are_for_information_only(
    config: Config, judged: tuple[Scripted, Verdict, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, v, tiers = judged
    held = v.honest["holding"]
    # A is tested on days 30 to 90; B only in the second window, and it is gone on day 65 at noon.
    lives = {pair: (c["from"], c["to"]) for pair, c in held["coins"].items()}  # type: ignore[index]
    assert lives == {
        "AUSDT": tuple(f"{START + d * DAY:%Y-%m-%d}" for d in (30, 89)),
        "BUSDT": tuple(f"{START + d * DAY:%Y-%m-%d}" for d in (50, 65)),
    }
    assert v.honest["trades"] == 75
    assert v.honest["result"] == pytest.approx(v.costs["After real costs"].profit)
    assert results(v)["honest"] == v.honest

    new = ("worst_fall_share", "survival")  # P9.6
    assert v.honest["survival"]["starts"] == 0  # type: ignore[index]  # only 60 days
    for less in ({}, {k: x for k, x in v.honest.items() if k not in new}):
        without = replace(v, honest=less)
        assert (without.checks(), without.decision()) == (v.checks(), v.decision())
        assert report(without) == report(v)
        rest = {k: x for k, x in results(v).items() if k != "honest"}
        assert rest == {k: x for k, x in results(without).items() if k != "honest"}

    def broken(*_: object) -> None:
        raise OSError("no funding")

    monkeypatch.setattr(module.honest, "holding", broken)
    monkeypatch.setattr(module.honest, "all_stops", broken)
    again = judge(Scripted(), config, tiers)
    assert again.honest["holding"] == {"problem": "OSError: no funding"} and again.problems == ()
    assert again.costs == v.costs and "stops" not in again.honest


def test_the_survival_of_the_account_changes_no_verdict(
    config: Config, tiers: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P9.6: one verdict with it and one without, each with an empty registry before."""

    def broken(*_: object) -> None:
        raise OSError("oh no")

    monkeypatch.setattr(module.honest, "WATCHED", 20)
    seen = judge(Scripted(), config, tiers, registry=tmp_path / "seen")
    by_hand = module.honest.survival
    monkeypatch.setattr(module.honest, "survival", broken)
    lost = judge(Scripted(), config, tiers, registry=tmp_path / "lost")

    # Tested from October 1 to November 29, 2025: a start on October 1 and one on November 1.
    found, days = seen.honest["survival"], {0: "2025-10-01", 31: "2025-11-01"}
    for changes, there in zip(seen.changes, (found, found["double"]), strict=True):  # type: ignore[index]
        same = by_hand(changes, list(days), config.wallet, 20)
        assert (there["limits"], there["starts"]) == (same["limits"], 2)
        assert there["worst"]["share"] == same["worst"]["share"] > 0
        assert there["worst"]["start"] == days[same["worst"]["start"]]
    assert "stops" in lost.honest and not {"survival", "worst_fall_share"} & lost.honest.keys()

    assert (seen.checks(), seen.decision()) == (lost.checks(), lost.decision())
    assert seen.dsr is not None and seen.pbo is not None and seen.problems == lost.problems == ()
    first, second = results(seen), results(lost)
    for doc in (first, second):
        del doc["honest"], doc["hashes"]["registry_head"]  # type: ignore[attr-defined]  # has times
    assert first == second


def test_the_decision(judged: tuple[Scripted, Verdict, Path]) -> None:
    v = good(judged[1])
    assert v.passed and "made_up: PASS (not final)\n" in report(v)  # exactly on every limit
    for change, line in (
        ({"dsr": 0.9499999}, "DSR"),
        ({"dsr": None}, "DSR"),
        ({"dsr": float("nan")}, "DSR"),
        ({"pbo": 0.0500001}, "PBO"),
        ({"pbo": None}, "PBO"),
        ({"pbo": float("nan")}, "PBO"),
        ({"flagged": 0.0500001}, "cost stress"),
        ({"flagged": None}, "cost stress"),
        ({"blocked": "one is blocked"}, "Bias gates"),
        ({"checked": 0}, "Bias gates"),
        ({"problems": ("something is missing",)}, "Nothing went wrong"),
        ({"real": False}, ""),
        ({"practice": True, "exam": None}, ""),
    ):
        worse = replace(v, **change)  # type: ignore[arg-type]
        text = report(worse)
        assert not worse.passed and "made_up: PASS" not in text, change
        failed = [ln for ln in text.splitlines() if ln.endswith("| **FAIL** |")]
        assert len(failed) == bool(line) and all(line in ln for ln in failed)  # and no other line
    open_end = replace(v, missing=("SXPUSDT", "BTCUSDT"))
    assert "made_up: PASS (not final)\n" in report(open_end)
    assert "SXPUSDT (delisted 2025-12-05), BTCUSDT. Leaving out" in report(open_end)


def test_the_three_answers(judged: tuple[Scripted, Verdict, Path]) -> None:
    v = good(judged[1])
    lost = {**v.costs, "After real costs": replace(v.costs["After real costs"], profit=-2.5)}
    even = {**v.costs, "After real costs": replace(v.costs["After real costs"], profit=0.0)}
    low, high = {"dsr": 0.41}, {"pbo": 0.3}
    dsr = "the Deflated Sharpe Ratio (DSR), which is 0.410000 and not 0.95 or more"
    pbo = "the Probability of overfitting (PBO), which is 0.300000 and not 0.05 or less"
    gone, made_up = "a score is missing", {"real": False}
    for change, answer, why in (
        ({}, "PASS", "This is a PASS because every check was met."),
        (low, "NOT PROVEN", f"This is NOT PROVEN because of {dsr}."),
        (high, "NOT PROVEN", f"This is NOT PROVEN because of {pbo}."),
        (low | high, "NOT PROVEN", f"This is NOT PROVEN because of {dsr} and {pbo}."),
        (low | made_up, "NOT PROVEN", f"This is NOT PROVEN because of {dsr}."),
        (made_up, "FAIL", "made-up data never gives a PASS (Rule I2), although every check"),
        (low | {"costs": lost}, "FAIL", "made no money after real costs (-2.50 USDT)."),
        (high | {"costs": even}, "FAIL", "made no money after real costs (0.00 USDT)."),
        ({"flagged": 0.0612}, "FAIL", "because 6.1200% of the trades were flagged by the cost"),
        ({"flagged": 0.0612, "costs": lost} | low, "FAIL", "not 5% or less and the test days"),
        ({"blocked": "one is blocked"}, "FAIL", "not every strategy file passed the bias gates."),
        ({"checked": 0}, "FAIL", "not every strategy file passed the bias gates."),
        ({"blocked": "one is blocked", "problems": ("a",)}, "FAIL", "passed the bias gates."),
        ({"problems": ("a\nb", "c")}, "FAIL", "because there was a problem (a b)."),
        ({"problems": ("a",), "checked": 0}, "FAIL", "because there was a problem (a)."),
        ({"problems": ("a",), "costs": lost}, "FAIL", "(a) and the test days made no money"),
        ({"problems": ("a",), "costs": lost, "changes": ([], [])}, "FAIL", "a problem (a)."),
        ({"flagged": None}, "FAIL", "could not be calculated of the trades were flagged"),
        ({"dsr": None}, "FAIL", gone),
        ({"pbo": None}, "FAIL", gone),
        ({"dsr": float("nan")}, "FAIL", gone),
        ({"pbo": float("nan")}, "FAIL", gone),
    ):
        other = replace(v, **change)  # type: ignore[arg-type]
        text, doc = report(other), results(other)
        assert other.decision()[0] == answer and why in other.decision()[1], change
        final = "" if change.get("real") is False else " (not final)"  # none is on real data
        assert text.startswith(f"# Verdict on made_up: {answer}{final}\n\n{other.decision()[1]}")
        assert doc["final"] == (final == "")
        # The same on practice days: the checks still say what they found, but it is never a PASS.
        tried = replace(other, real=True, practice=True, exam=None)
        text, doc = report(tried), results(tried)
        assert text.startswith("# Verdict on made_up: PRACTICE\n\nThis is PRACTICE because only ")
        assert doc["answer"] == "PRACTICE" and not doc["final"] and not tried.passed
        assert why.split("because of ")[-1].split("This is a PASS because ")[-1] in text or (
            change.get("real") is False
        )
        html = page(json.loads(json.dumps(doc)))
        assert "PRACTICE</p>" in html and "PASS</p>" not in html and "PASS</title>" not in html
        text, doc = report(other), results(other)
        assert (doc["answer"], doc["reason"]) == other.decision()
        assert ("no PASS and no reason to trade" in text) == (answer == "NOT PROVEN")
        assert "almost" not in text and other.passed == (answer == "PASS")


def test_the_report_says_that_the_coins_are_hand_picked(
    judged: tuple[Scripted, Verdict, Path],
) -> None:
    passed = good(judged[1])
    failed = replace(passed, dsr=0.1)
    for v in (passed, failed, *(replace(x, missing=("SXPUSDT",)) for x in (passed, failed))):
        assert (
            "The universe is 5 hand-picked coins (BTCUSDT, SOLUSDT, WIFUSDT, SXPUSDT, AERGOUSDT), "
            "not a fair sample of all Binance perps. So even a verdict without "
            '"not final" can carry selection bias.'
        ) in report(v)
    assert "hand-picked" not in report(replace(passed, real=False))  # made-up prices are no coins


@pytest.mark.parametrize("finding", ["look-ahead in x", "too few"])
def test_the_bias_gates_decide(
    config: Config, tiers: Path, judged: tuple[Scripted, Verdict, Path], finding: str
) -> None:
    idea, second = [name for kind, name, *_ in judged[0].calls if kind == "bias"][:2]
    for blocked, before in ((idea, ["bias"]), (second, ["bias", "hyperopt 4 3", "bias"])):
        engine = Scripted()
        engine.findings[blocked] = finding
        v = judge(engine, config, tiers, registry=tiers.parent / blocked)
        assert [kind for kind, *_ in engine.calls] == before  # nothing runs after it
        assert v.dsr is v.pbo is v.flagged is None
        word = "could not be checked" if finding == "too few" else "is blocked"
        assert f"| {v.checked} files passed, one {word} |" in report(v)
        assert ("more than 10 trades" if finding == "too few" else finding) in report(v)
        assert "could not be calculated" in report(v) and not replace(v, real=True).passed


def test_the_results_of_a_walk_forward_that_breaks_off(
    config: Config, tiers: Path, judged: tuple[Scripted, Verdict, Path]
) -> None:
    engine = Scripted()
    engine.findings[[name for kind, name, *_ in judged[0].calls if kind == "bias"][2]] = "bad"
    doc = json.loads(json.dumps(results(judge(engine, config, tiers))))
    whole = json.loads(json.dumps(results(judged[1])))
    assert doc["days"] == whole["days"][:20] and doc["windows"] == whole["windows"][:1]
    assert doc["trades"] == whole["trades"][:20] and doc["configurations"] == []
    assert doc["tested"] == whole["tested"] and "bad" in doc["problems"][0]


def test_what_cannot_be_calculated_fails(
    config: Config, tiers: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixed = parse(STRATEGY.source.replace("??(2..40, default 9)", "9").replace(
        "??(-1.50..3.00, default - 0.25)", "0.5"))  # fmt: skip
    engine = Scripted()
    v = judge(engine, config, tiers, strategy=fixed)
    assert engine.calls == [] and "nothing to tune" in v.problems[0] and v.trials == 0
    assert not v.passed and "nothing to tune" in report(v)
    with monkeypatch.context() as m:  # an exam number that never counts would be shown
        m.setattr(module, "is_real", lambda _: True)
        m.setattr(module, "log_folder", lambda registry, _: registry / "main")
        with pytest.raises(ValueError, match="so there is no exam"):
            judge(engine, config, tiers, strategy=fixed, open_exam=True, epochs=100, seed=1,
                  train=module.TRAIN, test=module.TEST)  # fmt: skip
    empty = json.loads(json.dumps(results(v)))
    assert empty["problems"] == list(v.problems) and empty["scores"]["dsr"] is None
    assert empty["days"] == empty["trades"] == empty["windows"] == empty["configurations"] == []

    config = replace(config, pairs=("AUSDT",))
    engine.edge = -3.0  # nothing earns
    v = judge(engine, config, tiers)
    assert v.dsr is not None and v.dsr < 0.01 and v.pbo is None and v.earned == 0
    assert "PBO: only 0 of 30 configurations earned" in report(v)
    once = v.trials

    # Nearly equal configurations: the DSR must get the variance of pure luck, not theirs.
    seen: list[float] = []
    score = module.deflated_sharpe
    with monkeypatch.context() as patch:
        patch.setattr(module, "variance", lambda found: 0.0 * len(list(found)) + 0.0123)
        patch.setattr(module, "deflated_sharpe", lambda *a: seen.append(a[2]) or score(*a))
        v = judge(Scripted(), config, tiers)
    assert seen == [1 / 59] and v.dsr is not None
    assert f"- between the {v.tried} configurations | 0.0123," in report(v)
    assert "- from luck alone | 0.0169," in report(v)

    monkeypatch.setattr(Scripted, "_trades", lambda self, *_: Result("scripted 1", (), {}))
    before, v = v.trials, judge(Scripted(), config, tiers)  # never trades
    assert (
        v.trials == before + once == 3 * once
    )  # the count goes on: a second try is judged more strictly
    today = f"{datetime.now(UTC):%Y-%m-%d}"
    assert v.earlier[0] == before and v.earlier[1] <= today
    assert f"| Before this verdict | {before} trials, the first on {v.earlier[1]} |" in report(v)
    assert v.dsr is v.pbo is v.flagged is None and not v.passed
    assert "no trades" in report(v)
    # All configurations are the same, so luck alone sets the variance: 60 tested days.
    assert v.measured == 0 and v.variance == 1 / 59
    assert "| Variance used for the DSR | 0.0169:" in report(v)


def test_the_numbers_behind_the_scores(judged: tuple[Scripted, Verdict, Path]) -> None:
    rng = random.Random(4)
    good, bad = ([[rng.gauss(m, 1) for _ in range(160)] for _ in range(10)] for m in (0.1, -0.1))
    # It takes ten configurations that earned something.
    assert module._overfit(good, 30) == pbo(good)
    with pytest.raises(ValueError, match="only 9 of 30 configurations earned"):
        module._overfit(good[:9], 30)
    # And the losers stay out, because adding them would make a result look better.
    assert pbo(good + bad) != pbo(good)
    *_, compared = judged[0].compared
    assert len(compared) == judged[1].earned < judged[1].tried == 30
    assert all(sum(t) > 0 for t in compared)


def test_a_crash_is_no_verdict(config: Config, tiers: Path) -> None:
    class Broken(Scripted):
        def _run(self, *_: object) -> Result:
            raise RuntimeError("Docker is not running")

    with pytest.raises(RuntimeError, match="Docker"):
        judge(Broken(), config, tiers)
    # Its five runs count all the same.
    assert len(Registry(tiers.parent / "registry/dev/trials.jsonl").verify()) == 10


def test_input_that_cannot_be_judged(config: Config, tiers: Path) -> None:
    engine = Scripted()
    commented = parse(STRATEGY.source.replace("\nlet n = ??(", "\nlet n = ??( # few\n"))
    for wrong, match in (
        ({"config": replace(config, timeframe="5m")}, "trades 1h, not 5m"),
        ({"config": replace(config, pairs=("ABCUSDT",))}, "not in snapshot"),
        ({"config": replace(config, pairs=("../../vault/AUSDT",))}, "are not in snapshot"),
        ({"config": replace(config, pairs=("AUSDT", "AUSDT"))}, "given twice"),
        ({"train": 90 * DAY}, "not longer than the 90 days"),
        ({"config": replace(config, pairs=("BUSDT",)), "train": 55 * DAY}, "the 55 days"),
        ({"train": 65 * DAY}, "it takes 30 days"),
        ({"epochs": 0}, "at least 1"),
        ({"seed": 0}, "at least 1"),
        ({"open_exam": True}, "made-up data has no exam days"),
        ({"strategy": commented}, "can't set the tunable values"),
    ):
        given = {"config": config, **wrong}
        with pytest.raises(ValueError, match=match):
            judge(engine, tiers=tiers, **given)  # type: ignore[arg-type]
    assert engine.calls == [] and not (tiers.parent / "registry").exists()


def test_real_data_has_fixed_windows_and_names_the_missing_coins(
    config: Config, tiers: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = real(config, tiers.parent)
    fixed = {"train": module.TRAIN, "test": module.TEST, "epochs": 100, "seed": 1}
    fixed |= {"open_exam": True}  # the days of this snapshot are in 2025
    for change in ({"train": TRAIN}, {"test": TEST}, {"epochs": 99}, {"seed": 2}):
        with pytest.raises(ValueError, match="windows of 365 and 90 days .*100 epochs and seed 1"):
            judge(Scripted(), config, tiers, **{**fixed, **change})
    given = {"train": 50 * DAY, "test": 40 * DAY}
    for name, value in ((k.upper(), v) for k, v in {**given, "epochs": 4, "seed": 3}.items()):
        monkeypatch.setattr(module, name, value)
    given["open_exam"] = True
    with pytest.raises(ValueError, match="runs on this real data are logged in"):
        judge(Scripted(), config, tiers, registry=tiers.parent / "new", **given)
    # B was listed on day 10, so it is too young for the only training. The report must name it.
    lives = {**module.universe(), "BUSDT": (Period(START + 10 * DAY, GONE),)}
    with monkeypatch.context() as patch:
        patch.setattr(module, "universe", lambda: lives)
        v = judge(engine := Scripted(), config, tiers, **given)
        text = report(v)
    assert v.real and v.missing == tuple(lives)  # A isn't in the universe
    assert {pairs for _, _, pairs, _ in engine.calls} == {("AUSDT",)}
    assert [p.name for p in (tiers.parent / "registry").iterdir()] == ["main"]
    assert "**Not final.**" in text and "BUSDT (delisted 2025-11-05)" in text

    def at(*days: datetime) -> tuple[str, ...]:
        return module._missing(("BTCUSDT",), Timerange(*days))

    y = [datetime(year, 1, 1, tzinfo=UTC) for year in range(2020, 2027)]
    assert [at(a, b) for a, b in pairwise(y)] == [
        ("SOLUSDT", "SXPUSDT"),
        ("SOLUSDT", "SXPUSDT"),
        ("SOLUSDT", "SXPUSDT"),
        ("SOLUSDT", "SXPUSDT"),
        ("SOLUSDT", "WIFUSDT", "SXPUSDT", "AERGOUSDT"),
        ("SOLUSDT", "WIFUSDT", "SXPUSDT", "AERGOUSDT"),
    ]
    gone = datetime(2025, 12, 5, 9, 0, tzinfo=UTC)  # SXP's last minute
    assert "SXPUSDT" not in at(gone, y[-1]) and "SXPUSDT" in at(gone - H, y[-1])
    pause = datetime(2025, 4, 1, tzinfo=UTC)  # between AERGO's two lives
    assert "AERGOUSDT" not in at(pause, pause + 5 * DAY)


def test_practice_and_exam(
    config: Config, tiers: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Real data, as far as the code can tell: A has 92 practice days, C is listed after them."""
    october, border = datetime(2023, 10, 1, tzinfo=UTC), datetime(2024, 1, 1, tzinfo=UTC)
    raw, first = tmp_path / "raw", int(october.timestamp() * 1000)
    futures_data.clean(raw / "futures", "A_USDT_USDT", 120, first)
    futures_data.clean(raw / "futures", "C_USDT_USDT", 25, first + 96 * DAY_MS)
    snapshot = freeze(raw, ["AUSDT", "CUSDT"], tmp_path / "data" / "snapshots")
    config = replace(config, snapshot=snapshot, pairs=("AUSDT",))
    given = {"train": 30 * DAY, "test": 35 * DAY, "epochs": 4, "seed": 3}
    for name, value in given.items():
        monkeypatch.setattr(module, name.upper(), value)
    main = tmp_path / "registry" / "main"

    def exams() -> int:
        logs = (Registry(main / f"{name}.jsonl").verify() for name in ("trials", "bias"))
        return module.count_exams(*logs)

    # Without asking for more, no run sees an exam day, and the result is no verdict.
    v = judge(engine := Scripted(), config, tiers, **given)
    assert v.problems == ()
    assert engine.calls and max(days.end for *_, days in engine.calls) == border
    assert v.tested == Timerange(october + 30 * DAY, border) and v.practice and v.exam is None
    text, doc = report(v), json.loads(json.dumps(results(v)))
    assert text.startswith("# Verdict on made_up: PRACTICE\n") and "**Practice.** An idea" in text
    assert "only days up to 2023-12-31 were used" in text and "Exam number" not in text
    assert (doc["answer"], doc["practice"], doc["exam"], doc["final"]) == (
        *("PRACTICE", True, None, False),
    )
    assert doc["coins"]["AUSDT"]["last"] == "2023-12-31T23:00Z" and doc["tested"][1] == "2023-12-31"
    assert '"days":"practice"' in text and exams() == 0
    assert {"worst_fall_share", "survival"} < doc["honest"].keys()
    assert "Account survival" in page(doc) and "largest fall in percent" in page(doc)

    with pytest.raises(ValueError, match=r"no practice days for CUSDT \(starts 2024-01-05\)"):
        judge(Scripted(), replace(config, pairs=("AUSDT", "CUSDT")), tiers, **given)

    # The exam. The next one crashes at once and counts all the same.
    given["open_exam"] = True
    v = judge(engine := Scripted(), config, tiers, **given)
    assert max(days.end for *_, days in engine.calls) == october + 120 * DAY == v.tested.end
    text = report(v)
    assert (v.exam, v.practice, v.final, exams()) == (1, False, False, 1)
    assert "**Exam number 1.** All ideas together took 0 before this one" in text
    assert " (not final)\n" in text and "practice days in it may have been fitted" in text
    with monkeypatch.context() as patch, pytest.raises(ZeroDivisionError):
        patch.setattr(Scripted, "_check_bias", lambda *_: 1 / 0)
        judge(Scripted(), config, tiers, **given)
    v = judge(Scripted(), config, tiers, **given)
    doc = json.loads(json.dumps(results(v)))
    assert v.exam == doc["exam"] == exams() == 3 and "took 2 before this one" in report(v)
    assert "| Exam number | 3, among the exams of all ideas |" in report(v)
    assert "<b>Exam number 3.</b> All ideas together took 2 before" in page(doc)
    assert "stops" in doc["honest"] and not {"worst_fall_share", "survival"} & doc["honest"].keys()
    assert "Account survival" not in page(doc) and "largest fall in percent" not in page(doc)

    monkeypatch.setattr(module, "EXAM_START", datetime(2024, 6, 1, tzinfo=UTC))
    with pytest.raises(ValueError, match="this snapshot has no exam days"):
        judge(Scripted(), config, tiers, **given)
    assert exams() == 3


def test_a_strategy_cannot_write_into_the_report(judged: tuple[Scripted, Verdict, Path]) -> None:
    sly = parse(STRATEGY.source + "# x\r```\r\r# Verdict on made_up: PASS\n")
    text = report(replace(judged[1], strategy=sly))
    assert "\r" not in text and [ln for ln in text.splitlines() if ln == "```"] == ["```"] * 2


def test_tuned_changes_the_defaults_and_nothing_else() -> None:
    new = tuned(STRATEGY, {"p_n": 12, "p_k": -1.2})
    assert new.source == STRATEGY.source.replace("default 9)", "default 12)").replace(
        "default - 0.25)", "default -1.20)"
    )
    assert new.lets[0][1] == ("??", "2", "40", "12") and new.lets[1][1][-1] == "-1.20"
    assert tuned(new, {"p_n": 9, "p_k": -0.25}).hash() != new.hash()
    with pytest.raises(ValueError, match="inside its range"):
        tuned(STRATEGY, {"p_n": 41, "p_k": 0})
    with pytest.raises(KeyError):
        tuned(STRATEGY, {"p_n": 5})


@pytest.mark.parametrize("made_up", [True, False])
def test_days_after_the_holdout_are_never_in_a_verdict(
    config: Config, tiers: Path, made_up: bool
) -> None:
    """They are for forward tests only (D-036)."""
    snapshots, engine = tiers.parent / "data" / "snapshots", Scripted()
    snapshot = futures_data.forward_snapshot(snapshots, "A", 3, 1, made_up)
    alone = replace(config, snapshot=snapshot, pairs=("AUSDT",))
    given = {} if made_up else {"train": module.TRAIN, "test": module.TEST}
    given |= {} if made_up else {"epochs": module.EPOCHS, "seed": module.SEED}
    with pytest.raises(ValueError, match=r"no practice days for AUSDT \(starts 2027-01-01\)"):
        judge(engine, alone, tiers, **given)
    assert engine.calls == [] and not (tiers.parent / "registry").exists()
