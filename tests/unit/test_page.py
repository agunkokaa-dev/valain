"""P9.3: the report page is made from the JSON of a verdict and needs nothing else."""

import copy
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

from valain.validation import page as module
from valain.validation.page import deepest_fall, main, page

LONG = {"window": 1, "pair": "AUSDT", "side": "long", "flag": ""}
DOC: dict[str, Any] = {
    "format": 1,
    "strategy": {"name": "made_up", "source": "dsl 1\nstrategy made_up"},
    "made_up": False,
    "answer": "NOT PROVEN",
    "reason": "This is NOT PROVEN because of the PBO, which is 0.3 and not 0.05 or less.",
    "final": False,
    "checks": [
        {"name": "DSR", "result": "0.970000", "needed": "0.95 or more", "met": True},
        {"name": "PBO", "result": "0.300000", "needed": "0.05 or less", "met": False},
        {"name": "Flagged", "result": "2.0000%", "needed": "5% or less", "met": True},
        {"name": "Bias gates", "result": "3 files passed", "needed": "every file", "met": True},
        {"name": "Nothing went wrong", "result": "no problems", "needed": "none", "met": True},
    ],
    "scores": {"dsr": 0.97, "pbo": 0.3, "flagged": 0.02},
    "limits": {"dsr": 0.95, "pbo": 0.05, "flagged": 0.05},
    "problems": [],
    "hashes": {k: k * 5 for k in ("config", "margin_table", "registry_head", "snapshot")},
    "engine": "engine 1",
    "settings": {"wallet": 1000.0, "pairs": ["AUSDT", "BUSDT"], "timeframe": "1h"},
    "trials": {"counted": 1234, "before": 34, "first": "2026-01-02"},
    "costs": [{"name": x, "sharpe": s} for x, s in (("a", None), ("b", 1.234), ("c", 0.5))],
    "windows": [
        {"train": ["2024-01-01", "2024-12-30"], "test": ["2024-12-31", "2025-01-02"],
         "pairs": ["AUSDT"], "params": {"p_n": 7}, "trades": 2, "profit": 40.0},
        {"train": ["2024-01-04", "2025-01-02"], "test": ["2025-01-03", "2025-01-04"],
         "pairs": ["AUSDT", "BUSDT"], "params": {"p_n": 9.5}, "trades": 1, "profit": -15.0},
    ],
    "tested": ["2024-12-31", "2025-01-04"],
    "days": [
        {"day": f"2025-01-0{i}", "normal": a, "double": a - 1}
        for i, a in enumerate((100.0, -50.0, -10.0, 5.0, -20.0))
    ],
    "trades": [
        {**LONG, "before_costs": 80, "fees": 3, "funding": -1, "impact": 2, "liquidation": 0,
         "profit": 74},
        {**LONG, "side": "short", "before_costs": -30, "fees": 3, "funding": 1, "impact": 2,
         "liquidation": 0, "profit": -34, "flag": "win turned into a loss"},
        {**LONG, "pair": "BUSDT", "before_costs": 10, "fees": 3, "funding": 0, "impact": 2,
         "liquidation": -20, "profit": -15, "flag": "liquidated"},
    ],
    "configurations": [{"profit": x} for x in (1.0, -1.0, 2.0)],
    "coins": {
        "AUSDT": {
            "first": "2024-01-01T00:00Z",
            "last": "2025-01-04T23:00Z",
            "gaps": {
                "1m-futures": [
                    {"from": f"2024-02-01T{i:02}:00Z", "to": "x", "candles": i + 1}
                    for i in range(12)
                ],
                "1h-mark": [],
            },
        }
    },
    "missing": {"SXPUSDT": "2025-12-05", "WIFUSDT": None},
}  # fmt: skip


def words(html: str) -> str:
    """What a reader sees, without tags, styles and scripts."""
    html = re.sub(r"<(style|script).*?</\1>", "", html, flags=re.S)
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def test_it_shows_everything() -> None:
    text = words(page(DOC))
    for part in (
        "Verdict on made_up Tested days: 2024-12-31 to 2025-01-04",
        "All test windows joined, at the end of each day.",
        "Each window starts with 1,000.00 USDT again",
        "NOT PROVEN (not final) This is NOT PROVEN because of the PBO, which is 0.3",
        "SXPUSDT (delisted 2025-12-05), WIFUSDT. Leaving out coins",
        "no fair sample of all perps",
        "DSR 0.970000 0.95 or more &#10003; met PBO 0.300000 0.05 or less &#10005; not met",
        # 1,000, then 1,100, 1,050, 1,040, 1,045 and 1,025: 75 below the top of 1,100
        "The deepest fall was 75.00 USDT, or 6.8% of the highest balance before it: from "
        "2025-01-00 to 2025-01-04",
        "USDT after real costs 25.00 USDT at double fees 20.00 Sharpe ratio per year 1.23",
        "Trades 3 Attempts counted 1,234",
        "2024-01-01 to 2024-12-30 2024-12-31 to 2025-01-02 AUSDT n = 7 2 40.00 1,040.00",
        "AUSDT, BUSDT n = 9.5 1 -15.00 1,025.00",
        "AUSDT 40.00 2 1 1 BUSDT -15.00 1 0 1",
        "long 59.00 2 1 1 short -34.00 1 0 1",
        "Before any costs 60.00 Fees -9.00 Funding 0.00 Market impact -6.00 Liquidations -20.00 "
        "After real costs 25.00",
        "1,234 attempts are in the registry",
        "34 of them were made before this verdict, the first on 2026-01-02.",
        "Of 3 random combinations of values over all tested days, 2 earned",
        "AUSDT 2024-01-01 2025-01-04 1m-futures: 12",
        "AUSDT, 1m-futures: 12 gaps, the 10 longest 2024-02-01T11:00Z to x: 12 candles",
        "SXPUSDT 2025-12-05 WIFUSDT still trading",
        "Registry head registry_head",
        "It says nothing about what it will earn.",
    ):
        assert part in text, part
    assert "It is no PASS and no reason to trade." in text and "Made-up" not in text
    assert "<title>made_up, NOT PROVEN (not final)</title>" in page(DOC)


