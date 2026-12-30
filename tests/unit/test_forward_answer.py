"""L.9: a locked strategy trades its days once, after the last one, and the locked mark decides
(docs/spec/forward.md §4)."""

import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import exam_rule
import forward_home
import pytest
from fake_engine import FakeEngine
from forward_home import EDGE, MARK, NO_SKILL, SixHours, lock, six_hours

from valain import engine
from valain.costs import equity, funding, impact
from valain.dsl.codegen import generate
from valain.dsl.parser import parse
from valain.engine.base import Engine, Trade
from valain.jobs.files import RUNNING
from valain.registry import forward as locks
from valain.registry import trials
from valain.registry.backup import Backup
from valain.registry.forward import Forward
from valain.registry.trials import Registry
from valain.validation import forward
from valain.validation.forward import decide, luck, main, replay, with_a_stop
from valain.validation.honest import full_stop
from valain.validation.verdict import MAX_FLAGGED, REAL_COSTS

ROOT = Path(__file__).resolve().parents[2]
OTHER = "f" * 64  # the hash of another version of the code


@pytest.fixture(autouse=True, scope="module")
def fast() -> Generator[None]:
    """The costs check the snapshot several times per run. Their own tests cover that."""
    with pytest.MonkeyPatch.context() as patch:
        for part in (equity, funding, impact):
            patch.setattr(part, "verify_snapshot", lambda _: None)
        yield


