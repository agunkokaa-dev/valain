"""Write deterministic synthetic 5m OHLCV in Freqtrade's JSON format.

Synthetic on purpose: smoke tests must not ship exchange data (Rule D5).
Runs on it are dev-only (Rule I2).
Usage: python tests/fixtures/make_ohlcv.py <out_dir>
"""

import json
import random
import sys
from datetime import UTC, datetime
from pathlib import Path

CANDLES = 3000
STEP_MS = 5 * 60 * 1000


def make_rows(seed: int = 42) -> list[list[float]]:
    rng = random.Random(seed)
    start = int(datetime(2026, 1, 1, tzinfo=UTC).timestamp() * 1000)
    price = 40_000.0
    rows: list[list[float]] = []
    for i in range(CANDLES):
        o = price
        c = o * (1 + rng.gauss(0, 0.002))
        h = max(o, c) * (1 + abs(rng.gauss(0, 0.001)))
        low = min(o, c) * (1 - abs(rng.gauss(0, 0.001)))
        rows.append(
            [
                start + i * STEP_MS,
                round(o, 2),
                round(h, 2),
                round(low, 2),
                round(c, 2),
                round(rng.uniform(1, 10), 4),
            ]
        )
        price = c
    return rows


def main(out_dir: str) -> None:
    rows = make_rows()
    assert all(r[2] >= max(r[1], r[4]) and r[3] <= min(r[1], r[4]) for r in rows)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "BTC_USDT-5m.json").write_text(json.dumps(rows))


if __name__ == "__main__":
    main(sys.argv[1])
