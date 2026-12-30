"""New days (L.8): get the days of one locked forward test, check them and freeze them.

Freqtrade downloads them into data/forward/<number>/, a folder of their own. A missing coin or day
stops the command, and then nothing is frozen. It never reads or writes data/raw or data/holdout.
Only the human runs it (Rule D2, D-046). Rules: docs/spec/forward.md §3.
Run: python -m valain.data_guard.new_days NUMBER
"""

import argparse
import io
import shutil
import sys
import tempfile
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import polars as pl

from valain import engine
from valain.data_guard.audit import fmt, gaps
from valain.data_guard.dataset_hash import SCHEME, dataset_hash, refuse_holdout
from valain.data_guard.holdout import HOLDOUT_END, _time_ms
from valain.data_guard.quality import DAY, STEP, check_pair
from valain.data_guard.snapshot import KINDS, store, warnings
from valain.registry import trials
from valain.registry.forward import ROOT, Forward, _back_up, _problem, tests

WRONG = "the data isn't complete, or it is wrong. Nothing was frozen."
ADVICE = """\
Run the same command again: it downloads everything once more.
If a coin was delisted during the test, nobody can download its days any more, and the test can have
no answer. Then end it: uv run python -m valain.registry.forward stop NUMBER --why "..." --go
"""


def _cut(source: Path, target: Path, kind: str, start: int, end: int) -> list[str]:
    """Copy the rows from start until end (ms), and say what is missing in them."""
    if not source.is_file():
        return ["there is no such file"]
    try:
        rows, time = pl.read_ipc(source), _time_ms(source)
    except pl.exceptions.PolarsError as e:
        return [f"the file is broken: {e}"]
    inside = time.is_between(start, end, closed="left")
    # In one chunk: how Freqtrade had split the rows changes the bytes, and so the hash.
    rows.filter(inside).rechunk().write_ipc(target)
    time = time.filter(inside)
    days = (time // DAY * DAY).unique().sort()
    if holes := gaps(pl.Series([start - DAY, *days, end]), DAY):
        return [f"no rows on {_days(a, b)}" for a, b, _ in holes]
    if kind == "1h-funding_rate":  # events, not candles: any time of the day is right
        return []
    time = time.sort()
    first, last, final = time[0], time[-1], end - STEP[kind.split("-")[0]]
    late = [f"starts at {fmt(first)}, not at {fmt(start)}"] if first != start else []
    return late + ([f"ends at {fmt(last)}, not at {fmt(final)}"] if last != final else [])


def _days(first: int, last: int) -> str:
    a, b = fmt(first)[:10], fmt(last)[:10]
    return a if a == b else f"{a} to {b}"


def freeze_days(
    raw: Path, coins: Sequence[str], first: date, last: date, snapshots: Path, made_up: bool = False
) -> Path:
    """Freeze the days from first to last (UTC, both included) of raw/futures, for forward tests.

    made_up: for synthetic data only, as in snapshot.freeze().
    """
    start, stop = (datetime(d.year, d.month, d.day, tzinfo=UTC) for d in (first, last))
    if start < HOLDOUT_END:
        raise ValueError(f"a forward test has no days before {HOLDOUT_END:%Y-%m-%d} (D-036)")
    refuse_holdout(raw / "futures")
    a, b = (int(t.timestamp()) * 1000 for t in (start, stop + timedelta(days=1)))
    problems, issues = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        # Only its owner may open tmp itself, and a copy of it would keep that. Freqtrade is another
        # user in its container, so on Linux it would find no data.
        days = Path(tmp) / "days"
        cut = days / "futures"
        cut.mkdir(parents=True)
        for coin in sorted(coins):
            pair = coin.removesuffix("USDT") + "_USDT_USDT"
            files = {f"{pair}-{kind}.feather": kind for kind in KINDS}
            missing = [
                f"{coin}, {name}: {problem}"
                for name, kind in files.items()
                for problem in _cut(raw / "futures" / name, cut / name, kind, a, b)
            ]
            issues[coin] = [] if missing else check_pair(cut, coin)
            problems += missing + [
                f"{coin}, {i.dataset}: {i.check}"
                + (f", on {_days(i.where[0][0], i.where[-1][1])}" if i.where else "")
                for i in issues[coin]
                if i.severity == "ERROR"
            ]
        if problems:
            raise ValueError("\n- ".join([WRONG, *problems]) + "\n" + ADVICE.rstrip())
        doc = {
            "snapshot": dataset_hash(days),
            "hash_scheme": SCHEME,
            "pairs": dict.fromkeys(issues, fmt(a)),
            "warnings": warnings(issues),
            "forward": True,
            **({"made_up": True} if made_up else {}),
        }
        return store(days, snapshots, doc)


def new_days(home: Path, number: int) -> Path:
    """The whole way for one test, up to its data line."""
    registry = home / "registry"
    found = tests(registry)
    # What the line will be checked for in the end is asked before anything is downloaded.
    line = {"number": number, "snapshot": "0" * 64}
    time = f"{trials.now():%Y-%m-%dT%H:%M:%SZ}"
    if problem := _problem({"event": "data", "time": time, "body": line}, found):
        raise ValueError(problem)
    lock = found[number - 1].lock
    if lock["made_up"]:
        raise ValueError(f"forward test {number} is on made-up data: nobody can download that")
    coins = lock["config"]["pairs"]
    first, last = (date.fromisoformat(d) for d in (lock["data_from"], lock["days"][1]))
    folder = home / "data" / "forward" / str(number)
    if folder.exists():  # Freqtrade would only add to what lies there, wherever that came from
        shutil.rmtree(folder)
    print(f"Downloading {', '.join(coins)}, {first} to {last}, into {folder}", flush=True)
    engine.download_days(coins, first, last, folder)
    snapshot = freeze_days(folder, coins, first, last, home / "data" / "snapshots")
    Forward(registry / "forward.jsonl").data(number, snapshot.name)
    return snapshot


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Download the days of one locked forward test, check them and freeze them."
    )
    ap.add_argument("number", type=int, help="the number of the forward test")
    ap.add_argument("--home", type=Path, default=ROOT, help="project folder")
    args = ap.parse_args(argv)
    home = args.home.resolve()
    try:
        if not home.is_dir():
            raise ValueError(f"there is no folder {home}")
        snapshot = new_days(home, args.number)
        print(f"Forward test {args.number} has its data: {snapshot}")
        print(f"Next, let it trade them: uv run python -m valain.validation.forward {args.number}")
        _back_up(home)
    except (OSError, RuntimeError, ValueError) as e:
        print(f"ERROR: {e}")
        return 1
    return 0


if __name__ == "__main__":
    for out in (sys.stdout, sys.stderr):
        if isinstance(out, io.TextIOWrapper):  # a file or a pipe on Windows may not know "≥"
            out.reconfigure(errors="replace")
    raise SystemExit(main())