@pytest.fixture(scope="module")
def year(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return forward_home.make(tmp_path_factory.mktemp("year") / "home")


@pytest.fixture
def home(year: Path, tmp_path: Path) -> Path:
    """A project folder of its own with the same data."""
    shutil.copytree(year, tmp_path / "home", copy_function=os.link)
    return tmp_path / "home"


def make_real(home: Path) -> None:
    """The record no longer says that this data is made up, and both strategies passed the gates."""
    (record,) = (home / "data" / "snapshots").glob("*.json")
    doc = json.loads(record.read_text("utf-8"))
    del doc["made_up"]
    record.unlink()  # it is a link to the file that the other tests share
    record.write_text(json.dumps(doc), "utf-8")
    checks = Registry(home / "registry" / "main" / "bias.jsonl")
    for source in (six_hours(EDGE), six_hours(NO_SKILL), six_hours(EDGE, 90)):
        file = hashlib.sha256(generate(parse(source)).encode("utf-8")).hexdigest()
        trial = {"kind": "bias-check", "strategy": {"name": "x", "sha256": file}, "snapshot": "x"}
        trial |= {"config": {"timeframe": "1h"}, "timerange": []}
        checks.finish(checks.start(trial), "ok", {"findings": []})


Patch = Callable[..., None]


@pytest.fixture
def patch(monkeypatch: pytest.MonkeyPatch) -> Patch:
    return monkeypatch.setattr


def answers(home: Path, number: int = 1) -> list[Any]:
    return locks.tests(home / "registry")[number - 1].answers


def files(home: Path) -> set[Path]:
    return {p for p in home.rglob("*") if p.is_file() and p.suffix != ".lock"}


# The math


def test_the_chance_of_luck_is_that_of_both_studies() -> None:
    rng = exam_rule.random.Random("L.9")
    for case in (*exam_rule.NO_SKILL, *exam_rule.SKILL):
        changes = exam_rule.days(case, rng)[:365]
        assert luck(changes) == exam_rule.luck(changes)
    for none in ([0.0] * 365, [], [1.0] * 29, [5.0] * 365):  # the studies call that 100% luck
        assert luck(none) is None and exam_rule.luck(none) == 1.0


def by_hand(sums: tuple[float, float, float, float], n: int) -> float:
    """The chance of luck from the sums of x, x², x³ and x⁴ over n days."""
    m, a, b, c = (s / n for s in sums)
    v = a - m**2
    skew = (b - 3 * m * a + 2 * m**3) / v**1.5
    kurtosis = (c - 4 * m * b + 6 * m**2 * a - 3 * m**4) / v**2
    sr = m / math.sqrt(v)
    z = sr * math.sqrt(n - 1) / math.sqrt(1 - skew * sr + (kurtosis - 1) / 4 * sr**2)
    return math.erfc(z / math.sqrt(2)) / 2


def test_one_more_stop_turns_a_pass_into_not_proven() -> None:
    """200 wins of 1 USDT with a stop of 50, as in forward-rule.md §1: a year without a loss says
    little about such a strategy, and the added loss gives z = 1.2."""
    changes = [1.0] * 200 + [0.0] * 165
    plain, counted = luck(changes), with_a_stop(changes, 50)
    assert plain == pytest.approx(by_hand((200, 200, 200, 200), 365), abs=1e-12)
    stopped = by_hand((200 - 50, 200 + 50**2, 200 - 50**3, 200 + 50**4), 366)
    assert counted == pytest.approx(stopped) and 0.11 < stopped < 0.12  # 1 - Phi(1.2) = 0.115
    test = {"kind": "real", "made_up": False, "mark": MARK}
    found = {"trades": 200, "profit": 200.0, "flagged": 0.0}
    without = {**test, "mark": {**MARK, "stop": False}}
    assert decide(without, {**found, "luck": plain})[0] == "PASS"
    assert decide(test, {**found, "luck": counted}) == (
        "NOT PROVEN",
        "This is NOT PROVEN because of the chance of luck with one more full stop loss, which is "
        f"{stopped:.4%} and not 2.5% or less.",
    )
    # The worse one counts, also if that is the one without the added loss.
    bad = [-1.0] * 200 + [0.0] * 165
    assert with_a_stop(bad, 0.5) == max(luck(bad) or 0, luck([*bad, -0.5]) or 0)
    assert with_a_stop([], 0) is None and with_a_stop([5.0] * 365, 50) is None


def test_the_size_of_a_full_stop() -> None:
    """10 coins at 100 and a stop of 5%: 50 on the way, 0.50 for the entry, and for the exit at 95
    or 105."""
    t0 = datetime(2027, 2, 1, tzinfo=UTC)
    for short, fee in ((False, 0.475), (True, 0.525)):
        trade = Trade("BTCUSDT", short, t0, t0, 100, 101, 10, 1, 0.0005, 0.0005, 0, 0, "roi")
        assert full_stop(trade, parse(six_hours(EDGE))) == pytest.approx(50 + 0.5 + fee)


GOOD = {"trades": 45, "profit": 412.3, "luck": 0.012, "flagged": 0.0222}
NUMBERS = (
    "412.30 USDT after real costs, a chance of luck of 1.2000% with one more full stop loss, "
    "45 trades, and 2.2200% of them flagged by the cost stress"
)
LUCKY = "the chance of luck with one more full stop loss, which is 2.5001% and not 2.5% or less"
FEW = "the number of trades, which is 29 and not 30 or more"
LOSS = "the test days made no money after real costs (-0.01 USDT)"
FRAGILE = "5.0100% of the trades were flagged by the cost stress, not 5% or less"


@pytest.mark.parametrize(
    ("change", "answer", "why"),
    [
        ({}, "PASS", f"because every check was met: {NUMBERS}."),
        ({"luck": 0.025}, "PASS", "a chance of luck of 2.5000% with"),
        ({"luck": 1e-9}, "PASS", "a chance of luck of less than 0.0001% with"),
        ({"luck": 0.025001}, "NOT PROVEN", f"because of {LUCKY}."),
        ({"trades": 30}, "PASS", "30 trades"),
        ({"trades": 29}, "NOT PROVEN", f"because of {FEW}."),
        ({"trades": 29, "luck": 0.025001}, "NOT PROVEN", f"because of {LUCKY} and {FEW}."),
        ({"flagged": 0.05}, "PASS", "5.0000% of them flagged"),  # as the verdict has it
        ({"flagged": 0.0501}, "FAIL", f"because {FRAGILE}."),
        ({"flagged": 0.0501, "luck": 0.9, "trades": 1}, "FAIL", f"because {FRAGILE}."),
        ({"profit": 0.0}, "FAIL", "no money after real costs (0.00 USDT)."),
        ({"profit": -0.01}, "FAIL", f"because {LOSS}."),
        ({"profit": -0.01, "flagged": 0.0501}, "FAIL", f"because {FRAGILE} and {LOSS}."),
        ({"luck": None}, "FAIL", "full stop loss can't be worked out."),
        (
            {"trades": 0, "profit": 0.0, "luck": None, "flagged": None},
            "FAIL",
            "because there was no trade.",
        ),
    ],
)
def test_every_row_of_the_table(change: dict[str, Any], answer: str, why: str) -> None:
    test = {"kind": "real", "made_up": False, "mark": MARK}
    found = {**GOOD, **change}
    got, reason = decide(test, found)
    assert got == answer and reason.startswith(f"This is {'a ' * (answer != 'NOT PROVEN')}{answer}")
    assert why in reason and reason.endswith(".")
    # A problem: the money isn't known, so it can't be a PASS, and nothing else is said about it.
    assert decide(test, found, "no price\n  at 8") == (
        "FAIL",
        "This is a FAIL because there was a problem (no price at 8).",
    )
    # Made-up data is a FAIL whatever it shows (Rule I2), and the reason keeps what decided.
    got, reason = decide({**test, "made_up": True}, found)
    assert got == "FAIL" and ("made-up data never gives a PASS (Rule I2)" in reason) == (
        answer != "FAIL"
    )
    if answer == "PASS":
        assert "never gives a PASS (Rule I2), although every check was met: " in reason
    elif answer == "NOT PROVEN":
        assert why.removeprefix("because of ") in reason
    # A rehearsal has no mark, and is never anything else.
    for made_up in (False, True):
        for problem in ("", "no price"):
            practice = {"kind": "rehearsal", "made_up": made_up, "mark": None}
            got, reason = decide(practice, found, problem)
            assert got == "REHEARSAL" and "proves nothing about the strategy" in reason
            assert ("there was a problem (no price)" in reason) == bool(problem)


def test_the_limit_for_flagged_trades_is_that_of_the_verdict() -> None:
    assert MAX_FLAGGED == 0.05  # Rule I7


# The replay


def test_what_it_refuses(home: Path, patch: Patch, capsys: pytest.CaptureFixture[str]) -> None:
    engine = SixHours()

    def refused(number: int, why: str) -> None:
        before = files(home)
        assert main([str(number), "--home", str(home)], engine) == 1
        out = capsys.readouterr().out
        assert out.startswith("ERROR: ") and why in out, out
        assert files(home) == before and engine.calls == []

    refused(1, "there is no forward test 1.")
    lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal", data=False)
    refused(2, "there is no forward test 2.")
    refused(0, "there is no forward test 0.")
    refused(
        1,
        "has no data yet. This command comes first: uv run python -m valain.data_guard.new_days 1",
    )
    log = Forward(home / "registry" / "forward.jsonl")
    log.data(1, next((home / "data" / "snapshots").glob("*.json")).stem)
    patch(trials, "now", lambda: datetime(2027, 3, 2, 23, 59, 59, tzinfo=UTC))
    refused(1, "the last day of forward test 1, 2027-03-02, isn't over (UTC)")
    lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal")
    Forward(log.path).stop(2, "a mistake")
    refused(2, "forward test 2 was stopped")

    # Real data under a lock for made-up data, or the other way round.
    lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal", made_up=False)
    refused(3, "is marked as made-up data in its record, and forward test 3 is a rehearsal")
    make_real(home)
    refused(1, "is not marked as made-up data in its record")

    # The two tables are found by their content, not by their name or age.
    markets = home / "data" / "markets"
    (markets / "binance-2027-01-01.json").rename(markets / "old.json")
    (markets / "binance-2028-01-01.json").write_text("[]")
    table = (markets / "margin-tiers.json").read_bytes()
    (markets / "margin-tiers.json").unlink()
    refused(3, "the margin table of the lock is missing")
    (markets / "margin-tiers.json").write_bytes(table)
    (markets / "old.json").unlink()
    refused(3, "the market list of the lock is missing")
    (markets / "whatever.json").write_text("{}")
    assert main(["3", "--home", str(home)], engine) == 0


def test_the_first_moment_after_the_last_day(home: Path, patch: Patch) -> None:
    number = lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal", data=False)
    end = datetime(2027, 3, 3, tzinfo=UTC)
    patch(trials, "now", lambda: end - timedelta(seconds=1))
    with pytest.raises(ValueError, match="isn't over"):
        replay(home, number, SixHours())
    patch(trials, "now", lambda: end)
    snapshot = next((home / "data" / "snapshots").glob("*.json")).stem
    Forward(home / "registry" / "forward.jsonl").data(number, snapshot)
    engine = SixHours()
    replay(home, number, engine)
    ((_, _, days), _) = engine.calls  # from midnight to midnight, at normal and at double fees
    assert (days.start, days.end) == (datetime(2027, 2, 1, tzinfo=UTC), end)
    log = Registry(home / "registry" / "dev" / "trials.jsonl").verify()
    assert [e["body"].get("forward") for e in log] == [number, None]


def test_a_second_run_gives_the_same_answer_and_writes_nothing(
    home: Path,
    patch: Patch,
    tmp_path_factory: pytest.TempPathFactory,
    capsys: pytest.CaptureFixture[str],
) -> None:
    stick = tmp_path_factory.mktemp("stick")
    Backup(home).choose(str(stick))
    lock(home, patch, "fake 1", six_hours(NO_SKILL), "real")
    log = home / "registry" / "forward.jsonl"
    assert main(["1", "--home", str(home)], SixHours()) == 0
    out, before = capsys.readouterr().out, log.read_bytes()
    assert "Forward test 1: FAIL\nThis is a FAIL because the test days made no" in out
    assert "Backup: done" in out and "doesn't decide" not in out and "already" not in out
    (test,) = locks.tests(home / "registry")
    assert test.state == "answered" and test.answers[0]["decides"]

    assert main(["1", "--home", str(home)], SixHours()) == 0
    out = capsys.readouterr().out
    assert "It had this answer already, and every figure is the same. No line was added." in out
    assert log.read_bytes() == before
    saved = sorted((home / "reports" / "forward").glob("*.md"))
    assert len(saved) == 2 and str(saved[1]) in out
    assert "gave the same one, in every figure" in saved[1].read_text("utf-8")
    copies = stick / "valain-backup"
    assert (copies / "registry" / "forward.jsonl").read_bytes() == before
    assert len(list((copies / "reports" / "forward").iterdir())) == 4

    class Other(SixHours):
        """Its first trade is a cent better."""

        def _run(self, *args: Any) -> Any:
            result = super()._run(*args)
            t = result.trades[0]
            object.__setattr__(t, "profit", t.profit + 0.01)
            return result

    assert main(["1", "--home", str(home)], Other()) == 1
    out = capsys.readouterr().out
    assert "ERROR: forward test 1 has an answer already, and this run gave another one." in out
    then = test.answers[0]["profit"]
    assert (
        f" profit: {then!r} then, " in out and "trades:" not in out
    )  # both, and only what differs
    assert log.read_bytes() == before and len(list(saved[0].parent.glob("*.md"))) == 2


def test_only_the_locked_version_decides(
    home: Path, patch: Patch, capsys: pytest.CaptureFixture[str]
) -> None:
    number = lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal")
    fingerprint = locks.tests(home / "registry")[0].hash
    locked = forward.code_hash(ROOT)
    patch(forward, "code_hash", lambda _: OTHER)
    page = home / "docs" / "forward-tests.md"
    page.parent.mkdir()
    for commit in ("COMMIT", "d" * 40):  # as often as one likes
        if commit != "COMMIT":
            page.write_text(f"| 1 | rehearsal | a | b | `{fingerprint}` | `{commit}` |\n")
        assert main(["1", "--home", str(home)], SixHours()) == 0
        out = capsys.readouterr().out
        for said in (
            "This run doesn't decide. Only the locked version of Valain decides.",
            "Forward test 1: REHEARSAL (does not decide)\n",
            f"git worktree add ../valain-test-1 {commit}\n",
            "uv sync --locked\n",
            f'uv run python -m valain.validation.forward 1 --home "{home}"\n',
        ):
            assert said in out, out
    path, shown = sorted((home / "reports" / "forward").glob("*.md"))
    missing = "And it isn't in docs/forward-tests.md here"
    assert missing in path.read_text("utf-8") and missing not in shown.read_text("utf-8")
    assert ": REHEARSAL (does not decide)\n" in path.read_text("utf-8")
    assert "**This run doesn't decide.**" in path.read_text("utf-8")
    assert "`: not the locked one |" in path.read_text("utf-8")
    assert [(a["decides"], a["code"]) for a in answers(home)] == [(False, OTHER)] * 2
    assert locks.tests(home / "registry")[0].state == "has data"

    patch(forward, "code_hash", lambda _: locked)
    assert main([str(number), "--home", str(home)], SixHours()) == 0
    assert "doesn't decide" not in capsys.readouterr().out
    *_, last = answers(home)
    assert last == {**answers(home)[0], "decides": True, "code": locked}
    patch(forward, "code_hash", lambda _: OTHER)  # also after the test has its answer
    assert main(["1", "--home", str(home)], SixHours()) == 0
    assert [a["decides"] for a in answers(home)] == [False, False, True, False]


@pytest.mark.parametrize("what", ["engine", "strategy"])
def test_nothing_runs_with_another_engine_or_file(home: Path, patch: Patch, what: str) -> None:
    engine = SixHours()
    if what == "engine":
        lock(home, patch, "fake 2", six_hours(EDGE), "rehearsal")
        why = "the engine is not the locked one: fake 1, not fake 2. "
    else:
        s = parse(six_hours(EDGE))
        body = {"name": s.name, "source": s.source, "dsl": s.hash(), "file": OTHER}
        lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal", strategy=body)
        why = f"the compiled strategy is not the locked one: .*, not {OTHER}. "
    with pytest.raises(ValueError, match=f"{why}The code is the locked one, so this must not"):
        replay(home, 1, engine)
    patch(forward, "code_hash", lambda _: OTHER)
    with pytest.raises(ValueError, match=f"{why}The code has changed .* nothing can be compared"):
        replay(home, 1, engine)
    with pytest.raises(ValueError, match="git worktree add"):
        replay(home, 1, engine)
    assert engine.calls == [] and answers(home) == []


def test_the_engine_itself_is_that_of_the_lock(home: Path, patch: Patch) -> None:
    """Without a made-up engine: with or without our margin table, as the lock says (D-026)."""
    markets, tiers = (
        home / "data" / "markets" / n for n in ("binance-2027-01-01.json", "margin-tiers.json")
    )
    asked: list[Any] = []

    def stop(self: Any, *_: object, **__: object) -> None:
        asked.append(self.tiers)
        raise RuntimeError("no Docker here")

    patch(Engine, "run", stop)
    for number, table in enumerate((None, tiers), 1):
        name = engine.default(markets, table).name()
        lock(home, patch, name, six_hours(EDGE), "rehearsal")
        assert main([str(number), "--home", str(home)]) == 1
    assert asked == [None, tiers.read_bytes()]


def test_the_data_must_cover_the_locked_days(home: Path, patch: Patch) -> None:
    """A data line can name any snapshot, and Freqtrade trades fewer days without a word."""
    lock(home, patch, "fake 1", six_hours(EDGE), days=["2027-02-02", "2028-02-01"], data=False)
    patch(trials, "now", lambda: datetime(2028, 2, 2, tzinfo=UTC))
    snapshot = next((home / "data" / "snapshots").glob("*.json")).stem
    Forward(home / "registry" / "forward.jsonl").data(1, snapshot)
    engine = SixHours()
    with pytest.raises(ValueError, match="BTCUSDT only from .* to 2028-01-31 23:00, and .* needs"):
        replay(home, 1, engine)
    assert engine.calls == [] and answers(home) == []


def test_it_waits_for_no_run_and_none_starts_beside_it(home: Path, patch: Patch) -> None:
    """D-037: one run at a time."""
    lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal")
    held = home / RUNNING
    held.parent.mkdir(exist_ok=True)
    engine = SixHours()
    with trials.locked(held), pytest.raises(ValueError, match="a run is going on now"):
        replay(home, 1, engine)
    assert engine.calls == []

    class Asks(SixHours):
        def _run(self, *args: Any) -> Any:
            assert trials.busy(held)
            return super()._run(*args)

    replay(home, 1, Asks())
    assert not trials.busy(held)


def test_a_crash_before_the_line_costs_nothing(home: Path, patch: Patch) -> None:
    lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal")
    with pytest.MonkeyPatch.context() as broken:
        broken.setattr(Forward, "answer", lambda *_: (_ for _ in ()).throw(KeyboardInterrupt))
        with pytest.raises(KeyboardInterrupt):
            replay(home, 1, SixHours())
    assert answers(home) == []
    doc = replay(home, 1, SixHours())
    assert answers(home) == [doc["answer"]] and not doc["repeated"]
    log = Registry(home / "registry" / "dev" / "trials.jsonl").verify()
    assert [e["event"] for e in log] == ["start", "finish"] * 2  # both runs are on record


def test_a_problem_with_the_costs_is_never_a_pass(home: Path, patch: Patch) -> None:
    (home / "data" / "markets" / "margin-tiers.json").unlink()
    (home / "data" / "markets" / "margin-tiers.json").write_text("{}")  # without the coin
    make_real(home)
    for kind, answer in (("real", "FAIL"), ("rehearsal", "REHEARSAL")):
        number = lock(home, patch, "fake 1", six_hours(EDGE), kind, made_up=False)
        doc = replay(home, number, SixHours())
        (a,) = answers(home, number)
        assert a["answer"] == answer and a["decides"]
        assert "there was a problem (BTCUSDT has no maintenance margin in the table" in a["reason"]
        assert (a["luck"], a["flagged"], a["profit"]) == (None, None, 0)
        assert a["trades"] == {"real": 365, "rehearsal": 30}[kind]  # the run itself happened
        text = forward.report(doc)
        assert "| Trades |" not in text and "0.00 USDT" not in text  # nothing that isn't known


def test_without_a_trade(home: Path, patch: Patch) -> None:
    lock(home, patch, "fake 1", six_hours(EDGE))
    doc = replay(home, 1, FakeEngine())
    a = doc["answer"]
    assert (a["answer"], a["reason"]) == ("FAIL", "This is a FAIL because there was no trade.")
    assert (a["trades"], a["profit"], a["luck"], a["flagged"]) == (0, 0, None, None)
    assert "| Chance of luck | can't be worked out | 2.5% or less |" in forward.report(doc)


def test_an_edge_is_found_and_no_skill_is_not(home: Path, patch: Patch) -> None:
    """On the same made-up days: one strategy trades the hours in which the price rises, the other
    one hours in which it goes nowhere."""
    lock(home, patch, "fake 1", six_hours(EDGE))
    lock(home, patch, "fake 1", six_hours(NO_SKILL))
    edge, none = (replay(home, n, SixHours())["answer"] for n in (1, 2))
    assert edge["trades"] == none["trades"] == 365
    assert "PASS (Rule I2), although every check was met: " in edge["reason"]
    assert edge["profit"] > 3000 and edge["luck"] < 1e-6 and edge["flagged"] <= 0.05
    assert "because the test days made no money after real costs" in none["reason"]
    assert none["profit"] < 0 and none["luck"] > 0.9
    assert (edge["answer"], none["answer"]) == ("FAIL", "FAIL")  # as always on made-up data


def test_all_three_answers_on_real_data(home: Path, patch: Patch) -> None:
    """The same days, if their record didn't say that they are made up."""
    make_real(home)
    wanted = (
        (six_hours(EDGE), "PASS", "every check was met: "),
        # A stop of 90% was never hit, but the added loss of one eats a quarter of all wins.
        (six_hours(EDGE, 90), "NOT PROVEN", "the chance of luck with one more full stop loss"),
    )
    for source, answer, why in wanted:
        number = lock(home, patch, "fake 1", source, made_up=False)
        doc = replay(home, number, SixHours())
        assert doc["answer"]["answer"] == answer and why in doc["answer"]["reason"]
        text = forward.report(doc)
        assert text.startswith(f"# Forward test {number} of six_hours: {answer}\n\nThis is ")
        assert ("no PASS and no reason to trade" in text) == (answer == "NOT PROVEN")
        assert "made-up data" not in text and "says nothing about what they will earn" in text
        assert "are no fair sample (D-046)" in text and "Whether the market itself did" in text
    log = Registry(home / "registry" / "main" / "trials.jsonl").verify()
    assert [e["body"].get("forward") for e in log[::2]] == [1, 2]
    assert not (home / "registry" / "dev").exists()


def test_the_saved_file_has_everything(home: Path, patch: Patch) -> None:
    lock(home, patch, "fake 1", six_hours(EDGE, 90))
    assert main(["1", "--home", str(home)], SixHours()) == 0
    (path,) = (home / "reports" / "forward").glob("1-six_hours-*.json")
    doc = json.loads(path.read_text("utf-8"))
    assert path.with_suffix(".md").read_text("utf-8") == forward.report(doc)
    # The lock line gives the fingerprint again, as docs/forward-tests.md says.
    line = dict(doc["lock"])
    raw = json.dumps(
        {k: v for k, v in line.items() if k != "hash"},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    assert hashlib.sha256(raw.encode("utf-8")).hexdigest() == line["hash"]
    (test,) = locks.tests(home / "registry")
    assert (line["hash"], line["body"], doc["data"]) == (test.hash, test.lock, test.data)
    assert doc["answer"] == test.answers[0] and doc["answer"]["decides"]
    log = Registry(home / "registry" / "dev" / "trials.jsonl").verify()
    assert doc["registry_head"] == log[-1]["hash"]
    # And the answer follows from the figures in it.
    normal, double = ([d[k] for d in doc["days"]] for k in ("normal", "double"))
    assert len(normal) == 365 and (doc["days"][0]["day"], doc["days"][-1]["day"]) == (
        "2027-02-01",
        "2028-01-31",
    )
    a, chances = doc["answer"], doc["chances"]
    assert a["profit"] == pytest.approx(sum(normal))
    assert a["double_fees"] == pytest.approx(sum(double)) and sum(double) < sum(normal)
    assert chances["plain"] == luck(normal)
    assert chances["with_stop"] == a["luck"] == luck([*normal, -chances["stop"]])
    assert chances["stop"] == pytest.approx(900 + 0.5 + 0.05)  # 90% of 1,000 USDT, and both fees
    assert sum(t["profit"] for t in doc["trades"]) == pytest.approx(a["profit"])
    assert a["flagged"] == sum(bool(t["flag"]) for t in doc["trades"]) / len(doc["trades"])
    (costs,) = (c for c in doc["costs"] if c["name"] == REAL_COSTS)
    assert costs["profit"] == a["profit"] and costs["trades"] == a["trades"] == 365
    assert decide(test.lock, a) == (a["answer"], a["reason"])


def test_the_report_of_a_rehearsal(home: Path, patch: Patch) -> None:
    lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal")
    text = forward.report(replay(home, 1, SixHours()))
    assert text.startswith("# Forward test 1 of six_hours: REHEARSAL\n\nThis is a REHEARSAL, so it")
    assert "30 days are far too few, so the figures below mean nothing" in text
    assert "| Trades | 30 |\n" in text and "Needed for a PASS" not in text
    assert "With one more full stop" not in text and "are no fair sample (D-046)" in text


def test_it_runs_as_a_program_for_another_folder(home: Path, patch: Patch) -> None:
    """As from the worktree with the locked version: the code is here, the data is there."""
    lock(home, patch, "fake 1", six_hours(EDGE), "rehearsal", data=False)
    command = [sys.executable, "-m", "valain.validation.forward", "1", "--home", str(home)]
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and not done.stderr, done
    assert "isn't over" in done.stdout or "has no data yet" in done.stdout
