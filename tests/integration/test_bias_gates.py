"""P5.1: the pinned Freqtrade's own bias checks pass compiled strategies and block biased ones.

Synthetic data only (Rules D5, I2). Run: make test-integration
"""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from ft import ROOT
from futures_data import clean

from valain.data_guard.snapshot import freeze
from valain.dsl import codegen
from valain.dsl.parser import parse
from valain.engine.base import Config, Timerange
from valain.engine.freqtrade_adapter import Freqtrade
from valain.registry.trials import Registry

SPEC = (ROOT / "docs" / "spec" / "dsl.md").read_text("utf-8")
EXAMPLES = {b.split()[3]: b for b in re.findall(r"```\n(dsl 1.*?)```", SPEC, re.S)}
START = datetime(2025, 11, 1, tzinfo=UTC)
# After the warm-up of all examples, which is up to 11 days of 1h candles
RANGE = Timerange(datetime(2025, 11, 13, tzinfo=UTC), datetime(2025, 12, 28, tzinfo=UTC))


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory: pytest.TempPathFactory) -> Path:
    raw = tmp_path_factory.mktemp("raw")
    clean(raw / "futures", "BTC_USDT_USDT", 60, int(START.timestamp() * 1000), sigma=0.0006)
    return freeze(raw, ["BTCUSDT"], tmp_path_factory.mktemp("snapshots"))


def compiled(example: str, snapshot: Path, folder: Path) -> tuple[Path, Config]:
    s = parse(EXAMPLES[example])
    return codegen.write(s, folder), Config(snapshot, ("BTCUSDT",), s.timeframe, 1, 100.0, 1000.0)


@pytest.mark.parametrize("example", ["trend_pullback", "ema_cross"])  # 5m with 1h, and 1h
def test_a_compiled_strategy_passes(snapshot: Path, tmp_path: Path, example: str) -> None:
    path, config = compiled(example, snapshot, tmp_path)
    assert Freqtrade("gate").check_bias(path, config, RANGE, tmp_path / "registry") == ()
    log = Registry(tmp_path / "registry" / "dev" / "bias.jsonl").verify()
    assert log[-1]["body"]["result"]["metrics"]["trades"] > 10


@pytest.mark.parametrize(
    ("changes", "finding"),
    [
        # reads the next candle instead of the last one
        ({r"\.shift\(n\)": ".shift(-n)"}, "look-ahead in .*rule_long"),
        # uses averages long before their starting value has faded
        (
            {
                r"count = \d+": "count = 20",
                r"== warmup": ">= 1",
                r"rolling\(warmup\)": "expanding()",
            },
            r"i2 changes by -?\d+\.\d% when only the warm-up is loaded",
        ),
    ],
    ids=["look-ahead", "warm-up"],
)
def test_a_biased_strategy_is_blocked(
    snapshot: Path, tmp_path: Path, changes: dict[str, str], finding: str
) -> None:
    path, config = compiled("trend_pullback", snapshot, tmp_path)
    text = path.read_text("utf-8").replace(path.stem, "biased")
    for old, new in changes.items():
        text, found = re.subn(old, new, text)
        assert found == 1
    biased, engine, registry = tmp_path / "biased.py", Freqtrade("gate"), tmp_path / "registry"
    biased.write_text(text, encoding="utf-8")
    assert re.search(finding, "; ".join(engine.check_bias(biased, config, RANGE, registry)))
    with pytest.raises(ValueError, match="biased is blocked by the bias gates"):
        engine.run(biased, config, RANGE, registry)
