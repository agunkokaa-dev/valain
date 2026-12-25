"""P10.6: what the Backtest page gets to know about a run, and that it can only stop one."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from test_app import Site, site  # noqa: F401  (a fixture)
from test_mcp_server import _short_windows, project
from test_verdict import STRATEGY, Scripted

from valain.app import runs
from valain.jobs import files
from valain.jobs.__main__ import run
from valain.registry.trials import locked
from valain.validation import verdict

PAGE = Path(runs.__file__).parent / "static"
ASKED: dict[str, Any] = {
    **{"kind": "verdict", "what": "secret plan", "strategy": "secret", "source": STRATEGY.source},
    **{"snapshot": "secret", "made_up": True, "pairs": ["AUSDT"], "timeframe": "1h", "idea": 7},
    **{"max_open_trades": 3, "stake_amount": 1000, "wallet": 10000, "exam": None},
    **{"epochs": 8, "seed": 1},
}


@pytest.mark.skipif(not shutil.which("node") and "CI" not in os.environ, reason="needs node")
def test_at_the_end_the_page_says_what_the_report_says(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(verdict, "CONFIGURATIONS", 12)
    monkeypatch.setattr(verdict, "windows", _short_windows)
    home = project(tmp_path / "home", "A")
    snapshot = next((home / "data" / "snapshots").glob("*.json")).stem
    number = files.create(home, {**ASKED, "snapshot": snapshot})
    run(home, number, lambda: None, Scripted())
    told = runs.one(home, number)
    assert told["state"] == "done"
    (tmp_path / "job.json").write_text(json.dumps(told), "utf-8")
    (saved,) = (home / "reports" / "verdicts").glob("*.json")
    check = Path(__file__).with_name("runs_check.mjs")
    ran = subprocess.run(
        ["node", check, PAGE / "runs.mjs", tmp_path / "job.json", saved, saved.with_suffix(".md")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr


def test_an_exam_shows_only_its_number_and_its_window(site: Site) -> None:  # noqa: F811
    """Even if its file said more."""
    number = files.create(site.home, {**ASKED, "exam": 3, "days": ["2024-01-01", "2025-12-31"]})
    files.add(site.home, number, "begin", pid=1, trials=5)
    files.add(site.home, number, "tested", window=2, profit=12345.0, days=[12345.0])
    files.add(site.home, number, "window", window=1, of=21, text="window 1 of 21, 2024-05-05")
    only = {"number": 1, "exam": 3, "state": "running", "stopping": False, "window": 1, "of": 21}
    with locked(site.home / files.RUNNING):
        assert json.loads(site.ask("/api/jobs")[2]) == {"jobs": [only]}
        assert json.loads(site.ask("/api/jobs/1")[2]) == {**only, "steps": []}
    files.add(site.home, number, "end", state="failed", why="no candle on 2024-05-05")
    files.path(site.home, number, "txt").write_text("the report")
    ended = {**only, "state": "failed"}
    assert json.loads(site.ask("/api/jobs/1?after=0")[2]) == {**ended, "steps": []}
    assert json.loads(site.ask("/api/jobs")[2]) == {"jobs": [ended]}


def test_an_odd_file_says_nothing_of_an_exam_and_hides_no_other_run(site: Site) -> None:  # noqa: F811
    good = files.create(site.home, ASKED)
    exam = {**ASKED, "exam": 3, "days": ["2024-01-01", "2025-12-31"]}
    for line in (
        b'{"event":"say","text":"2024-05-05 \xff"}',  # not a letter
        b'{"event":"window","window":"2024-05-05","of":"secret"}',
        b'{"event":"end","state":"secret 2024-05-05"}',
        *(b"5", b"[]", b"{}", b'{"text":"2024-05-05"}', b'{"event":"say","text":2024-05-05}'),
    ):
        number = files.create(site.home, exam)
        with files.path(site.home, number).open("ab") as f:
            f.write(line + b"\n")
    for asked in ({**exam, "exam": "2024-05-05"}, {k: v for k, v in exam.items() if k != "exam"}):
        files.create(site.home, asked)
    files.path(site.home, files.create(site.home, exam)).unlink()
    files.path(site.home, files.numbers(site.home)[-1] + 1).mkdir()  # can't be read at all
    told = site.ask("/api/jobs")
    assert told[0] == 200 and len(json.loads(told[2])["jobs"]) == 12
    assert json.loads(told[2])["jobs"][-1]["number"] == good
    answers = [told[2]]
    for number in files.numbers(site.home)[1:]:
        answers += [site.ask(f"/api/jobs/{number}{more}")[2] for more in ("", "?after=0")]
        answers += [site.ask(f"/api/jobs/{number}/stop", "POST", Origin=site.own)[2]]
    for answer in answers:
        shown = answer.replace(json.dumps(ASKED["source"])[1:-1], "").replace('"secret"', "", 1)
        assert "2024-" not in shown and "2025" not in shown, answer
        assert "secret" not in shown and "long when" not in shown, answer


def test_a_run_can_be_watched_and_stopped_but_not_started(site: Site) -> None:  # noqa: F811
    assert json.loads(site.ask("/api/jobs")[2]) == {"jobs": []}
    assert not (site.home / "build").exists()  # looking changes nothing
    first, number = files.create(site.home, ASKED), files.create(site.home, ASKED)
    for event in ("begin", "say", "plan"):
        files.add(site.home, number, event)
    files.path(site.home, first).write_text("damaged\n")

    def ask(path: str, method: str = "GET", **named: str) -> tuple[int, dict[str, Any]]:
        status, _, text = site.ask(f"/api/jobs{path}", method, **named)
        return status, json.loads(text) if text.startswith("{") else {}

    with locked(site.home / files.RUNNING):
        newest, damaged = ask("")[1]["jobs"]
        assert (newest["number"], newest["state"], newest["idea"]) == (2, "running", 7)
        assert damaged["number"] == 1 and "can't be read" in damaged["error"]
        assert [s["event"] for s in ask("/2?after=1")[1]["steps"]] == ["say", "plan"]
        assert ask("/2?after=9")[1]["steps"] == [] and ask("/2?after=-9")[1]["steps"]
        for wrong in ("/1", "/3", "/2?after=x"):
            assert ask(wrong)[0] == 400 and ask(wrong)[1]["error"], wrong
        # Neither another website nor a link can stop it, and an ended one can't be stopped.
        for named in ({}, {"Origin": "https://example.com"}, {"Origin": "null"}):
            assert ask("/2/stop", "POST", **named)[0] == 403
        assert ask("/2/stop")[0] == 405 and ask("/1/stop", "POST", Origin=site.own)[0] == 400
        assert not files.path(site.home, 2, "stop").exists()
        status, told = ask("/2/stop", "POST", Origin=site.own)
        assert status == 200 and told["stopping"] and files.path(site.home, 2, "stop").exists()
        # There is no way to start one.
        for path in ("", "/2", "/3"):
            for method in ("POST", "PUT", "DELETE"):
                assert ask(path, method, Origin=site.own)[0] == 405
    assert files.numbers(site.home) == [1, 2]
    told = ask("/2")[1]
    assert told["state"] == "stopped" and not told["stopping"]
    status, told = ask("/2/stop", "POST", Origin=site.own)
    assert status == 400 and told["error"] == "job 2 isn't running"
