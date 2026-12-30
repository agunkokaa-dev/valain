"""P10.2, P10.30: what the pages may ask Binance through the server, and that the feed is right."""

import http.client
import json
import os
import re
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from test_app import Site, site  # noqa: F401  (a fixture)

from valain.app import market
from valain.data_guard import holdout
from valain.data_guard.holdout import EXAM_START, HOLDOUT_START
from valain.data_guard.universe import universe

APP = Path(market.__file__).parent


class Fake:
    """Stands in for the connection to Binance: notes what is asked, and answers from a list."""

    made: list[str] = []
    asked: list[tuple[str, str, dict[str, str]]] = []
    answers: list[tuple[int, dict[str, str], bytes] | Exception] = []

    def __init__(self, host: str, **_: Any) -> None:
        self.made.append(host)

    def request(self, method: str, target: str, headers: dict[str, str]) -> None:
        self.asked.append((method, target, headers))

    def getresponse(self) -> Any:
        found = self.answers.pop(0)
        if isinstance(found, Exception):
            raise found
        status, headers, body = found

        class Answer:
            will_close = False

            def __init__(self) -> None:
                self.status, self.headers = status, headers
                self.length = int(headers.get("missing", 0))  # what never arrived

            def read(self, most: int) -> bytes:
                return body[:most]

        return Answer()

    def close(self) -> None:
        pass


@pytest.fixture(autouse=True)
def binance(monkeypatch: pytest.MonkeyPatch) -> type[Fake]:
    Fake.made, Fake.asked, Fake.answers = [], [], []
    monkeypatch.setattr(market.http.client, "HTTPSConnection", Fake)
    return Fake


GOOD = [
    "/fapi/v1/aggTrades?symbol=BTCUSDT&limit=1000",
    "/fapi/v1/aggTrades?symbol=WIFUSDT&limit=1000&fromId=123",
    "/fapi/v1/depth?symbol=ETHUSDT&limit=1000",
    "/fapi/v1/klines?symbol=SOLUSDT&interval=5m&limit=300",
    "/fapi/v1/klines?symbol=SOLUSDT&interval=1m&limit=1000",
    "/fapi/v1/ticker/24hr?symbol=SOLUSDT",
    # From the first millisecond after the holdout on, and any later one
    "/fapi/v1/klines?symbol=BTCUSDT&interval=1h&startTime=1798761600000&limit=1500",
    "/fapi/v1/klines?symbol=WIFUSDT&interval=1h&startTime=1801180800000&limit=1500",
    "/fapi/v1/fundingRate?symbol=BTCUSDT&startTime=1798761600000&limit=1000",
]
HOURS = "/fapi/v1/klines?symbol=BTCUSDT&interval=1h&limit=1500"
PAID = "/fapi/v1/fundingRate?symbol=BTCUSDT&limit=1000"
FRESH = "&startTime=1798761600000"
WRONG = (  # no startTime that reaches the server may bring an hour from before 2027
    "",  # Binance would then send the newest ones, whatever year it is
    "&startTime=",
    "&startTime=1798761599999",  # one millisecond too old
    "&startTime=0",
    "&startTime=-1798761600000",
    "&startTime=%2B1798761600000",
    "&startTime=1798761600000.0",
    "&startTime=1798761600000%0A",
    "&startTime=%201798761600000",
    "&startTime=1_798_761_600_000",
    "&startTime=1.8e12",
    "&startTime=%D9%A1%D9%A7%D9%A9%D9%A8%D9%A7%D9%A6%D9%A1%D9%A6%D9%A0%D9%A0%D9%A0%D9%A0%D9%A0",
    "&startTime=17987616000000",  # a digit more
    "&startTime=" + "9" * 5000,
    FRESH + "&startTime=1",
    FRESH + FRESH,
    FRESH + "&endTime=1798765200000",
    "&endTime=1798765200000",
    FRESH + "&fromId=1",
)
BAD = [
    *(question + start for question in (HOURS, PAID) for start in WRONG),
    *(HOURS.replace("1h", f"{i}") + FRESH for i in ("1m", "5m", "1d", "1h|5m")),
    *(HOURS.replace("1500", n) + FRESH for n in ("300", "1000", "1499", "15000")),
    HOURS.replace("&limit=1500", "") + FRESH,
    HOURS.replace("&interval=1h", "") + FRESH,
    PAID.replace("1000", "100") + FRESH,
    PAID.replace("&limit=1000", "") + FRESH,
    PAID.replace("BTC", "XRP") + FRESH,
    PAID.replace("symbol=BTCUSDT&", "") + FRESH,
    "/fapi/v1/klines?symbol=BTCUSDT&interval=1m&limit=1000" + FRESH,
    "/fapi/v1/klines?symbol=BTCUSDT&interval=5m&limit=300" + FRESH,
    "/fapi/v1/klines?symbol=BTCUSDT&interval=1m&limit=1500",
    "/fapi/v1/aggTrades?symbol=BTCUSDT&limit=1000" + FRESH,
    "/fapi/v1/depth?symbol=BTCUSDT&limit=1000" + FRESH,
    "/fapi/v1/aggTrades?limit=1000",  # no coin
    "/fapi/v1/aggTrades?symbol=XRPUSDT&limit=1000",
    "/fapi/v1/aggTrades?symbol=BTCUSDT&symbol=XRPUSDT&limit=1000",
    "/fapi/v1/aggTrades?symbol=BTCUSDT&fromId=1%0A",
    "/fapi/v1/aggTrades?symbol=BTCUSDT&fromId=%D9%A1",  # a digit, but not one of ours
    "/fapi/v1/depth?symbol=BTCUSDT&limit=5000",
    "/fapi/v1/klines?symbol=BTCUSDT&interval=1d&limit=300",
    "/fapi/v1/klines?symbol=BTCUSDT&interval=1m&limit=1000&endTime=1",  # no older days
    "/fapi/v1/ticker/24hr?symbol=BTCUSDT&signature=1",
    "/fapi/v1/order?symbol=BTCUSDT",
    "/fapi/v2/account?symbol=BTCUSDT",
    "/fapi/v1/../v1/order?symbol=BTCUSDT",
    "/?symbol=BTCUSDT",
]


