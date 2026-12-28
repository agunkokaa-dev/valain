"""P7.12: the random texts and the table are the ones that the design fixed before any run."""

import json
import os
import re
import shutil
import subprocess
from itertools import combinations, pairwise, product
from pathlib import Path

import polars as pl
import pytest
import random_rules as chance

from valain.dsl.codegen import generate
from valain.dsl.parser import parse

DESIGN = Path(__file__).parents[2] / "docs" / "spec" / "chance-check.md"
APP = Path(__file__).parents[2] / "src" / "valain" / "app" / "static"


def test_the_same_seed_gives_the_same_90_texts() -> None:
    """How often each one trades on the made-up coin is checked by drawing it again."""
    assert chance.texts() == chance.saved()


def test_the_design_fixes_all_120_texts() -> None:
    text = DESIGN.read_text("utf-8")
    first = re.findall(r"^\| (\d+) \| (\w+) \| `(\w{64})` \| `(\w{64})` \|$", text, re.M)
    more = re.findall(r"^\| (\d+) \| (\d+) \| `(\w{64})` \|$", text, re.M)
    assert [int(n) for n, *_ in first + more] == list(range(1, 91))
    assert [int(f) for _, f, _ in more] == [*range(1, 31)] * 2
    chosen = [r[3] for r in first] + [r[2] for r in more]
    assert chosen == [parse(t).hash() for t in chance.saved()]
    assert len({r[2] for r in first} | set(chosen)) == 120


def test_each_random_text_has_the_frame_of_an_idea_by_claude() -> None:
    entries_of: list[frozenset[str]] = []
    for i, (text, frame) in enumerate(zip(chance.saved(), chance.FRAMES * 3, strict=True), 1):
        s = parse(text)
        assert generate(s) and (s.name, s.timeframe, s.lets) == (f"random_{i:02}", "1h", ())
        lines = dict(re.findall(r"^((?:exit )?(?:long|short)) when (.*)$", text, re.M))
        sides, entries, exits, hold, stop, _ = frame
        ways = [w for w in ("long", "short") if w[0].upper() in sides]
        assert set(lines) == {*ways, *(f"exit {w}" for w in ways if exits)}
        for way in ways:
            into = re.sub(r"(hour >= \d+) and ", r"\1, ", lines[way])  # a window of hours is one
            assert into.count(" and ") == entries - 1
            entries_of.append(frozenset((way, *lines[way].split(" and "))))
            assert lines.get(f"exit {way}", "").count(" or ") == max(exits - 1, 0)
        if len(ways) == 2:
            assert lines["long"] != lines["short"]  # else nothing would ever open
        assert (s.stoploss, s.max_hold, s.take_profit) == (str(stop), hold * 60 or None, None)
    assert len(set(entries_of)) == len(entries_of)  # no two enter by the same, on either side


def test_the_number_that_claude_needs() -> None:
    """The four of the plan, every way to deal the results out for small numbers, and the table."""
    assert [chance.needed(c, 30, 30) for c in (0, 3, 6, 9, 30)] == [5, 10, 13, 17, None]
    n, m = 4, 8  # texts by Claude and random ones
    for random_ones in range(m + 1):
        for claude in range(n + 1):
            both = claude + random_ones
            deals = [sum(k < n for k in deal) for deal in combinations(range(n + m), both)]
            chance_of_luck = sum(d >= claude for d in deals) / len(deals)
            least = chance.needed(random_ones, n, m)
            assert (least is not None and claude >= least) == (chance_of_luck <= 0.05)
    rows = re.findall(r"^\| (\d+)(?: to (\d+))? \| (\d+) \|$", DESIGN.read_text("utf-8"), re.M)
    table = [(c, int(least)) for a, b, least in rows for c in range(int(a), int(b or a) + 1)]
    assert table == [(c, chance.needed(c)) for c in range(81)]
    assert {chance.needed(c) for c in range(81, 91)} == {None}


