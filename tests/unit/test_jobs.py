"""P10.5: a job is done by a program of its own, and its file says what happened."""

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from test_mcp_server import RUN, project
from test_verdict import STRATEGY

from valain.jobs import files, start
from valain.mcp_server import server
from valain.registry.backup import COPY, Backup
from valain.registry.trials import Registry, busy, locked

ROOT = Path(__file__).resolve().parents[2]
RUNNER = [sys.executable, str(ROOT / "tests" / "fixtures" / "fake_runner.py")]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(start, "PROGRAM", RUNNER)
    # The runner must find this code, and not an installed copy.
    monkeypatch.setenv(
        "PYTHONPATH", os.pathsep.join([str(ROOT / "src"), str(ROOT / "tests/fixtures")])
    )
    return project(tmp_path / "home", "A")


def order(home: Path, kind: str = "verdict", **more: object) -> int:
    snapshot = next((home / "data" / "snapshots").glob("*.json")).stem
    asked = {"kind": kind, "what": f"{kind} on made_up", "source": STRATEGY.source}
    asked |= {"snapshot": snapshot, "pairs": ["AUSDT"], "epochs": 8, "seed": 1, "idea": None}
    asked |= {"max_open_trades": 3, "stake_amount": 1000, "wallet": 10000, "exam": None}
    return files.create(home, {**asked, **more})


def until(true: Callable[[], object], seconds: float = 90) -> None:
    end = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < end
        time.sleep(0.05)


def tries(home: Path, number: int) -> int:
    return sum(s["event"] == "try" for s in files.load(home, number).steps)


def trials(home: Path) -> list[dict[str, Any]]:
    log = Registry(home / "registry" / "dev" / "trials.jsonl").verify()
    return [e for e in log if e["event"] == "start"]


def facts(home: Path, number: int) -> list[dict[str, Any]]:
    """What the steps say, without what differs from run to run. The luck line does: it grows with
    the tries that were counted before."""
    apart = ("time", "pid", "trials", "saved", "luck")
    return [{k: v for k, v in s.items() if k not in apart} for s in files.load(home, number).steps]


SERVER = """
import sys, time
from pathlib import Path
from valain.jobs import start
start.PROGRAM = sys.argv[1:3]
start.start(Path(sys.argv[3]), int(sys.argv[4]))
print("started", flush=True)
time.sleep(100)
"""
AGENT = "import subprocess, sys; subprocess.run([sys.executable, '-c', *sys.argv[1:]])"


def test_a_run_goes_on_without_the_server_and_its_parent(home: Path) -> None:
    undisturbed = order(home)
    start.start(home, undisturbed)
    until(lambda: files.load(home, undisturbed).state != "running")
    count = len(trials(home))
    assert files.load(home, undisturbed).state == "done" and count == 2 * (8 + 1) + 12

    number = order(home)
    agent = subprocess.Popen(
        [sys.executable, "-c", AGENT, SERVER, *RUNNER, str(home), str(number)],
        stdout=subprocess.PIPE,
        start_new_session=True,
    )
    assert agent.stdout is not None and agent.stdout.readline().strip() == b"started"
    until(lambda: tries(home, number) >= 3)
    if sys.platform == "win32":  # the whole tree, but the runner is no longer part of it
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(agent.pid)], capture_output=True)
    else:
        os.killpg(agent.pid, signal.SIGKILL)
    agent.wait(10)
    seen = tries(home, number)
    assert files.load(home, number).state == "running"
    until(lambda: files.load(home, number).state != "running")
    assert files.load(home, number).state == "done" and tries(home, number) > seen
    assert len(trials(home)) == 2 * count
    assert facts(home, number) == facts(home, undisturbed)
    counted = [files.load(home, n).end["luck"]["trials"] for n in (undisturbed, number)]
    assert counted == [count, 2 * count]


