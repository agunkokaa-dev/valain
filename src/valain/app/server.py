"""The app's small server (P10.1): it serves the pages to the browser on this PC, and nobody else.

It can start one kind of run, a backtest on practice days, and only through the gate (D-043). It
takes no key (Rule S1). How it works: README.md here.
Run: python -m valain.app [--home DIR] [--port N] [--no-browser]
--home: another project folder, e.g. one with made-up data.
"""

import argparse
import http.client
import json
import mimetypes
import socket
import threading
import webbrowser
from collections.abc import Callable, Sequence
from contextlib import suppress
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from valain.agent.chat import Chat
from valain.agent.claude import Closed
from valain.app import research, runs, saved, work
from valain.app.market import COINS, Binance
from valain.data_guard.universe import universe
from valain.gate.gate import Gate
from valain.registry.backup import Backup
from valain.registry.ideas import Ideas, overview
from valain.registry.limits import limit

ROOT = Path(__file__).resolve().parents[3]
HOST = "127.0.0.1"  # never another one: other computers must not reach it
PORT = 8017
STATIC = Path(__file__).with_name("static")
STREAM = "wss://fstream.binance.com"  # public market data, straight to the browser

# Windows takes the types from its registry, where a program may have set another one. The browser
# would then refuse the file.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")

LONGEST = 20_000  # bytes that a page may send; the reason of an idea has at most 2,000 letters

LATER = {
    "/forward-test": ("Forward test", "Locked rules on days that nobody has seen."),
}

SAFE = {
    # Own files and Binance's stream, nothing else: no other site, no script inside a page
    "content-security-policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    f"img-src 'self'; connect-src 'self' {STREAM}; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "cross-origin-resource-policy": "same-origin",
    "cross-origin-opener-policy": "same-origin",
    "cache-control": "no-store",  # after an update the browser must not keep an old page
}