def test_the_result_follows_from_its_own_table() -> None:
    """The answer in §2, counted again from the 120 results below it."""
    text = DESIGN.read_text("utf-8")
    names = re.findall(r"^\| \d+ \| (\w+) \| `\w{64}` \| `", text, re.M)
    rows = re.findall(r"^\| (\d+) \| (\w+) \|((?: [^|`]+ · [^|`]+ \|){4})$", text, re.M)
    assert [(int(n), name) for n, name, _ in rows] == list(enumerate(names, 1))
    earned = [0, 0, 0, 0]
    for _, _, cells in rows:
        for side, cell in enumerate(cells.strip(" |").split(" | ")):
            trades, usdt, told = cell.replace(",", "").split(" · ")
            won = usdt != "none" and float(usdt) > 0 and int(trades) >= 30
            assert told == ("yes" if won else "no")
            earned[side] += won
    claude, random_ones = earned[0], sum(earned[1:])
    assert f"| Ideas by Claude | **{claude}** | 30 |" in text
    assert f"| Random texts | **{random_ones}** | 90 |" in text
    assert (claude, random_ones, chance.needed(random_ones)) == (9, 34, 18)


def test_the_app_has_the_numbers_of_the_check() -> None:
    """P10.21: the table of the app is the one in §2, line by line, and gives 9, 34 and 18 again."""
    row = re.compile(r"^\| \d+ \| (\w+) \|((?: [^|`]+ · [^|`]+ \|){4})$", re.M)
    table = []
    for name, cells in row.findall(DESIGN.read_text("utf-8")):
        line: list[str | int | float | None] = [name]
        for cell in cells.strip(" |").split(" | "):
            trades, usdt, _ = cell.replace(",", "").split(" · ")
            line += [None, None] if usdt == "none" else [int(trades), float(usdt)]
        table.append(line)
    code = (APP / "chance.mjs").read_text("utf-8")
    ours = re.findall(r"^  (\[.*\]),?$", code[code.index("TABLE") : code.index("];")], re.M)
    assert [json.loads(line) for line in ours] == table and len(table) == 30
    earned = [0, 0]
    for line in table:
        for side in range(4):
            trades, usdt = line[1 + 2 * side : 3 + 2 * side]
            earned[side > 0] += usdt is not None and usdt > 0 and trades >= 30
    needed, least = re.findall(r"NEEDED = (\d+), LEAST = (\d+)", code)[0]
    assert (*earned, chance.needed(earned[1])) == (9, 34, int(needed)) == (9, 34, 18)
    assert least == "30"
    # No page says of a single run that it is better than chance. The only sentence is about all 30.
    words = re.compile(r".*(?:better than|beats?|beaten|above) (?:chance|luck)", re.I)
    pages = [page for page in APP.iterdir() if page.suffix in (".html", ".js", ".mjs")]
    said = [found for page in pages for found in words.findall(page.read_text("utf-8"))]
    assert len(said) == 1 and said[0].endswith("'Claude’s ideas did not beat chance")
    if not shutil.which("node") and "CI" not in os.environ:
        return
    ran = subprocess.run(
        ["node", Path(__file__).with_name("chance_check.mjs"), APP],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr


def test_how_often_an_advantage_is_noticed() -> None:
    """The numbers of the plan and of D-040, and for small numbers every pair of results."""
    assert [round(chance.noticed(x, 0.1, 30, 30), 2) for x in (0.4, 0.2)] == [0.8, 0.16]
    assert [round(chance.noticed(0.6, 1 / 3, 30, m), 2) for m in (30, 90)] == [0.56, 0.76]
    rows = re.findall(r"^\| (\d+)%.*?((?: \| \d+%){6}) \|$", DESIGN.read_text("utf-8"), re.M)
    assert [int(name) for name, _ in rows] == [10, 20, 30, 33, 40, 50]
    for name, cells in rows:
        share = 1 / 3 if name == "33" else int(name) / 100
        told = [f"{chance.noticed(x / 10, share):.0%}" for x in range(4, 10)]
        assert re.findall(r"\d+%", cells) == told
    n, m = 3, 7
    total = 0.0
    for deal in product((0, 1), repeat=n + m):
        claude, random_ones = sum(deal[:n]), sum(deal[n:])
        least = chance.needed(random_ones, n, m)
        if least is not None and claude >= least:
            total += 0.7**claude * 0.3 ** (n - claude) * 0.2**random_ones * 0.8 ** (m - random_ones)
    assert chance.noticed(0.7, 0.2, n, m) == pytest.approx(total)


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