def test_a_run_that_was_killed_shows_as_stopped_and_counts(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = order(home)
    start.start(home, number)
    until(lambda: tries(home, number) >= 2)
    job = files.load(home, number)
    assert job.state == "running" and files.progress(job).startswith("window 1 of 2: training")
    os.kill(job.steps[0]["pid"], signal.SIGTERM)  # Windows ends it at once, too
    until(lambda: files.load(home, number).state != "running")
    job = files.load(home, number)
    assert job.state == "stopped" and not job.end
    counted = len(trials(home))
    assert counted >= 2
    monkeypatch.setattr(server, "WAIT", 0.1)
    ask = server.create(home)
    found = json.dumps(run_tool(ask, "get_result", job=number))
    assert "was stopped: its program has ended" in found and f"holds {counted} trials" in found
    assert ": stopped" in json.dumps(run_tool(ask, "list_jobs"))
    # The next one can start, and nothing is resumed.
    given = {**RUN, "snapshot_name": job.asked["snapshot"], "epochs": 1}
    assert "Job 2 has started: verdict on made_up" in json.dumps(
        run_tool(ask, "start_verdict", **given)
    )
    until(lambda: files.load(home, 2).state != "running")
    assert files.load(home, 2).steps[0]["trials"] == counted
    # A server that starts later knows both.
    text = json.dumps(run_tool(server.create(home), "get_result", job=2))
    assert "# Verdict on made_up: FAIL" in text and "Trials counted" in text


def run_tool(target: Any, name: str, **args: object) -> list[str]:
    async def main() -> list[str]:
        async with Client(target, read_timeout_seconds=100) as client:
            return [c.text for c in (await client.call_tool(name, args)).content]

    return asyncio.run(main())


def test_the_human_can_stop_a_run(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stick = home.parent / "stick"
    stick.mkdir()
    Backup(home).choose(str(stick))
    number = order(home)
    start.start(home, number)
    until(lambda: tries(home, number) >= 2)
    files.stop(home, number)
    until(lambda: files.load(home, number).state != "running", 20)
    job = files.load(home, number)
    assert job.state == job.end["state"] == "stopped" and tries(home, number) < 8
    log = Registry(home / "registry" / "dev" / "trials.jsonl").verify()
    assert log[-1]["body"]["status"] == "failed"
    counted = len(trials(home))  # the one under way counts too
    assert job.steps[0]["trials"] == 0 and tries(home, number) < counted <= tries(home, number) + 2
    with pytest.raises(ValueError, match="isn't running"):
        files.stop(home, number)
    monkeypatch.setattr(server, "WAIT", 0.1)
    assert (
        "stopped by the human in the app"
        in run_tool(server.create(home), "get_result", job=number)[0]
    )
    assert not (home / "reports").exists()
    # The record is copied after every job, however it ended.
    copy = stick / COPY / "dev" / "trials.jsonl"
    until(lambda: copy.exists() and Registry(copy).verify() == log)


def test_a_runner_that_can_not_start_is_told(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(start, "PROGRAM", [sys.executable, "-c", "raise SystemExit('no memory')"])
    given = {**RUN, "snapshot_name": next((home / "data/snapshots").glob("*.json")).stem}
    (text,) = run_tool(server.create(home), "start_verdict", **given)
    assert "job 1 could not be started: the runner ended before it began: no memory" in text
    assert files.load(home, 1).state == "failed" and not (home / "registry").exists()


def test_the_file_of_a_job(home: Path) -> None:
    assert files.numbers(home) == []
    number = order(home)
    assert files.load(home, number).state == "stopped"  # nobody works on it
    files.add(home, number, "begin")
    with locked(home / files.RUNNING):
        assert files.load(home, number).state == "running"
        with files.path(home, number).open("a") as f:
            f.write('{"event":"end","sta')  # still being written
        assert len(files.load(home, number).steps) == 1
        assert order(home) == 2 and files.load(home, 1).state == "stopped"  # only the newest runs
    assert not busy(home / files.RUNNING) and not busy(home / "nothing")
    with pytest.raises(ValueError, match="no job 3"):
        files.load(home, 3)
    path = files.path(home, 2)
    path.write_text(path.read_text("utf-8").replace("valain-job-v1", "valain-job-v2"), "utf-8")
    with pytest.raises(ValueError, match="job 2 can't be read.*valain-job-v2"):
        files.load(home, 2)
    path.write_text("")
    with pytest.raises(ValueError, match="job 2 can't be read"):
        files.load(home, 2)
