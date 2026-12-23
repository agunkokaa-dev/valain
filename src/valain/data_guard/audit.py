"""Audit (P1.4): compare Freqtrade's download with the Binance Vision archive, row by row.

Writes one Markdown report per pair: rows only in one source, rows whose values differ, gaps in
both, and where trading ends (delisted pairs). Reads only data/raw, never data/holdout (Rule D2).
Run: python -m valain.data_guard.audit --freqtrade DIR --vision DIR --out DIR SYMBOL...
"""

from __future__ import annotations

import argparse
import re
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from valain.data_guard.dataset_hash import refuse_holdout
from valain.data_guard.universe import universe

OHLCV = ["open", "high", "low", "close", "volume"]
# (name, Freqtrade file suffix, Vision dataset, timeframe, compared columns)
DATASETS = [
    ("candles 1m", "1m-futures", "klines", "1m", OHLCV),
    ("candles 5m", "5m-futures", "klines", "5m", OHLCV),
    ("candles 1h", "1h-futures", "klines", "1h", OHLCV),
    ("mark price 1h", "1h-mark", "markPriceKlines", "1h", OHLCV[:4]),
    ("funding", "1h-funding_rate", "fundingRate", "", ["funding_rate"]),
]
STEP = {"1m": 60_000, "5m": 300_000, "1h": 3_600_000}
MINUTE = 60_000
LISTED = 10  # runs listed per kind in the report
_YEAR = re.compile(r"-(\d{4})-\d{2}(?:-\d{2})?\.zip$")

Run = tuple[int, int, int]  # first time, last time, rows


def fmt(t: int) -> str:
    return datetime.fromtimestamp(t / 1000, UTC).strftime("%Y-%m-%d %H:%M")


def year_ms(year: int) -> int:
    return int(datetime(year, 1, 1, tzinfo=UTC).timestamp() * 1000)


def empty(cols: list[str]) -> pl.DataFrame:
    return pl.DataFrame(schema={"time": pl.Int64, **dict.fromkeys(cols, pl.Float64)})


