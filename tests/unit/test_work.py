"""P10.26: the Run button. The app starts what the agent would start, and nothing else."""

import json
import os
import shutil
import subprocess
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from test_app import Site, served
from test_mcp_server import RUN, in_a_thread, project, real, talk
from test_mcp_server import create as tools
from test_verdict import STRATEGY, Scripted

from valain.app import runs, work
from valain.gate import drafts
from valain.gate.gate import Gate
from valain.jobs import files
from valain.registry.ideas import Ideas
from valain.registry.limits import ALL, limit
from valain.registry.trials import Registry, locked

PAGE = Path(work.__file__).parent / "static"
OTHER = STRATEGY.source.replace("strategy made_up", "strategy second").replace("90%", "80%")


@pytest.fixture(autouse=True)
def examples(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Rules that the made-up engine understands, in place of the project's own examples."""
    folder = tmp_path / "examples"
    folder.mkdir()
    for name, source in (("made_up", STRATEGY.source), ("second", OTHER)):
        (folder / f"{name}.dsl").write_text(source, "utf-8", newline="")
    monkeypatch.setattr(work, "EXAMPLES", folder)
    return folder


def door(engine: Scripted, todo: str = "") -> Callable[[Path], Gate]:
    return lambda home: Gate(home, {}, in_a_thread(engine), lambda: todo)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return project(tmp_path / "home", "A")


@pytest.fixture
def app(home: Path) -> Iterator[Site]:
    with served(home, door=door(Scripted())) as site:
        yield site


def look(site: Site, path: str) -> dict[str, Any]:
    status, _, text = site.ask(path)
    assert status == 200, text
    return dict(json.loads(text))


def wanted(site: Site, place: str = "example", name: str = "made_up", **more: Any) -> Any:
    """What the page sends after a look at these rules, with all days of the newest snapshot."""
    told, shown = look(site, "/api/work"), look(site, f"/api/rules/{place}/{name}")
    (first, *_), snapshot = told["snapshots"][0]["coins"], told["snapshots"][0]["name"]
    sent = {"place": place, "name": name, "fingerprint": shown.get("fingerprint", "")}
    sent |= {"snapshot": snapshot, "pairs": [first["pair"]], "newest": told["newest"]}
    sent |= {"drafts": max((d["number"] for d in told["drafts"]), default=0)}
    return {
        **sent,
        **{"first_day": first["first"], "last_day": first["last"], "idea": None},
        **told["money"],
        **more,
    }


def press(site: Site, sent: Any, **headers: str) -> tuple[int, dict[str, Any]]:
    named = {"Origin": site.own, **headers}
    status, _, text = site.ask("/api/run", "POST", json.dumps(sent), **named)
    return status, json.loads(text) if text.startswith("{") else {"error": text}


def ended(site: Site, number: int) -> dict[str, Any]:
    while (job := look(site, f"/api/jobs/{number}"))["state"] == "running":
        pass
    return job


def tries(home: Path) -> int:
    logs = [Registry(home / "registry" / k / "trials.jsonl") for k in ("dev", "main")]
    return sum(e["event"] == "start" for log in logs for e in log.verify())


def untouched(home: Path) -> None:
    assert files.numbers(home) == [] and tries(home) == 0


def test_the_app_and_the_agent_start_the_same_job(app: Site, home: Path) -> None:
    Ideas(home / "registry" / "ideas.jsonl").add("SOL", 1.0, "5s", "why")
    sent = wanted(app, idea=1, first_day="2025-09-02", last_day="2025-10-20")
    assert press(app, sent) == (201, {"job": 1, "again": False})
    job = ended(app, 1)
    assert (job["state"], job["idea"], job["kind"], tries(home)) == ("done", 1, "backtest", 1)

    async def script(call: Any) -> None:
        given = {"source": STRATEGY.source, "snapshot_name": sent["snapshot"], "pairs": ["AUSDT"]}
        days = {"first_day": "2025-09-02", "last_day": "2025-10-20"}
        ok, text = await call("start_backtest", **given, **days, idea=1)
        assert ok, text
        assert (await call("get_result", job=2))[0]

    talk(tools(home, Scripted()), script)
    by_app, by_agent = (files.load(home, n) for n in (1, 2))
    assert by_app.asked == {**by_agent.asked, "job": 1, "time": by_app.asked["time"]}
    timeless = ("time", "pid", "trials", "saved")
    first, second = (
        [{k: v for k, v in s.items() if k not in timeless} for s in job.steps]
        for job in (by_app, by_agent)
    )
    assert first == second and tries(home) == 2
    assert [j["number"] for j in look(app, "/api/work")["jobs"]] == [2, 1]
    assert look(app, "/api/work")["ideas"][0]["made_up"] == 2


def test_exam_days_and_the_holdout_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Made-up prices in a snapshot that says it is real: 61 practice days for A, none for C."""
    real(tmp_path / "home", monkeypatch)
    home, engine = tmp_path / "home", Scripted()
    later = {"snapshot": "f", "pairs": {"AUSDT": "2027-02-01 00:00"}, "forward": True}
    (home / "data" / "snapshots" / "f.json").write_text(json.dumps(later))
    with served(home, door=door(engine)) as site:
        (snapshot,) = look(site, "/api/work")["snapshots"]  # never one of a forward test (L.7)
        a, c = snapshot["coins"]
        assert (a["first"], a["last"], a["why"]) == ("2023-11-01", "2023-12-31", "")
        assert c["why"] == "no practice days" and not snapshot["made_up"]
        sent = wanted(site)
        for more, why in (
            ({"last_day": "2024-01-01"}, "2024-01-01 to 2025-12-31 are exam days: off limits"),
            ({"first_day": "2024-01-02", "last_day": "2024-01-20"}, "are exam days"),
            ({"last_day": "2026-01-01"}, "off limits: first the holdout, then days for forward"),
            ({"last_day": "2027-01-01"}, "off limits: first the holdout, then days for forward"),
            ({"pairs": ["CUSDT"]}, "CUSDT has data from 2024-01-10"),
            ({"first_day": "2023-10-31"}, "AUSDT has data from 2023-11-01"),
        ):
            status, told = press(site, {**sent, **more})
            assert status == 409 and why in told["error"], told
        assert engine.calls == []
        untouched(home)
        assert press(site, sent)[0] == 201
        assert ended(site, 1)["state"] == "done" and tries(home) == 1


def test_another_website_cannot_press_run(app: Site, home: Path) -> None:
    sent = wanted(app)
    for headers in (
        {"Origin": "https://example.com"},
        {"Origin": "null"},
        {"Sec_Fetch_Site": "cross-site"},
        {"Host": "valain.example"},
    ):
        assert press(app, sent, **headers)[0] == 403
    assert app.ask("/api/run", "POST", json.dumps(sent))[0] == 403  # says nothing of where from
    assert app.ask("/api/run")[0] == 405
    untouched(home)


def test_one_run_at_a_time(app: Site, home: Path) -> None:
    sent = wanted(app)
    going = files.create(home, {"kind": "hyperopt", "what": "hyperopt of other", "exam": None})
    with locked(home / files.RUNNING):
        status, told = press(app, sent)
    assert (status, told["kind"], told["job"]) == (409, "busy", going)
    assert "only one goes at a time" in told["error"]
    assert files.numbers(home) == [going] and tries(home) == 0


def test_two_presses_are_one_run(app: Site, home: Path) -> None:
    sent = wanted(app)
    with ThreadPoolExecutor(4) as pool:
        told = list(pool.map(lambda _: press(app, sent), range(4)))
    assert sorted(status for status, _ in told) == [200, 200, 200, 201]
    assert {t["job"] for _, t in told} == {1}
    ended(app, 1)
    assert press(app, sent) == (200, {"job": 1, "again": True})  # a page that was left open
    assert tries(home) == 1
    # Asked for again after a look at the run, it is a try of its own.
    assert press(app, wanted(app)) == (201, {"job": 2, "again": False})
    ended(app, 2)
    assert press(app, {**sent, "stake_amount": 500})[1]["job"] == 3
    ended(app, 3)
    assert tries(home) == 3


def test_changed_rules_cannot_be_run_unread(app: Site, home: Path, examples: Path) -> None:
    sent = wanted(app)
    (examples / "made_up.dsl").write_text(OTHER, "utf-8")
    status, told = press(app, sent)
    assert (status, told["kind"]) == (409, "changed")
    assert told["rules"]["source"] == OTHER and "Nothing was started" in told["error"]
    assert "source" not in sent  # a page can't send rules of its own at all
    assert press(app, {**sent, "source": OTHER})[0] == 400
    untouched(home)
    # A remark changes no rule, so it is still what was read.
    (examples / "made_up.dsl").write_text("# a remark\n" + STRATEGY.source, "utf-8")
    assert press(app, sent)[0] == 201
    ended(app, 1)


def test_rules_with_a_mistake_are_shown_with_it(app: Site, home: Path, examples: Path) -> None:
    bad = STRATEGY.source.replace("rsi(close, 5)", "close(-5)")
    (examples / "made_up.dsl").write_text(bad, "utf-8")
    shown = look(app, "/api/rules/example/made_up")
    assert shown["source"] == bad and "line 8" in shown["error"] and "fingerprint" not in shown
    assert press(app, wanted(app, fingerprint=""))[0] == 409
    untouched(home)


def test_the_limits_of_the_human_hold(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    real(tmp_path / "home", monkeypatch)
    home, registry = tmp_path / "home", tmp_path / "home" / "registry"
    Ideas(registry / "ideas.jsonl").add("SOL", 1.0, "5s", "why")
    with served(home, door=door(Scripted())) as site:
        limit(registry, 1, 0)
        status, told = press(site, wanted(site, idea=1))
        assert (status, told["kind"], told["idea"]) == (409, "limit", 1)
        assert told["error"].startswith("Idea 1 has used 0 tries, and you allow 0.")
        limit(registry, ALL, 0)
        for idea in (None, 1):  # leaving the idea out is no way around the ceiling
            status, told = press(site, wanted(site, idea=idea))
            assert (status, told["kind"], told["idea"]) == (409, "limit", None)
            assert told["error"].startswith("All runs together have used 0 tries")
        (registry / "limits.json").write_text("{")
        status, _, text = site.ask("/api/work")
        assert status == 500 and "limits.json is damaged" in text
        untouched(home)


def test_a_closed_docker_costs_nothing(home: Path) -> None:
    with served(home, door=door(Scripted(), "Docker is closed. Open Docker Desktop")) as site:
        status, told = press(site, wanted(site))
    assert (status, told["kind"]) == (409, "engine")
    assert told["error"].startswith("Docker is closed. Open Docker Desktop, then press Run again.")
    assert not (home / "build").exists() and tries(home) == 0


def test_a_run_that_cannot_start_is_told(home: Path) -> None:
    def broken(*_: object) -> bool:
        raise OSError("no such program")

    with served(home, door=lambda h: Gate(h, {}, broken, lambda: "")) as site:
        status, told = press(site, wanted(site))
        assert (status, told["kind"], told["job"]) == (409, "failed", 1)
        assert told["error"] == "Job 1 could not be started: no such program."
        assert look(site, "/api/jobs/1")["state"] == "failed" and tries(home) == 0


def test_run_can_be_pressed_again_after_a_job_that_failed(home: Path) -> None:
    broken = [True]

    def begin(home: Path, number: int) -> bool:
        if broken.pop():
            raise OSError("no such program")
        broken.append(False)
        return in_a_thread(Scripted())(home, number)

    with served(home, door=lambda h: Gate(h, {}, begin, lambda: "")) as site:
        sent = wanted(site)  # the page stays as it is
        assert press(site, sent)[1]["job"] == 1
        broken.append(False)
        assert press(site, sent) == (201, {"job": 2, "again": False})
        ended(site, 2)
        assert press(site, sent) == (200, {"job": 2, "again": True})


def test_what_is_no_run_is_refused(app: Site, home: Path) -> None:
    sent = wanted(app)
    for wrong in (
        *(None, 5, [], {}, {k: v for k, v in sent.items() if k != "idea"}, {**sent, "epochs": 5}),
        *({**sent, "open_exam": True}, {**sent, "kind": "verdict"}, {**sent, "pairs": "AUSDT"}),
        *({**sent, "pairs": [["AUSDT"]]}, {**sent, "newest": True}, {**sent, "idea": True}),
        *({**sent, "wallet": "all"}, {**sent, "wallet": float("inf")}, {**sent, "first_day": 1}),
        *(
            {**sent, "drafts": None},
            {**sent, "place": "draft"},
            {**sent, "place": "file"},
            {**sent, "name": "../secret"},
            {**sent, "place": "run"},
        ),
        {**sent, "max_open_trades": 1.5},
    ):
        status, told = press(app, wrong)
        assert status == 400 and told["error"].startswith("Not started: "), wrong
    for wrong in (
        *({**sent, "snapshot": "../secret"}, {**sent, "pairs": []}, {**sent, "pairs": ["../A"]}),
        *({**sent, "stake_amount": -5}, {**sent, "idea": 9}, {**sent, "max_open_trades": 0}),
        *({**sent, "stake_amount": 1e9}, {**sent, "first_day": "yesterday"}),
    ):
        status, told = press(app, wrong)
        assert status == 409 and told["error"].startswith("Not started: "), (wrong, told)
    assert app.ask("/api/run", "POST", "{", Origin=app.own)[0] == 400
    assert app.ask("/api/run", "POST", "[" * 19_000, Origin=app.own)[0] == 400
    assert app.ask("/api/run", "POST", "x" * 21_000, Origin=app.own)[0] == 413
    untouched(home)


def test_rules_of_an_earlier_run_belong_to_its_idea(app: Site, home: Path) -> None:
    ideas = Ideas(home / "registry" / "ideas.jsonl")
    for _ in range(2):
        ideas.add("SOL", 1.0, "5s", "why")
    assert press(app, wanted(app, idea=2, wallet=5000))[0] == 201
    ended(app, 1)
    shown = look(app, "/api/rules/run/1")
    assert (shown["source"], shown["idea"]) == (STRATEGY.source, 2)
    assert shown["settings"]["wallet"] == 5000 and shown["settings"]["pairs"] == ["AUSDT"]
    sent = wanted(app, "run", "1")
    assert press(app, {**sent, "idea": 1})[0] == 400  # a try can't be put on another idea
    assert press(app, sent)[0] == 201  # and it can't be left out either
    assert ended(app, 2)["idea"] == 2


def test_nothing_of_an_exam_is_offered(app: Site, home: Path) -> None:
    secret = {"kind": "verdict", "what": "secret", "strategy": "secret", "exam": 1}
    files.create(home, {**secret, "source": OTHER, "days": ["2024-01-01", "2025-12-31"]})
    for path in ("/api/work", "/api/rules/run/1"):
        text = app.ask(path)[2]
        assert "secret" not in text and "2024-" not in text and "long when" not in text
    assert app.ask("/api/rules/run/1")[0] == 400
    for path in (
        "draft/1",
        "draft/x",
        "run/2",
        "run/x",
        "run/%C2%B2",
        "file/made_up",
        "example/none",
        "example/..%2Fx",
    ):
        assert app.ask(f"/api/rules/{path}")[0] in (400, 404), path


def test_without_data_it_says_what_to_do(tmp_path: Path) -> None:
    (tmp_path / "home").mkdir()
    with served(tmp_path / "home", door=door(Scripted())) as site:
        told = look(site, "/api/work")
    assert told["snapshots"] == [] and "make data" in told["no_data"]
    assert (told["examples"], told["jobs"], told["newest"]) == (["made_up", "second"], [], 0)
    assert list((tmp_path / "home").iterdir()) == []  # looking changes nothing


@pytest.mark.skipif(not shutil.which("node") and "CI" not in os.environ, reason="needs node")
def test_the_page_runs_what_it_shows(app: Site, home: Path, tmp_path: Path) -> None:
    """The page's own scripts, with the answers of the real app. See work_check.mjs."""
    for coin in ("SOL", "WIF"):
        Ideas(home / "registry" / "ideas.jsonl").add(coin, 1.0, "5s", f"Buyers wait for {coin}")
    limit(home / "registry", 2, 5)
    told: dict[str, Any] = {"before": look(app, "/api/work")}
    told["rules"] = look(app, "/api/rules/example/made_up")
    told["other"] = look(app, "/api/rules/example/second")
    assert press(app, wanted(app, idea=2))[0] == 201
    told["job"] = ended(app, 1)
    told |= {"after": look(app, "/api/work"), "own": look(app, "/api/rules/run/1")}
    told["result"] = look(app, "/api/runs/1")
    for n, source in enumerate((STRATEGY.source, OTHER), 1):  # both of its agent, for idea 1
        drafts.hand_in(home, source, 1, ["exit long"], "Is <b>90%</b> too far?" * (n == 1))
        told[f"drafts{n}"] = look(app, "/api/drafts")
        told[f"draft{n}"] = look(app, f"/api/rules/draft/{n}")
    (tmp_path / "told.json").write_text(json.dumps(told), "utf-8")
    ran = subprocess.run(
        ["node", Path(__file__).with_name("work_check.mjs"), PAGE, tmp_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr
    assert runs.listed(home)[0]["number"] == 1 and RUN["source"] == STRATEGY.source
