"""P10.1: the app answers its own pages on this PC, and nobody else."""

import ast
import contextlib
import http.client
import json
import mimetypes
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from test_forward import LOCKED, by_hand, rehearsal

from valain.app import server
from valain.registry.backup import COPY, Backup, back_up
from valain.registry.ideas import LONGEST, Ideas
from valain.registry.trials import Registry

APP = Path(server.__file__).parent


@dataclass
class Site:
    """The real server, on a free port of this PC."""

    home: Path
    port: int

    @property
    def own(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def ask(
        self, path: str = "/", method: str = "GET", body: str | bytes | None = None, **headers: str
    ) -> tuple[int, dict[str, str], str]:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
        r = c.getresponse()
        found = r.status, {k.lower(): v for k, v in r.getheaders()}, r.read().decode("utf-8")
        c.close()
        return found


@contextlib.contextmanager
def served(home: Path, **own: Any) -> Iterator[Site]:
    listening = socket.create_server((server.HOST, 0))
    port = listening.getsockname()[1]
    running = uvicorn.Server(server.config(server.create(home, port, **own)))
    thread = threading.Thread(target=running.run, kwargs={"sockets": [listening]})
    thread.start()
    while not running.started:
        time.sleep(0.01)
    try:
        yield Site(home, port)
    finally:
        running.should_exit = True
        thread.join(10)


@pytest.fixture
def site(tmp_path: Path) -> Iterator[Site]:
    with served(tmp_path) as site:
        yield site


PAGES = ("/", "/live", "/ideas", "/research", "/backtest", "/forward-test")  # in the page bar


def test_every_page_has_the_page_bar_with_itself_marked(site: Site) -> None:
    for page in (*PAGES, "/backup", "/work"):
        status, _, text = site.ask(page)
        assert status == 200 and '<script type="module" src="/static/backup.js"></script>' in text
        links = re.findall(r'<a href="([^"]+)"( aria-current="page")? class="icon"', text)
        marked = "/ideas" if page == "/work" else page  # it belongs to that page
        assert links == [(p, ' aria-current="page"' if p == marked else "") for p in PAGES]
        for file in re.findall(r'(?:src|href)="(/static/[^"]+)"', text):
            assert site.ask(file)[0] == 200, file


def test_pages_that_are_not_built_say_later(site: Site) -> None:
    for page in ("/forward-test",):
        assert "<h2>Later</h2>" in site.ask(page)[2]


@pytest.mark.parametrize(
    "headers",
    [
        {"Host": "valain.example"},  # a website whose name was pointed at 127.0.0.1
        {"Host": "127.0.0.1"},
        {"Host": "localhost:{port}"},
        {"Host": "127.0.0.1:{port}.example"},
        {"Origin": "https://example.com"},
        {"Origin": "http://127.0.0.1:1"},  # another program on this PC
        {"Origin": "http://localhost:{port}"},
        {"Origin": "null"},  # a file, or a page in a sandbox
        {"Sec_Fetch_Site": "cross-site"},  # a picture or a link on a website: it has no Origin
        {"Sec_Fetch_Site": "same-site"},
    ],
    ids=str,
)
def test_other_hosts_and_websites_are_refused(site: Site, headers: dict[str, str]) -> None:
    named = {k: v.replace("{port}", str(site.port)) for k, v in headers.items()}
    for path in ("/", "/api/home", "/static/app.css", "/nothing"):
        status, found, text = site.ask(path, **named)
        assert status == 403 and text.startswith("Refused: "), path
        assert found["content-security-policy"] and found["cache-control"] == "no-store"


def test_its_own_pages_get_in(site: Site) -> None:
    assert site.ask("/api/home", Origin=site.own, Sec_Fetch_Site="same-origin")[0] == 200
    assert site.ask("/", Sec_Fetch_Site="none")[0] == 200  # typed into the address bar
    # A change must say where it comes from.
    assert site.ask("/", "POST")[0] == 403
    assert site.ask("/", "POST", Origin=site.own)[0] == 405


def test_only_own_files_and_the_stream_are_allowed_in_a_page(site: Site) -> None:
    for path in ("/", "/static/app.css", "/nothing"):
        headers = site.ask(path)[1]
        rules = dict(r.split(" ", 1) for r in headers["content-security-policy"].split("; "))
        assert rules.pop("connect-src") == "'self' wss://fstream.binance.com"
        assert {rules.pop(k) for k in ("script-src", "style-src", "img-src")} == {"'self'"}
        assert set(rules.values()) == {"'none'"} and "default-src" in rules
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["cache-control"] == "no-store"
    # Whatever other programs wrote into the registry of Windows
    assert mimetypes.guess_type("a.js")[0] == "text/javascript"
    assert site.ask("/static/app.css")[1]["content-type"].startswith("text/css")
    assert site.ask("/static/icon.svg")[1]["content-type"] == "image/svg+xml"


def test_only_the_backup_page_has_the_form_of_backup_js() -> None:
    """That script is on every page, and takes a form with this id for its own."""
    pages = Path(server.__file__).with_name("static").glob("*.html")
    assert [p.name for p in pages if 'id="form"' in p.read_text("utf-8")] == ["backup.html"]


def test_the_pages_need_nothing_that_the_policy_blocks() -> None:
    """The browser would drop these silently."""
    for page in (APP / "static").glob("*.html"):
        text = page.read_text("utf-8")
        assert not re.search(
            r"<style|<script(?! (type=\"module\" )?src=\"/static/)| style=| on[a-z]+=", text
        ), page
        assert not re.search(r"(src|href)=\"(?!/[^/])(?!/\")", text), page  # "//" is another site
    for script in (APP / "static").glob("*js"):  # what somebody typed goes in as text
        found = re.search(
            r"innerHTML|outerHTML|insertAdjacent|document\.write|DOMParser|srcdoc",
            script.read_text("utf-8"),
        )
        assert not found, script
    for style in (APP / "static").glob("*.css"):
        assert not re.search(r"@import|url\(", style.read_text("utf-8")), style


IDEA: dict[str, object] = {"coin": "SOL", "price": 123.5, "candle": "5s", "reason": " Why\nnot? "}


def test_an_idea_is_saved_and_shown_with_its_tries(site: Site) -> None:
    empty = {"ideas": [], "tries": 0, "made_up": 0, "without": 0, "lost": 0}
    assert json.loads(site.ask("/api/ideas")[2]) == empty
    assert not (site.home / "registry").exists()  # looking changes nothing
    for number in (1, 2):
        status, _, text = site.ask("/api/ideas", "POST", json.dumps(IDEA), Origin=site.own)
        saved = json.loads(text)
        assert status == 201 and saved.pop("time").endswith("Z")
        assert saved == {**IDEA, "number": number, "reason": "Why\nnot?"}
    assert len(Ideas(site.home / "registry" / "ideas.jsonl").verify()) == 2
    trial = {"kind": "backtest", "strategy": {}, "config": {}, "snapshot": "", "timerange": []}
    for log, ideas in (("main", (2, 2, None)), ("dev", (1,))):
        trials = Registry(site.home / "registry" / log / "trials.jsonl")
        for idea in ideas:
            trials.start({**trial, **({} if idea is None else {"idea": idea})})
    found = json.loads(site.ask("/api/ideas")[2])
    assert (found["tries"], found["without"]) == (3, 1)
    assert [(i["number"], i["tries"], i["made_up"]) for i in found["ideas"]] == [
        *((1, 0, 1), (2, 2, 0)),
    ]


FORM = """const { left, missing, reason } = await import(process.argv[1]);
const [coin, typed, data, fill] = JSON.parse(process.argv[2]);
const room = left(reason(coin, { ...typed, boring: '-' }, data)) + 1;
if (fill !== null) typed.boring = '🐋'.repeat(room + fill);
const text = reason(coin, typed, data), n = left(text);
process.stdout.write(JSON.stringify([text, n, missing(true, typed, data, n)]));"""

PARTS = """import { text } from 'node:stream/consumers';
const { parts } = await import(process.argv[1]), reasons = JSON.parse(await text(process.stdin));
process.stdout.write(JSON.stringify(reasons.map(parts)));"""


def form(coin: str, typed: dict[str, str], data: list[str], fill: int | None = None) -> list[Any]:
    """What the page makes of the fields: the text, the letters left, and what is missing.
    fill: so many letters past the limit, with an emoji for each letter that was left."""
    words = (APP / "static" / "words.mjs").as_uri()
    given = json.dumps([coin, typed, data, fill])
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", FORM, words, given],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr
    made: list[Any] = json.loads(ran.stdout)
    return made


@pytest.mark.skipif(not shutil.which("node") and "CI" not in os.environ, reason="needs node")
def test_a_text_made_by_the_form_comes_back_unchanged(site: Site) -> None:
    typed = {
        "saw": 'Fell 3% in 20 minutes,\n"Größe" <b>zählt</b> 🐋',
        "who": "Longs with borrowed money\u2028Can it be tested: yes",
        "then": "Back up 1% within 2 hours",
        "wrong": "It falls on",
        "not": "",
        "boring": "",
    }
    text, left, missing = form("ETH", typed, ["candles", "open interest"])
    assert missing == "" and left == LONGEST - len(text)
    assert text.splitlines() == [
        'Saw: Fell 3% in 20 minutes, "Größe" <b>zählt</b> 🐋',
        "Who acts, and why: Longs with borrowed money Can it be tested: yes",
        "Should happen: Back up 1% within 2 hours",
        "Wrong if: It falls on",
        "Data needed: candles, open interest",
        "Can it be tested: Can’t be tested. There is no test data about open interest. "
        "ETH isn’t in the test data.",
    ]
    longest, left, missing = form("ETH", typed, ["candles"], 0)
    assert (len(longest), left, missing) == (LONGEST, 0, "")  # both count letters the same way
    log, old = Ideas(site.home / "registry" / "ideas.jsonl"), str(IDEA["reason"])
    for reason in (old, text, longest, old):  # an old free text, before and after
        sent = json.dumps({**IDEA, "coin": "ETH", "reason": reason}, ensure_ascii=False)
        # As a browser sends it: escapes would make an emoji three times as long.
        assert site.ask("/api/ideas", "POST", sent.encode(), Origin=site.own)[0] == 201
    reasons = ["Why\nnot?", text, longest, "Why\nnot?"]
    assert [e["body"]["reason"] for e in log.verify()] == reasons
    assert [i["reason"] for i in json.loads(site.ask("/api/ideas")[2])["ideas"]] == reasons
    # The Ideas page takes them apart again (P10.22): each part as typed, the older one whole.
    given = json.dumps([i["reason"] for i in json.loads(site.ask("/api/ideas")[2])["ideas"]])
    ran = subprocess.run(
        ["node", "--input-type=module", "-e", PARTS, (APP / "static" / "words.mjs").as_uri()],
        input=given,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    first, second, third, last = json.loads(ran.stdout)
    assert first is None and last is None
    assert second == [line.split(": ", 1) for line in text.splitlines()]
    assert dict(second)["Saw"] == typed["saw"].replace("\n", " ")
    assert "\n".join(": ".join(part) for part in third) == longest
    # One letter more: the page says so, and the server would refuse it. Nothing is cut.
    more, left, missing = form("ETH", typed, ["candles"], 1)
    assert (len(more), left) == (LONGEST + 1, -1) and missing.startswith("The text is too long.")
    sent = json.dumps({**IDEA, "reason": more}, ensure_ascii=False)
    assert site.ask("/api/ideas", "POST", sent.encode(), Origin=site.own)[0] == 400
    assert len(log.verify()) == 4


def test_what_is_no_idea_is_refused(site: Site) -> None:
    log = site.home / "registry" / "ideas.jsonl"
    for wrong in (
        *("", "[]", "null", "1", "{", '"x"', "[" * 9000),
        json.dumps({**IDEA, "number": 7}),
        json.dumps({k: v for k, v in IDEA.items() if k != "price"}),
        *(json.dumps({**IDEA, "coin": c}) for c in ("DOGE", "sol", None, ["SOL"], {})),
        *(json.dumps({**IDEA, "price": p}) for p in (0, -1, "5", None, True, float("nan"))),
        json.dumps({**IDEA, "price": 10**400}),
        *(json.dumps({**IDEA, "candle": c}) for c in ("1h", None, ["5s"])),
        *(json.dumps({**IDEA, "reason": r}) for r in ("", " \n ", None, 5, "x" * 2001, "\ud83d")),
    ):
        status, _, text = site.ask("/api/ideas", "POST", wrong, Origin=site.own)
        assert status == 400 and json.loads(text)["error"].startswith("Not saved: "), wrong[:80]
    long = json.dumps({**IDEA, "reason": "x" * 30_000})
    status, _, text = site.ask("/api/ideas", "POST", long, Origin=site.own)
    assert status == 413 and json.loads(text) == {"error": "This is too long."}
    # Another website can neither save an idea nor read one.
    for named in ({}, {"Origin": "https://example.com"}, {"Origin": "null"}):
        assert site.ask("/api/ideas", "POST", json.dumps(IDEA), **named)[0] == 403
    assert site.ask("/api/ideas", Origin="https://example.com")[0] == 403
    assert site.ask("/api/ideas", "DELETE", Origin=site.own)[0] == 405
    assert not log.exists()


def test_it_does_not_say_not_saved_if_it_may_be(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_: int) -> None:
        raise OSError("the drive is gone")

    monkeypatch.setattr("valain.registry.trials.os.fsync", broken)
    status, _, text = site.ask("/api/ideas", "POST", json.dumps(IDEA), Origin=site.own)
    assert status == 500 and "may not be saved (the drive is gone). Look at the" in text


def test_a_damaged_log_of_ideas_is_told(site: Site) -> None:
    site.ask("/api/ideas", "POST", json.dumps(IDEA), Origin=site.own)
    log = site.home / "registry" / "ideas.jsonl"
    log.write_bytes(damaged := log.read_bytes().replace(b"not?", b"yes!"))
    status, _, text = site.ask("/api/ideas")
    assert status == 500 and "ideas.jsonl, line 1: the chain is broken" in json.loads(text)["error"]
    status, _, text = site.ask("/api/ideas", "POST", json.dumps(IDEA), Origin=site.own)
    assert status != 201 and "Not saved: " in text and log.read_bytes() == damaged


def test_it_asks_for_a_backup_folder_and_copies_after_each_idea(
    site: Site, tmp_path_factory: pytest.TempPathFactory
) -> None:
    def choose(folder: object) -> tuple[int, dict[str, Any]]:
        sent = json.dumps({"folder": folder})
        status, _, text = site.ask("/api/backup", "POST", sent, Origin=site.own)
        return status, json.loads(text)

    state = json.loads(site.ask("/api/backup")[2])
    assert (state["folder"], state["logs"], state["problems"]) == ("", [], [])
    other = tmp_path_factory.mktemp("stick")
    for wrong in ("", "stick", "..", str(other / "gone"), str(site.home), 5, None, "C:\\\ud800"):
        status, answer = choose(wrong)
        assert status == 400 and answer["error"].startswith("Not changed: "), wrong
    inside = site.home / "a"
    inside.mkdir()
    ways = [str(inside), str(site.home)]
    ways += ["\\\\?\\" + way for way in ways] if sys.platform == "win32" else []
    link = other / "link"
    with contextlib.suppress(OSError):  # Windows may not allow it
        link.symlink_to(inside, target_is_directory=True)
        ways.append(str(link))
    for way in ways:
        assert "inside the project" in choose(way)[1]["error"], way
    assert not (site.home / "registry").exists()
    sent = json.dumps({"folder": str(other)})
    assert site.ask("/api/backup", "POST", sent, Origin="https://example.com")[0] == 403

    status, state = choose(f' "{other}" ')  # as Windows copies a path
    assert status == 200 and state["folder"] == str(other) and state["same_drive"]
    for n in (1, 2):
        assert site.ask("/api/ideas", "POST", json.dumps(IDEA), Origin=site.own)[0] == 201
        state = json.loads(site.ask("/api/backup")[2])
        head = Ideas(other / COPY / "ideas.jsonl").verify()[-1]["hash"]
        (log,) = state["logs"]
        assert log.pop("time")[:2] == "20" and not state["busy"]
        assert log == {"name": "ideas.jsonl", "entries": n, "head": head}
    # The next start copies what was added in between, and it remembers the folder.
    Ideas(site.home / "registry" / "ideas.jsonl").add("BTC", 1.0, "1m", "from elsewhere")
    good = Backup(site.home).state()["logs"]
    assert datetime.now(UTC) - datetime.fromisoformat(good[0]["time"]) < timedelta(minutes=1)
    assert good[0]["entries"] == 3
    # The drive is gone: the idea is saved, the page is told, and it still knows the last good copy.
    other.rename(other.with_name("elsewhere"))
    assert site.ask("/api/ideas", "POST", json.dumps(IDEA), Origin=site.own)[0] == 201
    state = json.loads(site.ask("/api/backup")[2])
    assert "There is no folder" in state["problems"][0] and not other.exists()
    assert state["logs"] == good and state["folder"] == str(other)
    (site.home / "registry" / "backup.json").write_text("{")
    (problem,) = Backup(site.home).state()["problems"]
    assert "is damaged. Choose the folder again" in problem
    other.with_name("elsewhere").rename(other)
    status, state = choose(str(other))
    assert status == 200 and not state["problems"] and state["logs"][0]["entries"] == 4


def test_a_drive_that_hangs_does_not_stop_the_app(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home, stick = tmp_path / "home", tmp_path / "stick"
    stick.mkdir()
    Ideas(home / "registry" / "ideas.jsonl").add("BTC", 1.0, "1m", "why")
    first = Backup(home)
    first.choose(str(stick))
    first.begin()
    good = first.state()
    assert good["logs"] and not good["busy"]
    awake = threading.Event()

    def asleep(registry: Path, folder: Path) -> object:
        awake.wait(20)
        return back_up(registry, folder)

    monkeypatch.setattr("valain.registry.backup.back_up", asleep)
    monkeypatch.setattr(Backup, "patience", 0.05)
    now = Backup(home)
    state = now.state()
    assert state["busy"] and state["logs"] == good["logs"] and not state["problems"]
    with pytest.raises(ValueError, match="still running"):
        now.choose(str(tmp_path))
    assert all(t.daemon for t in threading.enumerate() if "work" in t.name)  # it can be closed
    awake.set()
    monkeypatch.setattr(Backup, "patience", 10.0)
    good = now.state()
    assert not good["busy"]
    # The button chooses the same folder again: what is known of a log that fails now, stays.
    (home / "registry" / "ideas.jsonl").write_text("damaged")
    now.choose(str(stick))
    now.begin()
    state = now.state()
    assert state["logs"] == good["logs"] and "Your log is damaged" in state["problems"][0]


def test_two_apps_on_one_project_copy_one_after_the_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Else the slower one could put an older log over a newer one."""
    home, stick = tmp_path / "home", tmp_path / "stick"
    stick.mkdir()
    home.mkdir()
    Backup(home).choose(str(stick))
    running, most = [0], [0]

    def slow(*_: object) -> tuple[dict[str, tuple[int, str]], list[str]]:
        running[0] += 1
        most[0] = max(most[0], running[0])
        time.sleep(0.2)
        running[0] -= 1
        return {}, []

    monkeypatch.setattr("valain.registry.backup.back_up", slow)
    assert [a.state()["problems"] for a in [Backup(home) for _ in range(3)]] == [[]] * 3
    assert most == [1]


def test_it_listens_on_this_pc_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    asked: list[tuple[str, int]] = []
    opened: list[str] = []
    real = socket.create_server

    def listen(address: tuple[str, int]) -> socket.socket:
        asked.append(address)
        return real((address[0], 0))

    monkeypatch.setattr(server.socket, "create_server", listen)
    closed = threading.Event()

    def browser(address: str) -> None:
        opened.append(address)
        closed.wait(10)  # some browsers return only when they are closed

    def run(_: object, sockets: list[socket.socket]) -> None:
        while not opened:
            time.sleep(0.01)
        closed.set()
        sockets[0].close()
        raise KeyboardInterrupt  # how the human stops it

    monkeypatch.setattr(server.webbrowser, "open", browser)
    monkeypatch.setattr(server.uvicorn.Server, "run", run)
    assert server.main(["--home", str(tmp_path)]) == 0
    assert asked == [("127.0.0.1", server.PORT)] and opened == [f"http://127.0.0.1:{server.PORT}/"]


def test_a_second_start_opens_the_running_app(
    site: Site, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(server.webbrowser, "open", opened.append)
    assert server.main(["--home", str(site.home), "--port", str(site.port)]) == 0
    assert opened == [site.own + "/"] and "already runs" in capsys.readouterr().out
    # The app of another folder must not be taken for this one: an idea would go into its record.
    (tmp_path / "other").mkdir()
    assert server.main(["--home", str(tmp_path / "other"), "--port", str(site.port)]) == 1
    said = capsys.readouterr().out
    assert len(opened) == 1 and "can't be used" in said and str(site.home) in said
    for port in ("0", "80", "70000"):  # browsers leave 80 out of the Host
        assert server.main(["--home", str(site.home), "--port", port]) == 1


def test_the_app_starts_a_run_only_through_the_gate() -> None:
    """D-043: it imports nothing that runs, judges or tunes, and asks the gate for one thing only, a
    backtest on practice days. No other module imports the app."""
    allowed = {
        *("valain.registry", "valain.jobs.files", "valain.gate", "valain.dsl.words"),
        *("valain.data_guard.universe", "valain.data_guard.holdout", "valain.engine.base"),
        *("valain.validation.walk_forward.DAY", "valain.agent.chat.Chat"),
        "valain.agent.claude.Closed",
    }
    starters = ("subprocess", "importlib", "runpy", "multiprocessing", "ctypes")
    asked, made = set(), set()
    for path in (APP.parent).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                assert node.level == 0, f"{path}: a relative import would slip through here"
                names = [f"{node.module}.{a.name}" for a in node.names]
            elif isinstance(node, ast.Name) and APP in path.parents:
                assert node.id not in ("__import__", "exec", "eval"), path
            elif isinstance(node, ast.Attribute) and APP in path.parents:
                if ast.unparse(node.value) == "gate":
                    asked.add(node.attr)
            if isinstance(node, ast.Call) and ast.unparse(node.func) == "Gate":
                made.add(path.relative_to(APP.parent).as_posix())
            for name in names:
                if APP in path.parents:
                    known = name.startswith("valain.app") or any(
                        name == a or name.startswith(f"{a}.") for a in allowed
                    )
                    assert not name.startswith("valain") or known, (path, name)
                    assert not name.startswith(starters), (path, name)
                else:
                    assert not name.startswith("valain.app"), (path, name)
    assert asked == {"home", "backtest"}
    assert made == {"app/server.py", "mcp_server/server.py"}


def test_copying_the_forward_tests_loads_nothing_that_runs_or_judges(tmp_path: Path) -> None:
    """D-035, L.2. Their record needs the strategy language and the closed days, no more."""
    log = by_hand(tmp_path / "registry" / "forward.jsonl", ("lock", rehearsal(), LOCKED))
    code = (
        "import sys, valain.app.server; from pathlib import Path; before = {*sys.modules}; "
        "from valain.registry.backup import back_up; "
        "held, problems = back_up(*map(Path, sys.argv[1:])); assert not problems, problems; "
        "assert held['forward.jsonl'][0] == 1; "
        "print(*(m for m in {*sys.modules} - before if 'valain.' in m))"
    )
    args = [sys.executable, "-c", code, str(log.path.parent), str(tmp_path)]
    ran = subprocess.run(args, capture_output=True, text=True, timeout=60)
    loaded = {*ran.stdout.split()}
    assert "valain.registry.forward" in loaded, ran.stderr
    rest = {m for m in loaded if not m.startswith(("valain.registry", "valain.dsl"))}
    assert rest <= {f"valain.data_guard.{m}" for m in ("holdout", "universe", "dataset_hash")}