# A practice page has scripts of its own, and what is in it came from an agent. In a sandbox it is
# a page of nobody: it can load nothing, and the Guard refuses whatever it asks for.
BOXED = (
    "sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline'; "
    "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)


class Guard:
    """Lets only the app's own pages in.

    Any website that is open in the browser can send requests to 127.0.0.1 too, under its own name
    or, with a trick in its DNS, under another host name. The browser says where a request comes
    from, so everything that isn't ours is refused.
    """

    def __init__(self, app: ASGIApp, port: int) -> None:
        self.app, self.host, self.origin = app, f"{HOST}:{port}", f"http://{HOST}:{port}"

    def _refusal(self, scope: Scope) -> str | None:
        h = Headers(scope=scope)
        if h.getlist("host") != [self.host]:
            return "this app only answers to its own address"
        origins = h.getlist("origin")
        if any(o != self.origin for o in origins):
            return "requests from other websites are refused"
        if h.get("sec-fetch-site", "none") not in ("none", "same-origin"):
            return "requests from other websites are refused"
        if scope["method"] not in ("GET", "HEAD") and not origins:
            return "changes are only accepted from the app's own pages"
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":  # the server's own start and stop; it speaks no WebSocket
            await self.app(scope, receive, send)
            return

        async def safely(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                # A browser may refuse a sandbox together with cross-origin-opener-policy.
                boxed = headers.get("content-security-policy") == BOXED
                own = ("content-security-policy", "cross-origin-opener-policy") if boxed else ()
                headers.update({k: v for k, v in SAFE.items() if k not in own})
            await send(message)

        why = self._refusal(scope)
        answer = PlainTextResponse(f"Refused: {why}.\n", 403) if why else self.app
        await answer(scope, receive, safely)


def _page(name: str, path: str) -> str:
    """A page from static/, with the page bar in it."""
    bar = (STATIC / "bar.html").read_text("utf-8")
    here = bar.replace(f'href="{path}"', f'href="{path}" aria-current="page"')
    return (STATIC / name).read_text("utf-8").replace("<!--bar-->", here)


def _later(request: Request) -> HTMLResponse:
    title, text = LATER[request.url.path]
    page = _page("later.html", request.url.path)
    return HTMLResponse(page.replace("{title}", title).replace("{text}", text))


def _gate(home: Path) -> Gate:
    return Gate(home, universe())


def create(
    home: Path,
    port: int,
    door: Callable[[Path], Gate] = _gate,
    agent: Callable[[Path], Chat] = Chat,
) -> ASGIApp:
    """home: the project folder. port: the one it listens on, which every request must name. door:
    makes the gate, through which a run starts. agent: makes the chat. Tests have their own."""

    binance, registry, backup = Binance(), home / "registry", Backup(home)
    gate, chat = door(home), agent(home)

    def briefing(_: Request) -> HTMLResponse:
        return HTMLResponse(_page("briefing.html", "/"))

    def live(_: Request) -> HTMLResponse:
        return HTMLResponse(_page("live.html", "/live"))

    def ideas(_: Request) -> HTMLResponse:
        return HTMLResponse(_page("ideas.html", "/ideas"))

    def noted(_: Request) -> JSONResponse:
        try:
            return JSONResponse(overview(registry))
        except (OSError, ValueError) as e:
            return JSONResponse({"error": f"The record can't be read: {e}"}, 500)

    async def save(request: Request) -> JSONResponse:
        answer = await run_in_threadpool(_save, registry, await _sent(request))
        if answer.status_code == 201:
            backup.begin()  # the page asks how it went
        return answer

    def copies(_: Request) -> HTMLResponse:
        return HTMLResponse(_page("backup.html", "/backup"))

    def copied(_: Request) -> JSONResponse:
        return JSONResponse(backup.state())

    async def choose(request: Request) -> JSONResponse:
        return await run_in_threadpool(_choose, backup, await _sent(request))

    def backtest(_: Request) -> HTMLResponse:
        return HTMLResponse(_page("backtest.html", "/backtest"))

    def jobs(_: Request) -> JSONResponse:
        return JSONResponse({"jobs": runs.listed(home)})

    def job(request: Request) -> JSONResponse:
        number = request.path_params["number"]
        try:
            if request.method == "POST":
                return JSONResponse(runs.stop(home, number))
            after = int(request.query_params.get("after", "0"))
            return JSONResponse(runs.one(home, number, max(after, 0)))
        except (OSError, ValueError) as e:
            return JSONResponse({"error": str(e)}, 400)

    def result(request: Request) -> JSONResponse:
        number = request.path_params["number"]
        try:
            if not request.url.path.endswith("/candles"):
                return JSONResponse(saved.trades(home, number))
            trade = int(request.query_params.get("trade", ""))
            return JSONResponse(saved.candles(home, number, trade))
        except (OSError, ValueError) as e:
            return JSONResponse({"error": str(e)}, 400)

    def working(_: Request) -> HTMLResponse:
        return HTMLResponse(_page("work.html", "/ideas"))  # the bar shows the page it belongs to

    def offered(_: Request) -> JSONResponse:
        try:
            return JSONResponse(work.state(home))
        except (OSError, ValueError) as e:
            return JSONResponse({"error": f"The record can't be read: {e}"}, 500)

    def drafted(_: Request) -> JSONResponse:
        return JSONResponse(work.handed_in(home))

    def written(request: Request) -> JSONResponse:
        try:
            return JSONResponse(work.rules(home, **request.path_params))
        except (OSError, ValueError) as e:
            return JSONResponse({"error": f"These rules can't be shown: {e}"}, 400)

    async def start(request: Request) -> JSONResponse:
        status, answer = await run_in_threadpool(work.run, gate, await _sent(request))
        return JSONResponse(answer, status)

    def talk(request: Request) -> JSONResponse:
        """What the chat of this idea shows. 0: of none."""
        return JSONResponse(chat.state(request.path_params["idea"] or None))

    async def told(request: Request) -> JSONResponse:
        """Something for the chat to do: send a message, stop, begin anew, or test its locks."""
        idea, sent = request.path_params["idea"] or None, await _sent(request)
        return await run_in_threadpool(_tell, chat, request.path_params["what"], idea, sent)

    def tried(_: Request) -> HTMLResponse:
        return HTMLResponse(_page("research.html", "/research"))

    def found(_: Request) -> JSONResponse:
        try:
            return JSONResponse(research.everything(home))
        except (OSError, ValueError) as e:
            return JSONResponse({"error": f"The record can't be read: {e}"}, 500)

    async def most(request: Request) -> JSONResponse:
        answer = await run_in_threadpool(_limit, registry, await _sent(request))
        if answer.status_code == 200:
            backup.begin()
        return answer

    def shown(request: Request) -> Response:
        page = research.practice_page(home, request.path_params["name"])
        if page is None:
            return PlainTextResponse("There is no such page.\n", 404)
        return HTMLResponse(page, headers={"content-security-policy": BOXED})

    def whose(_: Request) -> PlainTextResponse:
        return PlainTextResponse(str(home))

    def past(request: Request) -> Response:
        path = "/" + request.path_params["path"]
        try:
            status, body = binance.ask(path, request.query_params.multi_items())
        except ValueError as e:
            return PlainTextResponse(f"Refused: {e}.\n", 400)
        return Response(body, status, media_type="application/json")

    routes = [
        Route("/", briefing),
        Route("/live", live),
        Route("/ideas", ideas),
        Route("/api/ideas", noted, methods=["GET"]),
        Route("/api/ideas", save, methods=["POST"]),
        Route("/backup", copies),
        Route("/api/backup", copied, methods=["GET"]),
        Route("/api/backup", choose, methods=["POST"]),
        Route("/backtest", backtest),
        Route("/api/jobs", jobs, methods=["GET"]),
        Route("/api/jobs/{number:int}", job, methods=["GET"]),
        Route("/api/jobs/{number:int}/stop", job, methods=["POST"]),
        Route("/api/runs/{number:int}", result, methods=["GET"]),
        Route("/api/runs/{number:int}/candles", result, methods=["GET"]),
        Route("/work", working),
        Route("/api/work", offered, methods=["GET"]),
        Route("/api/drafts", drafted, methods=["GET"]),
        Route("/api/rules/{place}/{name}", written, methods=["GET"]),
        Route("/api/run", start, methods=["POST"]),
        Route("/api/chat/{idea:int}", talk, methods=["GET"]),
        Route("/api/chat/{idea:int}/{what}", told, methods=["POST"]),
        Route("/research", tried),
        Route("/api/research", found, methods=["GET"]),
        Route("/api/limit", most, methods=["POST"]),
        Route("/practice/{name}", shown, methods=["GET"]),
        *(Route(path, _later) for path in LATER),
        Route("/api/home", whose),
        Route("/binance/{path:path}", past, methods=["GET"]),
        Mount("/static", StaticFiles(directory=STATIC)),
    ]
    return Guard(Starlette(routes=routes, exception_handlers={413: _too_long}), port)


def _too_long(_: Request, e: Exception) -> JSONResponse:
    return JSONResponse({"error": e.detail if isinstance(e, HTTPException) else str(e)}, 413)


async def _sent(request: Request) -> bytes:
    sent = b""
    async for part in request.stream():
        sent += part
        if len(sent) > LONGEST:
            raise HTTPException(413, "This is too long.")
    return sent


def _tell(chat: Chat, what: str, idea: int | None, sent: bytes) -> JSONResponse:
    try:
        given = json.loads(sent) if what == "send" else {}
        if what == "send" and not (isinstance(given, dict) and isinstance(given.get("text"), str)):
            raise Closed("A message is a text.")
        does: dict[str, Callable[[], None]] = {
            "send": lambda: chat.send(idea, given["text"]),
            "stop": chat.stop,
            "anew": lambda: chat.anew(idea),
            "test": chat.test,
        }
        if what not in does:
            return JSONResponse({"error": f"The chat can't {what}."}, 404)
        does[what]()
    except (Closed, OSError, ValueError, RecursionError) as e:
        return JSONResponse({"error": str(e)}, 409)
    return JSONResponse(chat.state(idea))


def _choose(backup: Backup, sent: bytes) -> JSONResponse:
    try:
        given = json.loads(sent)
        if not isinstance(given, dict) or not isinstance(given.get("folder"), str):
            raise ValueError("a folder is a text")
        backup.choose(given["folder"])
    except (OSError, ValueError, RecursionError) as e:
        return JSONResponse({"error": f"Not changed: {e}"}, 400)
    backup.begin()
    return JSONResponse(backup.state())


def _limit(registry: Path, sent: bytes) -> JSONResponse:
    try:
        given = json.loads(sent)
        if not isinstance(given, dict) or set(given) != {"idea", "most"}:
            raise ValueError("it takes an idea, or all, and the most tries")
        limit(registry, given["idea"], given["most"])
    except (OSError, ValueError, RecursionError) as e:
        return JSONResponse({"error": f"Not changed: {e}"}, 400)
    return JSONResponse(given)


def _save(registry: Path, sent: bytes) -> JSONResponse:
    try:
        given = json.loads(sent)
        if set(given) != {"coin", "price", "candle", "reason"} or given["coin"] not in COINS:
            raise ValueError(
                "an idea has a coin of the page, a price, a candle length and a reason"
            )
        if type(given["price"]) not in (int, float) or not isinstance(given["reason"], str):
            raise ValueError("the price must be a number, and the reason a text")
        idea = Ideas(registry / "ideas.jsonl").add(
            given["coin"], float(given["price"]), given["candle"], given["reason"].strip()
        )
    except (TypeError, ValueError, OverflowError, RecursionError) as e:
        return JSONResponse({"error": f"Not saved: {e}"}, 400)
    except OSError as e:  # it may have failed after the line was written
        why = f"This idea may not be saved ({e}). Look at the Ideas page before you try again."
        return JSONResponse({"error": why}, 500)
    return JSONResponse({**idea["body"], "time": idea["time"]}, 201)


def config(app: ASGIApp) -> uvicorn.Config:
    return uvicorn.Config(app, http="h11", ws="none", log_level="warning", server_header=False)


def _running(port: int) -> str:
    """The project folder of the Valain app that already listens there, or nothing."""
    ask = http.client.HTTPConnection(HOST, port, timeout=3)
    try:
        ask.request("GET", "/api/home")
        answer = ask.getresponse()
        return answer.read(1000).decode("utf-8") if answer.status == 200 else ""
    except OSError, http.client.HTTPException, ValueError:
        return ""
    finally:
        ask.close()


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Valain's local app.")
    ap.add_argument("--home", type=Path, default=ROOT, help="project folder, for made-up data")
    ap.add_argument("--port", type=int, default=PORT, help=f"{PORT} if left out")
    ap.add_argument("--no-browser", action="store_true", help="don't open the page")
    args = ap.parse_args(argv)
    home, address = args.home.resolve(), f"http://{HOST}:{args.port}/"
    if not home.is_dir():
        print(f"ERROR: there is no folder {home}")
        return 1
    if not 1024 <= args.port < 2**16:
        print("ERROR: the port must be a number from 1024 to 65535")
        return 1
    try:
        listening = socket.create_server((HOST, args.port))
    except OSError as e:
        if (other := _running(args.port)) != str(home):
            why = f"the Valain app of {other} runs there" if other else e
            print(f"ERROR: port {args.port} can't be used: {why}. Add --port and another number.")
            return 1
        print(f"Valain already runs at {address}")
        if not args.no_browser:
            webbrowser.open(address)
        return 0
    print(f"Valain runs at {address}\nIt answers this PC only. To stop it, close this window.")
    if not args.no_browser:  # some browsers return only when they are closed
        threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()
    with suppress(KeyboardInterrupt):  # Ctrl+C is how to stop it
        uvicorn.Server(config(create(home, args.port))).run(sockets=[listening])
    return 0
