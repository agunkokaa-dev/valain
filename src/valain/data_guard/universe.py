"""The audit universe (P1.1).

Dates are copied from docs/spec/data-guard.md §1, approved by the human on 2026-12-13.
`last_traded` is the last traded minute, or None for a pair that is still listed.
"""

from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True)
class Pair:
    base: str
    symbol: str
    listed: datetime
    last_traded: datetime | None = None


def _utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


UNIVERSE: tuple[Pair, ...] = (
    Pair("BTC", "BTCUSDT", _utc(2019, 9, 8, 17, 55)),
    Pair("SOL", "SOLUSDT", _utc(2020, 9, 14, 7)),
    Pair("WIF", "WIFUSDT", _utc(2024, 1, 18, 14, 15)),
    Pair("SXP", "SXPUSDT", _utc(2020, 7, 21), _utc(2025, 12, 5, 9)),
    # The archive ends here. The API's funding history suggests trading went on until
    # about 2026-07-24 08:00 (data-guard.md §1, note 3), so late events need a look.
    Pair("AERGO", "AERGOUSDT", _utc(2024, 9, 10), _utc(2026, 7, 23, 23, 59)),
)
