"""Quality checks (P2.1) on Freqtrade-format data: gaps, duplicates, zero-volume and outlier
candles, plus the funding and timeframe problems found in P1.4 and P1.5.

ERROR: the data is corrupt, or Freqtrade would silently mishandle it. The command exits 1.
WARN: a market or exchange quirk that a snapshot must record (gaps, zero volume, outliers).
Rules: docs/spec/data-guard.md §7. Reads only the given folder, never data/holdout (Rule D2).
Run: python -m valain.data_guard.quality --data DIR --out DIR SYMBOL...
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import polars as pl

from valain.data_guard.audit import Run, fmt, gaps, runs
from valain.data_guard.dataset_hash import refuse_holdout

STEP = {"1m": 60_000, "5m": 300_000, "1h": 3_600_000}
DAY = 86_400_000
PRICES = ["open", "high", "low", "close"]
OUTLIER_K = 20.0  # a move more than K times the median move of the previous day ...
OUTLIER_MIN = 0.03  # ... and more than 3 % (log), so quiet markets don't flag ordinary moves
LISTED = 10  # runs listed per issue in the report
TRAILING = "zero-volume run of a day or more up to the end of the data"
PAUSE = "zero-volume run of a day or more"


@dataclass(frozen=True)
class Issue:
    severity: str  # "ERROR" or "WARN"
    dataset: str
    check: str
    where: tuple[Run, ...] = ()
    detail: str = ""

    @property
    def rows(self) -> int:
        return sum(n for *_, n in self.where)


def load(path: Path, cols: list[str]) -> pl.DataFrame | None:
    refuse_holdout(path)
    if not path.exists():
        return None
    return pl.read_ipc(path).select(pl.col("date").cast(pl.Int64).alias("time"), *cols)


def flag(df: pl.DataFrame, sev: str, name: str, check: str, mask: pl.Expr) -> list[Issue]:
    where = tuple(runs(df, mask.fill_null(False)))
    return [Issue(sev, name, check, where)] if where else []


def check_series(df: pl.DataFrame, name: str, step: int, volume: bool) -> list[Issue]:
    """Candles or mark price. Structural errors first; the WARN checks assume clean data."""
    if df.is_empty():
        return [Issue("ERROR", name, "empty file")]
    num = PRICES + (["volume"] if volume else [])
    h, lo, o, c, t = (pl.col(x) for x in ("high", "low", "open", "close", "time"))
    errors = [
        *flag(
            df,
            "ERROR",
            name,
            "missing or non-finite value",
            pl.any_horizontal((~pl.col(x).is_finite()).fill_null(True) for x in num),
        ),
        *flag(df, "ERROR", name, "price <= 0", pl.any_horizontal(pl.col(x) <= 0 for x in PRICES)),
        *flag(
            df,
            "ERROR",
            name,
            "high below open/close or low above it",
            (h < pl.max_horizontal(o, c)) | (lo > pl.min_horizontal(o, c)),
        ),
        *flag(df, "ERROR", name, "timestamp off the candle grid", t % step != 0),
        *flag(df, "ERROR", name, "duplicate timestamp", t.is_duplicated()),
        *flag(df, "ERROR", name, "timestamps not sorted", t.diff() < 0),
    ]
    if volume:
        errors += flag(df, "ERROR", name, "negative volume", pl.col("volume") < 0)
    if errors:
        return errors

    out: list[Issue] = []
    if holes := gaps(df["time"], step):
        out.append(Issue("WARN", name, "gap (missing candles)", tuple(holes)))
    zero = runs(df, pl.col("volume") == 0) if volume else []
    if zero and zero[-1][1] == df["time"][-1] and zero[-1][2] * step >= DAY:
        # ghost candles after a delisting (§2.1): not real prices
        out.append(
            Issue(
                "ERROR",
                name,
                TRAILING,
                (zero.pop(),),
                "trading stopped: cut the series at the last candle with volume",
            )
        )
    # The same between two lives of a pair that was delisted and launched again (§12)
    if pause := tuple(r for r in zero if r[2] * step >= DAY):
        out.append(Issue("ERROR", name, PAUSE, pause, "trading stopped: drop these candles"))
        zero = [r for r in zero if r not in pause]
    if zero:
        out.append(Issue("WARN", name, "zero-volume candles", tuple(zero)))
    window = DAY // step
    moves = df.with_columns(
        move=pl.max_horizontal((c / c.shift()).log().abs(), (h / lo).log())
    ).with_columns(scale=pl.col("move").rolling_median(window, min_samples=window // 2).shift())
    spike = (pl.col("move") > OUTLIER_K * pl.col("scale")) & (pl.col("move") > OUTLIER_MIN)
    out += flag(moves, "WARN", name, "outlier move", spike.fill_null(False))
    return out


def check_aggregate(one: pl.DataFrame, other: pl.DataFrame, name: str, step: int) -> list[Issue]:
    """Higher-timeframe candles must equal the aggregate of the 1m candles (P1.4 finding 2)."""
    agg = (
        one.group_by((pl.col("time") // step * step).alias("time"), maintain_order=True)
        .agg(
            pl.col("open").first(),
            pl.col("high").max(),
            pl.col("low").min(),
            pl.col("close").last(),
            pl.col("volume").sum(),
            n=pl.len(),
        )
        .filter(pl.col("n") == step // STEP["1m"])
    )
    j = other.join(agg, on="time", suffix="_1m")
    v, v1 = pl.col("volume"), pl.col("volume_1m")
    bad = pl.any_horizontal(pl.col(x) != pl.col(f"{x}_1m") for x in PRICES) | (
        (v - v1).abs() > 1e-6 * pl.max_horizontal(v.abs(), v1.abs()) + 1e-9
    )
    return flag(j, "WARN", name, "differs from the aggregate of the 1m candles", bad)


def check_funding(
    f: pl.DataFrame, mark: pl.DataFrame | None, last_trade: int | None
) -> list[Issue]:
    name = "funding"
    if f.is_empty():
        return [Issue("ERROR", name, "empty file")]
    f = f.with_columns((pl.col("time") // 1000 * 1000).alias("time"))  # Freqtrade floors to 1 s
    t = pl.col("time")
    errors = [
        *flag(
            f,
            "ERROR",
            name,
            "missing or non-finite rate",
            (~pl.col("funding_rate").is_finite()).fill_null(True),
        ),
        *flag(
            f, "ERROR", name, "event not on a full hour (Freqtrade drops it)", t % STEP["1h"] != 0
        ),
        *flag(f, "ERROR", name, "duplicate event", t.is_duplicated()),
        *flag(f, "ERROR", name, "events not sorted", t.diff() < 0),
    ]
    if mark is not None and not mark.is_empty():
        first, last = mark["time"].min(), mark["time"].max()
        errors += flag(
            f,
            "ERROR",
            name,
            "event outside the mark-price data (Freqtrade drops it silently, §6)",
            (t < first) | (t > last),
        )
    if errors:
        return errors
    out: list[Issue] = []
    if mark is not None:
        out += flag(
            f,
            "WARN",
            name,
            "event in a mark-price gap (charged at the previous mark close)",
            ~t.is_in(mark["time"].implode()),
        )
    if last_trade is not None:
        out += flag(
            f,
            "WARN",
            name,
            "event after the last traded candle (ghost funding, §2.7)",
            t > last_trade,
        )
    g = t.diff()
    out += flag(
        f,
        "WARN",
        name,
        "gap longer than both neighbouring gaps (missing event?)",
        ((g > g.shift(1)) & (g > g.shift(-1))).fill_null(False),
    )
    return out


def check_pair(data: Path, symbol: str) -> list[Issue]:
    pair = symbol.removesuffix("USDT") + "_USDT_USDT"
    issues: list[Issue] = []
    candles: dict[str, pl.DataFrame] = {}
    for tf in STEP:
        name = f"candles {tf}"
        df = load(data / f"{pair}-{tf}-futures.feather", [*PRICES, "volume"])
        if df is None:
            issues.append(Issue("ERROR", name, "no file"))
            continue
        found = check_series(df, name, STEP[tf], volume=True)
        issues += found
        if not any(i.severity == "ERROR" and i.check not in (TRAILING, PAUSE) for i in found):
            candles[tf] = df
    mark = load(data / f"{pair}-1h-mark.feather", PRICES)
    if mark is None:
        issues.append(Issue("ERROR", "mark price 1h", "no file"))
    else:
        issues += check_series(mark, "mark price 1h", STEP["1h"], volume=False)
    funding = load(data / f"{pair}-1h-funding_rate.feather", ["funding_rate"])
    if funding is None:
        issues.append(Issue("ERROR", "funding", "no file"))
    else:
        finest = next((candles[tf] for tf in STEP if tf in candles), None)
        traded = None if finest is None else finest.filter(pl.col("volume") > 0)["time"]
        last = int(traded.max()) if traded is not None and len(traded) else None  # type: ignore[arg-type]
        issues += check_funding(funding, mark, last)
    if "1m" in candles:
        for tf in ("5m", "1h"):
            if tf in candles:
                issues += check_aggregate(candles["1m"], candles[tf], f"candles {tf}", STEP[tf])
    return issues


def report(symbol: str, issues: Sequence[Issue]) -> str:
    errors = sum(i.severity == "ERROR" for i in issues)
    warns = len(issues) - errors
    verdict = "FAIL" if errors else "PASS"
    lines = [
        f"# Quality {symbol}: {verdict} ({errors} errors, {warns} warnings)",
        "",
        "Generated by `valain.data_guard.quality` (P2.1). Rules: docs/spec/data-guard.md §7. "
        "Times are UTC open times.",
        "",
        "| Severity | Dataset | Check | Rows | Runs | First | Last |",
        "|---|---|---|---|---|---|---|",
    ]
    details: list[str] = []
    for i in issues:
        first = fmt(i.where[0][0]) if i.where else "—"
        last = fmt(i.where[-1][1]) if i.where else "—"
        lines.append(
            f"| {i.severity} | {i.dataset} | {i.check} | {i.rows:,} | {len(i.where):,} "
            f"| {first} | {last} |"
        )
        if i.where or i.detail:
            details += ["", f"## {i.severity}: {i.dataset}: {i.check}", ""]
            if i.detail:
                details.append(f"- {i.detail}")
            longest = sorted(sorted(i.where, key=lambda r: -r[2])[:LISTED])
            details += [f"- {fmt(a)} → {fmt(b)} ({n:,})" for a, b, n in longest]
            if len(i.where) > LISTED:
                details.append(f"- … {len(i.where) - LISTED} shorter runs not listed")
    return "\n".join(lines + details) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--data", type=Path, required=True, help="Freqtrade futures data dir")
    ap.add_argument("--out", type=Path, required=True, help="report dir")
    ap.add_argument("symbols", nargs="+", help="Binance symbols, e.g. BTCUSDT")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    failed = []
    for symbol in args.symbols:
        if not symbol.endswith("USDT"):
            ap.error(f"{symbol}: only USDT-margined symbols are supported")
        issues = check_pair(args.data, symbol)
        path = args.out / f"{symbol}.md"
        path.write_text(report(symbol, issues), encoding="utf-8", newline="\n")
        errors = sum(i.severity == "ERROR" for i in issues)
        if errors:
            failed.append(symbol)
        print(
            f"{symbol}: {'FAIL' if errors else 'PASS'} ({errors} errors, "
            f"{len(issues) - errors} warnings) -> {path}",
            flush=True,
        )
    if failed:
        print(f"ERROR: quality check failed for {', '.join(failed)}", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