def read_zip(path: Path, dataset: str, cols: list[str]) -> pl.DataFrame:
    """One archive CSV as time + cols. Older files have no header row."""
    with zipfile.ZipFile(path) as zf:
        (name,) = zf.namelist()
        data = zf.read(name)
    funding = dataset == "fundingRate"
    raw = pl.read_csv(
        data, has_header=False, skip_rows=0 if data[:1].isdigit() else 1, infer_schema=False
    )
    idx = [0, 2] if funding else range(len(cols) + 1)
    df = raw.select(
        pl.col(raw.columns[i]).alias(n) for i, n in zip(idx, ["time", *cols], strict=True)
    ).cast({"time": pl.Int64, **dict.fromkeys(cols, pl.Float64)})
    if df.height and df["time"].max() >= 10**13:  # type: ignore[operator]
        raise ValueError(f"{path}: timestamps are not in milliseconds")
    if funding:  # calc_time carries a few ms of jitter, e.g. ...00:00:00.003
        df = df.with_columns((pl.col("time") + MINUTE // 2) // MINUTE * MINUTE)
    return df


def archive_files(vision: Path, symbol: str, dataset: str, tf: str) -> dict[int, list[Path]]:
    """The archive's files by year, for merge()."""
    by_year: dict[int, list[Path]] = {}
    # daily first, so it wins a conflict: monthly files can hold flat zero-volume filler candles
    # where daily and the API have real trades (BTCUSDT 1m 2023-11-10 15:06-16:45)
    for kind in ("daily", "monthly"):
        for p in sorted((vision / "futures/um" / kind / dataset / symbol / tf).glob("*.zip")):
            if not (m := _YEAR.search(p.name)):
                raise ValueError(f"unexpected archive file: {p}")
            by_year.setdefault(int(m[1]), []).append(p)
    return by_year


def merge(files: Sequence[Path], dataset: str, cols: list[str]) -> tuple[pl.DataFrame, int]:
    """The rows of these files, one per time, and at how many times the files disagree."""
    u = pl.concat([read_zip(p, dataset, cols) for p in files]).unique(maintain_order=True)
    one = u.unique("time", keep="first", maintain_order=True)
    return one, u.height - one.height


def runs(rows: pl.DataFrame, mask: pl.Expr) -> list[Run]:
    """Runs of rows next to each other in time order where mask holds."""
    r = rows.with_row_index("i").filter(mask)
    if r.is_empty():
        return []
    g = (
        r.with_columns(run=(pl.col("i").diff() != 1).fill_null(True).cum_sum())
        .group_by("run", maintain_order=True)
        .agg(a=pl.col("time").first(), b=pl.col("time").last(), n=pl.len())
    )
    return [(a, b, n) for a, b, n in g.select("a", "b", "n").iter_rows()]


def gaps(times: pl.Series, step: int) -> list[Run]:
    """Missing grid slots between sorted times."""
    d = pl.DataFrame({"t": times}).with_columns(p=pl.col("t").shift())
    d = d.filter(pl.col("t") - pl.col("p") > step)
    return [(p + step, t - step, (t - p) // step - 1) for t, p in d.select("t", "p").iter_rows()]


@dataclass
class Result:
    name: str
    tf: str
    cols: list[str]
    ft_file: bool
    rows: pl.DataFrame = field(repr=False)  # time, f, v: present in Freqtrade / Vision; d: differ
    conflicts: int = 0  # timestamps where Vision's monthly and daily files disagree
    differ: dict[str, int] = field(default_factory=dict)
    max_rel: dict[str, float] = field(default_factory=dict)
    examples: dict[str, list[tuple[int, float, float]]] = field(default_factory=dict)
    last_volume: dict[str, int] = field(default_factory=dict)  # "f" / "v" -> time


def audit_dataset(
    ft_path: Path, vision: Path, symbol: str, name: str, dataset: str, tf: str, cols: list[str]
) -> Result:
    """Compare one dataset, one year at a time to keep memory flat."""
    refuse_holdout(ft_path)
    ft_all = empty(cols)
    if ft_path.exists():
        ft_all = pl.read_ipc(ft_path).select(pl.col("date").cast(pl.Int64).alias("time"), *cols)
    by_year = archive_files(vision, symbol, dataset, tf)
    years = set(by_year)
    if ft_all.height:
        ts = ft_all["time"].sort()
        lo, hi = (datetime.fromtimestamp(t / 1000, UTC).year for t in (ts[0], ts[-1]))
        years |= set(range(lo, hi + 1))

    res = Result(name, tf, cols, ft_path.exists(), empty([]))
    res.differ, res.max_rel, res.examples = (
        dict.fromkeys(cols, 0),
        dict.fromkeys(cols, 0.0),
        {c: [] for c in cols},
    )
    presence = []
    for y in sorted(years):
        ft = ft_all.filter(pl.col("time").is_between(year_ms(y), year_ms(y + 1), closed="left"))
        vz = empty(cols)
        if by_year.get(y):
            vz, conflicts = merge(by_year[y], dataset, cols)
            res.conflicts += conflicts
        j = ft.with_columns(f=pl.lit(True)).join(
            vz.with_columns(v=pl.lit(True)), on="time", how="full", coalesce=True, suffix="_v"
        )
        both = j.filter(pl.col("f") & pl.col("v"))
        for c in cols:
            bad = both.filter(pl.col(c) != pl.col(f"{c}_v"))
            res.differ[c] += bad.height
            res.examples[c] += bad.sort("time").head(3).select("time", c, f"{c}_v").rows()
            rel = ((pl.col(c) - pl.col(f"{c}_v")).abs() / pl.col(f"{c}_v").abs()).max()
            res.max_rel[c] = max(res.max_rel[c], bad.select(rel).item() or 0.0)
        if "volume" in cols:
            for k, col in (("f", "volume"), ("v", "volume_v")):
                t = j.filter(pl.col(col) > 0)["time"].max()
                if t is not None:
                    res.last_volume[k] = max(res.last_volume.get(k, 0), int(t))  # type: ignore[arg-type]
        d = pl.any_horizontal(pl.col(c) != pl.col(f"{c}_v") for c in cols).fill_null(False)
        presence.append(j.select("time", pl.col("f", "v").fill_null(False), d.alias("d")))
    if presence:
        res.rows = pl.concat(presence).sort("time")
    else:
        res.rows = pl.DataFrame(schema={"time": pl.Int64, **dict.fromkeys("fvd", pl.Boolean)})
    for c in cols:
        res.examples[c] = sorted(res.examples[c])[:3]
    return res


def _span(rows: pl.DataFrame, col: str) -> str:
    t = rows.filter(pl.col(col))["time"]
    return f"{fmt(t.min())} → {fmt(t.max())}" if len(t) else "—"  # type: ignore[arg-type]


def _list(title: str, items: list[Run]) -> list[str]:
    if not items:
        return []
    out = [f"- {title}: {len(items)} run(s), {sum(n for *_, n in items):,} rows"]
    out += [f"  - {fmt(a)} → {fmt(b)} ({n:,})" for a, b, n in items[:LISTED]]
    if len(items) > LISTED:
        out.append(f"  - … {len(items) - LISTED} more")
    return out


def report(symbol: str, results: Sequence[Result]) -> str:
    lines = [
        f"# Audit {symbol}: Freqtrade download vs Binance Vision archive",
        "",
        "Generated by `valain.data_guard.audit` (P1.4). Vision data: personal use only "
        "(CC BY-NC-SA 4.0, Rule D5). Times are UTC open times; values compared exactly.",
        "",
        *(
            ["**This pair is delisted: its Freqtrade files were made from this same archive, so "]
            + ["agreement proves nothing (data-guard.md §12).**", ""]
            if (periods := universe().get(symbol)) and periods[-1].delisted
            else []
        ),
        "| Dataset | Freqtrade | Vision | Both | Only Freqtrade | Only Vision "
        "| Values differ | Gaps in both |",
        "|---|---|---|---|---|---|---|---|",
    ]
    details: list[str] = []
    for r in results:
        f, v = pl.col("f"), pl.col("v")
        nf, nv, nb = (int(r.rows.select(e.sum()).item()) for e in (f, v, f & v))
        only_f, only_v = runs(r.rows, f & ~v), runs(r.rows, v & ~f)
        holes = gaps(r.rows["time"], STEP[r.tf]) if r.tf else []
        ndiff = sum(r.differ.values())
        ft_cell = f"{nf:,}" if r.ft_file else "**no file**"
        lines.append(
            f"| {r.name} | {ft_cell} | {nv:,} | {nb:,} | {nf - nb:,} | {nv - nb:,} "
            f"| {ndiff:,} | {sum(n for *_, n in holes):,} |"
        )
        details += ["", f"## {r.name}", "", f"- Freqtrade: {_span(r.rows, 'f')}"]
        details.append(f"- Vision: {_span(r.rows, 'v')}")
        for k, who in (("f", "Freqtrade"), ("v", "Vision")):
            if k in r.last_volume:
                details.append(f"- Last candle with volume > 0 in {who}: {fmt(r.last_volume[k])}")
        if r.conflicts:
            details.append(f"- Vision monthly and daily files disagree at {r.conflicts} timestamps")
        for c in r.cols:
            if r.differ[c]:
                ex = ", ".join(f"{fmt(t)} {a} vs {b}" for t, a, b in r.examples[c])
                details.append(
                    f"- `{c}` differs in {r.differ[c]:,} rows, max relative diff "
                    f"{r.max_rel[c]:.3g} (e.g. {ex})"
                )
        details += _list("Values differ", runs(r.rows, pl.col("d")))
        details += _list("Only in Freqtrade", only_f)
        details += _list("Only in Vision", only_v)
        details += _list("Gaps in both", holes)
    return "\n".join(lines + details) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--freqtrade", type=Path, required=True, help="Freqtrade futures data dir")
    ap.add_argument("--vision", type=Path, required=True, help="Binance Vision download dir")
    ap.add_argument("--out", type=Path, required=True, help="report dir")
    ap.add_argument("symbols", nargs="+", help="Binance symbols, e.g. BTCUSDT")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    for symbol in args.symbols:
        if not symbol.endswith("USDT"):
            ap.error(f"{symbol}: only USDT-margined symbols are supported")
        pair = symbol.removesuffix("USDT") + "_USDT_USDT"
        results = [
            audit_dataset(
                args.freqtrade / f"{pair}-{suffix}.feather", args.vision, symbol, name, ds, tf, cols
            )
            for name, suffix, ds, tf, cols in DATASETS
        ]
        path = args.out / f"{symbol}.md"
        path.write_text(report(symbol, results), encoding="utf-8", newline="\n")
        print(f"{symbol}: {path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
