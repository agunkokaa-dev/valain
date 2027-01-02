"""Freeze a snapshot (P2.6): the only data Freqtrade may read (Rules D1, D3).

freeze() takes Freqtrade's raw download, trims each pair to the time where mark price exists,
drops the holdout period, runs the quality checks and stores the result as
<snapshots>/<dataset hash>/, with <dataset hash>.json next to it. That record also holds the
hash of the holdout half, fixed before any research starts.

Cutting the real holdout (--cut-holdout) is for the human only (Rule D2).
Rules: docs/spec/data-guard.md §11.
Run: python -m valain.data_guard.snapshot --raw DIR --snapshots DIR SYMBOL...
"""

import argparse
import json
import shutil
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import polars as pl

from valain.data_guard.audit import fmt
from valain.data_guard.dataset_hash import SCHEME, dataset_hash, refuse_holdout
from valain.data_guard.holdout import HOLDOUT_START, check_no_holdout, split_folder
from valain.data_guard.quality import Issue, check_pair

KINDS = ["1m-futures", "5m-futures", "1h-futures", "1h-mark", "1h-funding_rate"]


def _trim(raw: Path, symbol: str, out: Path) -> str:
    """Copy one pair from its first mark candle on: Freqtrade drops funding before it (§6)."""
    refuse_holdout(raw / "futures")
    pair = symbol.removesuffix("USDT") + "_USDT_USDT"
    names = [f"{pair}-{kind}.feather" for kind in KINDS]
    if missing := [n for n in names if not (raw / "futures" / n).is_file()]:
        raise ValueError(f"{symbol}: no data in {raw}: {', '.join(missing)} (Rule D4)")
    ms = pl.col("date").cast(pl.Int64)
    mark = pl.read_ipc(raw / "futures" / f"{pair}-1h-mark.feather").select(ms)["date"]
    if mark.is_empty():
        raise ValueError(f"{symbol}: the mark-price file is empty")
    start = int(mark.min())  # type: ignore[arg-type]
    out.mkdir(parents=True, exist_ok=True)
    for name in names:
        pl.read_ipc(raw / "futures" / name).filter(ms >= start).write_ipc(out / name)
    return fmt(start)


def verify_snapshot(path: Path) -> None:
    """Raise unless the folder still matches its name and holds no holdout rows."""
    if (found := dataset_hash(path)) != path.name:
        raise ValueError(f"{path} was changed after freezing: its hash is now {found} (Rule D3)")
    check_no_holdout(path)


def warnings(issues: Mapping[str, Sequence[Issue]]) -> dict[str, list[dict[str, Any]]]:
    """What the record of a snapshot says about its data, by pair."""
    return {
        s: [{"dataset": i.dataset, "check": i.check, "rows": i.rows} for i in issues[s]]
        for s in issues
    }


def store(data: Path, snapshots: Path, doc: Mapping[str, Any]) -> Path:
    """Copy the checked data to snapshots/<hash>, and then write its record: doc.

    If both are there already, they are only checked. doc["snapshot"] is the hash.
    """
    name: str = doc["snapshot"]
    target, record = snapshots / name, snapshots / f"{name}.json"
    if target.exists() and record.exists():
        verify_snapshot(target)
        before = json.loads(record.read_text("utf-8"))
        for key in ("made_up", "forward"):
            if before.get(key, False) != (now := doc.get(key, False)):
                raise ValueError(f"snapshot {name} exists already, but not with {key}={now}")
        return target
    if not target.exists():  # it does if the freeze was interrupted before the record
        part = snapshots / f"{name}.part"
        shutil.rmtree(part, ignore_errors=True)  # from an interrupted freeze
        shutil.copytree(data, part)
        if dataset_hash(part) != name:
            raise OSError(f"{part} was not copied correctly")
        part.rename(target)
    verify_snapshot(target)
    new = snapshots / f"{name}.json.part"  # half a record would stop every later command
    new.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")
    new.replace(record)
    return target


def freeze(
    raw: Path,
    symbols: Sequence[str],
    snapshots: Path,
    cut_holdout: Path | None = None,
    made_up: bool = False,
) -> Path:
    """Freeze raw into snapshots/<hash>. With cut_holdout, also write the holdout there.

    made_up: for synthetic data only. The record says so, and its runs never count (Rule I2).
    """
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        starts = {s: _trim(raw, s, t / "trimmed" / "futures") for s in sorted(set(symbols))}
        split_folder(t / "trimmed", t / "research", t / "late")
        issues = {s: check_pair(t / "research" / "futures", s) for s in starts}
        errors = [
            f"{s}: {i.dataset}: {i.check}"
            for s in issues
            for i in issues[s]
            if i.severity == "ERROR"
        ]
        if errors:
            raise ValueError("quality check failed, nothing frozen: " + "; ".join(errors))

        name = dataset_hash(t / "research")
        doc = {
            "snapshot": name,
            "holdout": dataset_hash(t / "late"),
            "holdout_start": f"{HOLDOUT_START:%Y-%m-%d %H:%M}",
            "hash_scheme": SCHEME,
            "pairs": starts,
            "warnings": warnings(issues),
            **({"made_up": True} if made_up else {}),
        }
        target = store(t / "research", snapshots, doc)
        before = json.loads((snapshots / f"{name}.json").read_text("utf-8"))
        if before["holdout"] != doc["holdout"]:
            raise ValueError(
                f"{raw} has the same research data as snapshot {name}, but a "
                "different holdout period: it changed since the freeze"
            )
        if cut_holdout is not None:
            shutil.copytree(t / "late", cut_holdout / name)  # fails if it exists already
    return target


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--raw", type=Path, required=True, help="Freqtrade download (has futures/)")
    ap.add_argument("--snapshots", type=Path, required=True, help="where snapshots are stored")
    ap.add_argument(
        "--cut-holdout",
        type=Path,
        metavar="DIR",
        help="HUMAN ONLY (Rule D2): also write the holdout to DIR/<snapshot hash>",
    )
    ap.add_argument("symbols", nargs="+", help="Binance symbols, e.g. BTCUSDT")
    args = ap.parse_args(argv)
    try:
        path = freeze(args.raw, args.symbols, args.snapshots, args.cut_holdout)
    except (ValueError, OSError) as e:
        print(f"ERROR: {e}", flush=True)
        return 1
    print(f"snapshot: {path}", flush=True)
    if args.cut_holdout is not None:
        print("holdout: cut. Don't open it before the final test.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
