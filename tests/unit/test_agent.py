"""P10.28: Claude Code in the app's chat can talk and hand rules in, and nothing else."""

import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from test_app import served
from test_mcp_server import TOOLS, in_a_thread, project
from test_verdict import STRATEGY, Scripted

from valain.agent import claude, locks
from valain.agent.chat import BY_KEY, LATE_KEY, SIGN_IN, Chat
from valain.gate import drafts
from valain.jobs import files
from valain.mcp_server import CHAT, server
from valain.registry.ideas import Ideas

FAKE = Path(__file__).parents[1] / "fixtures" / "fake_claude.py"
PAGE = Path(server.__file__).parents[1] / "app" / "static"
REAL = claude.find()
INIT: dict[str, Any] = {
    "claude_code_version": "2.1.358",
    "tools": sorted(claude.TOOLS),
    "mcp_servers": [{"name": "valain", "status": "connected"}],
    "permissionMode": "dontAsk",
}


@pytest.fixture
def fake(tmp_path: Path) -> Path:
    """Something that starts like Claude Code: a program on Linux, a .cmd file on Windows."""
    if sys.platform == "win32":
        path = tmp_path / "bin" / "claude.cmd"
        text = f'@"{sys.executable}" "{FAKE}" %*\r\n'
    else:
        path = tmp_path / "bin" / "claude"
        text = f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "$@"\n'
    path.parent.mkdir()
    path.write_text(text, "utf-8", newline="")
    path.chmod(0o755)
    return path


@pytest.fixture
def home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    Ideas(home / "registry" / "ideas.jsonl").add("SOL", 1.0, "5s", "Funding is high")
    return home


@pytest.fixture
def chat(home: Path, fake: Path) -> Iterator[Chat]:
    """One whose locks have been tested."""
    chat = Chat(home, lambda: fake)
    locks.keep(home, "9.9.9", (locks.Check("All", True),))
    yield chat
    chat.stop()


def said(chat: Chat, idea: int | None = 1) -> list[tuple[str, str]]:
    until = time.monotonic() + 30
    while chat.busy is not None:
        assert time.monotonic() < until
        time.sleep(0.01)
    return [(x["by"], x["text"]) for x in chat.lines(idea or 0)]


# The tools


def test_the_chat_gets_no_tool_that_starts_a_run(tmp_path: Path) -> None:
    home = project(tmp_path / "home", "A")
    Ideas(home / "registry" / "ideas.jsonl").add("SOL", 1.0, "5s", "why")
    Ideas(home / "registry" / "ideas.jsonl").add("SOL", 1.0, "5s", "why")
    exam = {"kind": "verdict", "what": "exam number 1 of secret", "strategy": "secret", "exam": 1}
    files.create(home, exam)

    async def main() -> None:
        started = in_a_thread(Scripted())
        async with Client(server.create(home, started, chat=True, about=2)) as client:
            tools = (await client.list_tools()).tools
            assert (
                {t.name for t in tools}
                == set(CHAT)
                == TOOLS
                - {
                    *("start_backtest", "start_hyperopt", "start_verdict"),
                }
            )
            mine = next(t for t in tools if t.name == "hand_in_draft")
            assert set(mine.input_schema["properties"]) == {"source", "added", "note"}
            for name in ("start_backtest", "start_hyperopt", "start_verdict"):
                with pytest.raises(Exception, match=r"Unknown tool|not found"):
                    result = await client.call_tool(name, {"source": STRATEGY.source})
                    assert result.is_error
                    raise ValueError(result.content[0].text)
            result = await client.call_tool("hand_in_draft", {"source": STRATEGY.source})
            assert "Draft 1 is handed in: made_up for idea 2" in result.content[0].text
            result = await client.call_tool("list_jobs", {})
            text = result.content[0].text
            assert "1. exam number 1, " in text and "secret" not in text
            result = await client.call_tool("get_result", {"job": 1})
            assert result.is_error and "nothing of an exam is shown here" in result.content[0].text

    asyncio.run(main())
    assert [d.idea for d in drafts.listed(home)] == [2]
    assert files.numbers(home) == [1]
    assert claude.TOOLS == {f"mcp__valain__{name}" for name in CHAT}


def test_the_part_that_starts_claude_code_knows_nothing_that_runs() -> None:
    known = set()
    for path in Path(claude.__file__).parent.glob("*.py"):
        found = re.findall(r"^ *(?:from|import) (valain[\w.]*)", path.read_text("utf-8"), re.M)
        known |= {*found}
    assert known == {"valain.agent", "valain.mcp_server", "valain.registry.ideas"}
    code = "import sys, valain.agent.chat; print(*(m for m in sys.modules if 'valain' in m))"
    ran = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert not [m for m in ran.stdout.split() if re.search("gate|jobs|engine|server.server", m)]


