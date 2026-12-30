"""A project folder with forward tests on made-up days of 2027 and 2028, for the tests of L.9 with a
made-up engine and with the pinned one."""

import hashlib
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fake_engine import FakeEngine
from futures_data import forward_snapshot, read

from valain.dsl.codegen import generate
from valain.dsl.parser import parse
from valain.engine.base import Config, Result, Timerange, Trade
from valain.registry import forward, trials
from valain.registry.forward import Forward

MARK = {"luck": 0.025, "trades": 30, "stop": True}  # only for tests: the human hasn't chosen one
BEFORE, AFTER = datetime(2027, 1, 20, tzinfo=UTC), datetime(2028, 2, 1, tzinfo=UTC)
DAYS = {"rehearsal": ["2027-02-01", "2027-03-02"], "real": ["2027-02-01", "2028-01-31"]}
EDGE, NO_SKILL = 17, 1  # in at these hours. The prices are those of futures_data.evenings()


def six_hours(hour: int, stop: int = 5) -> str:
    """One trade a day, in at the open of this hour and out six hours later."""
    return f"""dsl 1
strategy six_hours
timeframe 1h
long when hour > {hour - 1} and hour < {hour + 1}
stoploss {stop}%
max_hold 6h
"""


class SixHours(FakeEngine):
    """Trades six_hours() at the prices of the snapshot. The stop is never hit."""

    def _run(self, path: Path, config: Config, days: Timerange, fee: float | None) -> Result:
        self.calls.append((path, config, days))
        found = re.search(r"long when hour > (\d+)", path.read_text("utf-8"))
        assert found is not None
        candles = read(config.snapshot / "futures" / "BTC_USDT_USDT-1h-futures.feather")
        opens = dict(candles.select("date", "open").iter_rows())
        fee, trades = 0.0005 if fee is None else fee, []
        for i in range((days.end - days.start) // timedelta(days=1)):
            opened = days.start + timedelta(days=i, hours=int(found[1]) + 1)
            closed = opened + timedelta(hours=6)
            a, b = (opens[int(t.timestamp() * 1000)] for t in (opened, closed))
            amount = config.stake_amount / a
            profit = amount * (b - a) - amount * (a + b) * fee
            money = (a, b, amount, 1.0, fee, fee, 0.0, profit)
            trades.append(Trade("BTCUSDT", False, opened, closed, *money, "roi"))
        return Result("fake 1", tuple(trades), {})


def make(home: Path, markets: bytes = b"{}") -> Path:
    (home / "data" / "snapshots").mkdir(parents=True)
    (home / "data" / "markets").mkdir()
    (home / "data" / "markets" / "binance-2027-01-01.json").write_bytes(markets)
    tier = {"maintenanceMarginRate": 0.004, "info": {"cum": "0"}}
    tiers = json.dumps({"BTC/USDT:USDT": [tier]})
    (home / "data" / "markets" / "margin-tiers.json").write_text(tiers)
    forward_snapshot(home / "data" / "snapshots", "BTC", 396, planted=True)
    return home


def lock(
    home: Path,
    patch: Callable[[object, str, object], None],
    engine: str,
    source: str,
    kind: str = "real",
    made_up: bool = True,
    mark: dict[str, Any] = MARK,
    data: bool = True,
    **more: object,
) -> int:
    """Lock a test on 2027-01-20, and give it its data on 2028-02-01. patch: monkeypatch.setattr

    What the record has from after that January is written again behind the new lock."""
    s = parse(source)
    markets, tiers = (
        hashlib.sha256((home / "data" / "markets" / name).read_bytes()).hexdigest()
        for name in ("binance-2027-01-01.json", "margin-tiers.json")
    )
    number = len(forward.tests(home / "registry")) + 1
    file = hashlib.sha256(generate(s).encode("utf-8")).hexdigest()
    body = {
        "number": number,
        "kind": kind,
        "made_up": made_up,
        "strategy": {"name": s.name, "source": source, "dsl": s.hash(), "file": file},
        "config": {
            **{"pairs": ["BTCUSDT"], "timeframe": "1h", "max_open_trades": 1},
            **{"stake_amount": 1000.0, "wallet": 10000.0},
        },
        "days": DAYS[kind],
        "data_from": "2027-01-31",
        "mark": mark if kind == "real" else None,
        "engine": engine,
        "markets": markets,
        "tiers": tiers,
        "code": forward.code_hash(forward.ROOT),
        "author": "a test",
        "salt": f"{number:032}",
    }
    path = home / "registry" / "forward.jsonl"
    old = path.read_text("utf-8").splitlines(keepends=True) if path.exists() else []
    later = [e for e in map(json.loads, old) if e["event"] != "lock"]
    if old:
        path.write_text("".join(old[: len(old) - len(later)]), "utf-8", newline="\n")
    log = Forward(path)
    patch(forward, "MARK", mark)
    patch(trials, "now", lambda: BEFORE)
    log.lock({**body, **more})
    for e in later:
        patch(trials, "now", lambda e=e: datetime.fromisoformat(e["time"]))
        log._append(e["event"], lambda _, e=e: e["body"])
    patch(trials, "now", lambda: AFTER)
    if data:
        log.data(number, next((home / "data" / "snapshots").glob("*.json")).stem)
    return number
