"""The whole way of a forward test through the human's three commands: lock, new days, replay. Only
Docker, git and the engine have stand-ins. The data counts as real, so every rule for it applies."""

import json
import subprocess
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from forward_home import EDGE, SixHours, six_hours
from futures_data import clean
from test_forward import CONFIG, practised
from test_new_days import DAY, START, Docker

from valain.data_guard import new_days
from valain.registry import forward as locks
from valain.registry import trials
from valain.registry.backup import COPY, Backup
from valain.registry.exams import count_exams
from valain.registry.trials import Registry
from valain.validation import forward as replays


def test_from_the_lock_to_the_answer(
    tmp_path: Path,
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    home, stick, files = tmp_path, *map(tmp_path_factory.mktemp, ("stick", "files"))
    for coin in ("BTC", "SOL"):  # a day more than asked for, at both ends
        clean(files, f"{coin}_USDT_USDT", 33, START - DAY, sigma=0.0005)
    docker = Docker(files)
    monkeypatch.setattr(subprocess, "run", docker)
    monkeypatch.setattr(locks, "_commit", lambda _: "c" * 40)
    markets, source = home / "data" / "markets", six_hours(EDGE)
    markets.mkdir(parents=True)
    (markets / "binance-2027-01-01.json").write_text("{}")
    tier = [{"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}]
    (markets / "margin-tiers.json").write_text(
        json.dumps({f"{c}/USDT:USDT": tier for c in ("BTC", "SOL")})
    )
    (home / "six.dsl").write_text(source)
    practised(home, source)
    Backup(home).choose(str(stick))

    def at(day: date) -> None:
        now = datetime(day.year, day.month, day.day, tzinfo=UTC)
        monkeypatch.setattr(trials, "now", lambda: now)

    def lock() -> int:
        args = ["lock", str(home / "six.dsl"), "--kind", "rehearsal", "--coins", *CONFIG["pairs"]]
        args += ["--first", "2027-02-01", "--wallet", "10000", "--stake", "1000"]
        args += ["--open-trades", "3", "--author", "a test", "--home", str(home), "--go"]
        return locks.main(args)

    def get() -> int:
        return new_days.main(["1", "--home", str(home)])

    def trade() -> int:
        engine = SixHours()
        name = locks.tests(home / "registry")[0].lock["engine"]
        monkeypatch.setattr(engine, "_name", lambda: name)
        return replays.main(["1", "--home", str(home)], engine)

    at(date(2027, 1, 20))
    assert lock() == 0
    for table in markets.iterdir():  # `make margin-tiers` was run again in between
        table.write_text("{  }")
    at(date(2027, 3, 2))  # the last day
    assert get() == trade() == 1 and docker.cmds == []
    assert capsys.readouterr().out.count("isn't over (UTC)") == 2
    at(date(2027, 3, 3))
    assert trade() == 1 and "valain.data_guard.new_days 1" in capsys.readouterr().out
    assert get() == 0 and "valain.validation.forward 1" in capsys.readouterr().out
    assert trade() == 0
    assert "Forward test 1: REHEARSAL" in capsys.readouterr().out
    assert trade() == 0
    assert "every figure is the same" in capsys.readouterr().out

    (test,) = locks.tests(home / "registry")
    (answer,) = test.answers
    assert test.state == "answered" and answer["decides"] and answer["trades"] == 30
    assert test.data is not None and answer["snapshot"] == test.data["snapshot"]
    runs = Registry(home / "registry" / "main" / "trials.jsonl").verify()
    replayed = [e["body"] for e in runs if e["body"].get("forward") == 1]
    assert [b["timerange"] for b in replayed] == [
        ["2027-02-01T00:00:00Z", "2027-03-03T00:00:00Z"]
    ] * 2
    assert count_exams(runs, []) == 0

    copies = stick / COPY.parent
    kept = [p for f in ("registry", "reports/forward") for p in (home / f).rglob("*.json*")]
    kept = [p for p in kept if p.suffix != ".lock" and p.name != "backup.json"]
    assert len(kept) == 1 + 2 + 2 + 2  # tests; market list and margin table; trials, bias; reports
    for path in kept:
        assert (copies / path.relative_to(home)).read_bytes() == path.read_bytes()
