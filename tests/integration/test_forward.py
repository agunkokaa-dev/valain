"""L.9: the replay of a forward test in the pinned Freqtrade. On the same made-up days of 2027 a
strategy with a planted edge is found, and one without skill isn't.

Synthetic data only (Rules D5, I2), so the answer is always a FAIL: the reasons and the figures tell
the two apart. Run: make test-integration
"""

from pathlib import Path

import pytest
from forward_home import EDGE, NO_SKILL, SixHours, lock, make, six_hours
from ft import MARKETS

from valain import engine
from valain.registry.forward import Forward
from valain.validation.forward import main, replay


def test_an_edge_is_found_and_no_skill_is_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home, patch = make(tmp_path / "home", MARKETS.read_bytes()), monkeypatch.setattr
    pinned = engine.default(home / "data" / "markets" / "binance-2027-01-01.json").name()
    for name in (pinned, "fake 1"):
        for hour in (EDGE, NO_SKILL):
            lock(home, patch, name, six_hours(hour))
    for number in (1, 2):
        assert main([str(number), "--home", str(home)]) == 0
    log = Forward(home / "registry" / "forward.jsonl")
    edge, none = (e["body"] for e in log.verify() if e["event"] == "answer")
    print(edge, none, sep="\n")
    assert (edge["answer"], none["answer"]) == ("FAIL", "FAIL") and edge["decides"]
    assert "never gives a PASS (Rule I2), although every check was met: " in edge["reason"]
    assert "because the test days made no money after real costs" in none["reason"]
    assert edge["luck"] < 0.0001 and none["luck"] > 0.5

    # A second, much simpler backtest of the same rules gives nearly the same figures. Freqtrade
    # rounds each order to the smallest amount that the exchange takes.
    for number, found in ((3, edge), (4, none)):
        simple = replay(home, number, SixHours())["answer"]
        assert found["trades"] == simple["trades"] == 365
        for money in ("profit", "double_fees"):
            assert found[money] == pytest.approx(simple[money], rel=0.01)

    # A second run gives the same answer.
    before = log.path.read_bytes()
    capsys.readouterr()
    assert main(["1", "--home", str(home)]) == 0
    assert "every figure is the same. No line was added." in capsys.readouterr().out
    assert log.path.read_bytes() == before
