"""L.8: the days of a forward test are downloaded into a folder of their own, and only frozen if
nothing is missing (docs/spec/forward.md §3). A stand-in for Docker writes made-up files."""

import json
import re
import subprocess
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from futures_data import H, M, clean, read, write
from test_forward import CONFIG, B, rehearsal

from valain.data_guard.dataset_hash import dataset_hash
from valain.data_guard.new_days import freeze_days, main
from valain.data_guard.snapshot import KINDS, verify_snapshot
from valain.engine.freqtrade_adapter import COMPOSE
from valain.registry import forward, trials
from valain.registry.backup import COPY, Backup
from valain.registry.forward import Forward

DAY = 24 * H
FIRST, LAST = date(2027, 1, 31), date(2027, 3, 2)  # with the day of candles before the first trade
START, END = (
    int(datetime(2027, m, d, tzinfo=UTC).timestamp() * 1000) for m, d in ((1, 31), (3, 3))
)
OVER = datetime(2027, 3, 3, tzinfo=UTC)
COINS = ["BTCUSDT", "SOLUSDT"]


@pytest.fixture(scope="module")
def whole(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """What Freqtrade may bring: every day of the test, and a day more at both ends."""
    folder = tmp_path_factory.mktemp("whole")
    for coin in ("BTC", "SOL"):
        clean(folder, f"{coin}_USDT_USDT", 33, START - DAY, sigma=0.0005)
    return folder


class Docker:
    """Stands in for subprocess.run: puts these files into the mounted folder."""

    def __init__(self, files: Path) -> None:
        self.files, self.code, self.cmds = files, 0, list[list[str]]()
        # What is wrong with the next download: a part of a file name, and the rows that it has
        self.wrong: dict[str, Callable[[pl.DataFrame], pl.DataFrame]] = {}

    def __call__(self, cmd: list[str], **_: Any) -> subprocess.CompletedProcess[bytes]:
        self.cmds.append(cmd)
        folder = Path(cmd[cmd.index("-v") + 1].removesuffix(":/ft/forward"))
        for path in self.files.iterdir():
            rows = read(path)
            for name, change in self.wrong.items():
                rows = change(rows) if name in path.name else rows
            target = folder / "futures" / path.name
            if rows.columns:
                write(target, rows)
            else:
                target.unlink(missing_ok=True)
        return subprocess.CompletedProcess(cmd, self.code)


@pytest.fixture
def docker(whole: Path, monkeypatch: pytest.MonkeyPatch) -> Docker:
    docker = Docker(whole)
    monkeypatch.setattr(subprocess, "run", docker)
    return docker


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project folder with test 1 locked, one day after its end. Its raw data and its holdout
    are no data at all, so whoever read them would fail."""
    at(monkeypatch, datetime(2027, 1, 20, tzinfo=UTC))
    Forward(tmp_path / "registry" / "forward.jsonl").lock(rehearsal())
    for name in ("raw/binance/futures", "holdout/abc/futures"):
        (tmp_path / "data" / name).mkdir(parents=True)
        (tmp_path / "data" / name / "BTC_USDT_USDT-1m-futures.feather").write_text("closed")
    at(monkeypatch, OVER)
    return tmp_path


def at(monkeypatch: pytest.MonkeyPatch, time: datetime) -> None:
    monkeypatch.setattr(trials, "now", lambda: time)


def get(home: Path, number: int = 1) -> int:
    return main([str(number), "--home", str(home)])


def files(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*.*")}


def without(start: int, end: int) -> Callable[[pl.DataFrame], pl.DataFrame]:
    """A download without the rows from START + start until START + end."""
    return lambda rows: rows.filter(
        ~pl.col("date").is_between(START + start, START + end, closed="left")
    )


def test_the_days_of_a_test_are_downloaded_cut_and_frozen(
    home: Path,
    docker: Docker,
    capsys: pytest.CaptureFixture[str],
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    stick = tmp_path_factory.mktemp("stick")
    Backup(home).choose(str(stick))
    closed = files(home / "data")
    assert get(home) == 0
    (snapshot,) = (p for p in (home / "data" / "snapshots").iterdir() if p.is_dir())
    verify_snapshot(snapshot)
    for folder in (snapshot, snapshot / "futures"):  # on Linux the engine is another user
        assert folder.stat().st_mode & 0o055 == 0o055
    assert {p.name for p in (snapshot / "futures").iterdir()} == {
        f"{coin}_USDT_USDT-{kind}.feather" for coin in ("BTC", "SOL") for kind in KINDS
    }
    last = {"1m": END - M, "5m": END - 5 * M, "1h": END - H}
    for path in (snapshot / "futures").iterdir():
        time = read(path)["date"]  # the download had a day more at both ends
        kind = path.stem.split("-", 1)[1]
        end = END - 8 * H if "funding" in kind else last[kind[:2]]
        assert (time[0], time[-1]) == (START, end), path.name
    record = snapshot.with_name(f"{snapshot.name}.json")
    assert json.loads(record.read_text("utf-8")) == {
        "snapshot": dataset_hash(snapshot),
        "hash_scheme": "valain-dataset-v1",
        "pairs": dict.fromkeys(COINS, "2027-01-31 00:00"),
        "warnings": {"BTCUSDT": [], "SOLUSDT": []},
        "forward": True,
    }
    assert '\n  "forward": true' in record.read_text("utf-8")  # what `make listing` looks for
    (test,) = forward.tests(home / "registry")
    assert test.data == {"number": 1, "snapshot": snapshot.name} and test.state == "has data"
    out = capsys.readouterr().out
    assert str(snapshot) in out and "Backup: done\n" in out
    assert "uv run python -m valain.validation.forward 1\n" in out
    copy = stick / COPY / "forward.jsonl"
    assert copy.read_bytes() == (home / "registry" / "forward.jsonl").read_bytes()
    # The other days were neither read (they are no data) nor changed.
    now = files(home / "data")
    assert {name: now[name] for name in closed} == closed and len(closed) == 2
    assert {n.split("/")[0] for n in now.keys() - closed.keys()} == {"forward", "snapshots"}


def test_the_container_gets_the_coins_and_days_of_the_lock_and_one_folder(
    home: Path, docker: Docker
) -> None:
    assert get(home) == 0
    (cmd,) = docker.cmds
    assert cmd == [
        *("docker", "compose", "-f", str(COMPOSE), "run", "--rm", "-T"),
        *("-v", f"{home.resolve() / 'data' / 'forward' / '1'}:/ft/forward", "new-days"),
        *("--config", "/ft/config/binance-futures.json", "--datadir", "/ft/forward"),
        *("--include-inactive-pairs", "-t", "1m", "5m", "1h"),
        *("--timerange", "20270131-20270303", "--pairs", "BTC/USDT:USDT", "SOL/USDT:USDT"),
    ]


def test_what_is_refused_before_the_download(
    home: Path,
    docker: Docker,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def refused(why: str, number: int = 1) -> None:
        before = files(home)
        assert get(home, number) == 1
        out = capsys.readouterr().out
        assert out.startswith("ERROR: ") and why in out, out
        assert files(home) == before and docker.cmds == []
        assert not (home / "data" / "forward").exists()

    refused("there is no forward test 2", 2)
    refused("number can't be 0", 0)
    at(monkeypatch, datetime(2027, 3, 2, 23, 59, 59, tzinfo=UTC))
    refused("the last day of forward test 1, 2027-03-02, isn't over (UTC)")
    at(monkeypatch, datetime(2027, 1, 20, tzinfo=UTC))
    log = Forward(home / "registry" / "forward.jsonl")
    log.lock(rehearsal(number=2, made_up=True))
    log.lock(rehearsal(number=3))
    log.stop(3, "a mistake")
    at(monkeypatch, OVER)
    refused("forward test 2 is on made-up data", 2)
    refused("forward test 3 was stopped", 3)
    log.data(1, B)
    refused("forward test 1 has its data already")
    log.path.write_bytes(log.path.read_bytes()[:-1])
    refused("the last line is incomplete")
    assert main(["1", "--home", str(home / "nowhere")]) == 1
    assert "there is no folder" in capsys.readouterr().out


GONE = without(-DAY, 40 * DAY)


@pytest.mark.parametrize(
    ("wrong", "said"),
    [
        ({"SOL": lambda _: pl.DataFrame()}, [f"SOL_USDT_USDT-{k}.feather" for k in KINDS]),
        ({"BTC_USDT_USDT-1h-mark": lambda _: pl.DataFrame()}, ["there is no such file"]),
        ({"BTC_USDT_USDT-1m": GONE}, ["no rows on 2027-01-31 to 2027-03-02"]),
        ({"-1m-": without(-DAY, DAY)}, ["no rows on 2027-01-31\n"] * 2),
        ({"-5m-": without(3 * DAY, 4 * DAY)}, ["no rows on 2027-02-03\n"] * 2),
        ({"BTC_USDT_USDT-1h-futures": without(30 * DAY, 40 * DAY)}, ["no rows on 2027-03-02\n"]),
        ({"SOL_USDT_USDT-1h-mark": without(5 * DAY, 7 * DAY)}, ["2027-02-05 to 2027-02-06\n"]),
        ({"SOL_USDT_USDT-1h-funding": without(DAY, 2 * DAY)}, ["no rows on 2027-02-01\n"]),
        (
            {"BTC_USDT_USDT-1m": without(DAY - H, 2 * DAY + H), "SOL_USDT_USDT-5m": GONE},
            ["no rows on 2027-02-01\n", "no rows on 2027-01-31 to 2027-03-02\n"],
        ),
        (
            {"BTC_USDT_USDT-1m": without(-DAY, M)},
            ["starts at 2027-01-31 00:01, not at 2027-01-31 00:00"],
        ),
        (
            {"BTC_USDT_USDT-1h-mark": without(30 * DAY + 23 * H, 40 * DAY)},
            ["ends at 2027-03-02 22:00, not at 2027-03-02 23:00"],
        ),
        (
            {"BTC_USDT_USDT-5m": lambda rows: pl.concat([rows, rows[1000:1001]]).sort("date")},
            ["BTCUSDT, candles 5m: duplicate timestamp, on 2027-02-02"],
        ),
        (  # what the exchange may send after a delisting
            {
                "BTC_USDT_USDT-1m": lambda rows: rows.with_columns(
                    volume=pl.when(pl.col("date") < END - 2 * DAY).then("volume").otherwise(0.0)
                )
            },
            ["zero-volume run of a day or more up to the end of the data, on 2027-03-01 to 2027-"],
        ),
    ],
)
def test_nothing_is_frozen_if_a_coin_or_a_day_is_missing(
    home: Path,
    docker: Docker,
    capsys: pytest.CaptureFixture[str],
    wrong: dict[str, Callable[[pl.DataFrame], pl.DataFrame]],
    said: list[str],
) -> None:
    docker.wrong = wrong
    before = (home / "registry" / "forward.jsonl").read_bytes()
    assert get(home) == 1
    out = capsys.readouterr().out
    assert "ERROR: the data isn't complete, or it is wrong. Nothing was frozen.\n- " in out
    lines = [line for line in out.splitlines(keepends=True) if line.startswith("- ")]
    assert len(lines) == len(said), out
    for line, words in zip(lines, said, strict=True):
        assert words in line and re.match("- (BTC|SOL)USDT, ", line)
    assert "Run the same command again" in out and "delisted during the test" in out
    assert str(home.resolve() / "data" / "forward" / "1") in out
    assert not (home / "data" / "snapshots").exists()
    assert (home / "registry" / "forward.jsonl").read_bytes() == before
    docker.wrong = {}  # the next download is complete
    assert get(home) == 0


def test_a_shorter_hole_is_a_warning_in_the_record(home: Path, docker: Docker) -> None:
    docker.wrong = {"BTC_USDT_USDT-1m": without(5 * H, 6 * H)}
    assert get(home) == 0
    (record,) = (home / "data" / "snapshots").glob("*.json")
    gap = {"dataset": "candles 1m", "check": "gap (missing candles)", "rows": 60}
    assert json.loads(record.read_text("utf-8"))["warnings"] == {"BTCUSDT": [gap], "SOLUSDT": []}


def test_a_broken_file_and_a_failed_download(
    home: Path,
    docker: Docker,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def broken(cmd: list[str], **more: Any) -> subprocess.CompletedProcess[bytes]:
        done = docker(cmd, **more)
        path = home / "data" / "forward" / "1" / "futures" / "SOL_USDT_USDT-5m-futures.feather"
        path.write_bytes(path.read_bytes()[:5000])
        return done

    monkeypatch.setattr(subprocess, "run", broken)
    assert get(home) == 1
    assert "SOL_USDT_USDT-5m-futures.feather: the file is broken" in capsys.readouterr().out

    monkeypatch.setattr(subprocess, "run", docker)
    docker.code = 1
    assert get(home) == 1
    assert "ERROR: the download failed, see the messages above" in capsys.readouterr().out

    def nothing(*_: object, **__: object) -> None:
        raise FileNotFoundError("docker")

    monkeypatch.setattr(subprocess, "run", nothing)
    assert get(home) == 1
    assert "ERROR: Docker isn't installed" in capsys.readouterr().out
    assert forward.tests(home / "registry")[0].data is None
    assert not (home / "data" / "snapshots").exists()


def test_two_tests_can_share_one_snapshot(
    home: Path, docker: Docker, monkeypatch: pytest.MonkeyPatch
) -> None:
    at(monkeypatch, datetime(2027, 1, 20, tzinfo=UTC))
    log = Forward(home / "registry" / "forward.jsonl")
    log.lock(rehearsal(number=2, config=CONFIG | {"pairs": COINS[::-1]}))
    log.lock(rehearsal(number=3))
    at(monkeypatch, OVER)
    assert get(home) == 0
    folder = home / "data" / "snapshots"
    before = files(folder)
    # The second download brings other rows around the days.
    docker.wrong = {"": without(-DAY, 0)}
    assert get(home, 2) == 0
    one, two, _ = forward.tests(home / "registry")
    assert one.data and two.data and one.data["snapshot"] == two.data["snapshot"]
    assert files(folder) == before and len(list(folder.iterdir())) == 2
    assert {p.name for p in (home / "data" / "forward").iterdir()} == {"1", "2"}

    # One that was changed since is not taken.
    path = folder / one.data["snapshot"] / "futures" / "BTC_USDT_USDT-1h-mark.feather"
    write(path, read(path)[:-1])
    assert get(home, 3) == 1
    assert forward.tests(home / "registry")[2].data is None


def test_a_file_that_lay_there_before_is_never_frozen(
    home: Path, docker: Docker, whole: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Freqtrade only adds to a file that is there, wherever it came from."""
    folder, name = home / "data" / "forward" / "1" / "futures", "SOL_USDT_USDT-1h-mark.feather"
    folder.mkdir(parents=True)
    (folder / name).write_bytes((whole / name).read_bytes())
    docker.wrong = {"SOL_USDT_USDT-1h-mark": lambda rows: rows.select()}  # the download misses it
    assert get(home) == 1
    assert "SOL" in capsys.readouterr().out and not (home / "data" / "snapshots").exists()
    docker.wrong = {}
    assert get(home) == 0


@pytest.mark.parametrize("place", [(Path, "write_text"), (Path, "rename"), (Forward, "data")])
def test_after_a_crash_the_same_command_simply_works(
    home: Path,
    docker: Docker,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    place: tuple[type, str],
) -> None:
    def stop(*_: object, **__: object) -> None:
        raise OSError("the power is gone")

    with monkeypatch.context() as patch:
        patch.setattr(*place, stop)
        assert get(home) == 1
    assert "the power is gone" in capsys.readouterr().out
    assert forward.tests(home / "registry")[0].data is None
    assert get(home) == 0
    folder = home / "data" / "snapshots"
    (test,) = forward.tests(home / "registry")
    assert test.data is not None
    name = test.data["snapshot"]
    assert sorted(p.name for p in folder.iterdir()) == [name, f"{name}.json"]


def test_made_up_days_say_so(tmp_path: Path, whole: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    whole.copy(raw / "futures")
    snapshots = tmp_path / "snapshots"
    snapshot = freeze_days(raw, COINS, FIRST, LAST, snapshots, made_up=True)
    record = json.loads(snapshot.with_name(f"{snapshot.name}.json").read_text("utf-8"))
    assert (record["forward"], record["made_up"]) == (True, True)
    with pytest.raises(ValueError, match="exists already, but not with made_up=False"):
        freeze_days(raw, COINS, FIRST, LAST, snapshots)
    assert freeze_days(raw, COINS, FIRST, LAST, snapshots, made_up=True) == snapshot


def test_the_way_a_download_splits_its_rows_changes_nothing(tmp_path: Path) -> None:
    """Freqtrade writes a long file in pieces. Two tests with the same days need the same bytes."""
    days, found = (date(2027, 1, 31), date(2027, 4, 30)), set()  # polars splits from 122,880 rows
    clean(tmp_path / "all", "BTC_USDT_USDT", 91, START - DAY)
    for n, rows in ((0, 65_536), (1, 10_000)):
        folder = tmp_path / str(n) / "futures"
        folder.mkdir(parents=True)
        for path in (tmp_path / "all").iterdir():
            pl.read_ipc(path)[n:].write_ipc(folder / path.name, record_batch_size=rows)
        raw, snapshots = tmp_path / str(n), tmp_path / "snapshots" / str(n)
        found |= {freeze_days(raw, ["BTCUSDT"], *days, snapshots, made_up=True).name}
    assert len(found) == 1


def test_no_day_of_the_holdout_is_ever_taken(tmp_path: Path) -> None:
    futures = clean(tmp_path / "raw" / "futures", "BTC_USDT_USDT", 4, START - 32 * DAY)
    first = int(datetime(2027, 1, 1, tzinfo=UTC).timestamp() * 1000)
    assert read(futures / "BTC_USDT_USDT-1m-futures.feather")["date"][0] < first
    raw, snapshots = tmp_path / "raw", tmp_path / "snapshots"
    days = date(2026, 12, 31), date(2027, 1, 2)
    with pytest.raises(ValueError, match="no days before 2027-01-01"):
        freeze_days(raw, ["BTCUSDT"], *days, snapshots, made_up=True)
    assert not snapshots.exists()
    days = date(2027, 1, 1), date(2027, 1, 2)
    snapshot = freeze_days(raw, ["BTCUSDT"], *days, snapshots, made_up=True)
    for path in (snapshot / "futures").iterdir():
        assert read(path)["date"][0] == first
