"""Run the P1.4 audit: one report per pair.

    python -m valain.data_guard --raw data/raw/binance/futures --archive <P1.3 folder>

Source A is the Freqtrade download, source B is the Binance Vision archive. Exit code 1
means a pair lacks data in one source or an input could not be read (Rule D4).
"""

import argparse
import sys
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

from valain.data_guard import archive
from valain.data_guard.audit import (
    HOUR_MS,
    CandleReport,
    FundingReport,
    Ranges,
    compare_candles,
    compare_funding,
)
from valain.data_guard.universe import UNIVERSE, Pair
from valain.engine import freqtrade_files

STEPS = {"1m": 60_000, "5m": 300_000, "1h": HOUR_MS}
NAMES = ("Freqtrade", "Archive")
DAY_MS = 24 * HOUR_MS


def _ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


def _when(ts: int | None) -> str:
    return "none" if ts is None else datetime.fromtimestamp(ts / 1000, UTC).strftime("%F %H:%M")


def _ranges(ranges: Ranges) -> str:
    if not ranges.missing:
        return "0"
    shown = ", ".join(_when(a) if a == b else f"{_when(a)} to {_when(b)}" for a, b in ranges.first)
    more = "" if ranges.stretches <= len(ranges.first) else ", ..."
    return f"{ranges.missing} in {ranges.stretches} stretch(es): {shown}{more}"


def _candle_lines(title: str, report: CandleReport) -> list[str]:
    lines = [f"## {title}", ""]
    for name, s in zip(NAMES, (report.a, report.b), strict=True):
        lines.append(
            f"- {name}: {s.rows} rows, {_when(s.first)} to {_when(s.last)}; "
            f"missing steps {_ranges(s.gaps)}; out of order or duplicate {s.out_of_order}; "
            f"off grid {s.off_grid}; zero volume {s.zero_volume} "
            f"(at the end {s.trailing_zero_volume}); before listing {s.before_listing}; "
            f"after delisting {s.after_delisting}"
        )
    lines += [
        f"- Compared {report.compared}, mismatched {report.mismatched}",
        f"- Only in Freqtrade: {_ranges(report.only_a)}",
        f"- Only in Archive: {_ranges(report.only_b)}",
        f"- Outside the other's span: Freqtrade {report.a_beyond_b}, Archive {report.b_beyond_a}",
    ]
    if report.mismatched:
        worst = ", ".join(f"{k} {v:.2e}" for k, v in report.max_rel_diff.items())
        lines.append(f"- Largest relative differences: {worst}")
        lines += [
            f"  - {_when(ts)} {name}: Freqtrade {x}, Archive {y}"
            for ts, name, x, y in report.examples
        ]
    return [*lines, ""]


def _funding_lines(report: FundingReport) -> list[str]:
    lines = ["## Funding events", ""]
    for name, s in zip(NAMES, (report.a, report.b), strict=True):
        spacing = ", ".join(f"{h:g}h from {_when(ts)}" for ts, h in s.spacing[:40])
        lines.append(
            f"- {name}: {s.events} events, {_when(s.first)} to {_when(s.last)}; "
            f"duplicates {s.duplicates}; off the hour {s.off_hour}; "
            f"before listing {s.before_listing}; after delisting {s.after_delisting}"
        )
        lines.append(f"  - Spacing: {spacing or 'n/a'}" + (" ..." if len(s.spacing) > 40 else ""))
        if s.holes:
            holes = ", ".join(f"{_when(a)} to {_when(b)}" for a, b in s.holes[:10])
            lines.append(f"  - Wider than the stated interval ({len(s.holes)}): {holes}")
    lines += [
        f"- Compared {report.compared}, rate mismatches {len(report.rate_mismatches)}",
        f"- Only in Freqtrade: {len(report.only_a)} "
        + ", ".join(_when(t) for t in report.only_a[:10]),
        f"- Only in Archive: {len(report.only_b)} "
        + ", ".join(_when(t) for t in report.only_b[:10]),
    ]
    lines += [f"  - {_when(t)}: {x} vs {y}" for t, x, y in report.rate_mismatches[:10]]
    return [*lines, ""]