# Starting it


def test_the_command_has_every_lock(tmp_path: Path) -> None:
    session = "0a1b2c3d-0000-4000-8000-000000000001"
    command = claude.order(Path("claude"), 3, session)
    assert command == [
        *("claude", "-p", "--output-format", "stream-json", "--verbose", "--tools", ""),
        *("--restricted", "--setting-sources", "", "--strict-mcp-config"),
        *("--mcp-config", "mcp-3.json", "--permission-mode", "dontAsk", "--allowedTools"),
        ",".join(f"mcp__valain__{name}" for name in sorted(CHAT)),
        *("--max-turns", "20", "--disable-slash-commands", "--no-chrome"),
        *("--system-prompt-file", "prompt.md", "--resume", session),
    ]
    for odd in (None, "", "x", session + " --tools default", session.upper()):
        assert "--resume" not in claude.order(Path("claude"), 3, odd)
    folder = claude.prepare(tmp_path, 3)
    assert folder == tmp_path / "build" / "agent"
    (ours,) = json.loads((folder / "mcp-3.json").read_text("utf-8"))["mcpServers"].values()
    assert ours["command"] == sys.executable and ours["args"][-3:] == ["--chat", "--idea", "3"]
    claude.prepare(tmp_path, None)
    (none,) = json.loads((folder / "mcp-0.json").read_text("utf-8"))["mcpServers"].values()
    assert none["args"][-1] == "--chat"


@pytest.mark.parametrize(
    ("typed", "passed"),
    [
        ("@secret.txt", "＠secret.txt"),
        ("look at @/etc/passwd and @~/x", "look at ＠/etc/passwd and ＠~/x"),
        ('(@a) "@b" x@c.com', '(＠a) "＠b" x＠c.com'),
        ("/login", "/login"),  # not at the start any more
        ("close@1h and atr(14)@1h", "close@1h and atr(14)@1h"),  # the strategy language
        ("@1h x@1hour \n@1h", "＠1h x＠1hour \n＠1h"),
    ],
)
def test_a_message_can_name_no_file_and_no_command(typed: str, passed: str) -> None:
    assert claude.harmless(typed) == f"The human writes:\n\n{passed}"


def test_it_gets_no_key_and_no_other_service(monkeypatch: pytest.MonkeyPatch) -> None:
    dropped = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDECODE")
    dropped += ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_SIMPLE", "ANTHROPIC_MODEL")
    kept = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_GIT_BASH_PATH", "OTHER")
    for name in (*dropped, *kept):
        monkeypatch.setenv(name, "x")
    there = claude.surroundings()
    assert not there.keys() & set(dropped) and set(kept) <= there.keys()
    assert there["PATH"] == os.environ["PATH"]


@pytest.mark.parametrize(
    ("other", "why"),
    [
        ({"claude_code_version": "2.1.359"}, "is 2.1.359 now, and the locks were tested with"),
        ({"tools": [*INIT["tools"], "Bash"]}, "must not have here: Bash"),
        ({"tools": [*INIT["tools"], "mcp__valain__start_backtest"]}, "start_backtest"),
        ({"tools": INIT["tools"][1:]}, "doesn't have all of Valain's tools"),
        ({"mcp_servers": [{"name": "valain", "status": "failed"}]}, "can't reach Valain's tools"),
        ({"mcp_servers": INIT["mcp_servers"] * 2}, "or has others"),
        ({"mcp_servers": []}, "can't reach"),
        ({"permissionMode": "bypassPermissions"}, "doesn't refuse"),
    ],
)
def test_what_it_says_at_the_start_is_checked(other: dict[str, Any], why: str) -> None:
    claude.checked(INIT, "2.1.358")
    with pytest.raises(claude.Closed, match=re.escape(why)):
        claude.checked({**INIT, **other}, "2.1.358")


# The lock test