def test_only_the_questions_of_the_page_reach_binance(site: Site, binance: type[Fake]) -> None:  # noqa: F811
    for path in GOOD:
        binance.answers.append((200, {}, b"[1]"))
        status, headers, body = site.ask("/binance" + path)
        assert (status, body, headers["content-type"]) == (200, "[1]", "application/json")
    assert binance.asked == [("GET", path, {"User-Agent": "valain"}) for path in GOOD]  # no key
    assert binance.made == ["fapi.binance.com"]  # one connection, used again
    for path in BAD:
        assert site.ask("/binance" + path)[0] in (400, 404), path
    assert site.ask("/binance" + GOOD[0], "POST", Origin=site.own)[0] == 405
    assert site.ask("/binance" + GOOD[0], Origin="https://example.com")[0] == 403
    assert len(binance.asked) == len(GOOD)


def test_a_lost_connection_is_an_error_and_not_an_empty_answer(binance: type[Fake]) -> None:
    b, ask = market.Binance(), [("symbol", "BTCUSDT")]
    binance.answers = [(200, {}, b"1"), http.client.RemoteDisconnected(), (200, {}, b"2")]
    assert b.ask("/fapi/v1/ticker/24hr", ask) == (200, b"1")
    # Binance closes a connection that was idle for a while. That is no error yet.
    assert b.ask("/fapi/v1/ticker/24hr", ask) == (200, b"2") and len(binance.made) == 2
    binance.answers = [OSError(), OSError()]
    status, body = b.ask("/fapi/v1/ticker/24hr", ask)
    assert status == 502 and "no connection to Binance" in json.loads(body)["msg"]
    # An answer that was cut in the middle is no answer. After sleep all old connections are dead:
    # one is tried, not all of them.
    binance.answers = [(200, {"missing": "3"}, b'{"a'), (200, {}, b"3")]
    b._idle.put(Fake(""))
    b._idle.put(Fake(""))
    assert b.ask("/fapi/v1/ticker/24hr", ask) == (200, b"3") and b._idle.qsize() == 1


