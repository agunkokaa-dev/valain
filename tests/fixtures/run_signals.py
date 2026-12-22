"""Runs inside the Freqtrade container: the signals of generated strategies, as JSON.

Usage: python run_signals.py <folder with strategies/ and data/futures/> <cuts...>
Each cut is a time in ms. After it every candle and funding rate is replaced; "changed" lists the
signals of candles closed by then that are no longer the same (there should be none).
"""

import json
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

COLUMNS = ["enter_long", "enter_short", "exit_long", "exit_short"]
KINDS = {"5m": "5m-futures", "1h": "1h-futures", "funding": "1h-funding_rate"}
STEPS = {"5m": pd.Timedelta(minutes=5), "1h": pd.Timedelta(hours=1), "funding": pd.Timedelta(0)}


def replace_after(cut: pd.Timestamp, data: dict) -> dict:
    rng, out = np.random.default_rng(cut.value), {}
    for kind, frame in data.items():
        out[kind] = frame = frame.copy()
        known = frame["date"] + STEPS[kind]
        later = known >= cut if kind == "funding" else known > cut
        for column in frame.columns.drop("date"):
            frame.loc[later, column] *= rng.uniform(0.5, 2, later.sum())
    return out


def signals(strategy, data: dict) -> pd.DataFrame:
    def get_pair_dataframe(pair, timeframe, candle_type=""):
        return data["funding" if candle_type else timeframe].copy()

    strategy.dp = SimpleNamespace(get_pair_dataframe=get_pair_dataframe)
    df = data[strategy.timeframe].copy()
    for step in ("populate_indicators", "populate_entry_trend", "populate_exit_trend"):
        df = getattr(strategy, step)(df, {"pair": "BTC/USDT:USDT"})
    return df.reindex(columns=COLUMNS, fill_value=0)


folder, cuts = Path(sys.argv[1]), [pd.Timestamp(int(c), unit="ms", tz="UTC") for c in sys.argv[2:]]
data = {
    k: pd.read_feather(folder / "data" / "futures" / f"BTC_USDT_USDT-{kind}.feather")
    for k, kind in KINDS.items()
}
changed_data = [(cut, replace_after(cut, data)) for cut in cuts]
result = {}
for path in sorted((folder / "strategies").glob("*.py")):
    spec = spec_from_file_location(path.stem, path)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    strategy = getattr(module, path.stem)({"candle_type_def": "futures"})
    full = signals(strategy, data)
    changed = []
    for cut, other in changed_data:
        closed = data[strategy.timeframe]["date"] + STEPS[strategy.timeframe] <= cut
        changed += [
            [str(cut), c, int(i)]
            for c, column in (full != signals(strategy, other))[closed].items()
            for i in np.flatnonzero(column)
        ]
    on = {c: np.flatnonzero(full[c]).tolist() for c in COLUMNS}
    result[path.stem] = {"on": on, "changed": changed}
print(json.dumps(result))