def _short(series: str, first: int | None, last: int | None, start: int, end: int) -> list[str]:
    """For a delisted pair the archive is the only source, so check it against the dates."""
    if first is None or last is None:
        return [f"{series}: archive has no rows between listing and delisting"]
    problems = []
    if first > start + DAY_MS:  # some listing dates are known to the day only
        problems.append(f"{series}: archive starts late, {_when(first)}")
    if last < end:
        problems.append(f"{series}: archive ends early, {_when(last)}")
    return problems


def audit_pair(pair: Pair, raw: Path, archive_root: Path) -> tuple[str, list[str]]:
    """Return the Markdown report and the series that one source lacks."""
    listed = _ms(pair.listed)
    last = None if pair.last_traded is None else _ms(pair.last_traded)
    missing: list[str] = []
    body: list[str] = []

    def check(series: str, path: Path, files: list[Path]) -> None:
        if not path.exists():
            why = "" if last is None else " (expected for a delisted pair, D-009)"
            missing.append(f"{series}: no Freqtrade file{why}")
        if not files:
            missing.append(f"{series}: no archive files")

    series = [(tf, "futures", False) for tf in STEPS] + [("1h", "mark", True)]
    for timeframe, kind, mark in series:
        label = f"{'Mark price' if mark else 'Candles'} {timeframe}"
        path = freqtrade_files.data_file(raw, pair.base, timeframe, kind)
        files = archive.find_files(archive_root, pair.symbol, timeframe, mark=mark)
        check(label, path, files)
        a = freqtrade_files.read_candles(path) if path.exists() else iter(())
        report = compare_candles(
            a,
            archive.read_candles(files),
            step=STEPS[timeframe],
            listed=listed,
            last_traded=last,
            volume=not mark,
        )
        body += _candle_lines(label, report)
        if last is not None and files:
            end = last - last % STEPS[timeframe]
            missing.extend(_short(label, report.b.first, report.b.last, listed, end))

    path = freqtrade_files.data_file(raw, pair.base, "1h", "funding_rate")
    files = archive.find_files(archive_root, pair.symbol, "fundingRate")
    check("Funding", path, files)
    funding = freqtrade_files.read_funding(path) if path.exists() else iter(())
    events = compare_funding(funding, archive.read_funding(files), listed=listed, last_traded=last)
    body += _funding_lines(events)
    if last is not None and files:
        # The last event can be up to one 8h interval before the last traded minute.
        missing.extend(_short("Funding", events.b.first, events.b.last, listed, last - 8 * HOUR_MS))

    head = [
        f"# P1.4 data audit: {pair.symbol}",
        "",
        f"Listed {pair.listed:%F %H:%M} UTC. Last traded: "
        f"{'still listed' if pair.last_traded is None else f'{pair.last_traded:%F %H:%M} UTC'}.",
        "",
        "Source A: Freqtrade download. Source B: Binance Vision (personal audit only, D5).",
        "",
    ]
    if missing:
        head += ["## MISSING DATA", "", *[f"- {m}" for m in missing], ""]
    return "\n".join(head + body), missing


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="valain.data_guard", description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/raw/binance/futures"))
    parser.add_argument("--archive", type=Path, required=True, help="folder with the P1.3 files")
    parser.add_argument("--out", type=Path, default=Path("reports"))
    parser.add_argument("--pair", action="append", choices=[p.base for p in UNIVERSE])
    args = parser.parse_args(argv)

    pairs: Iterator[Pair] = (p for p in UNIVERSE if not args.pair or p.base in args.pair)
    failed = False
    try:
        for folder in (args.raw, args.archive, args.out):
            archive.refuse_holdout(folder)
        args.out.mkdir(parents=True, exist_ok=True)
        for pair in pairs:
            text, missing = audit_pair(pair, args.raw, args.archive)
            target = args.out / f"p1.4-audit-{pair.symbol}.md"
            target.write_text(text, encoding="utf-8")
            status = f"MISSING DATA ({len(missing)})" if missing else "both sources present"
            print(f"{pair.symbol}: {status} -> {target}")
            failed = failed or bool(missing)
    except (archive.ArchiveError, RuntimeError, OSError) as error:
        print(f"audit failed: {error}", file=sys.stderr)
        return 1
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