def test_made_up_data_is_labelled() -> None:
    html = page({**DOC, "made_up": True, "final": True, "missing": {}, "answer": "FAIL"})
    assert "<title>Made-up data: made_up, FAIL</title>" in html
    text = words(html)
    assert "Made-up data. A test run. It says nothing about the strategy (Rule I2)." in text
    assert "not final" not in text and "reason to trade" not in text and "fair sample" not in text


def test_practice_and_exams_are_labelled() -> None:
    assert "Exam number" not in page(DOC) and "Practice." not in page(DOC)  # an older file
    html = page({**DOC, "practice": True, "exam": None, "answer": "PRACTICE"})
    assert "<title>made_up, PRACTICE</title>" in html and '"answer PRACTICE"' in html
    assert "can't be a PASS and is no reason to trade" in words(html)
    text = words(page({**DOC, "practice": False, "exam": 1234}))
    assert "Exam number 1,234. All ideas together took 1,233 before this one" in text
    assert "NOT PROVEN (not final)" in text and "no rule that judges the exam days alone" in text


def test_it_needs_no_network_and_cannot_be_written_into() -> None:
    bad = '</script><script>alert(1)</script><img src="https://x.org/a.png">'
    sly = copy.deepcopy(DOC)
    sly["strategy"] = {"name": bad, "source": bad}
    sly["problems"] = [bad]
    sly["days"][0]["day"] = sly["windows"][0]["test"][0] = sly["engine"] = sly["reason"] = bad
    sly["coins"] = {bad: DOC["coins"]["AUSDT"]}
    found: list[tuple[str, dict[str, str | None]]] = []

    class Tags(HTMLParser):
        def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
            found.append((tag, dict(attrs)))

    html = page(sly)
    Tags().feed(html)
    assert sum(tag == "script" for tag, _ in found) == 2  # the days, and the page's own
    assert not {"img", "link", "iframe", "a", "form"} & {tag for tag, _ in found}
    assert not any({"src", "href", "onclick", "onerror"} & set(attrs) for _, attrs in found)
    policy = next(a["content"] for tag, a in found if tag == "meta" and "http-equiv" in a)
    assert policy is not None and policy.startswith("default-src 'none';")
    assert "url(" not in html and "@import" not in html and "fetch(" not in html
    days = html.split('id="days">')[1].split("</script>")[0]
    assert json.loads(days)[1] == [bad, 1100.0, 1099.0]
    # a lone \r ends a line in a browser but not in the language: a comment would look like a rule
    rule = page({**DOC, "strategy": {"name": "x", "source": "dsl 1 # a\rstoploss 1%\r\n"}})
    assert "<pre>dsl 1 # astoploss 1%</pre>" in rule and "\r" not in rule


def test_a_walk_forward_that_broke_off() -> None:
    short = {**DOC, "days": DOC["days"][:3], "windows": DOC["windows"][:1], "configurations": []}
    short["days"] = [*short["days"][:2], {**short["days"][2], "double": None}]
    short["problems"] = ["the engine <stopped>"]
    text = words(page(short))
    assert "Problems the engine &lt;stopped&gt;" in text and "USDT after real costs 40.00" in text
    assert "The test broke off: only 3 of 5 days were tested." in text
    assert "USDT at double fees not complete" in text and "All test windows" not in text
    empty = {**short, "days": [], "windows": [], "trades": [], "coins": {}}
    empty["scores"] = {"dsr": None, "pbo": None, "flagged": None}
    text = words(page(empty))
    assert "No test window was finished, so there is no balance." in text and "No trades." in text


def test_nothing_lost_is_not_minus_nothing() -> None:
    free = {**DOC["trades"][0], "fees": 0.0, "impact": 0.0, "profit": 79}
    gains = [{"day": "2025-01-01", "normal": 1.0, "double": 1.0}]
    text = words(page({**DOC, "trades": [free], "days": gains}))
    assert "USDT, deepest fall 0.00" in text and "Fees 0.00" in text and "-0.00" not in text


def test_the_deepest_fall() -> None:
    assert deepest_fall([10, 12, 9, 11, 13, 10.5, 12, 8, 14]) == (4, 7, 5)
    assert deepest_fall([1, 2, 3]) == (0, 0, 0)
    assert deepest_fall([5, 3, 2]) == (0, 2, 3)


@pytest.mark.parametrize(
    ("low", "high", "ticks"),
    [
        (9_100, 21_000, [5_000, 10_000, 15_000, 20_000, 25_000]),
        (-0.3, 0.4, [-0.4, -0.2, 0, 0.2, 0.4]),
        (1_000, 1_000, [1_000, 1_250]),
        (0, 0, [0, 0.25]),
    ],
)
def test_round_numbers_at_the_axis(low: float, high: float, ticks: list[float]) -> None:
    assert module._ticks(low, high) == pytest.approx(ticks)


def test_a_page_can_be_made_again(tmp_path: Path) -> None:
    path = tmp_path / "v.json"
    path.write_text(json.dumps(DOC), encoding="utf-8")
    main([str(path)])
    assert path.with_suffix(".html").read_text("utf-8") == page(DOC)
    with pytest.raises(FileExistsError):
        main([str(path)])
    with pytest.raises(KeyError):
        module.write({}, tmp_path / "bad.html")
    assert not (tmp_path / "bad.html").exists()  # or it would be in the way later
