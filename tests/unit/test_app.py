"""P10.1: the app answers its own pages on this PC, and nobody else."""

import ast
import http.client
import re
import socket
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
import uvicorn

from valain.app import server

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
        self, path: str = "/", method: str = "GET", body: str | None = None, **headers: str
    ) -> tuple[int, dict[str, str], str]:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
        r = c.getresponse()
        found = r.status, {k.lower(): v for k, v in r.getheaders()}, r.read().decode("utf-8")
        c.close()
        return found


@pytest.fixture
def site(tmp_path: Path) -> Iterator[Site]:
    listening = socket.create_server((server.HOST, 0))
    port = listening.getsockname()[1]
    running = uvicorn.Server(server.config(server.create(tmp_path, port)))
    thread = threading.Thread(target=running.run, kwargs={"sockets": [listening]})
    thread.start()
    while not running.started:
        time.sleep(0.01)
    yield Site(tmp_path, port)
    running.should_exit = True
    thread.join(10)


PAGES = ("/", "/ideas", "/research", "/backtest", "/forward-test")


def test_every_page_has_the_page_bar_with_itself_marked(site: Site) -> None:
    for page in PAGES:
        status, _, text = site.ask(page)
        assert status == 200
        links = re.findall(r'<a href="([^"]+)"( aria-current="page")? class="icon"', text)
        assert links == [(p, ' aria-current="page"' if p == page else "") for p in PAGES]
        for file in re.findall(r'(?:src|href)="(/static/[^"]+)"', text):
            assert site.ask(file)[0] == 200, file


def test_pages_that_are_not_built_say_later(site: Site) -> None:
    for page in ("/research", "/backtest", "/forward-test"):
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
        status, _, text = site.ask(path, **named)
        assert status == 403 and text.startswith("Refused: "), path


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
    assert site.ask("/static/app.css")[1]["content-type"].startswith("text/css")


def test_the_pages_need_nothing_that_the_policy_blocks() -> None:
    """The browser would drop these silently."""
    for page in (APP / "static").glob("*.html"):
        text = page.read_text("utf-8")
        assert not re.search(
            r"<style|<script(?! (type=\"module\" )?src=\"/static/)| style=| on[a-z]+=", text
        ), page
        assert not re.search(r"(src|href)=\"(?!/)", text), page


def test_it_listens_on_this_pc_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    asked: list[tuple[str, int]] = []
    opened: list[str] = []
    real = socket.create_server

    def listen(address: tuple[str, int]) -> socket.socket:
        asked.append(address)
        return real((address[0], 0))

    monkeypatch.setattr(server.socket, "create_server", listen)
    monkeypatch.setattr(server.webbrowser, "open", opened.append)
    monkeypatch.setattr(server.uvicorn.Server, "run", lambda *_, sockets: sockets[0].close())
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
    assert len(opened) == 1 and "can't be used" in capsys.readouterr().out


def test_the_app_can_not_start_a_run() -> None:
    """D-035: it imports nothing that runs, judges or tunes, and no other module imports the app."""
    allowed = ("valain.app", "valain.registry")
    for path in (APP.parent).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [f"{node.module}.{a.name}" for a in node.names]
            for name in names:
                if APP in path.parents:
                    assert not name.startswith("valain") or name.startswith(allowed), (path, name)
                else:
                    assert not name.startswith("valain.app"), (path, name)
