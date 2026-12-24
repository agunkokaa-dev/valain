"""P7.4: the decision, and the whole path to it with a made-up engine."""

import hashlib
import json
import math
import random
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
from valain.validation.pbo import pbo
from valain.validation.verdict import Verdict, report, save, verdict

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
        for part in (equity_module, funding, impact):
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
    assert text.startswith("# Verdict on made_up: FAIL\n")
    path = save(v, tmp_path / "reports" / "verdicts")
    assert path.read_text("utf-8") == text and v.config_hash[:8] in path.name


def good(v: Verdict) -> Verdict:
    return replace(v, real=True, problems=(), dsr=0.95, pbo=0.05, flagged=0.05, blocked="")


def test_the_decision(judged: tuple[Scripted, Verdict, Path]) -> None:
    v = good(judged[1])
    assert v.passed and "made_up: PASS\n" in report(v)  # exactly on every limit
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
    ):
        worse = replace(v, **change)  # type: ignore[arg-type]
        text = report(worse)
        assert not worse.passed and "made_up: FAIL\n" in text, change
        failed = [ln for ln in text.splitlines() if ln.endswith("| **FAIL** |")]
        assert len(failed) == bool(line) and all(line in ln for ln in failed)  # and no other line
    open_end = replace(v, missing=("SXPUSDT", "BTCUSDT"))
    assert "made_up: PASS (not final)\n" in report(open_end)
    assert "SXPUSDT (delisted 2025-12-05), BTCUSDT. Leaving out" in report(open_end)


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


def test_what_cannot_be_calculated_fails(
    config: Config, tiers: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixed = parse(STRATEGY.source.replace("??(2..40, default 9)", "9").replace(
        "??(-1.50..3.00, default - 0.25)", "0.5"))  # fmt: skip
    engine = Scripted()
    v = judge(engine, config, tiers, strategy=fixed)
    assert engine.calls == [] and "nothing to tune" in v.problems[0] and v.trials == 0
    assert not v.passed and "nothing to tune" in report(v)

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
    for change in ({"train": TRAIN}, {"test": TEST}, {"epochs": 99}, {"seed": 2}):
        with pytest.raises(ValueError, match="windows of 365 and 90 days .*100 epochs and seed 1"):
            judge(Scripted(), config, tiers, **{**fixed, **change})
    given = {"train": 50 * DAY, "test": 40 * DAY}
    for name, value in ((k.upper(), v) for k, v in {**given, "epochs": 4, "seed": 3}.items()):
        monkeypatch.setattr(module, name, value)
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
