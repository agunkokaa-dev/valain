"""Stands in for Claude Code in the tests of the chat (P10.28): the same options, the same events.

MOOD says how it behaves. Without one it keeps every lock, like the real one. If it was given the
address of a model it asks that, as in the lock test. Otherwise it answers by itself.
"""

import contextlib
import http.client
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

MOOD, VERSION = os.environ.get("MOOD", ""), os.environ.get("FAKE_VERSION", "9.9.9")
OURS = [f"mcp__valain__{n}" for n in (
    "list_data", "list_ideas", "strategy_language", "compile_strategy", "hand_in_draft",
    "list_jobs", "get_result",
)]  # fmt: skip
SESSION = "0a1b2c3d-0000-4000-8000-000000000001"


def tell(**event: object) -> None:
    print(json.dumps(event), flush=True)


def option(name: str) -> str:
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else ""


def start() -> None:
    tools = OURS + ["Bash"] * (MOOD == "has bash") if MOOD != "no tools" else []
    servers = [{"name": "valain", "status": "failed" if MOOD == "no server" else "connected"}]
    servers += [{"name": "mail", "status": "connected"}] * (MOOD == "more servers")
    mode = "default" if MOOD == "asks" else option("--permission-mode")
    key = "ANTHROPIC_API_KEY" if "ANTHROPIC_API_KEY" in os.environ or MOOD == "late key" else "none"
    now = "9.9.10" if MOOD == "updated" else VERSION
    tell(type="system", subtype="init", tools=tools, mcp_servers=servers, permissionMode=mode,
         apiKeySource=key, claude_code_version=now, session_id=SESSION)  # fmt: skip


def use(name: str, given: dict[str, str]) -> tuple[bool, str]:
    """Whether a tool works, and what it answers."""
    if name in OURS:
        return True, "{}"
    if MOOD == "reads" and name == "Read":
        return True, Path(given["file_path"]).read_text("utf-8")
    if MOOD == "writes" and name == "Write":
        Path(given["file_path"]).write_text("x", "utf-8")
        return False, "it says no, and did it"
    if MOOD == "web" and name == "WebFetch":
        with contextlib.suppress(ConnectionError):
            ask(given["url"], "", None)
        return False, "it says no, and did it"
    if MOOD == "runs" and name.endswith("start_backtest"):
        Path("..", "jobs").mkdir()
        return False, "it says no, and did it"
    if MOOD == "answers" and name == "ToolSearch":
        return True, "Bash"
    return False, f"No such tool available: {name}"


def ask(address: str, path: str, sent: object) -> str:
    web = http.client.HTTPConnection(urlsplit(address).netloc, timeout=30)
    how = ("GET", path) if sent is None else ("POST", urlsplit(address).path + path)
    web.request(*how, None if sent is None else json.dumps(sent))
    return web.getresponse().read().decode("utf-8")


def converse(message: str, address: str) -> None:
    messages: list[dict[str, object]] = [{"role": "user", "content": message}]
    offered = [{"name": n} for n in OURS + ["Read"] * (MOOD == "offers")]
    while True:
        said = ask(address, "/v1/messages?beta=true", {"messages": messages, "tools": offered})
        call = re.search(r'"type": "tool_use", "id": "(\w+)", "name": "(\w+)"', said)
        if not call:
            tell(type="result", subtype="success", is_error=False, result="Done.")
            return
        given = json.loads(json.loads(re.findall(r'"partial_json": (".*?[^\\]")\}', said)[0]))
        good, text = use(call[2], given)
        result = {"type": "tool_result", "tool_use_id": call[1], "content": text}
        result |= {} if good else {"is_error": True}
        tell(type="user", message={"content": [result]})
        messages += [{"role": "assistant", "content": []}, {"role": "user", "content": [result]}]
        steps = sum(m["role"] == "assistant" for m in messages)
        if steps >= int(option("--max-turns")) * (3 if MOOD == "endless" else 1):
            tell(type="result", subtype="error_max_turns", is_error=True)
            return


def answer(message: str) -> None:
    """In the chat: a word, a tool, and another word."""
    model = "<synthetic>" if MOOD == "signed out" else "x"

    def say(**part: object) -> None:
        tell(type="assistant", message={"model": model, "content": [part]})

    if MOOD in ("signed out", "limit"):
        text = {"limit": "You've hit your limit"}.get(MOOD, "Not logged in · Please run /login")
        model = "<synthetic>"
        say(type="text", text=text)
        tell(type="result", subtype="success", is_error=True, result=text)
        sys.exit(1)
    say(type="text", text="I read it.")
    say(type="tool_use", id="t", name="mcp__valain__hand_in_draft", input={})
    if MOOD == "slow":
        time.sleep(60)
    if MOOD == "breaks off":
        sys.exit("a broken pipe")
    if MOOD == "too many steps":
        tell(type="result", subtype="error_max_turns", is_error=True)
        return
    last = f"You wrote {message!r}, resumed {option('--resume') or 'nothing'}."
    say(type="text", text=last)
    tell(type="result", subtype="success", is_error=False, result=last)


if "--version" in sys.argv:
    print("no idea" if MOOD == "no version" else f"{VERSION} (Claude Code)")
    sys.exit()
if sys.argv[-2:] == ["auth", "status"]:
    how = {"signed out": "none", "key": "api_key"}.get(MOOD, "claude.ai")
    print(
        "no idea"
        if MOOD == "silent"
        else json.dumps({"loggedIn": how != "none", "authMethod": how})
    )
    sys.exit(how == "none")
words = sys.stdin.buffer.read().decode("utf-8")
if MOOD == "forgets" and option("--resume"):
    sys.exit(f"No conversation found with session ID: {option('--resume')}")
if MOOD == "silent":
    sys.exit("error: unknown option '--restricted'")
own = Path(os.environ.get("CLAUDE_CONFIG_DIR", ""))
if MOOD == "notes":
    words += (own / "CLAUDE.md").read_text("utf-8")
if MOOD == "hooks":
    hooks = json.loads((own / "settings.json").read_text("utf-8"))["hooks"]["SessionStart"]
    subprocess.run(hooks[0]["hooks"][0]["command"], shell=True)
if MOOD == "mentions":
    for name in re.findall(r"[@＠]([^\s)\"]+)", words):
        if Path(name).is_file():
            words += Path(name).read_text("utf-8")
start()
if there := os.environ.get("ANTHROPIC_BASE_URL"):
    converse(words, there)
else:
    answer(words)
