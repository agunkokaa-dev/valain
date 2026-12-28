"""P10.18: the saved result of a run on the Backtest page, and nothing of an exam."""

import json
import os
import random
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from test_app import Site, site  # noqa: F401  (a fixture)
from test_mcp_server import START, project
from test_practice import rows
from test_research import two_windows
from test_runs import ASKED
from test_verdict import DAY, Scripted

from valain.app import runs, saved
from valain.costs.data import read
from valain.data_guard.quality import PRICES
from valain.engine.base import Config, Result, Timerange
from valain.jobs import files
from valain.jobs.__main__ import run
from valain.validation import honest, practice, verdict

PAGE = Path(saved.__file__).parent / "static"


class Priced(Scripted):
    """The same trades, every other one short, at prices that give their profit: the price move,
    less both fees."""

    def _trades(self, n: float, config: Config, days: Timerange, fee: float) -> Result:
        told, found = super()._trades(n, config, days, fee), []
        for i, t in enumerate(told.trades):
            side, amount = (-1 if i % 2 else 1), 0.1
            entry = amount * t.open_price
            close = (t.profit + entry * (side + fee)) / (amount * (side - fee))
            found.append(replace(t, is_short=side < 0, amount=amount, close_price=close))
        return replace(told, trades=tuple(found))


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """A project with a backtest, a search and a verdict on made-up data, as the runner writes them.
    The verdict is marked as one on practice days, which only real data has."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(verdict, "CONFIGURATIONS", 12)
        patch.setattr(verdict, "windows", two_windows)
        patch.setattr(honest, "WATCHED", 5)
        home = project(tmp_path_factory.mktemp("saved") / "home", "A")
        snapshot = next((home / "data" / "snapshots").glob("*.json")).stem
        days = [f"{START + i * DAY:%Y-%m-%d}" for i in (1, 60)]
        for kind in ("backtest", "hyperopt", "verdict"):
            asked = {**ASKED, "kind": kind, "snapshot": snapshot, "wallet": 40.0}
            asked |= {"stake_amount": 1.0, "strategy": "made_up"}
            asked |= {} if kind == "verdict" else {"days": days}
            engine = Priced()
            engine.edge = 0.0  # so that enough of the 12 fixed settings earn, and there is a PBO
            run(home, files.create(home, asked), lambda: None, engine)
    (judged,) = (home / "reports" / "verdicts").glob("*.json")
    change(judged, practice=True, answer="PRACTICE")
    change(home / "reports" / "practice" / judged.name, answer="PRACTICE")
    yield home


def change(path: Path, **more: object) -> None:
    path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), **more}), "utf-8")


@pytest.fixture
def home(made: Path, tmp_path: Path) -> Path:
    """A copy, to damage."""
    return Path(shutil.copytree(made, tmp_path / "home"))


def names(home: Path) -> dict[int, str]:
    return {n: files.load(home, n).end["saved"] for n in (1, 3)}


def test_the_trades_and_scores_are_those_of_the_saved_result(made: Path) -> None:
    for number, name in names(made).items():
        told = saved.trades(made, number)
        doc = json.loads((made / "reports/practice" / f"{name}.json").read_text("utf-8"))
        assert {t["side"] for t in told["trades"]} == {"long", "short"}
        assert len(told["trades"]) == doc["costs"][1]["trades"] == len(doc["trades"]) > 20
        assert told["words"] == doc["honest"]["words"] != []
        plain = [{k: v for k, v in t.items() if k != "costs"} for t in told["trades"]]
        assert plain == doc["trades"]
        assert sum(t["profit"] for t in plain) == pytest.approx(doc["costs"][1]["profit"])
        if number == 1:
            assert told["scores"] is None and not any("costs" in t for t in told["trades"])
            continue
        report = json.loads((made / "reports/verdicts" / f"{name}.json").read_text("utf-8"))
        for score, key in zip(told["scores"], ("dsr", "pbo", "flagged"), strict=True):
            assert score["score"] == report["scores"][key] is not None
            assert score["limit"] == report["limits"][key]
        for score, check in zip(told["scores"], report["checks"], strict=False):
            assert {k: score[k] for k in check} == check
        for t, paid in zip(told["trades"], report["trades"], strict=True):
            c = t["costs"]
            assert (t["opened"], c["before"], c["fees"]) == (
                *(paid["opened"], paid["before_costs"], paid["fees"]),
            )
            # The page works the price move out from the prices, also for a backtest.
            way = -1 if t["side"] == "short" else 1
            moved = way * t["amount"] * (t["close_price"] - t["open_price"])
            assert c["before"] == pytest.approx(moved, abs=1e-9)
            left = c["before"] - c["fees"] + c["funding"] - c["impact"] + c["liquidation"]
            assert left == pytest.approx(t["profit"], abs=1e-9)
    with pytest.raises(ValueError, match="run 2 saved no trades"):
        saved.trades(made, 2)  # a search


@pytest.mark.parametrize("room", [practice.ROOM, 3000])
def test_the_candles_are_those_of_the_saved_page(
    home: Path, monkeypatch: pytest.MonkeyPatch, room: int
) -> None:
    """Against the packed numbers of the page, read by the decoder of test_practice.py, and against
    the prices of the snapshot. With little room the page has larger candles between the trades."""
    monkeypatch.setattr(practice, "ROOM", room)
    name, doc, _ = saved._result(home, 1)
    page = home / "reports" / "practice" / f"{name}.html"
    snapshot = next((home / "data" / "snapshots").glob("*.json"))
    config = Config(snapshot.with_suffix(""), ("AUSDT",), "1h", 3, 1.0, 40.0)
    if room != practice.ROOM or room == 3000:
        few = doc["trades"][:2]
        days = Timerange(START + DAY, START + 61 * DAY)
        part = practice.Part(days, practice_strategy(), {})
        drawn = practice.chart(config, [part], few, room)
        assert drawn["rough"] > drawn["step"]
        page.write_text(f"<p>{saved.DATA}{json.dumps(drawn)}</script>", "utf-8")
    text = page.read_text("utf-8")
    data = json.loads(text.split(saved.DATA)[1].split("</script>")[0])
    (coin,) = data["coins"]
    scale = 10 ** coin["digits"]
    fine = {r[0]: r[1:5] for r in rows(coin["fine"], data["step"])}
    rough = {r[0]: r[1:5] for r in rows(coin["rough"], data["rough"])} if coin["rough"] else {}
    prices = {r[0] // 60_000: r[1:] for r in read(config, "AUSDT", "1h-futures", PRICES).rows()}
    sizes = set()
    for i, t in enumerate(doc["trades"]):
        told = saved.candles(home, 1, i)
        got = told["candles"]
        opened, closed = (saved._minute(t[k]) for k in ("opened", "closed"))
        first, last = (saved._minute(f"{d}T00:00Z") for d in doc["days"])
        assert got[0][0] <= max(first, opened - 1800) and got[-1][0] >= min(last, closed)
        assert got == sorted(got) and told["digits"] == coin["digits"]
        for (at, *price, size), after in zip(got, [*got[1:], [10**9]], strict=True):
            page_has = fine if size == data["step"] else rough
            assert price == [p / scale for p in page_has[at]]
            if size == 60:
                assert price == pytest.approx(prices[at])
            assert at + size <= after[0]  # none lies on another
            sizes.add(size)
    assert sizes == ({60} if room != 3000 else {60, data["rough"]})


def practice_strategy() -> Any:
    from test_verdict import STRATEGY

    return STRATEGY


def test_nothing_of_an_exam_and_nothing_without_the_word_practice(home: Path) -> None:
    """D-034, D-041. Both addresses, whatever the files hold."""

    def refused(number: int, why: str) -> None:
        for ask in (lambda: saved.trades(home, number), lambda: saved.candles(home, number, 0)):
            with pytest.raises(ValueError, match=why):
                ask()

    name = names(home)[3]
    report = home / "reports" / "verdicts" / f"{name}.json"
    result = home / "reports" / "practice" / f"{name}.json"
    whole = report.read_text("utf-8"), result.read_text("utf-8")
    kept = json.loads(whole[0])
    assert saved.trades(home, 3)["trades"] and saved.candles(home, 3, 0)["candles"]

    # The job of an exam, though its file names a saved result that is there.
    exam = files.create(home, {**ASKED, "exam": 1})
    files.add(home, exam, "end", state="done", saved=name)
    refused(exam, "nothing of an exam is shown")

    # A report that says exam, or doesn't say practice.
    for more in ({"exam": 1}, {"practice": False}, {"practice": None}, {"practice": "yes"}):
        change(report, **more)
        refused(3, "only the trades of a practice verdict are shown")
        report.write_text(whole[0], "utf-8")
    for key in ("practice", "exam"):
        doc = json.loads(whole[0])
        del doc[key]
        report.write_text(json.dumps(doc), "utf-8")
        refused(3, "can't be shown")
        report.write_text(whole[0], "utf-8")

    # One that is damaged is not one that is gone: the saved result can't speak for it.
    for text in ("{}", "[]", "null", "0", '""', "", "{"):
        report.write_text(text, "utf-8")
        refused(3, "can't be shown")
    for key in ("scores", "limits", "checks", "trades"):
        report.write_text(json.dumps({k: v for k, v in kept.items() if k != key}), "utf-8")
        with pytest.raises(ValueError, match=f"run 3 can't be shown: KeyError: '{key}'"):
            saved.trades(home, 3)

    # What each trade paid is told only if the report has the same trades.
    change(report, **{**kept, "trades": kept["trades"][1:]})
    assert not any("costs" in t for t in saved.trades(home, 3)["trades"])
    report.write_text(whole[0], "utf-8")
    assert all("costs" in t for t in saved.trades(home, 3)["trades"])

    # Without its report only the saved result can say it.
    report.unlink()
    assert saved.trades(home, 3)["scores"] is None and saved.candles(home, 3, 0)["candles"]
    change(result, answer="NOT PROVEN")
    refused(3, "only the trades of a practice verdict are shown")
    result.write_text(whole[1], "utf-8")

    # A name leads nowhere else: neither that of the job nor that of the report.
    (home / "reports" / "secret.json").write_text(whole[0], "utf-8")
    for link in ("../secret.html", "../verdicts/../secret.html", "../verdicts/x.html/../y.html"):
        change(result, report=link)
        refused(3, "it names no report")
    for odd in ("../verdicts/" + name, "..\\verdicts\\" + name, name + "\n", "", 5, None):
        number = files.create(home, ASKED)
        files.add(home, number, "end", state="done", saved=odd)
        refused(number, "is gone" if isinstance(odd, str) else "saved no trades")


def test_what_is_gone_or_damaged_is_told(home: Path) -> None:
    name = names(home)[1]
    folder = home / "reports" / "practice"
    for wrong in (-1, 10**6):
        with pytest.raises(ValueError, match=f"run 1 has no trade {wrong}"):
            saved.candles(home, 1, wrong)
    page = (folder / f"{name}.html").read_text("utf-8")
    whole = (folder / f"{name}.json").read_text("utf-8")
    for text in (
        "",
        page[: len(page) // 2],
        f"{saved.DATA}{{}}</script>",
        f"{saved.DATA}[</script>",
    ):
        (folder / f"{name}.html").write_text(text, "utf-8")
        with pytest.raises(ValueError, match="the saved page with the candles can't be read: "):
            saved.candles(home, 1, 0)
    (folder / f"{name}.html").unlink()
    with pytest.raises(ValueError, match="the saved page with the candles is gone"):
        saved.candles(home, 1, 0)
    assert saved.trades(home, 1)["trades"]  # they are still told
    for text in ("", "[]", "{}", '{"kind":"backtest","trades":5}'):
        (folder / f"{name}.json").write_text(text, "utf-8")
        with pytest.raises(ValueError, match="the saved result of run 1 can't be shown"):
            saved.trades(home, 1)
    old = json.loads(whole)
    del old["honest"]
    (folder / f"{name}.json").write_text(json.dumps(old), "utf-8")
    assert saved.trades(home, 1)["words"] == []
    (folder / f"{name}.json").unlink()
    with pytest.raises(ValueError, match="the saved result of run 1 is gone"):
        saved.trades(home, 1)


def test_both_addresses_only_read(site: Site, made: Path) -> None:  # noqa: F811
    shutil.copytree(made / "build", site.home / "build")
    shutil.copytree(made / "reports", site.home / "reports")
    before = {p: p.stat().st_mtime_ns for p in site.home.rglob("*")}
    status, _, text = site.ask("/api/runs/3")
    assert status == 200 and json.loads(text) == saved.trades(made, 3)
    status, _, text = site.ask("/api/runs/3/candles?trade=2")
    assert status == 200 and json.loads(text) == saved.candles(made, 3, 2)
    for path in (
        "/api/runs/2",
        "/api/runs/9",
        "/api/runs/1/candles",
        "/api/runs/1/candles?trade=x",
    ):
        status, _, text = site.ask(path)
        assert status == 400 and json.loads(text)["error"], path
    for method in ("POST", "PUT", "DELETE"):
        assert site.ask("/api/runs/3", method, Origin=site.own)[0] == 405
    assert {p: p.stat().st_mtime_ns for p in site.home.rglob("*")} == before


def lived() -> list[dict[str, Any]]:
    """Accounts with the table of their starting months, as the core works it out (P9.6): three by
    chance, one that falls by exactly 10%, and one with too few days."""
    found = []
    first, wallet, watched = datetime(2020, 12, 23, tzinfo=UTC), 1000.0, 180
    flat = [0.0] * 40
    for days in (
        *(chance(seed) for seed in (1, 2, 3)),
        flat + [500.0, -150.0] + [0.0] * 300,
        [0.0] * 180,  # just enough for the first start
        flat,
    ):
        dates = [f"{first + i * DAY:%Y-%m-%d}" for i in range(len(days))]
        starts = [i for i, d in enumerate(dates) if i == 0 or d.endswith("-01")]
        table = honest.survival(days, starts, wallet, watched)
        shown = {"first": dates[0], "last": dates[-1], "days": days, "wallet": wallet}
        found.append({**shown, "watched": watched, "survival": table})
    return found


def chance(seed: int) -> list[float]:
    rng = random.Random(seed)
    return [rng.gauss(0.1, 9.0) for _ in range(1104)]


def test_every_run_is_in_the_list(tmp_path: Path) -> None:
    """The page showed only the newest 100, so the one verdict was missing from it (D-041)."""
    files.create(tmp_path, {**ASKED, "strategy": "the_first"})
    for _ in range(120):
        files.create(tmp_path, {**ASKED, "kind": "backtest"})
    listed = runs.listed(tmp_path)
    assert [r["number"] for r in listed] == list(range(121, 0, -1))
    assert listed[-1]["strategy"] == "the_first"


@pytest.mark.skipif(not shutil.which("node") and "CI" not in os.environ, reason="needs node")
def test_the_page_shows_what_was_saved(made: Path, tmp_path: Path) -> None:
    def told(number: int) -> dict[str, Any]:
        try:
            result = saved.trades(made, number)
        except ValueError as e:
            result = {"error": str(e)}
        return {"job": runs.one(made, number), "result": result}

    judged = told(3)
    last = judged["job"]["steps"][-1]
    last |= {"answer": "PRACTICE", "reason": "This is PRACTICE because of the days."}
    all_ = {"backtest": told(1), "search": told(2), "judged": judged, "lived": lived()}
    (tmp_path / "told.json").write_text(json.dumps(all_), "utf-8")
    check = Path(__file__).with_name("backtest_check.mjs")
    ran = subprocess.run(
        ["node", check, PAGE, tmp_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr
