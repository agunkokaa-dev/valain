"""L.2: a forward test is locked before its days exist, and nothing that breaks the rules gets into
its record (docs/spec/forward.md §2, D-046)."""

import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from test_jobs import order
from test_mcp_server import project
from test_verdict import Scripted

from valain import engine
from valain.dsl.codegen import class_name, generate, write
from valain.dsl.parser import parse
from valain.engine.base import Config, Result, Timerange
from valain.jobs.__main__ import run
from valain.jobs.work import listing
from valain.registry import forward, trials
from valain.registry.backup import COPY, Backup
from valain.registry.forward import Forward, chance, code_hash, main
from valain.registry.trials import Registry

ROOT = Path(__file__).resolve().parents[2]
SOURCE = """dsl 1
strategy fixed
timeframe 1h
let n = 20  # größer
long when close > sma(close, n)
exit long when close < sma(close, n)
stoploss 5%
"""
CONFIG = {"pairs": ["BTCUSDT", "SOLUSDT"], "timeframe": "1h", "max_open_trades": 3}
CONFIG |= {"stake_amount": 1000.0, "wallet": 10000.0}
A, B, C = "a" * 64, "b" * 64, "c" * 64
MARK = {"luck": 0.025, "trades": 50, "stop": True}  # only for these tests: nobody has chosen it
EARLY = datetime(2027, 1, 20, 12, tzinfo=UTC)

Body = dict[str, Any]


def rehearsal(**more: object) -> Body:
    s = parse(SOURCE)
    strategy = {"name": "fixed", "source": SOURCE, "dsl": s.hash(), "file": A}
    body = {"number": 1, "kind": "rehearsal", "made_up": False, "strategy": strategy}
    body |= {"config": CONFIG, "days": ["2027-02-01", "2027-03-02"], "data_from": "2027-01-31"}
    body |= {"mark": None, "engine": "scripted 1", "markets": B, "tiers": C, "code": A}
    return {**body, "author": "the human", "salt": "0" * 32, **more}


def real(number: int = 1, year: int = 2027, **more: object) -> Body:
    days = [f"{year}-04-01", f"{year + 1}-03-31"]
    return rehearsal(
        **{"number": number, "kind": "real", "days": days, "mark": MARK}
        | {"data_from": f"{year}-03-31"}
        | more
    )


def answer(**more: object) -> Body:
    body = {"number": 1, "decides": True, "code": A, "snapshot": B, "answer": "REHEARSAL"}
    body |= {"reason": "it is one", "trades": 5, "profit": -1.5, "double_fees": -2.5}
    return {**body, "luck": 0.6, "flagged": None, **more}


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Callable[[datetime], None]:
    def at(time: datetime) -> None:
        monkeypatch.setattr(trials, "now", lambda: time)

    at(EARLY)
    return at


@pytest.fixture
def log(tmp_path: Path, clock: object, monkeypatch: pytest.MonkeyPatch) -> Forward:
    monkeypatch.setattr(forward, "MARK", MARK)
    return Forward(tmp_path / "registry" / "forward.jsonl")


def hashed(entry: Body) -> str:
    """As docs/spec/registry.md §2 says, without the module's own code."""
    text = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def by_hand(path: Path, *lines: tuple[str, Any, Any]) -> Forward:
    """A file with a good chain: event, body and time of each line."""
    prev, text = "0" * 64, ""
    for seq, (event, body, time) in enumerate(lines):
        e = {"scheme": "valain-forward-v1", "seq": seq, "time": time, "event": event}
        e |= {"body": body, "prev": prev}
        prev = e["hash"] = hashed(e)
        text += json.dumps(e, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, "utf-8", newline="\n")
    return Forward(path)


GOOD = {"answer": "PASS", "trades": 50, "profit": 0.01, "luck": 0.025}  # it just meets MARK
LOCKED = "2027-01-20T12:00:00Z"
OVER = "2027-03-03T00:00:00Z"  # the first moment after the last day


def test_the_fingerprint_is_what_the_spec_says(log: Forward) -> None:
    fingerprint = log.lock(rehearsal())
    log.lock(rehearsal(number=2))
    first, second = map(json.loads, log.path.read_text("utf-8").splitlines())
    for entry, prev in ((first, "0" * 64), (second, fingerprint)):
        assert (entry["scheme"], entry["event"]) == ("valain-forward-v1", "lock")
        assert (entry["time"], entry["prev"]) == (LOCKED, prev)
        stored = entry.pop("hash")
        assert hashed(entry) == stored
    assert first["body"] == rehearsal() and hashed(first) == fingerprint
    assert [t.hash for t in forward.tests(log.path.parent)] == [fingerprint, hashed(second)]


