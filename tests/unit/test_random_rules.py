"""P7.12: the random texts and the table are the ones that the design fixed before any run."""

import re
from itertools import combinations, pairwise, product
from pathlib import Path

import polars as pl
import pytest
import random_rules as chance

from valain.dsl.codegen import generate
from valain.dsl.parser import parse

DESIGN = Path(__file__).parents[2] / "docs" / "spec" / "chance-check.md"


def test_the_same_seed_gives_the_same_30_texts() -> None:
    """How often each one trades on the made-up coin is checked by drawing it again."""
    assert chance.texts() == chance.saved()


def test_the_design_fixes_all_60_texts() -> None:
    rows = re.findall(
        r"^\| (\d+) \| (\w+) \| `(\w{64})` \| `(\w{64})` \|$", DESIGN.read_text("utf-8"), re.M
    )
    assert [int(n) for n, *_ in rows] == list(range(1, 31))
    assert [r[3] for r in rows] == [parse(t).hash() for t in chance.saved()]
    assert len({r[2] for r in rows} | {r[3] for r in rows}) == 60


def test_each_random_text_has_the_frame_of_an_idea_by_claude() -> None:
    for i, (text, frame) in enumerate(zip(chance.saved(), chance.FRAMES, strict=True), 1):
        s = parse(text)
        assert generate(s) and (s.name, s.timeframe, s.lets) == (f"random_{i:02}", "1h", ())
        lines = dict(re.findall(r"^((?:exit )?(?:long|short)) when (.*)$", text, re.M))
        sides, entries, exits, hold, stop, _ = frame
        ways = [w for w in ("long", "short") if w[0].upper() in sides]
        assert set(lines) == {*ways, *(f"exit {w}" for w in ways if exits)}
        for way in ways:
            into = re.sub(r"(hour >= \d+) and ", r"\1, ", lines[way])  # a window of hours is one
            assert into.count(" and ") == entries - 1
            assert lines.get(f"exit {way}", "").count(" or ") == max(exits - 1, 0)
        if len(ways) == 2:
            assert lines["long"] != lines["short"]  # else nothing would ever open
        assert (s.stoploss, s.max_hold, s.take_profit) == (str(stop), hold * 60 or None, None)
    assert len({chance.entry_rule(t) for t in chance.saved()}) == 30


def test_the_number_that_claude_needs() -> None:
    """The four of the plan, every way to deal the results out for small numbers, and the table."""
    assert [chance.needed(c) for c in (0, 3, 6, 9, 30)] == [5, 10, 13, 17, None]
    n = 6  # texts on each side
    for random_ones in range(n + 1):
        for claude in range(n + 1):
            both = claude + random_ones
            deals = [sum(k < n for k in deal) for deal in combinations(range(2 * n), both)]
            chance_of_luck = sum(d >= claude for d in deals) / len(deals)
            least = chance.needed(random_ones, n)
            assert (least is not None and claude >= least) == (chance_of_luck <= 0.05)
    text = DESIGN.read_text("utf-8")
    earned, needs = (
        [int(x) for row in re.findall(rf"^\| {name} \|(.*)\|$", text, re.M) for x in row.split("|")]
        for name in ("Random ones that earned", "Claude needs")
    )
    assert earned == list(range(26)) and needs == [chance.needed(c) for c in earned]
    assert chance.needed(26) is None


def test_how_often_an_advantage_is_noticed() -> None:
    """The two numbers of the plan, and for small numbers every pair of results by itself."""
    assert [round(chance.noticed(x, 0.1), 2) for x in (0.4, 0.2)] == [0.8, 0.16]
    n = 5
    total = 0.0
    for deal in product((0, 1), repeat=2 * n):
        claude, random_ones = sum(deal[:n]), sum(deal[n:])
        least = chance.needed(random_ones, n)
        if least is not None and claude >= least:
            total += 0.7**claude * 0.3 ** (n - claude) * 0.2**random_ones * 0.8 ** (n - random_ones)
    assert chance.noticed(0.7, 0.2, n) == pytest.approx(total)


def test_who_earns_by_luck(monkeypatch: pytest.MonkeyPatch) -> None:
    """30 trades or more and above 0 after costs. A price of 100 at every opening."""
    price = pl.DataFrame({"date": range(100), "open": [100.0] * 100})
    monkeypatch.setattr(chance, "coin", lambda *_: (price, price))
    worlds = {
        (10, False, "roi", 100.12): 1,  # ten on each of three coins, 0.12% up: more than the costs
        (10, False, "roi", 100.10): 0,
        (10, True, "roi", 99.88): 1,
        (10, True, "roi", 100.12): 0,
        (10, False, "stop_loss", 100.37): 1,  # a stop fills 0.25% late
        (10, False, "stop_loss", 100.35): 0,
        (9, False, "roi", 200.0): 0,  # 27 trades
    }
    for (many, short, why, end), earned in worlds.items():
        deals = [(i, i + 1, short, why, end) for i in range(many)]
        monkeypatch.setattr(chance, "trades", lambda *_, deals=deals: deals)
        assert chance.lucky(1, chance.saved()[:1]) == earned


def test_the_made_up_coins_have_funding_like_the_real_formula() -> None:
    rates = chance.coin()[1]["funding_rate"]
    usual = [abs(r - 0.0001) < 1e-12 for r in rates]
    assert 0.4 < sum(usual) / len(usual) < 0.7
    both = sum(a and b for a, b in pairwise(usual)) / (len(usual) - 1)
    assert both > 1.2 * (sum(usual) / len(usual)) ** 2  # it lasts: more often twice in a row
    assert not chance.coin(1, 0)[0]["close"].equals(chance.coin(1, 1)[0]["close"])


def test_the_directions_are_a_coin_flip(monkeypatch: pytest.MonkeyPatch) -> None:
    """A rise is as likely to be bought as to be sold."""
    monkeypatch.setattr(chance, "FRAMES", (("LS", 1, 0, 24, 5, 0),))
    up = [" > " in chance.draw(1, k).split("long when ")[1].split("\n")[0] for k in range(2000)]
    assert 900 < sum(up) < 1100
