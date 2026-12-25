"""P10.3: saved ideas are chained like the trials, and nothing but an idea gets in."""

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import pytest

from valain.registry.ideas import LONGEST, Ideas, count_tries, main
from valain.registry.trials import GENESIS, Registry

IDEA: dict[str, Any] = {"coin": "SOL", "price": 123.0, "candle": "1m", "reason": "Größe\nzählt"}


@pytest.fixture
def log(tmp_path: Path) -> Ideas:
    ideas = Ideas(tmp_path / "registry" / "ideas.jsonl")
    for reason in ("one", "two", "three"):
        ideas.add(**{**IDEA, "reason": reason})
    return ideas


def test_a_line_is_what_the_spec_says(tmp_path: Path) -> None:
    """Worked out again as docs/spec/ideas.md describes it, without the module's own code."""
    ideas = Ideas(tmp_path / "registry" / "ideas.jsonl")
    ideas.add(**IDEA)
    ideas.add(**IDEA)
    first, second = (json.loads(line) for line in ideas.path.read_text("utf-8").splitlines())
    assert first["prev"] == GENESIS and second["prev"] == first["hash"]
    for seq, entry in enumerate((first, second)):
        assert entry["scheme"] == "valain-ideas-v1" and entry["event"] == "idea"
        assert entry["seq"] == seq and entry["body"] == {"number": seq + 1, **IDEA}
        stored = entry.pop("hash")
        text = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        assert hashlib.sha256(text.encode("utf-8")).hexdigest() == stored


def test_a_changed_line_is_found(log: Ideas, capsys: pytest.CaptureFixture[str]) -> None:
    head = log.verify()[-1]["hash"]
    assert main([str(log.path)]) == 0 and f"OK: 3 ideas\nhead: {head}" in capsys.readouterr().out
    raw = log.path.read_bytes()
    lines = raw.splitlines(keepends=True)
    for bad in (
        raw.replace(b'"two"', b'"new"'),
        raw.replace(b"123.0", b"124.0", 1),
        b"".join([lines[0], lines[2]]),  # one removed
        b"".join([lines[1], lines[0], lines[2]]),
        raw[:-1],
    ):
        assert bad != raw
        log.path.write_bytes(bad)
        with pytest.raises(ValueError):
            log.verify()
        with pytest.raises(ValueError):  # and nothing is added to it
            log.add(**IDEA)
        assert log.path.read_bytes() == bad
        assert main([str(log.path)]) == 1 and "ERROR: " in capsys.readouterr().out
    log.path.write_bytes(b"".join(lines[:2]))  # only the noted head shows that the end is gone
    assert main([str(log.path)]) == 0
    assert main([str(log.path), "--head", head]) == 1


@pytest.mark.parametrize(
    ("wrong", "why"),
    [
        ({"coin": "sol"}, "no coin"),
        ({"coin": "SOL/USDT"}, "no coin"),
        ({"price": 0.0}, "no price"),
        ({"price": -1.0}, "no price"),
        ({"price": math.inf}, "no price"),
        ({"price": math.nan}, "no price"),
        ({"price": True}, "no price"),
        ({"candle": "1h"}, "candle length"),
        ({"reason": ""}, "needs a reason"),
        ({"reason": " x"}, "needs a reason"),
        ({"reason": "x" * (LONGEST + 1)}, "longer than 2,000"),
        ({"reason": "\ud800"}, "surrogates"),  # half a letter: no UTF-8
    ],
)
def test_what_is_no_idea_is_not_saved(log: Ideas, wrong: dict[str, Any], why: str) -> None:
    before = log.path.read_bytes()
    with pytest.raises(ValueError, match=why):
        log.add(**{**IDEA, **wrong})
    assert log.path.read_bytes() == before


def test_the_logs_can_not_be_mixed_up(log: Ideas, tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        Registry(log.path).verify()
    trials = Registry(tmp_path / "trials.jsonl")
    trial = {"kind": "backtest", "strategy": {}, "config": {}, "snapshot": "", "timerange": []}
    for more in ({"idea": 2}, {}, {"idea": 2}, {"idea": 1}):
        trials.finish(trials.start({**trial, **more}), "failed", {})
    with pytest.raises(ValueError):
        Ideas(trials.path).verify()
    assert count_tries(trials.verify()) == {2: 2, 1: 1, None: 1}