def test_it_is_quiet_when_binance_asks_for_it(
    binance: type[Fake], monkeypatch: pytest.MonkeyPatch
) -> None:
    now = 100.0
    monkeypatch.setattr(market.time, "monotonic", lambda: now)
    b, ask = market.Binance(), [("symbol", "BTCUSDT")]
    binance.answers = [(429, {"Retry-After": "7"}, b"{}"), (418, {}, b"{}"), (200, {}, b"1")]
    assert b.ask("/fapi/v1/ticker/24hr", ask)[0] == 429
    now = 106.0
    assert b.ask("/fapi/v1/ticker/24hr", ask)[0] == 503 and len(binance.asked) == 1
    now = 107.0
    assert b.ask("/fapi/v1/ticker/24hr", ask)[0] == 418
    now = 166.0
    assert b.ask("/fapi/v1/ticker/24hr", ask)[0] == 503
    now = 167.0
    assert b.ask("/fapi/v1/ticker/24hr", ask) == (200, b"1")
    # Two answers that were under way at the same time: the longer pause counts.
    b._quiet_until = now + 120
    monkeypatch.setattr(market.Binance, "_get", lambda *_: (429, "1", b"{}"))
    monkeypatch.setattr(market.time, "monotonic", iter([now + 121, now]).__next__)
    assert b.ask("/fapi/v1/ticker/24hr", ask)[0] == 429 and b._quiet_until == now + 120


def test_the_page_and_the_server_know_the_same_coins() -> None:
    text = (APP / "static" / "feed.mjs").read_text("utf-8")
    coins = re.search(r"export const COINS = \{(.*?)\}", text)
    assert coins and tuple(re.findall(r"(\w+):", coins[1])) == market.COINS


def test_no_hour_of_the_holdout_can_be_asked_for() -> None:
    """The first day that the briefing may ask for is the first one after the held-back year."""
    assert market.FRESH == getattr(holdout, "HOLDOUT_END", market.FRESH)  # L.7 brings it
    assert market.FRESH == HOLDOUT_START.replace(year=HOLDOUT_START.year + 1)
    text = (APP / "static" / "briefing.mjs").read_text("utf-8")
    found = re.search(r"\bFRESH = Date\.UTC\((\d+), (\d+), (\d+)\)", text)
    assert found
    year, month, day = map(int, found.groups())  # January is 0 there
    assert datetime(year, month + 1, day, tzinfo=UTC) == market.FRESH


def test_the_badge_knows_which_coins_have_practice_days() -> None:
    text = (APP / "static" / "words.mjs").read_text("utf-8")
    off, said = re.search(r"export const OFF = \{(.*?)\};", text), "only be tried on BTC and SOL."
    pairs = universe()
    can = [c for c in market.COINS if any(p.listed < EXAM_START for p in pairs.get(f"{c}USDT", ()))]
    assert off and [c for c in market.COINS if c not in re.findall(r"(\w+): '", off[1])] == can
    assert can == ["BTC", "SOL"] and said in text
    assert "ETHUSDT" not in pairs and "WIFUSDT" in pairs  # what the two sentences say


@pytest.mark.skipif(not shutil.which("node") and "CI" not in os.environ, reason="needs node")
@pytest.mark.parametrize("name", ["feed", "words", "motion", "orders"])
def test_the_scripts_of_the_pages(name: str) -> None:
    """feed: full minutes, missing trades, a broken order book, a cut, silence, old news, scales.
    words: what can be saved, and what the pages say.
    motion: figures, bars and dots on their way.
    orders: the days of a run mixed again (P10.29)."""
    check = Path(__file__).with_name(f"{name}_check.mjs")
    ran = subprocess.run(
        ["node", str(check), str(APP / "static" / f"{name}.mjs")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr
