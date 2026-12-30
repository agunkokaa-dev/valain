"""The chat of the app (P10.28): one conversation for each idea, one message at a time.

It is closed until the lock test has passed with the Claude Code that is there now. What was said
is kept in build/chats/, a file for each idea. Format: README.md in this folder.
"""

import atexit
import json
import threading
from collections.abc import Callable, Iterable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from valain.agent import claude, locks

FORMAT = "valain-chat-v1"
LONGEST = 4000  # letters of one message
SHOWN = 200  # lines of a conversation that the page gets
# What the human sees while a tool works
DOES = {
    "list_data": "Looks at the data",
    "list_ideas": "Reads your ideas",
    "strategy_language": "Reads the strategy language",
    "compile_strategy": "Checks the rules",
    "hand_in_draft": "Hands the rules in",
    "list_jobs": "Looks at the runs",
    "get_result": "Reads a result",
}
SIGN_IN = (
    "Claude Code isn’t signed in. Open a terminal, type claude, sign in there with your plan, and "
    "send your message again. Valain never sees your login."
)
BY_KEY = (
    "Claude Code is signed in here with an API key and not with your plan, so each message would "
    "cost money of its own. Nothing was sent. Type claude in a terminal, then /login, and choose "
    "your plan."
)
LATE_KEY = (
    "Claude Code uses an API key here and not your plan, so this message may have cost money of "
    "its own. It was ended. Type claude in a terminal, then /login, and choose your plan."
)


class Chat:
    def __init__(self, home: Path, find: Callable[[], Path | None] = claude.find) -> None:
        """find: where Claude Code is on this PC, if it is. Tests have their own."""
        self.home, self.find = home, find
        self.lock = threading.Lock()
        self.testing = False
        self.busy: int | None = None  # the idea whose message is on its way, 0 for none
        self.doing = ""
        self.running: claude.Running | None = None
        self.halted = False  # the human pressed Stop before the program was there
        self.complaint = ""  # what Claude Code wrote beside its answer
        self.versions: dict[tuple[str, float, int], str] = {}
        atexit.register(self.stop)

    # What the page shows

    def state(self, idea: int | None) -> dict[str, Any]:
        """why: missing (no Claude Code), untested, changed (it was updated since), testing, failed,
        or ready."""
        number = idea or 0
        told: dict[str, Any] = {"lines": self.lines(number)[-SHOWN:], "busy": self.busy == number}
        told |= {"doing": self.doing if told["busy"] else "", "elsewhere": None}
        if self.busy is not None and self.busy != number:
            told["elsewhere"] = self.busy
        tested = locks.last(self.home)
        checks = [vars(c) for c in tested.checks] if tested else []
        try:
            why, version = self._why(tested)
        except claude.Closed as e:
            return {**told, "why": "failed", "error": str(e), "checks": [], "version": None}
        return {**told, "why": why, "error": "", "version": version, "checks": checks}

    def _why(self, tested: locks.Tested | None) -> tuple[str, str | None]:
        if (program := self.find()) is None:
            return "missing", None
        version = self._version(program)
        if self.testing:
            return "testing", version
        if tested is None:
            return "untested", version
        if not tested.passed:
            return "failed", version
        same = tested.version == version and tested.of == locks.mark()
        return ("ready" if same else "changed"), version

    def _version(self, program: Path) -> str:
        """Asked once for each file, because that starts the program."""
        there = program.stat()
        key = str(program.resolve()), there.st_mtime, there.st_size
        if key not in self.versions:
            self.versions[key] = claude.version(program)
        return self.versions[key]

    # What the human can do

    def test(self) -> None:
        """Take the lock test, in the background. The page asks how it went."""
        with self.lock:
            if self.testing or self.busy is not None:
                raise claude.Closed("Claude Code is busy. Try again in a moment.")
            if (program := self.find()) is None:
                raise claude.Closed("Claude Code isn’t there.")
            self.testing = True
            self.versions.clear()  # the file may be the same after an update

        def run() -> None:
            try:
                locks.test(self.home, program)
            except (claude.Closed, OSError) as e:
                broken = locks.Check("The test could run", False, str(e))
                with suppress(OSError):
                    locks.keep(self.home, "", (broken,))
            finally:
                self.testing = False

        threading.Thread(target=run, daemon=True).start()

    def send(self, idea: int | None, text: str) -> None:
        """Pass one message on. The answer comes line by line into the conversation."""
        text, number = text.strip(), idea or 0
        if not text or len(text) > LONGEST:
            raise claude.Closed(f"A message has 1 to {LONGEST:,} letters.")
        with self.lock:
            if self.busy is not None:
                raise claude.Closed("Your agent is still answering another message.")
            why, version = self._why(locks.last(self.home))
            if why != "ready" or not (program := self.find()) or not version:
                raise claude.Closed("The chat is closed until its locks are tested.")
            self._add(number, "you", text)  # if this fails, nothing is on its way
            self.busy, self.doing, self.halted = number, "Starts", False
        given = (program, version, idea, text)
        threading.Thread(target=self._pass_on, args=given, daemon=True).start()

    def stop(self) -> None:
        """End the message that is on its way. What was handed in before stays."""
        self.halted = True
        if running := self.running:
            running.stop()

    def anew(self, idea: int | None) -> None:
        """Begin a new conversation. The old one stays in the file, but Claude forgets it."""
        with self.lock:
            if self.busy is not None:
                raise claude.Closed("Your agent is still answering a message.")
            self._add(
                idea or 0, "app", "A new conversation. Your agent doesn’t know the one before."
            )
            self._keep(idea or 0, {"session": None})

    # One message

    def _pass_on(self, program: Path, version: str, idea: int | None, text: str) -> None:
        number = idea or 0
        try:
            if (how := claude.signed_in(program)) in ("no", "key"):
                self._add(number, "app", SIGN_IN if how == "no" else BY_KEY)
                return
            if self.halted:
                self._add(number, "app", "You stopped it. Nothing was sent.")
                return
            folder, session = claude.prepare(self.home, idea), self._session(number)
            began = self._once(program, version, idea, folder, session, text)
            if session and not began:  # Claude Code has deleted it, for example because it is old
                forgot = (
                    "Claude Code doesn’t know this conversation any more, so it began a new one."
                )
                self._add(number, "app", forgot)
                began = self._once(program, version, idea, folder, None, text)
            if not began:
                why = self.complaint or "It says no reason."
                self._add(number, "app", f"Claude Code ended without an answer. {why}")
        except (claude.Closed, OSError) as e:
            self.versions.clear()  # perhaps it was updated behind the same file
            with suppress(OSError):
                self._add(number, "app", f"{e} Nothing more was sent.")
        finally:
            self.busy, self.doing, self.running = None, "", None

    def _once(
        self,
        program: Path,
        version: str,
        idea: int | None,
        folder: Path,
        session: str | None,
        text: str,
    ) -> bool:
        """Whether Claude Code began at all."""
        order = claude.order(program, idea, session)
        running = claude.Running(order, folder, claude.harmless(text), claude.surroundings())
        self.running = running
        if self.halted:
            running.stop()
        began, ended = self._follow(idea or 0, version, running)
        self.complaint = running.complaint()
        if running.stopped:
            self._add(idea or 0, "app", "You stopped it.")
        elif began and not ended:
            self._add(idea or 0, "app", f"Claude Code broke off. {self.complaint}".strip())
        return began or running.stopped

    def _follow(self, number: int, version: str, running: claude.Running) -> tuple[bool, bool]:
        """Write down what comes. Nothing is shown before the locks have been looked at. Whether it
        began with the right ones, and whether it said that it was done."""
        checked, ended, last = False, False, ""
        for event in running.events():
            kind = event.get("type")
            if kind == "system" and event.get("subtype") == "init":
                try:
                    claude.checked(event, version)
                except claude.Closed:
                    running.stop()
                    running.stopped = False  # by us, and the reason is said
                    raise
                if event.get("apiKeySource") not in (None, "none"):  # signed_in() didn't notice
                    running.stop()
                    running.stopped = False
                    raise claude.Closed(LATE_KEY)
                checked = True
                if isinstance(session := event.get("session_id"), str):
                    self._keep(number, {"session": session})
            elif kind == "assistant" and checked and not _own(event):
                self.doing = "Thinks"
                for part in _parts(event):
                    if part.get("type") == "text" and (said := str(part["text"]).strip()):
                        last = said
                        self._add(number, "agent", said)
                    elif part.get("type") == "tool_use":
                        name = str(part.get("name")).removeprefix("mcp__valain__")
                        self.doing = DOES.get(name, "Asks for a tool that it doesn’t have")
            elif kind == "result" and checked:
                self._end(number, event, last)
                ended = True
        return checked, ended

    def _end(self, number: int, event: dict[str, Any], last: str) -> None:
        said = str(event.get("result") or "").strip()
        if event.get("subtype") == "error_max_turns":
            text = f"It stopped after {claude.STEPS} steps. Send another message to go on."
            self._add(number, "app", text)
        elif not event.get("is_error"):
            if said and said != last:
                self._add(number, "agent", said)
        elif "/login" in said:
            self._add(number, "app", SIGN_IN)
        else:
            self._add(number, "app", f"Claude Code says: {said or event.get('subtype')}")

    # The file of a conversation

    def _path(self, number: int) -> Path:
        return self.home / "build" / "chats" / f"{number:06}.jsonl"

    def _keep(self, number: int, facts: dict[str, Any]) -> None:
        path = self._path(number)
        path.parent.mkdir(parents=True, exist_ok=True)
        now = {"time": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}"}
        text = json.dumps({"format": FORMAT, **now, **facts}, separators=(",", ":")) + "\n"
        with path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def _add(self, number: int, by: str, text: str) -> None:
        self._keep(number, {"by": by, "text": text})

    def _read(self, number: int) -> Iterable[dict[str, Any]]:
        try:
            written = self._path(number).read_bytes().decode("utf-8", "replace").splitlines()
        except OSError:
            return
        for line in written:
            with suppress(ValueError):  # one that is still written, or damaged
                facts = json.loads(line)
                if isinstance(facts, dict) and facts.get("format") == FORMAT:
                    yield facts

    def lines(self, number: int) -> list[dict[str, Any]]:
        keys = ("time", "by", "text")
        return [{k: f[k] for k in keys} for f in self._read(number) if "text" in f and "by" in f]

    def _session(self, number: int) -> str | None:
        found = [f["session"] for f in self._read(number) if "session" in f]
        return found[-1] if found else None


def _own(event: dict[str, Any]) -> bool:
    """Whether Claude Code itself wrote it, not Claude. Its result says the same again."""
    return bool(event.get("error")) or event.get("message", {}).get("model") == "<synthetic>"


def _parts(event: dict[str, Any]) -> list[dict[str, Any]]:
    content = event.get("message", {}).get("content")
    return [p for p in content if isinstance(p, dict)] if isinstance(content, list) else []
