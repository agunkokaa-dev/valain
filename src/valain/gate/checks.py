"""What must be right before a run is started. Nothing here starts anything.

The engine interface and the runner check again what must never happen, but only after the job has
begun, when it may have cost a try.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from valain.costs.data import read
from valain.data_guard.holdout import EXAM_START, HOLDOUT_START
from valain.data_guard.universe import Period
from valain.dsl.codegen import generate
from valain.dsl.parser import Strategy, parse
from valain.engine.base import Config, Timerange, is_real
from valain.jobs.work import listing
from valain.validation.walk_forward import DAY

MAX_EPOCHS = 1000
MAX_NAME = 60  # of a strategy: it becomes a part of file names
EXAM_DAYS = f"{EXAM_START:%Y-%m-%d} to {HOLDOUT_START - DAY:%Y-%m-%d}"


class Refused(ValueError):
    """The gate doesn't let this run through. The text says why, for whoever asked.

    kind and facts: the same for a program. The app has words of its own for some kinds.
    """

    def __init__(self, text: str, kind: str = "settings", **facts: object) -> None:
        super().__init__(text)
        self.kind, self.facts = kind, facts


def parsed(source: str) -> Strategy:
    try:
        source.encode("utf-8")  # or the finished report could not be saved
        strategy = parse(source)
        generate(strategy)  # finds what the text alone doesn't show, such as too long a warm-up
    except ValueError as e:
        raise Refused(f"this strategy can't be used: {e}", "rules") from e
    if len(strategy.name) > MAX_NAME:
        raise Refused(f"the name of the strategy is longer than {MAX_NAME} letters", "rules")
    return strategy


def tunable(strategy: Strategy) -> dict[str, tuple[Any, ...]]:
    lets = strategy.lets
    return {name: tree for name, tree in lets if isinstance(tree, tuple) and tree[0] == "??"}


def searchable(strategy: Strategy, epochs: int, seed: int) -> None:
    """Refuse what would fail only after the engine has started, and cost a trial."""
    if not tunable(strategy):
        raise Refused("this strategy has nothing to tune: use ??(low..high, default x)", "rules")
    if not 1 <= epochs <= MAX_EPOCHS or not 1 <= seed < 2**32:
        raise Refused(f"epochs must be 1 to {MAX_EPOCHS}, and seed 1 to {2**32 - 1}")


def period(first: str, last: str) -> Timerange:
    """Both days included. The engine checks this again."""
    try:
        a, b = (datetime.strptime(d, "%Y-%m-%d").replace(tzinfo=UTC) for d in (first, last))
    except ValueError as e:
        raise Refused(f"dates look like 2024-01-31: {e}", "days") from e
    if b >= HOLDOUT_START:
        raise Refused(
            f"days from {HOLDOUT_START:%Y-%m-%d} on are off limits: first the holdout, then days "
            "for forward tests only",
            "days",
        )
    if b < a:
        raise Refused(f"the last day {last} is before the first day {first}", "days")
    return Timerange(a, b + DAY)


def ends(days: Timerange) -> list[str]:
    return [f"{day:%Y-%m-%d}" for day in (days.start, days.end - DAY)]


def lives(config: Config, pair: str) -> tuple[date, date]:
    """The first and last day of a coin in the snapshot."""
    hours = read(config, pair, "1h-futures", [])["time"]
    first, last = (datetime.fromtimestamp(hours[i] / 1000, UTC).date() for i in (0, -1))
    return first, last


def covered(
    config: Config,
    days: Timerange,
    lived: Callable[[Config, str], tuple[date, date]] = lives,
) -> None:
    """Freqtrade leaves out a coin without data, and a hyperopt doesn't even say so. The engine
    refuses exam days as well (D-033), but only after the job has started."""
    if is_real(config.snapshot) and days.end > EXAM_START:
        raise Refused(
            f"{EXAM_DAYS} are exam days: off limits. Use practice days, up to "
            f"{EXAM_START - DAY:%Y-%m-%d}",
            "days",
        )
    for pair in config.pairs:
        first, last = lived(config, pair)
        if days.start.date() < first or (days.end - DAY).date() > last:
            raise Refused(
                f"{pair} has data from {first} to {last} only: change days or coins", "days"
            )


def snapshots(home: Path) -> dict[str, dict[str, Any]]:
    """The records of all frozen snapshots, newest first. Never one of a forward test (L.7)."""
    files = sorted(
        (home / "data" / "snapshots").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    found = {}
    for f in files:
        try:
            found[f.stem] = dict(json.loads(f.read_text("utf-8")))
            found[f.stem]["pairs"]
        except (ValueError, TypeError, KeyError) as e:
            raise Refused(f"{f} is not the record of a snapshot: {e!r}", "data") from e
    return {name: record for name, record in found.items() if "forward" not in record}


def not_ready(home: Path, coins: Mapping[str, Sequence[Period]]) -> set[str]:
    """The delisted ones of these coins that are missing in the market list or margin table."""
    try:
        markets, tiers = listing(home)
    except ValueError as e:
        raise Refused(str(e), "data") from e
    symbols = json.loads(markets.read_text("utf-8")).get("symbols", [])
    listed = {m["symbol"] for m in symbols if m["status"] == "TRADING"}  # Freqtrade skips others
    known = {name.partition("/")[0] + "USDT" for name in json.loads(tiers.read_text("utf-8"))}
    return {p for p, times in coins.items() if times[-1].delisted} - (listed & known)