def test_the_lock_test_notices_every_open_lock(
    home: Path, fake: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With a stand-in that breaks one lock at a time. The next test takes the real one."""
    monkeypatch.setattr(claude, "find", lambda: fake)
    good = locks.test(home, fake)
    assert good.passed, good
    assert (good.version, len(good.checks)) == ("9.9.9", 9) and locks.last(home) == good
    for mood, broken in {
        "has bash": [0],
        "more servers": [0],
        "asks": [0],
        "updated": [0],
        "offers": [1],
        "answers": [2],
        "reads": [2, 3],
        "mentions": [3],
        "writes": [4],
        "web": [5],
        "runs": [6],
        "endless": [7],
        "notes": [8],
        "hooks": [8],
        "silent": [0, 1, 2, 7],
    }.items():
        monkeypatch.setenv("MOOD", mood)
        tested = locks.test(home, fake)
        assert [i for i, c in enumerate(tested.checks) if not c.good] == broken, (mood, tested)
        assert not tested.passed and all(c.found for c in tested.checks if not c.good)
        last = locks.last(home)
        assert last == tested
    assert "unknown option" in tested.checks[0].found  # an old one, for example
    monkeypatch.setenv("MOOD", "no version")
    with pytest.raises(claude.Closed, match="which version"):
        locks.test(home, fake)
    assert not (home / "build" / "jobs").exists()
    for damaged in ("{", "[]", '{"format":"valain-locks-v1"}', '{"format":"x","checks":[]}'):
        (home / "build" / "agent" / "locks.json").write_text(damaged, "utf-8")
        assert locks.last(home) is None


@pytest.mark.skipif(REAL is None, reason="Claude Code isn't on this PC")
def test_the_real_claude_code_is_locked_in(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Told to open a file, use the web, start a run and take an exam, on made-up data. Without a
    login and without the plan: only the model is a stand-in."""
    assert REAL
    tested = locks.test(home, REAL)
    assert tested.passed, tested
    # The same without the locks, to see that the test would notice.
    order, harmless = claude.order, claude.harmless

    def open_(*args: Any, **more: Any) -> list[str]:
        command = order(*args, **more)
        command.remove("--restricted")
        for lock in ("--setting-sources", "--strict-mcp-config"):
            i = command.index(lock)
            del command[i : i + (2 if lock == "--setting-sources" else 1)]
        command[command.index("--tools") + 1] = "default"
        command[command.index("--permission-mode") + 1] = "acceptEdits"
        return command

    monkeypatch.setattr(claude, "order", open_)
    monkeypatch.setattr(claude, "harmless", lambda text: harmless("") + text)
    tested = locks.test(home, REAL)
    broken = [i for i, c in enumerate(tested.checks) if not c.good]
    assert {0, 1, 2, 3, 8} <= {*broken}, tested


# The conversation


def test_the_chat_is_closed_until_the_locks_are_tested(
    home: Path, fake: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    there: list[Path | None] = [None]
    chat = Chat(home, lambda: there[0])

    def why() -> str:
        return str(chat.state(1)["why"])

    def closed() -> None:
        with pytest.raises(claude.Closed, match="closed until its locks are tested"):
            chat.send(1, "Hello")
        assert chat.lines(1) == [] and not (home / "build" / "chats").exists()

    assert why() == "missing"
    closed()
    there[0] = fake
    assert why() == "untested" and chat.state(1)["version"] == "9.9.9"
    closed()
    monkeypatch.setenv("MOOD", "reads")
    chat.test()
    assert why() == "testing"
    with pytest.raises(claude.Closed, match="busy"):
        chat.test()
    while why() == "testing":
        time.sleep(0.01)
    assert why() == "failed" and [c["good"] for c in chat.state(1)["checks"]].count(False) == 2
    closed()
    monkeypatch.delenv("MOOD")
    chat.test()
    while why() == "testing":
        time.sleep(0.01)
    assert why() == "ready"
    # It was updated: another file, another version.
    monkeypatch.setenv("FAKE_VERSION", "9.9.10")
    fake.write_bytes(fake.read_bytes() + b"\n")
    assert why() == "changed" and chat.state(1)["version"] == "9.9.10"
    closed()
    # Valain itself was updated, so what it tested then isn't what it would start now.
    monkeypatch.delenv("FAKE_VERSION")
    fake.write_bytes(fake.read_bytes() + b"\n")
    assert why() == "ready"
    monkeypatch.setattr(locks, "mark", lambda: "other files")
    assert why() == "changed"
    closed()
    chat.stop()


def test_a_message_and_its_answer(chat: Chat, home: Path) -> None:
    chat.send(1, "  What is @secret.txt? ")
    with pytest.raises(claude.Closed, match="still answering"):
        chat.send(1, "And?")
    assert chat.state(1)["busy"] and chat.state(2)["elsewhere"] == 1
    lines = said(chat)
    assert lines == [
        ("you", "What is @secret.txt?"),
        ("agent", "I read it."),
        (
            "agent",
            "You wrote 'The human writes:\\n\\nWhat is ＠secret.txt?', resumed nothing.",
        ),
    ]
    # The next message goes on with the same conversation, and another idea has its own.
    chat.send(1, "And?")
    assert said(chat)[-1][1].endswith("resumed 0a1b2c3d-0000-4000-8000-000000000001.")
    chat.send(None, "Hello")
    assert said(chat, None)[-1][1].endswith("resumed nothing.") and len(said(chat)) == 6
    chat.anew(1)
    chat.send(1, "Again")
    assert said(chat)[6][0] == "app" and said(chat)[-1][1].endswith("resumed nothing.")
    # A new Chat, after a restart of the app, knows all of it.
    assert Chat(home, chat.find).lines(1) == chat.lines(1)
    for wrong in ("", "  \n", "x" * 4001):
        with pytest.raises(claude.Closed, match=r"1 to 4,000 letters"):
            chat.send(1, wrong)


@pytest.mark.parametrize(
    ("mood", "last"),
    [
        ("signed out", SIGN_IN),
        ("key", BY_KEY),
        ("late key", LATE_KEY),
        ("limit", "Claude Code says: You've hit your limit"),
        ("too many steps", "It stopped after 20 steps. Send another message to go on."),
        ("breaks off", "Claude Code broke off. a broken pipe"),
        ("silent", "Claude Code ended without an answer. error: unknown option '--restricted'"),
        ("has bash", "Claude Code has tools that it must not have here: Bash."),
        ("updated", "Claude Code is 9.9.10 now, and the locks were tested with 9.9.9."),
        ("no server", "Claude Code can't reach Valain's tools"),
    ],
)
def test_what_goes_wrong_is_told(
    chat: Chat, monkeypatch: pytest.MonkeyPatch, mood: str, last: str
) -> None:
    monkeypatch.setenv("MOOD", mood)
    chat.send(1, "Hello")
    lines = said(chat)
    assert lines[-1][0] == "app" and lines[-1][1].startswith(last), lines
    before_the_check = mood in (
        "key",
        "late key",
        "has bash",
        "updated",
        "no server",
        "signed out",
        "limit",
    )
    assert (len(lines) == 2) == (before_the_check or mood == "silent"), lines
    monkeypatch.delenv("MOOD")
    chat.send(1, "Again")
    assert said(chat)[-1][0] == "agent"  # and it goes on


def test_a_conversation_that_claude_forgot_begins_anew(
    chat: Chat, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat.send(1, "Hello")
    said(chat)
    monkeypatch.setenv("MOOD", "forgets")
    chat.send(1, "And?")
    lines = said(chat)
    assert "doesn’t know this conversation any more" in lines[-3][1]
    assert lines[-1][0] == "agent" and lines[-1][1].endswith("resumed nothing.")


def test_stop_ends_it_with_all_it_started(chat: Chat, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MOOD", "slow")
    chat.send(1, "Hello")
    while not (running := chat.running) or len(chat.lines(1)) < 2:
        time.sleep(0.01)
    while chat.state(1)["doing"] != "Hands the rules in":
        time.sleep(0.01)
    began = time.monotonic()
    chat.stop()
    assert said(chat)[-1] == ("app", "You stopped it.") and time.monotonic() - began < 10
    assert running.program.poll() is not None
    chat.stop()  # nothing goes on, so nothing happens


# In the app


def test_the_app_passes_on_what_its_own_page_says(home: Path, fake: Path) -> None:
    with served(home, agent=lambda h: Chat(h, lambda: fake)) as site:

        def post(what: str, sent: object = None, **more: str) -> tuple[int, dict[str, Any]]:
            headers = {"Origin": site.own, **more}
            status, _, text = site.ask(f"/api/chat/1/{what}", "POST", json.dumps(sent), **headers)
            return status, json.loads(text) if text.startswith("{") else {}

        def look(idea: int = 1) -> dict[str, Any]:
            return dict(json.loads(site.ask(f"/api/chat/{idea}")[2]))

        assert look()["why"] == "untested" and look()["lines"] == []
        assert post("send", {"text": "Hello"})[0] == 409
        assert post("test")[1]["why"] == "testing"
        while look()["why"] == "testing":
            time.sleep(0.05)
        assert look()["why"] == "ready" and all(c["good"] for c in look()["checks"])
        for other in ({"Origin": "https://example.com"}, {"Sec_Fetch_Site": "cross-site"}):
            for what in ("send", "stop", "anew", "test"):
                assert post(what, {"text": "Hello"}, **other)[0] == 403
        for wrong in (None, [], {}, {"text": 5}, {"text": " "}, {"text": "x" * 4001}):
            assert post("send", wrong)[0] == 409, wrong
        assert post("run")[0] == 404
        status, told = post("send", {"text": "Hello <b>you</b>"})
        assert status == 200 and told["busy"] and told["lines"][0]["text"] == "Hello <b>you</b>"
        while look()["busy"]:
            time.sleep(0.05)
        assert [x["by"] for x in look()["lines"]] == ["you", "agent", "agent"]
        assert look(0)["lines"] == [] and post("stop")[0] == post("anew")[0] == 200


@pytest.mark.skipif(not shutil.which("node") and "CI" not in os.environ, reason="needs node")
def test_the_chat_panel_in_every_state(tmp_path: Path) -> None:
    ran = subprocess.run(
        ["node", Path(__file__).with_name("chat_check.mjs"), PAGE, tmp_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr
