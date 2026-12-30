"""P10.7: the runs of an idea side by side, the most tries it may use, and pages in a sandbox."""

import json
import math
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from test_app import Site, site  # noqa: F401  (a fixture)
from test_honest import START, S
from test_mcp_server import DAYS, RUN, Call, create, project, talk
from test_verdict import DAY, Scripted

from valain.app import research, runs
from valain.engine.base import Config, Timerange
from valain.jobs import files, work
from valain.registry.backup import COPY, RESULTS, Backup
from valain.registry.ideas import Ideas, overview
from valain.registry.limits import ALL, limit, limits
from valain.registry.trials import Registry
from valain.validation import honest as numbers
from valain.validation import practice, verdict
from valain.validation.dsr import expected_best

PAGE = Path(research.__file__).parent / "static"


def two_windows(period: Timerange, *_: object) -> tuple[verdict.Window, ...]:
    a, b = period.start + 30 * DAY, period.start + 50 * DAY
    first = verdict.Window(Timerange(period.start, a), Timerange(a, b))
    return first, verdict.Window(Timerange(period.start + 20 * DAY, b), Timerange(b, period.end))


def normal(survival: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in survival.items() if k != "double"}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(verdict, "CONFIGURATIONS", 3)
    monkeypatch.setattr(verdict, "windows", two_windows)
    home = project(tmp_path / "home", "A")
    Ideas(home / "registry" / "ideas.jsonl").add("SOL", 123.0, "5s", "Buyers wait below")
    return home


def test_a_run_past_the_most_tries_is_refused_and_the_page_shows_the_others(
    home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(numbers, "WATCHED", 5)  # of 40 tested days, so there are two starts
    given = {**RUN, "snapshot_name": next((home / "data/snapshots").glob("*.json")).stem}
    given |= {"wallet": 40.0, "stake_amount": 1.0}  # so small that a limit is hit
    registry = home / "registry"
    asked: list[tuple[str, dict[str, Any], int]] = [
        ("start_backtest", DAYS, 1),
        ("start_hyperopt", {**DAYS, "epochs": 2}, 2),
        ("start_verdict", {"epochs": 2}, 2 * (2 + 1) + 3),  # two windows, and the configurations
    ]

    def used() -> int:
        log = Registry(registry / "dev" / "trials.jsonl").verify()
        return sum(e["event"] == "start" for e in log)

    async def script(call: Call) -> None:
        for job, (tool, more, needs) in enumerate(asked, 1):
            before = used()
            limit(registry, 1, before + needs - 1)
            ok, text = await call(tool, **given, **more, idea=1)
            assert (
                not ok and f"needs up to {needs} tries. Idea 1 has used {before}, and the" in text
            )
            assert f"allows {before + needs - 1}. Nothing was started" in text
            assert used() == before and files.numbers(home) == list(range(1, job))
            limit(registry, 1, before + needs)
            ok, text = await call(tool, **given, **more, idea=1)
            assert ok, text
            assert (await call("get_result", job=job))[0]
            assert used() == before + needs  # what it was said to need is what it took
        assert f", at most {used()} allowed.\n" in (await call("list_ideas"))[1]
        assert not (await call("start_backtest", **given, **DAYS, idea=1))[0]
        # A damaged file is no permission, but a run without an idea has no limit.
        (registry / "limits.json").write_text('{"1": "many"}')
        ok, text = await call("start_backtest", **given, **DAYS, idea=1)
        assert not ok and "limits.json is damaged" in text and used() == 12
        (registry / "limits.json").write_text('{"1": 12}')
        assert (await call("start_backtest", **given, **DAYS))[0]
        assert (await call("get_result", job=4))[0]

    talk(create(home, Scripted()), script)

    told = research.everything(home)
    assert [(i["number"], i["made_up"], i["most"]) for i in told["ideas"]] == [(1, 12, 12)]
    assert told["gone"] == []
    newest, judged, searched, first = told["runs"]
    assert [(r["number"], r["idea"], r["tries"]) for r in told["runs"]] == [
        *((4, None, 1), (3, 1, 9), (2, 1, 2), (1, 1, 1)),
    ]
    assert searched["luck"] is searched["honest"] is newest["luck"] is None
    (saved,) = (home / "reports" / "verdicts").glob("*.json")
    doc = json.loads(saved.read_text("utf-8"))
    # The luck line is the one of the verdict: its count, its variance, the same formula.
    count, spread = doc["trials"]["counted"], doc["trials"]["variance_used"]
    assert judged["luck"] == {
        "trials": count,
        "sharpe": expected_best(count, spread) * math.sqrt(365),
    }
    assert count == 12 and judged["costs"] == doc["costs"]
    assert (judged["answer"], judged["reason"]) == (doc["answer"], doc["reason"])
    for run in (first, judged):
        page = home / "reports" / "practice" / f"{run['saved']}.json"
        honest = json.loads(page.read_text("utf-8"))["honest"]
        assert run["honest"] == {
            "fall": honest["deepest_fall"],
            "fall_share": honest["deepest_fall_share"],
            "worst_fall_share": honest["worst_fall_share"],
            "holding": honest["holding"]["profit"],
        }
        # The page doesn't need the starting months. The Backtest page has them, of every run.
        ended = runs.one(home, run["number"])["steps"][-1]["honest"]
        assert ended == {**run["honest"], "survival": normal(honest["survival"])}
        shown = research.practice_page(home, run["saved"])
        assert shown and shown == page.with_suffix(".html").read_bytes()
    if not shutil.which("node") and "CI" not in os.environ:
        return
    for name, sent in (("told", told), ("job", runs.one(home, 3))):
        (tmp_path / f"{name}.json").write_text(json.dumps(sent), "utf-8")
    check = Path(__file__).with_name("tries_check.mjs")
    given_ = [PAGE / "tries.mjs", tmp_path / "told.json", tmp_path / "job.json", saved]
    ran = subprocess.run(
        ["node", check, *given_], capture_output=True, text=True, encoding="utf-8", timeout=60
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr
    # The same tries in 3D (P10.23).
    check = check.with_name("scene_check.mjs")
    ran = subprocess.run(
        ["node", check, PAGE, tmp_path / "told.json", tmp_path / "job.json"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr
    # And the script of the page itself, with the same answers. Then of the Ideas page (P10.22).
    for name in ("page_check.mjs", "ideas_check.mjs"):
        ran = subprocess.run(
            ["node", check.with_name(name), PAGE, tmp_path],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=60,
        )
        assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr


def test_the_fall_in_percent_and_not_the_other_one(home: Path) -> None:
    """1,000, 750, 2,000, 1,700: down 25% early, and 15% in the fall that cost more USDT."""
    days = {"AUSDT": Timerange(START, START + 3 * DAY)}
    config = Config(home / "no prices", ("AUSDT",), "1h", 1, 300.0, 1000.0)
    honest = numbers.numbers(S, config, days, [], [-250.0, 1250.0, -300.0])
    facts: dict[str, Any] = {}
    order = cast(Any, SimpleNamespace(home=home, config=config))
    work._drawn(order, "x", lambda: ({"honest": honest}, ()), facts)
    assert facts["honest"]["fall_share"] == 0.15 and facts["honest"]["worst_fall_share"] == 0.25
    assert facts["honest"]["survival"] == normal(honest["survival"])
    assert "double" in honest["survival"] and "double" not in facts["honest"]["survival"]


def test_budget_and_limit_stay_in_the_browser() -> None:
    """All that the pages ask the app for. Research: the runs, one job, and the most tries of an
    idea. Backtest: the jobs, one of them, its trades, their candles, and to stop it. Ideas: only
    to read them and the runs."""
    script = (PAGE / "backtest.js").read_text("utf-8")
    assert re.findall(r"\bask\((.*?)\)(?:[,;]| :)", script) == [
        "'/api/runs/' + job.number + '/candles?trade=' + t.i",
        "'/api/jobs'",
        "'/api/jobs/' + n + '?after=' + (job?.number === n ? steps.length : 0)",
        "'/api/runs/' + n",
        "'/api/jobs/' + job.number + '/stop', { method: 'POST' }",
    ]
    away = r"fetch\(|XMLHttpRequest|sendBeacon|WebSocket"
    assert not re.findall(away, script)
    assert len(re.findall(away, (PAGE / "page.mjs").read_text("utf-8"))) == 1  # in ask()
    script = (PAGE / "research.js").read_text("utf-8")
    assert re.findall(r"\bask\((.*?)\)[,;]", script) == [
        "'/api/jobs/' + r.number",
        "'/api/limit', { method: 'POST', headers: { 'content-type': 'application/json' }, "
        "body: JSON.stringify({ idea, most }) }",
        "'/api/research'",
    ]
    assert not re.findall(away, script)
    script = (PAGE / "ideas.js").read_text("utf-8")
    assert re.findall(r"\bask\((.*?)\)[,;]", script) == ["'/api/research'", "'/api/ideas'"]
    assert not re.findall(away, script)


def test_tries_of_a_run_that_died_and_nothing_of_an_exam(home: Path) -> None:
    """The count comes from the registry, so it also holds what a dead runner never wrote down."""
    log = Registry(home / "registry" / "main" / "trials.jsonl")
    trial = {"kind": "backtest", "strategy": {}, "config": {}, "snapshot": "", "timerange": []}
    asked = {"kind": "verdict", "strategy": "s", "source": "", "pairs": [], "timeframe": "1h"}
    asked |= {"made_up": False, "idea": 1, "exam": None, "days": None}

    def job(tries: int, **more: Any) -> None:
        number = files.create(home, {**asked, **more})
        before = 0 if more.get("made_up") else len(log.verify())
        files.add(home, number, "begin", pid=1, trials=before)
        for _ in range(tries):
            log.start({**trial, "idea": 1, **({"exam": "x"} if more.get("exam") else {})})

    job(5)
    job(0, made_up=True)
    job(4, exam=7)
    broken = files.create(home, asked)  # its runner could not start
    files.add(home, broken, "end", state="failed")
    job(2)
    told = research.everything(home)
    assert [(r["number"], r["state"], r["tries"]) for r in told["runs"]] == [
        *((5, "stopped", 2), (4, "failed", 0), (2, "stopped", 0), (1, "stopped", 5)),
    ]
    assert (told["ideas"][0]["tries"], told["ideas"][0]["exams"]) == (11, 1)

    # Without the file of a run its tries must not be shown as those of the run before it.
    text = files.path(home, 3).read_bytes()
    for change in (Path.unlink, lambda path: path.write_text("damaged\n")):
        files.path(home, 3).write_bytes(text)
        change(files.path(home, 3))
        told = research.everything(home)
        assert {r["number"]: r["tries"] for r in told["runs"]} == {5: 2, 4: 0, 2: None, 1: None}
        assert told["gone"] == [3]  # and the page says so


def test_the_logs_are_checked_again_only_if_they_changed(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[Path] = []
    monkeypatch.setattr(research, "overview", lambda r: (asked.append(r), overview(r))[1])
    now = [1000.0]
    monkeypatch.setattr(research.time, "monotonic", lambda: now[0])
    ideas = Ideas(home / "registry" / "ideas.jsonl")
    for wait, more, found, checks in ((0, 0, 1, 1), (9, 0, 1, 1), (9, 1, 2, 2), (0, 1, 3, 3)):
        now[0] += wait
        for _ in range(more):
            ideas.add("SOL", 1.0, "5s", "more")
        told = research.everything(home)
        assert (len(told["ideas"]), len(asked)) == (found, checks)

    def slow(registry: Path) -> dict[str, Any]:
        now[0] += 5
        return overview(registry)

    monkeypatch.setattr(research, "overview", slow)
    for wait, found in ((1, 4), (99, 4), (2, 6)):  # after 5 seconds of work it waits for 100
        ideas.add("SOL", 1.0, "5s", "more")
        now[0] += wait
        assert len(research.everything(home)["ideas"]) == found


def test_a_practice_page_opens_in_a_sandbox(site: Site) -> None:  # noqa: F811
    folder = site.home / "reports" / "practice"
    folder.mkdir(parents=True)
    (folder / "a-1.html").write_text("<script>1</script>", "utf-8")
    (folder / "a-1.json").write_text("{}")
    (site.home / "reports" / "verdicts").mkdir()
    (site.home / "reports" / "verdicts" / "secret.html").write_text("exam")
    status, headers, text = site.ask("/practice/a-1")
    rules = dict(r.partition(" ")[::2] for r in headers["content-security-policy"].split("; "))
    assert status == 200 and text == "<script>1</script>"
    # Not allow-same-origin: then it could ask the app for anything.
    assert rules.pop("sandbox") == "allow-scripts" and "connect-src" not in rules
    assert {rules.pop(k) for k in ("script-src", "style-src")} == {"'unsafe-inline'"}
    assert set(rules.values()) == {"'none'"} and "default-src" in rules
    assert headers["x-content-type-options"] == "nosniff"
    assert "cross-origin-opener-policy" not in headers  # some browsers refuse it with a sandbox
    assert site.ask("/research")[1]["cross-origin-opener-policy"] == "same-origin"
    for path in ("/api/research", "/api/ideas", "/practice/a-1"):  # what such a page would send
        assert site.ask(path, Origin="null")[0] == 403
        assert site.ask(path, Sec_Fetch_Site="cross-site")[0] == 403
    for name in ("b", "a-1.json", "a-1.html", "..%2Fverdicts%2Fsecret", "..%5Cverdicts%5Csecret"):
        status, headers, _ = site.ask(f"/practice/{name}")
        assert status == 404 and "sandbox" not in headers["content-security-policy"], name


def test_the_page_says_what_a_run_takes(monkeypatch: pytest.MonkeyPatch) -> None:
    """With the first and the last hour of BTC and SOL in the snapshot (data-guard.md §11). On real
    data the days and the number of combinations are fixed (D-023, D-028, D-033)."""

    def hours(_: object, pair: str, *__: object) -> dict[str, list[int]]:
        first = {"BTC": datetime(2019, 12, 23, 11), "SOL": datetime(2020, 9, 14, 7)}[pair[:3]]
        ends = (first, datetime(2025, 12, 31, 23))
        return {"time": [int(t.replace(tzinfo=UTC).timestamp() * 1000) for t in ends]}

    monkeypatch.setattr(verdict, "read", hours)
    monkeypatch.setattr(verdict, "is_real", lambda _: True)
    config = Config(Path("real"), ("BTCUSDT", "SOLUSDT"), "1h", 2, 1000.0, 10000.0)
    most = verdict.needed(config, verdict.EPOCHS)
    assert most == 13 * 101 + 30
    page = (PAGE / "research.html").read_text("utf-8")
    assert f"A practice verdict on BTC and SOL takes up to {most:,}." in page
    assert f'data-tries="{most}">A verdict</button>' in page  # and what it would add to the bar


def test_the_limits_are_copied_when_they_change(
    site: Site,  # noqa: F811
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    stick = tmp_path_factory.mktemp("stick")
    Ideas(site.home / "registry" / "ideas.jsonl").add("SOL", 1.0, "5s", "one")

    def post(where: str, sent: object) -> dict[str, Any]:
        status, _, text = site.ask(where, "POST", json.dumps(sent), Origin=site.own)
        assert status == 200, text
        return dict(json.loads(text))

    post("/api/backup", {"folder": str(stick)})
    for most in (500, 20):
        post("/api/limit", {"idea": 1, "most": most})
        state = json.loads(site.ask("/api/backup")[2])
        assert not state["problems"] and not state["busy"]
        assert [log["name"] for log in state["logs"]] == ["ideas.jsonl", "limits.json"]
        assert limits(stick / COPY) == {1: most}


def test_a_restored_copy_shows_the_same_runs_and_results(home: Path, tmp_path: Path) -> None:
    """P10.15: the disk is dead, and there is only the copy."""
    given = {**RUN, "snapshot_name": next((home / "data/snapshots").glob("*.json")).stem, "idea": 1}

    async def script(call: Call) -> None:
        for job, (tool, more) in enumerate(
            (("start_backtest", DAYS), ("start_verdict", {"epochs": 2})), 1
        ):
            ok, text = await call(tool, **given, **more)
            assert ok, text
            assert (await call("get_result", job=job))[0]

    talk(create(home, Scripted()), script)
    (home / "reports" / "rounds").mkdir()
    (home / "reports" / "rounds" / "01.md").write_text("# Round 01\n")
    stick, new = tmp_path / "stick", tmp_path / "new"
    stick.mkdir()
    backup = Backup(home)
    backup.choose(str(stick))
    backup.begin()
    state = backup.state()
    assert not state["problems"]
    counts = {log["name"]: log["entries"] for log in state["logs"] if not log["head"]}
    kinds = [kind for kind in RESULTS if kind != "reports/forward"]  # no forward test here (L.2)
    assert counts == dict(zip(kinds, (2, 2, 1, 2), strict=True))
    shutil.copytree(stick / COPY.parent, new)
    told = research.everything(new)
    assert told == research.everything(home) and [r["state"] for r in told["runs"]] == ["done"] * 2
    assert overview(new / "registry") == overview(home / "registry")

    def listed(top: Path) -> str:
        """The list of all results, without its links: the pages aren't in the copy."""
        text = practice.overview(top / "reports" / "practice").read_text("utf-8")
        return re.sub("</?a[^>]*>", "", text)

    assert listed(new) == listed(home) and listed(new).count("<tr>") == 3
    for run in told["runs"]:  # with every trade
        name = f"reports/practice/{run['saved']}.json"
        assert (new / name).read_bytes() == (home / name).read_bytes()
    assert (new / "reports/rounds/01.md").read_text() == "# Round 01\n"


def test_only_the_human_sets_the_most_tries(site: Site) -> None:  # noqa: F811
    def ask(sent: object, **named: str) -> tuple[int, dict[str, Any]]:
        status, _, text = site.ask("/api/limit", "POST", json.dumps(sent), **named)
        return status, json.loads(text) if text.startswith("{") else {}

    own, registry = {"Origin": site.own}, site.home / "registry"
    assert ask({"idea": 1, "most": 5}, **own)[0] == 400 and not registry.exists()
    assert ask({"idea": "all", "most": 7}, **own)[0] == 200  # it needs no idea
    assert limits(registry) == {ALL: 7} and ask({"idea": "all", "most": None}, **own)[0] == 200
    for reason in ("one", "two"):
        Ideas(registry / "ideas.jsonl").add("SOL", 1.0, "5s", reason)
    kept = (registry / "ideas.jsonl").read_bytes()
    for idea, most in ((2, 70), (1, 0), (1, 500)):
        assert ask({"idea": idea, "most": most}, **own) == (200, {"idea": idea, "most": most})
    assert limits(registry) == {1: 500, 2: 70}
    assert ask({"idea": 2, "most": None}, **own)[0] == 200 and limits(registry) == {1: 500}
    for wrong in (
        *([], None, 5, {}, {"idea": 1}, {"idea": 1, "most": 5, "x": 1}),
        *({"idea": i, "most": 5} for i in (0, 3, "1", None, True, 1.0, [1])),
        *({"idea": 1, "most": m} for m in (-1, 1.5, "5", True, 10**7, [5])),
    ):
        status, told = ask(wrong, **own)
        assert status == 400 and told["error"].startswith("Not changed: "), wrong
    for named in ({}, {"Origin": "null"}, {"Origin": "https://example.com"}):
        assert ask({"idea": 1, "most": 5}, **named)[0] == 403
    assert limits(registry) == {1: 500}
    # The ceiling for all tries (P10.16) stands beside them.
    for most in (8300, 0, None, 8300):
        assert json.loads(site.ask("/api/research")[2])["most"] == limits(registry).get(ALL)
        assert ask({"idea": "all", "most": most}, **own) == (200, {"idea": "all", "most": most})
        assert limits(registry) == {1: 500} | ({} if most is None else {ALL: most})
    for most in (-1, 1.5, "5", True, 10**7):
        assert ask({"idea": "all", "most": most}, **own)[0] == 400
    assert ask({"idea": "all", "most": 5})[0] == 403
    assert (registry / "limits.json").read_text() == '{"1": 500, "all": 8300}\n'
    told = json.loads(site.ask("/api/research")[2])
    assert (told["ideas"][0]["most"], told["most"]) == (500, 8300)
    assert (registry / "ideas.jsonl").read_bytes() == kept
    (registry / "limits.json").write_text("{")
    assert ask({"idea": 1, "most": 5}, **own)[0] == 400  # it must not throw the others away
    status, _, text = site.ask("/api/research")
    assert status == 500 and "limits.json is damaged" in json.loads(text)["error"]