def test_the_public_page_explains_the_check(
    log: Forward, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """What docs/forward-tests.md tells anybody to run prints the fingerprint."""
    page = (ROOT / "docs" / "forward-tests.md").read_text("utf-8")
    fingerprint = log.lock(rehearsal())
    monkeypatch.chdir(log.path.parent)
    Path("line.json").write_bytes(log.path.read_bytes())
    exec(re.findall(r"```python\n(.*?)```", page, re.S)[0], {})
    assert capsys.readouterr().out.strip() == fingerprint
    # A row is added at the end, so the table must stay the last thing on the page.
    assert page.endswith("|\n") and "| Last day | Fingerprint | Version of Valain |" in page


def test_a_test_from_the_lock_to_the_answer(log: Forward, clock: Callable[..., None]) -> None:
    def states() -> list[str]:
        return [t.state for t in forward.tests(log.path.parent)]

    assert states() == []
    log.lock(rehearsal())
    log.lock(real(2))
    log.stop(2, "a mistake")
    assert states() == ["locked", "stopped"]
    clock(datetime(2027, 3, 3, tzinfo=UTC))
    log.data(1, B)
    assert states() == ["has data", "stopped"]
    log.answer(answer(decides=False, code=B))  # another version of the code
    assert states() == ["has data", "stopped"]
    log.answer(answer())
    log.answer(answer(decides=False))
    one, two = forward.tests(log.path.parent)
    assert (one.state, two.state) == ("answered", "stopped")
    assert (one.lock, one.time) == (rehearsal(), LOCKED)
    assert one.data == {"number": 1, "snapshot": B} and one.stop is None
    assert one.answers == [answer(decides=False, code=B), answer(), answer(decides=False)]
    assert two.stop == {"number": 2, "reason": "a mistake"} and not two.data and not two.answers


def without(body: Body, key: str) -> Body:
    return {k: v for k, v in body.items() if k != key}


def text(source: str) -> Body:
    """The strategy part of a lock, with the right name and hash for this text."""
    s = parse(source)
    return {"name": s.name, "source": source, "dsl": s.hash(), "file": A}


OPEN = SOURCE.replace("20  ", "??(10..30, default 20)  ")


@pytest.mark.parametrize(
    ("lock", "why"),
    [
        (rehearsal(number=2), "the next forward test is number 1, not 2"),
        (rehearsal(number=True), "number can't be True"),
        (rehearsal(number="1"), "number can't be '1'"),
        (rehearsal(more=1), "the body must have the keys"),
        (without(rehearsal(), "salt"), "the body must have the keys"),
        ([], "the body must have the keys"),
        (rehearsal(kind="other"), "kind can't be"),
        (rehearsal(made_up=0), "made_up can't be"),
        (rehearsal(strategy=text(OPEN)), "the value of n is still open"),
        (rehearsal(strategy=text(SOURCE) | {"source": "import os"}), "can't be read"),
        (rehearsal(strategy=text(SOURCE) | {"source": 5}), "source can't be 5"),
        (rehearsal(strategy=text(SOURCE) | {"dsl": B}), "not those of its text"),
        (rehearsal(strategy=text(SOURCE) | {"name": "other"}), "not those of its text"),
        (rehearsal(strategy=text(SOURCE) | {"file": "x"}), "file can't be"),
        (rehearsal(strategy=without(text(SOURCE), "file")), "strategy must have the keys"),
        (rehearsal(config=CONFIG | {"timeframe": "5m"}), "trades 1h candles, not 5m"),
        (rehearsal(config=CONFIG | {"pairs": []}), "pairs can't be"),
        (rehearsal(config=CONFIG | {"pairs": ["BTCUSDT", "BTCUSDT"]}), "pairs can't be"),
        (rehearsal(config=CONFIG | {"pairs": ["../x"]}), "pairs can't be"),
        (rehearsal(config=CONFIG | {"pairs": [["BTCUSDT"]]}), "pairs can't be"),
        (rehearsal(config=CONFIG | {"wallet": 0}), "wallet can't be 0"),
        (rehearsal(config=CONFIG | {"stake_amount": "9"}), "stake_amount can't be"),
        (rehearsal(config=CONFIG | {"max_open_trades": 1.5}), "max_open_trades can't be"),
        (rehearsal(days=["2027-02-01"]), "days can't be"),
        (rehearsal(days=["2027-02-01", "2027-3-2"]), "days can't be"),
        (rehearsal(days=["2027-02-01", "2027-03-01"]), "can't end on 2027-03-01"),
        (real(days=["2027-04-01", "2028-04-01"]), "can't end on 2028-04-01"),
        (rehearsal(days=["2027-01-20", "2027-02-18"]), "its first day, 2027-01-20, has begun"),
        (rehearsal(data_from="2026-12-31"), "all days before 2027-01-01 are closed"),
        (rehearsal(data_from="2026-12-31"), "The first day can be 2027-02-02 at the earliest"),
        (rehearsal(data_from="2027-02-01"), "candles from before its first day"),
        (rehearsal(data_from="soon"), "data_from can't be"),
        (rehearsal(mark=MARK), "a rehearsal has no mark"),
        (real(mark=None), "a real test needs a mark"),
        (real(mark=without(MARK, "stop")), "mark can't be"),
        (real(mark=MARK | {"more": 1}), "mark can't be"),
        (real(mark=MARK | {"luck": 1}), "mark can't be"),
        (real(mark=MARK | {"luck": 0.0}), "mark can't be"),
        (real(mark=MARK | {"luck": 1.0}), "mark can't be"),
        (real(mark=MARK | {"trades": 0}), "mark can't be"),
        (real(mark=MARK | {"trades": 50.0}), "mark can't be"),
        (real(mark=MARK | {"stop": 1}), "mark can't be"),
        (rehearsal(engine=""), "engine can't be"),
        (rehearsal(markets=None), "markets can't be"),
        (rehearsal(tiers=B[:-1]), "tiers can't be"),
        (rehearsal(code=B.upper()), "code can't be"),
        (rehearsal(author=" "), "author can't be"),
        (rehearsal(salt="0" * 31), "salt can't be"),
    ],
)
def test_a_wrong_lock_is_refused_and_found_in_a_file(log: Forward, lock: Any, why: str) -> None:
    with pytest.raises(ValueError, match=re.escape(why)):
        log.lock(lock)
    assert not log.path.exists()
    with pytest.raises(ValueError, match=re.escape(why)):
        by_hand(log.path, ("lock", lock, LOCKED)).verify()


def test_the_last_second_before_the_first_day(log: Forward, clock: Callable[..., None]) -> None:
    clock(datetime(2027, 2, 1, tzinfo=UTC))
    with pytest.raises(ValueError, match="has begun"):
        log.lock(rehearsal())
    assert not log.path.exists() and log.refused(rehearsal())
    clock(datetime(2027, 1, 31, 23, 59, 59, tzinfo=UTC))
    log.lock(rehearsal())
    assert forward.tests(log.path.parent)[0].time == "2027-01-31T23:59:59Z"


def test_at_most_two_real_tests_start_in_2027(log: Forward) -> None:
    log.lock(real(1))
    log.lock(rehearsal(number=2))
    log.lock(real(3, made_up=True))  # a test of Valain itself doesn't count
    log.stop(1, "changed my mind")  # but a stopped one does
    log.lock(real(4))
    third = real(5, days=["2027-12-31", "2028-12-30"], data_from="2027-12-30")
    with pytest.raises(ValueError, match="2 real tests that start in 2027, and no more"):
        log.lock(third)
    lines = [json.loads(line) for line in log.path.read_text("utf-8").splitlines()]
    seen = [(e["event"], e["body"], e["time"]) for e in lines]
    with pytest.raises(ValueError, match=r"line 6: there are 2 real tests"):
        by_hand(log.path.with_name("other"), *seen, ("lock", third, LOCKED)).verify()
    log.lock(rehearsal(number=5))
    with pytest.raises(ValueError, match="no real test can start in 2028: only 2027 is decided"):
        log.lock(real(6, year=2028))
    log.lock(real(6, year=2028, made_up=True))


def test_no_real_test_before_the_human_chose_the_mark(
    log: Forward, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.undo()  # the mark in the code, whatever it is now
    if forward.MARK is not None:
        assert not forward._misfit(forward.MARK, forward.MARKS)
    monkeypatch.setattr(forward, "MARK", None)
    monkeypatch.setattr(trials, "now", lambda: EARLY)
    for made_up in (False, True):
        with pytest.raises(
            ValueError, match="must first choose the mark of a PASS .*docs/spec/forward-rule.md"
        ):
            log.lock(real(made_up=made_up))
    assert not log.path.exists()
    log.lock(rehearsal())
    # The version that a rehearsal was locked with has to replay it, also when a later version has
    # locked real tests by then.
    later = by_hand(
        log.path,
        ("lock", rehearsal(), LOCKED),
        ("lock", real(2), LOCKED),
        ("lock", real(3, year=2028), LOCKED),
    )
    assert len(later.verify()) == 3
    later.stop(1, "it still works")


def test_a_new_real_test_gets_the_mark_of_today_and_an_old_one_keeps_its_own(
    log: Forward, monkeypatch: pytest.MonkeyPatch
) -> None:
    for other in ({"luck": 0.05}, {"trades": 49}, {"stop": False}):
        with pytest.raises(ValueError, match="the mark of a real test is {'luck': 0.025"):
            log.lock(real(mark=MARK | other))
    assert not log.path.exists()
    log.lock(real())
    new = {"luck": 0.02, "trades": 60, "stop": False}
    monkeypatch.setattr(forward, "MARK", new)
    with pytest.raises(ValueError, match="the mark of a real test is {'luck': 0.02,"):
        log.lock(real(2))
    log.lock(real(2, mark=new))
    assert [t.lock["mark"] for t in forward.tests(log.path.parent)] == [MARK, new]


@pytest.mark.parametrize(
    ("lines", "why"),
    [
        ([("data", {"number": 2, "snapshot": B}, OVER)], "there is no forward test 2"),
        ([("data", {"number": 1, "snapshot": "x"}, OVER)], "snapshot can't be"),
        ([("data", {"number": 1}, OVER)], "must have the keys number, snapshot"),
        ([("data", {"number": 1, "snapshot": B}, "2027-03-02T23:59:59Z")], "isn't over"),
        ([("data", {"number": 1, "snapshot": B}, OVER)] * 2, "has its data already"),
        ([("stop", {"number": 1, "reason": ""}, OVER)], "reason can't be"),
        ([("stop", {"number": 1, "reason": "x"}, OVER)] * 2, "was stopped"),
        ([("stop", {"number": 0, "reason": "x"}, OVER)], "number can't be 0"),
        ([("answer", answer(), OVER)], "has no data yet"),
        ([("other", {}, OVER)], "'other' is nothing that happens"),
        ([(["lock"], {}, OVER)], "is nothing that happens"),
        ([("stop", {"number": 1, "reason": "x"}, "today")], "'today' is no time"),
        ([("stop", {"number": 1, "reason": "x"}, 5)], "5 is no time"),
    ],
)
def test_a_wrong_line_after_a_lock_is_found(
    log: Forward, lines: list[tuple[str, Any, Any]], why: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(why)):
        by_hand(log.path, ("lock", rehearsal(), LOCKED), *lines).verify()


STOP, DATA = ("stop", {"number": 1, "reason": "x"}, OVER), ("data", {"number": 1, "snapshot": B})


@pytest.mark.parametrize(
    ("lock", "wrong", "why"),
    [
        (rehearsal(), answer(answer="PASS"), "a rehearsal test can't have the answer PASS"),
        (rehearsal(), answer(answer="maybe"), "answer can't be 'maybe'"),
        (rehearsal(), answer(snapshot=C), "has other data"),
        (rehearsal(), answer(code=C), "only the locked version of the code decides"),
        (rehearsal(), answer(trades=1.0), "trades can't be 1.0"),
        (rehearsal(), answer(profit=None), "profit can't be None"),
        (rehearsal(), answer(double_fees="1"), "double_fees can't be '1'"),
        (rehearsal(), answer(luck=1.1), "luck can't be 1.1"),
        (rehearsal(), answer(flagged=-0.1), "flagged can't be -0.1"),
        (rehearsal(), answer(decides=1), "decides can't be 1"),
        (rehearsal(), answer(reason=""), "reason can't be ''"),
        (rehearsal(), without(answer(), "luck"), "the body must have the keys"),
        (real(), answer(), "a real test can't have the answer REHEARSAL"),
        (real(made_up=True), answer(answer="PASS"), "made-up data can never have a PASS"),
        *(
            (real(), answer(**GOOD | {key: value}), "a PASS must meet its mark")
            for key, value in (("profit", 0), ("trades", 49), ("luck", 0.0251), ("luck", None))
        ),
    ],
)
def test_a_wrong_answer_is_refused(
    log: Forward, clock: Callable[..., None], lock: Body, wrong: Body, why: str
) -> None:
    over = f"{int(lock['days'][1][:4])}-04-01T00:00:00Z"
    start = (("lock", lock, LOCKED), (*DATA, over))
    clock(datetime.fromisoformat(over))
    log = by_hand(log.path, *start)
    with pytest.raises(ValueError, match=re.escape(why)):
        log.answer(wrong)
    assert len(log.verify()) == 2
    with pytest.raises(ValueError, match=re.escape(why)):
        by_hand(log.path, *start, ("answer", wrong, over)).verify()


def test_a_test_ends_only_once(log: Forward) -> None:
    lock, data = ("lock", rehearsal(), LOCKED), (*DATA, OVER)
    first, other = ("answer", answer(), OVER), ("answer", answer(decides=False), OVER)
    for lines, why in (
        ((lock, data, first, first), "has its answer already"),
        ((lock, data, first, STOP), "has an answer, so it can't be stopped"),
        ((lock, data, other, STOP), "has an answer, so it can't be stopped"),  # it was seen
        ((lock, data, STOP, first), "was stopped"),
        ((lock, STOP, data), "was stopped"),
        ((lock, data, first, data), "has its data already"),
    ):
        good = by_hand(log.path, *lines[:-1])
        assert len(good.verify()) == len(lines) - 1
        with pytest.raises(ValueError, match=f"line {len(lines)}: .*{why}"):
            by_hand(log.path, *lines).verify()
    for number in (1, 2):  # real tests on real data may have any of the other answers
        for word in ("PASS", "NOT PROVEN", "FAIL"):
            over = "2028-04-01T00:00:00Z"
            line = ("answer", answer(**GOOD | {"answer": word}, number=number), over)
            data = ("data", {"number": number, "snapshot": B}, over)
            locks = [("lock", real(n + 1), LOCKED) for n in range(number)]
            by_hand(log.path, *locks, data, line).verify()


@pytest.mark.parametrize("kind", ["main", "dev"])
def test_a_test_that_traded_cant_be_stopped(log: Forward, kind: str) -> None:
    """The replay may have died before it wrote the answer, and somebody may have seen it."""
    log.lock(rehearsal())
    log.lock(rehearsal(number=2))
    runs = Registry(log.path.parent / kind / "trials.jsonl")
    trial = {"kind": "backtest", "strategy": {"name": "x"}, "config": {}, "snapshot": B}
    trial |= {"timerange": ["2027-02-01T00:00:00Z", OVER], "forward": 1}
    runs.finish(runs.start(trial), "failed", {"error": "no Docker"})  # it has no result to see
    broken = runs.start(trial)
    before = log.path.read_bytes()
    runs.finish(broken, "ok", {})
    with pytest.raises(ValueError, match="forward test 1 has traded its days already"):
        log.stop(1, "I don't like it")
    assert log.path.read_bytes() == before
    log.stop(2, "a mistake")


def test_time_only_goes_forward(log: Forward, clock: Callable[..., None]) -> None:
    log.lock(rehearsal())
    clock(EARLY - timedelta(seconds=1))
    with pytest.raises(ValueError, match="is before the last line, .* Is the clock right"):
        log.lock(rehearsal(number=2))
    lines = ("lock", rehearsal(), LOCKED), ("lock", rehearsal(number=2), "2027-01-20T11:59:59Z")
    with pytest.raises(ValueError, match="line 2: .* is before the last line"):
        by_hand(log.path, *lines).verify()


def test_a_tampered_line_is_found(log: Forward) -> None:
    fingerprint = log.lock(rehearsal())
    log.stop(1, "why")
    raw = log.path.read_bytes()
    lines = raw.splitlines(keepends=True)
    for bad in (
        raw.replace(b"let n = 20", b"let n = 21"),
        raw.replace(b"2027-01-20T12", b"2027-01-19T12", 1),
        raw.replace(b"why", b"who"),
        lines[1],
        lines[1] + lines[0],
        raw[:-1],
    ):
        assert bad != raw
        log.path.write_bytes(bad)
        with pytest.raises(ValueError):
            forward.tests(log.path.parent)
        with pytest.raises(ValueError):  # and nothing is added to it
            log.lock(rehearsal(number=2))
        assert log.path.read_bytes() == bad
    log.path.write_bytes(raw)
    entry = json.loads(lines[0])
    entry["body"]["strategy"] = text(SOURCE.replace("20", "21"))  # rebuilt with new hashes
    rebuilt = by_hand(log.path, ("lock", entry["body"], entry["time"]))
    assert rebuilt.verify()[0]["hash"] != fingerprint  # only the public one shows it


def test_the_hash_of_the_code(tmp_path: Path) -> None:
    """Worked out by hand, as docs/spec/forward.md §2 says."""
    names = [f"src/valain/{d}/a.py" for d in forward.DECIDES]
    names += ["src/valain/dsl/deep/b.json", "src/valain/__init__.py"]
    names += ["freqtrade/docker-compose.yml", "uv.lock"]
    for name in (*names, "src/valain/app/a.py", "src/valain/dsl/README.md", "src/valain/dsl/a.pyc"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(f"{name}\nend\n".encode())
    listed = {n: hashlib.sha256(f"{n}\nend\n".encode()).hexdigest() for n in names}
    raw = json.dumps(listed, sort_keys=True, separators=(",", ":")).encode()
    found = code_hash(tmp_path)
    assert found == hashlib.sha256(raw).hexdigest()
    for name in ("src/valain/app/a.py", "src/valain/dsl/README.md"):
        (tmp_path / name).write_text("changed")
    (tmp_path / names[0]).write_bytes(f"{names[0]}\r\nend\r\n".encode())  # as on Windows
    assert code_hash(tmp_path) == found
    for name in names:
        before = (tmp_path / name).read_bytes()
        (tmp_path / name).write_bytes(before + b"#")
        assert code_hash(tmp_path) != found
        (tmp_path / name).write_bytes(before)
    (tmp_path / names[0]).unlink()
    with pytest.raises(ValueError, match="there is no code in"):
        code_hash(tmp_path)
    assert len(code_hash(ROOT)) == 64


def test_how_likely_a_pass_is() -> None:
    """D-046: a yearly Sharpe ratio of 0.62 passes in about 9% of the cases."""
    assert chance(0.62, 365) == pytest.approx(0.0901, abs=1e-4)  # 1 - Phi(1.95996 - 0.62)
    assert chance(0, 365) == pytest.approx(0.025) and chance(1.959964, 365) == pytest.approx(0.5)
    assert chance(1.0, 4 * 365) == pytest.approx(chance(2.0, 365))
    assert chance(0, 365, 0.01) == pytest.approx(0.01)


def test_code_that_no_commit_has_is_found(tmp_path: Path) -> None:
    def git(*args: str) -> str:
        who = ("-c", "user.name=a test", "-c", "user.email=test@example.com")
        command = ["git", "-C", str(tmp_path), *who, *args]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

    with pytest.raises(ValueError, match="git can't say whether the code in .* is committed"):
        COMMIT(tmp_path)
    code = tmp_path / "src" / "valain"
    for name in (*forward.DECIDES, "app"):
        (code / name).mkdir(parents=True)
        (code / name / "x.py").write_text("x = 1\n")
    git("init")
    git("add", "-A")
    git("commit", "-m", "all")
    (code / "app" / "x.py").write_text("x = 2\n")  # it doesn't decide
    assert COMMIT(tmp_path) == git("rev-parse", "HEAD")
    (code / "costs" / "x.py").write_text("x = 2\n")
    (code / "dsl" / "new.py").write_text("x = 2\n")
    with pytest.raises(ValueError, match="no commit has the code as it is now") as e:
        COMMIT(tmp_path)
    changed = ["M src/valain/costs/x.py", "?? src/valain/dsl/new.py"]
    assert [line.strip() for line in str(e.value).splitlines()[1:]] == changed


# The commands


COMMIT = forward._commit


@pytest.fixture(autouse=True)
def committed(monkeypatch: pytest.MonkeyPatch) -> None:
    """While somebody works on the code, these tests must pass all the same."""
    monkeypatch.setattr(forward, "_commit", lambda _: "c" * 40)


@pytest.fixture
def home(tmp_path: Path, clock: Callable[..., None]) -> Path:
    """A project folder in which SOURCE had its practice backtest, on real data."""
    (tmp_path / "data" / "markets").mkdir(parents=True)
    (tmp_path / "data" / "markets" / "binance-2026-12-01.json").write_text("{}")
    (tmp_path / "data" / "markets" / "margin-tiers.json").write_text("{ }")
    (tmp_path / "docs").mkdir()
    page = (ROOT / "docs" / "forward-tests.md").read_bytes()
    (tmp_path / "docs" / "forward-tests.md").write_bytes(page)
    (tmp_path / "fixed.dsl").write_text(SOURCE, "utf-8")
    clock(EARLY - timedelta(days=30))
    practised(tmp_path)
    clock(EARLY)
    return tmp_path


def practised(home: Path, source: str = SOURCE, **more: Any) -> None:
    given = {"status": "ok", "findings": [], "config": CONFIG, "end": "2024-01-01T00:00:00Z"}
    given |= {"sharpe": 0.62, "saved": "2026-12-30T10:00:00Z"} | more
    file = hashlib.sha256(generate(parse(source)).encode("utf-8")).hexdigest()
    (markets,) = (home / "data" / "markets").glob("binance-*.json")
    trial = {"kind": "backtest", "strategy": {"name": class_name(parse(source)), "sha256": file}}
    trial |= {"engine": given.get("engine", engine.default(markets).name()), "snapshot": A}
    trial |= {"config": given["config"], "timerange": ["2020-10-01T00:00:00Z", given["end"]]}
    checks = Registry(home / "registry" / "main" / "bias.jsonl")
    checks.finish(checks.start(trial), "ok", {"findings": given["findings"]})
    log = Registry(home / "registry" / "main" / "trials.jsonl")
    log.finish(log.start(trial), given["status"], {})
    doc = {"kind": "backtest", "saved": given["saved"], "made_up": False}
    doc |= {"strategy": {"name": "fixed", "source": source}, "settings": given["config"]}
    doc["days"] = ["2020-10-01", "2023-12-31"]
    names = ("As the engine reports it", "After real costs", "After real costs, at double fees")
    ratios = (9.0, given["sharpe"], 8.0)
    doc["costs"] = [
        {"name": n, "trades": 123, "profit": 456.7, "sharpe": x}
        for n, x in zip(names, ratios, strict=True)
    ]
    folder = home / "reports" / "practice"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"r{len(list(folder.iterdir()))}.json").write_text(json.dumps(doc), "utf-8")


def ask(home: Path, *more: str, **change: str) -> int:
    """`lock` with these arguments. change: other values."""
    given = {"kind": "rehearsal", "coins": "BTCUSDT SOLUSDT", "first": "2027-02-01"}
    given |= {"wallet": "10000", "stake": "1000", "open_trades": "3", "author": "Claude"}
    args = ["lock", str(home / change.pop("file", "fixed.dsl")), "--home", str(home)]
    for name, value in (given | change).items():
        words = value.split() if name == "coins" else [value]
        args += [f"--{name.replace('_', '-')}", *words]
    return main([*args, *more])


def files(home: Path) -> dict[str, bytes]:
    return {p.relative_to(home).as_posix(): p.read_bytes() for p in home.rglob("*") if p.is_file()}


def test_without_go_nothing_is_written(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before, folders = files(home), sorted(home.rglob("*"))
    assert ask(home) == 0
    assert files(home) == before and sorted(home.rglob("*")) == folders
    out = capsys.readouterr().out
    for said in (
        "Forward test 1: rehearsal of fixed\n",
        "Days: 2027-02-01 to 2027-03-02, 30 days (UTC). It needs candles from 2027-01-31.\n",
        "Coins: BTCUSDT, SOLUSDT, 1h candles.\n",
        "Money: 10,000 USDT in the wallet, 1,000 USDT per trade, at most 3 open trades.\n",
        "Written by: Claude\n",
        "    let n = 20  # größer\n",
        "Mark: none. A rehearsal tests Valain, not the strategy, and is never a PASS.\n",
        "Practice: r0, 2020-10-01 to 2023-12-31: 123 trades, 456.70 USDT after real costs.\n",
        "Its Sharpe ratio is 0.62 per year. If all of that were skill, about 4 of 100 tests ",
        "Nothing was written.",
    ):
        assert said in out, out
    assert "fingerprint" not in out


def test_go_writes_the_line_the_row_and_the_backup(
    home: Path, tmp_path_factory: pytest.TempPathFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    stick = tmp_path_factory.mktemp("stick")
    Backup(home).choose(str(stick))
    page = home / "docs" / "forward-tests.md"
    before = page.read_text("utf-8")
    assert ask(home, "--go") == 0
    out = capsys.readouterr().out
    (test,) = forward.tests(home / "registry")
    assert f"Locked. The fingerprint is {test.hash}\n" in out
    row = f"| 1 | rehearsal | 2027-02-01 | 2027-03-02 | `{test.hash}` | `{'c' * 40}` |"
    assert out.count(row) == 1 and page.read_text("utf-8") == f"{before}{row}\n"
    assert "put it on GitHub before 2027-02-01, 00:00 UTC (2027-0" in out
    assert "    git add docs/forward-tests.md\n" in out and "    git push\n" in out
    assert "Backup: done\n" in out
    copy = stick / COPY / "forward.jsonl"
    assert copy.read_bytes() == (home / "registry" / "forward.jsonl").read_bytes()

    lock = test.lock
    path = write(parse(SOURCE), home)  # the file that the engine gets
    assert lock["strategy"]["file"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert lock["strategy"]["source"] == SOURCE and lock["config"] == CONFIG
    assert lock["code"] == code_hash(ROOT) and lock["mark"] is None
    assert lock["markets"] == hashlib.sha256(b"{}").hexdigest()
    assert lock["tiers"] == hashlib.sha256(b"{ }").hexdigest()
    assert lock["markets"] in lock["engine"] and "freqtrade:" in lock["engine"]
    for place in (home / "registry", stick / COPY):  # whatever happens to data/markets
        kept = {p.name: p.read_bytes() for p in (place / "forward").iterdir()}
        assert kept == {f"{lock['markets']}.json": b"{}", f"{lock['tiers']}.json": b"{ }"}
    assert (lock["author"], lock["made_up"], lock["data_from"]) == ("Claude", False, "2027-01-31")

    page.write_text(page.read_text("utf-8") + "\n\n", "utf-8")  # it must stay one table
    assert ask(home, "--go", first="2027-05-01") == 0
    second = forward.tests(home / "registry")[1]
    row_2 = f"| 2 | rehearsal | 2027-05-01 | 2027-05-30 | `{second.hash}` | `{'c' * 40}` |"
    assert page.read_text("utf-8") == f"{before}{row}\n{row_2}\n"
    assert second.lock["salt"] != lock["salt"]
    capsys.readouterr()

    page.unlink()  # another project folder has no such page
    assert ask(home, "--go", first="2027-06-01") == 0
    out = capsys.readouterr().out
    assert "Add this row at the end of" in out and "Backup: done" in out and not page.exists()

    stop = ["stop", "1", "--why", "a typing mistake", "--home", str(home)]
    assert main(stop) == 0 and "Nothing was written." in capsys.readouterr().out
    assert forward.tests(home / "registry")[0].state == "locked"
    assert main([*stop, "--go"]) == 0
    assert "Backup: done" in capsys.readouterr().out
    assert copy.read_bytes() == (home / "registry" / "forward.jsonl").read_bytes()
    assert main(["stop", "1", "--why", "again", "--home", str(home), "--go"]) == 1
    assert "ERROR: forward test 1 was stopped" in capsys.readouterr().out
    assert main(["list", "--home", str(home)]) == 0
    out = capsys.readouterr().out
    assert "1. rehearsal of fixed, 2027-02-01 to 2027-03-02: stopped\n" in out
    assert f"fingerprint {test.hash}\n   Stopped {LOCKED}: a typing mistake\n2. " in out
    assert "OK: 3 forward tests\n" in out


def test_what_a_lock_is_refused_for(
    home: Path, clock: Callable[..., None], capsys: pytest.CaptureFixture[str]
) -> None:
    before = files(home)

    def refused(why: str, *more: str, **change: str) -> None:
        assert ask(home, "--go", *more, **change) == 1
        out = capsys.readouterr().out
        assert out.startswith("ERROR: ") and why in out, out
        assert files(home) == before

    refused("its first day, 2027-01-20, has begun", first="2027-01-20")
    refused("its first day, 2026-12-30, has begun", first="2026-12-30")
    clock(datetime(2026, 12, 20, tzinfo=UTC))
    refused("it is 2026-12-20T00:00:00Z, and the last run was at 2026-12-21T12:00:00Z. Set the")
    clock(datetime(2026, 12, 30, tzinfo=UTC))
    refused("The first day can be 2027-01-02 at the earliest", first="2027-01-01")
    refused("SXPUSDT doesn't trade on 2027-02-01", coins="BTCUSDT SXPUSDT")
    refused("AERGOUSDT doesn't trade on 2027-02-01", coins="AERGOUSDT")
    refused("AUSDT doesn't trade on 2027-02-01", coins="AUSDT")
    refused("WIFUSDT has no practice days: it was listed on 2024-01-18", coins="WIFUSDT")
    refused("pairs can't be", coins="BTC")
    refused("wallet can't be nan", wallet="nan")
    for change in (
        {"wallet": "10001"},
        {"stake": "999"},
        {"open_trades": "2"},
        {"coins": "BTCUSDT"},
        {"coins": "SOLUSDT BTCUSDT"},  # with fewer open trades than coins, the order counts
    ):
        refused("has no finished practice backtest of fixed_", **change)
    refused("has no finished practice backtest of fixed_", "--made-up")  # that was on real data
    refused("the human must first choose the mark of a PASS", kind="real", first="2027-04-01")

    file = home / "fixed.dsl"
    for source, why in (
        (OPEN, "the value of n is still open"),
        (SOURCE.replace("# größer", ""), "tried with: another text, perhaps only in a comment or"),
        (SOURCE.rstrip(), "or give the saved result in reports/practice as the file"),
        (SOURCE.replace("sma(close, n)", "sma(close, 900)", 1), "days before 2027-01-01 are"),
        ("import os", "this looks like Python"),
    ):
        file.write_text(source, "utf-8")
        before = files(home)
        refused(why)
    file.unlink()
    before = files(home)
    refused("fixed.dsl")


@pytest.mark.parametrize(
    ("more", "why"),
    [
        ({"status": "failed"}, "has no finished practice backtest"),
        ({"end": "2024-01-02T00:00:00Z"}, "has no finished practice backtest"),  # an exam day
        (
            {"engine": "freqtrade, older list"},
            "- it was tried with: engine freqtrade, older list\n",
        ),
        ({"findings": ["looks ahead"]}, "is blocked by the bias gates: looks ahead"),
    ],
)
def test_the_gates_and_a_practice_backtest_come_first(
    home: Path, capsys: pytest.CaptureFixture[str], more: dict[str, Any], why: str
) -> None:
    other = SOURCE.replace("20", "30")
    (home / "fixed.dsl").write_text(other, "utf-8")
    practised(home, other, **more)
    assert ask(home) == 1
    assert why in capsys.readouterr().out
    if "findings" not in more:  # once it is there, the same command works
        practised(home, other)
        assert ask(home) == 0


def test_the_code_must_be_in_a_commit(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def dirty(root: Path) -> str:
        raise ValueError(f"no commit has the code as it is now: M {root.name}/x.py")

    monkeypatch.setattr(forward, "_commit", dirty)
    for go in ((), ("--go",)):
        assert ask(home, *go) == 1
        out = capsys.readouterr().out
        assert "no commit has the code as it is now" in out and f"M {ROOT.name}/x.py" in out
    assert not (home / "registry" / "forward.jsonl").exists()


def test_the_saved_result_is_the_surest_text(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A text easily loses or gains a line end on its way, and then it is another one."""
    bare = SOURCE.rstrip()
    practised(home, bare)
    (home / "bare.dsl").write_text(f"{bare}\n\n", "utf-8")
    assert ask(home, file="bare.dsl") == 1
    assert "perhaps only in a comment or at a line end" in capsys.readouterr().out
    assert ask(home, "--go", file="reports/practice/r1.json") == 0
    assert forward.tests(home / "registry")[0].lock["strategy"]["source"] == bare
    capsys.readouterr()
    (home / "odd.dsl").write_text(SOURCE, "utf-16")  # as PowerShell 5 writes it with >
    (home / "odd.json").write_text("[]")
    for name in ("odd.dsl", "odd.json"):
        assert ask(home, file=name) == 1
        assert f"{name} has no rules that can be read" in capsys.readouterr().out


def test_the_public_page_must_have_the_same_tests(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A test that was taken out of the record, or that nobody published, shows here."""
    page, record = home / "docs" / "forward-tests.md", home / "registry" / "forward.jsonl"
    empty = page.read_bytes()
    assert ask(home, "--go") == 0
    full = page.read_bytes()
    record.rename(record.with_suffix(".away"))
    assert ask(home, "--go", first="2027-03-01") == 1
    out = capsys.readouterr().out
    assert "doesn't have the same fingerprints as the record, which has none." in out
    assert not record.exists()
    record.with_suffix(".away").rename(record)
    page.write_bytes(empty)
    assert ask(home, "--go", first="2027-03-01") == 1
    page.write_bytes(full)
    assert ask(home, "--go", first="2027-03-01") == 0


def test_the_gates_must_have_passed(home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (home / "registry" / "main" / "bias.jsonl").unlink()
    assert ask(home) == 1
    assert "has not passed the bias gates yet" in capsys.readouterr().out


def test_a_real_test_needs_its_mark_and_a_practice_result(
    home: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(forward, "MARK", MARK)
    asked = {"kind": "real", "first": "2027-04-01"}
    practised(home, sharpe=1.0, saved="2026-12-30T11:00:00Z")  # the newest one counts
    (home / "reports" / "practice" / "broken.json").write_text("{")
    assert ask(home, **asked) == 0
    out = capsys.readouterr().out
    assert "Forward test 1: real test of fixed\n" in out
    assert "Days: 2027-04-01 to 2028-03-31, 366 days (UTC)" in out
    assert "a chance of luck of at most 2.5%, at least 50 trades, and at most 5% of them" in out
    assert "It must also pass if one more trade had lost its full stop.\n" in out
    assert "Practice: r1, " in out and " about 17 of 100 tests of 366 days would" in out

    folder = home / "reports" / "practice"
    for path in folder.iterdir():
        path.unlink()
    assert ask(home, **asked) == 1
    assert "has no result with a Sharpe ratio for this text" in capsys.readouterr().out
    assert ask(home) == 0  # a rehearsal only says so
    assert "So how likely a PASS would be isn't known." in capsys.readouterr().out
    practised(home, sharpe=None)
    assert ask(home, **asked) == 1 and ask(home) == 0
    assert "It has no Sharpe ratio. So how likely" in capsys.readouterr().out
    practised(home, saved="2026-12-30T12:00:00Z")

    assert ask(home, "--go", **asked) == 0
    assert ask(home, "--go", **asked) == 0
    assert forward.tests(home / "registry")[1].lock["mark"] == MARK
    capsys.readouterr()
    for go in ((), ("--go",)):
        assert ask(home, *go, **asked) == 1
        assert "2 real tests that start in 2027, and no more" in capsys.readouterr().out
    assert len(forward.tests(home / "registry")) == 2


class Fixed(Scripted):
    """For a strategy without a tunable value."""

    def _run(self, path: Path, config: Config, days: Timerange, fee: float | None) -> Result:
        return self._trades(9, config, days, 0.0005 if fee is None else fee)


def test_after_a_true_backtest_on_made_up_data(
    tmp_path: Path,
    clock: object,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The record and the practice result as a job really leaves them."""
    home = project(tmp_path / "home", "A")
    (home / "fixed.dsl").write_bytes(SOURCE.replace("\n", "\r\n").encode("utf-8-sig"))  # Notepad
    asked = {"coins": "AUSDT"}
    assert ask(home, "--made-up", **asked) == 1
    assert "has no finished practice backtest" in capsys.readouterr().out
    number = order(home, "backtest", source=SOURCE, days=["2025-09-02", "2025-10-20"])
    tool = Fixed()
    monkeypatch.setattr(tool, "_name", engine.default(*listing(home)[:1]).name)
    run(home, number, lambda: None, tool)
    assert ask(home, "--made-up", "--go", **asked) == 0
    out = capsys.readouterr().out
    assert "rehearsal on made-up data of fixed" in out and ": 49 trades, " in out
    assert "Its Sharpe ratio is " in out and "Backup: none, no folder is chosen" in out
    (test,) = forward.tests(home / "registry")
    assert test.lock["made_up"] and test.lock["config"]["pairs"] == ["AUSDT"]
    assert ask(home, **asked) == 1  # it says nothing about real data


def test_it_runs_as_a_program(home: Path) -> None:
    """The backup, which a command calls at its end, reads this very module."""
    earlier = "2026-12-01T12:00:00Z"  # a program has the true clock
    by_hand(home / "registry" / "forward.jsonl", ("lock", rehearsal(), earlier))

    def program(*args: str) -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-m", "valain.registry.forward", *args, "--home", str(home)]
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "cp1252"}
        return subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)

    done = program("stop", "1", "--why", "a test ≥ 1", "--go")
    assert done.returncode == 0 and "Backup: none, no folder is chosen" in done.stdout, done
    assert not done.stderr and "stopped" in program("list").stdout
    assert ": a test ? 1\n" in program("list").stdout  # this pipe doesn't know the sign
    assert program("stop", "2", "--why", "a test", "--go").returncode == 1
    assert main(["list", "--home", str(home / "gone")]) == 1


def test_the_days_of_a_rehearsal_and_a_real_test() -> None:
    for kind, first, last in (
        ("rehearsal", "2027-02-01", "2027-03-02"),
        ("real", "2027-04-01", "2028-03-31"),
        ("real", "2027-01-15", "2028-01-14"),
    ):
        day = datetime.fromisoformat(first).date()
        assert str(forward._last(kind, day)) == last
    assert timedelta(days=forward.REHEARSAL) == datetime(2027, 3, 3) - datetime(2027, 2, 1)
