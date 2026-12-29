"""P10.27: rules that an agent hands in for the human to read."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from test_app import Site
from test_dsl_parser import EXAMPLES
from test_mcp_server import create as tools
from test_mcp_server import talk
from test_verdict import STRATEGY, Scripted
from test_work import (  # noqa: F401  (fixtures too)
    OTHER,
    app,
    ended,
    examples,
    home,
    look,
    press,
    untouched,
    wanted,
)

from valain.gate import drafts
from valain.gate.checks import Refused
from valain.registry.ideas import Ideas

FADE = EXAMPLES["funding_fade"]


@pytest.fixture
def idea(home: Path) -> Ideas:  # noqa: F811
    log = Ideas(home / "registry" / "ideas.jsonl")
    log.add("SOL", 1.0, "5s", "Funding is high")
    log.add("WIF", 1.0, "5s", "It fell too fast")
    return log


def test_a_draft_is_written_once_and_comes_back(home: Path, idea: Ideas) -> None:  # noqa: F811
    first = drafts.hand_in(home, FADE, 1, ["max_hold", "stretch"], " Is 3 days fine? ")
    assert (first.number, first.idea, first.strategy) == (1, 1, "funding_fade")
    assert (first.source, first.added) == (FADE, ("max_hold", "stretch"))
    assert first.note == "Is 3 days fine?" and drafts.load(home, 1) == first
    file = home / "build" / "drafts" / "000001.json"
    written = file.read_bytes()
    assert json.loads(written)["format"] == "valain-draft-v1"
    # The very same again is no new draft. Anything else is one, and the old one stays.
    assert drafts.hand_in(home, FADE, 1, ["max_hold", "stretch"], "Is 3 days fine?") == first
    second = drafts.hand_in(home, FADE, 1, ["max_hold"], "Is 3 days fine?")
    assert (second.number, drafts.numbers(home)) == (2, [1, 2])
    assert file.read_bytes() == written and drafts.listed(home) == [second, first]


def test_two_at_once_get_two_numbers(home: Path) -> None:  # noqa: F811
    sources = [FADE.replace("6%", f"{n}%") for n in range(1, 9)]
    with ThreadPoolExecutor(8) as pool:
        made = list(pool.map(lambda s: drafts.hand_in(home, s, None), sources))
    assert sorted(d.number for d in made) == list(range(1, 9))
    assert {d.source for d in drafts.listed(home)} == set(sources)


def test_what_is_no_draft_is_refused(home: Path, idea: Ideas) -> None:  # noqa: F811
    for wrong, why in (
        ({"source": FADE.replace("stoploss 6%", "")}, "this strategy can't be used: line"),
        ({"source": "import os"}, "looks like Python"),
        ({"source": FADE + "#" * 20_000}, "at most 20,000 letters"),
        ({"note": "x" * 1001}, "at most 20,000 letters, and its note 1,000"),
        ({"note": "\ud800"}, "can't be saved"),
        ({"idea": 3}, "there is no idea 3"),
        ({"idea": 0}, "there is no idea 0"),
        ({"added": ["leverage"]}, "added names \\['leverage'\\], which these rules don't have"),
        ({"added": ["long"]}, "It can name \\['exit short', 'limit', 'max_hold', 'short'"),
    ):
        given: dict[str, Any] = {"source": FADE, "idea": 1, **wrong}
        with pytest.raises(Refused, match=why):
            drafts.hand_in(home, **given)
    assert not (home / "build").exists()


def test_a_damaged_draft_hides_no_other(home: Path) -> None:  # noqa: F811
    for n in range(1, 6):
        drafts.hand_in(home, FADE.replace("6%", f"{n}%"), None)
    folder = home / "build" / "drafts"
    good = json.loads((folder / "000005.json").read_text("utf-8"))
    (folder / "000001.json").write_text("{", "utf-8")
    (folder / "000002.json").write_text(json.dumps({**good, "number": 7}), "utf-8")
    (folder / "000003.json").write_text(json.dumps({**good, "number": 3, "idea": "1"}), "utf-8")
    (folder / "000004.json").write_text(json.dumps({**good, "number": 4, "more": 1}), "utf-8")
    assert [d.number for d in drafts.listed(home)] == [5]
    for n in (1, 2, 3, 4, 9):
        with pytest.raises(ValueError, match=f"draft {n}"):
            drafts.load(home, n)
    assert drafts.hand_in(home, FADE, None).number == 6


def test_an_agent_hands_in_and_the_human_runs_it(
    app: Site,  # noqa: F811
    home: Path,  # noqa: F811
    idea: Ideas,
) -> None:
    """The way of the plan: the agent hands rules in, the human reads them in plain words with what
    the agent added marked, and their press starts just these."""

    async def script(call: Any) -> None:
        given = {"source": STRATEGY.source, "idea": 2, "added": ["k", "stoploss"]}
        ok, text = await call("hand_in_draft", **given, note="Is 90% too far?")
        assert ok and "Draft 1 is handed in: made_up for idea 2." in text
        assert "/work#draft-1" in text and "decides if it runs" in text
        ok, text = await call("hand_in_draft", source="dsl 1")
        assert not ok and "can't be used" in text
        ok, text = await call("hand_in_draft", source=STRATEGY.source, added=["wick"])
        assert not ok and "wick" in text

    talk(tools(home, Scripted()), script)
    untouched(home)  # a draft is no run and no try
    (told,) = look(app, "/api/drafts")["drafts"]
    assert (told["number"], told["idea"], told["strategy"]) == (1, 2, "made_up")
    shown = look(app, "/api/rules/draft/1")
    assert (shown["idea"], shown["note"]) == (2, "Is 90% too far?")
    marks = [(p["label"], [x["added"] for x in p["lines"]], p["there"]) for p in shown["parts"][:6]]
    assert marks == [
        ("Buy (long) when", [True], True),  # it has k in it
        ("Close the long when", [False], True),
        ("Sell short when", [False], False),
        ("Stop loss", [True], True),
        ("Take profit", [False], False),
        ("Longest hold", [False], False),
    ]
    assert shown["parts"][0]["lines"][0]["text"] == (
        "The 9-hour RSI (n) of the price is above −0.25 (k)."
    )
    assert press(app, wanted(app, "draft", "1", idea=1))[0] == 400  # they belong to idea 2
    assert press(app, wanted(app, "draft", "1"))[0] == 201
    job = ended(app, 1)
    assert (job["state"], job["idea"], job["source"]) == ("done", 2, STRATEGY.source)


def test_a_draft_that_was_replaced_cannot_be_run_unread(
    app: Site,  # noqa: F811
    home: Path,  # noqa: F811
    idea: Ideas,
) -> None:
    drafts.hand_in(home, STRATEGY.source, 1)
    sent = wanted(app, "draft", "1")
    drafts.hand_in(home, OTHER, 2)  # for another idea: it takes nobody's place
    drafts.hand_in(home, OTHER, None)
    drafts.hand_in(home, OTHER, 1, note="Closer stop")
    status, told = press(app, sent)
    assert (status, told["kind"], told["rules"]["name"]) == (409, "changed", "4")
    assert told["rules"]["source"] == OTHER and "handed in new rules" in told["error"]
    untouched(home)
    # Opened again on purpose, the older one still runs: the page knows of the newer one now.
    assert press(app, wanted(app, "draft", "1"))[0] == 201
    ended(app, 1)


def test_new_rules_also_replace_an_earlier_run_and_an_example(
    app: Site,  # noqa: F811
    home: Path,  # noqa: F811
    idea: Ideas,
) -> None:
    """As after "Change one thing": run 1 is open while the agent hands in new rules."""
    assert press(app, wanted(app, idea=1))[0] == 201
    ended(app, 1)
    ran, example = wanted(app, "run", "1"), wanted(app, idea=1)
    free, other = wanted(app), wanted(app, idea=2)
    drafts.hand_in(home, OTHER, 1)
    for sent in (ran, example):
        status, told = press(app, sent)
        assert (status, told["kind"], told["rules"]["name"]) == (409, "changed", "1")
    for number, sent in ((2, free), (3, other)):  # they belong to no idea, or to another one
        assert press(app, sent)[0] == 201
        ended(app, number)
    assert press(app, wanted(app, "run", "1"))[0] == 201  # opened again on purpose
    ended(app, 4)


def test_a_draft_file_that_was_changed_is_not_run(app: Site, home: Path) -> None:  # noqa: F811
    drafts.hand_in(home, STRATEGY.source, None)
    sent = wanted(app, "draft", "1")
    file = home / "build" / "drafts" / "000001.json"
    other = {**json.loads(file.read_text("utf-8")), "source": OTHER}
    file.write_text(json.dumps(other), "utf-8")
    status, told = press(app, sent)
    assert (status, told["kind"], told["rules"]["source"]) == (409, "changed", OTHER)
    file.unlink()
    assert press(app, sent)[0] == 400
    untouched(home)
