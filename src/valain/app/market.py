"""Past market data for the live page (P10.2) and the briefing (P10.30), asked of Binance.

Only the questions and coins below, only reading, and never with a key (D-035, Rule S1). Nothing
is saved: live prices never become test data. If Binance moves its addresses, change them here, in
STREAM of server.py and in static/feed.mjs.
"""

import http.client
import queue
import re
import ssl
import time
import urllib.parse
from collections.abc import Sequence
from datetime import UTC, datetime

HOST = "fapi.binance.com"
COINS = ("BTC", "ETH", "SOL", "WIF")
PATHS = {  # what may be asked, and with which values
    "/fapi/v1/aggTrades": {"limit": "1000", "fromId": r"[0-9]{1,18}"},
    "/fapi/v1/depth": {"limit": "1000"},
    "/fapi/v1/klines": {"interval": "1m|5m", "limit": "300|1000"},
    "/fapi/v1/ticker/24hr": {},
}
FRESH = datetime(2027, 1, 1, tzinfo=UTC)  # D-036: the first day after the holdout
SINCE = {  # what reaches back for weeks: only as a whole, and only with a startTime from FRESH on
    "/fapi/v1/klines": {"interval": "1h", "limit": "1500"},
    "/fapi/v1/fundingRate": {"limit": "1000"},
}
LARGEST = 5_000_000  # bytes; the longest real answer, 1,500 candles, is far shorter
PAUSE = 60.0  # seconds of silence if Binance says "too many requests" without saying how long


class Binance:
    def __init__(self) -> None:
        self._idle: queue.LifoQueue[http.client.HTTPSConnection] = queue.LifoQueue()
        self._context = ssl.create_default_context()
        self._quiet_until = 0.0

    def ask(self, path: str, query: Sequence[tuple[str, str]]) -> tuple[int, bytes]:
        """The status and the JSON of the answer. ValueError: the page may not ask this."""
        given = dict(query)
        twice, start = len(given) < len(query), given.pop("startTime", None)
        allowed = PATHS.get(path) if start is None else SINCE.get(path)
        if allowed is None or twice:
            raise ValueError("this question isn't allowed")
        if given.pop("symbol", None) not in {f"{coin}USDT" for coin in COINS}:
            raise ValueError(f"only {', '.join(COINS)}")
        if not all(k in allowed and re.fullmatch(allowed[k], v) for k, v in given.items()):
            raise ValueError("this question isn't allowed")
        if start is not None:
            if len(given) < len(allowed):
                raise ValueError("this question isn't allowed")
            if not re.fullmatch("[0-9]{13}", start) or int(start) < FRESH.timestamp() * 1000:
                raise ValueError(f"no hour from before {FRESH:%Y-%m-%d}")
        if time.monotonic() < self._quiet_until:  # who goes on asking is locked out for longer
            return 503, b'{"msg":"Binance asked for a pause"}'
        try:
            status, wait, body = self._get(f"{path}?{urllib.parse.urlencode(query)}")
        except (OSError, http.client.HTTPException) as e:
            return 502, b'{"msg":"no connection to Binance: %s"}' % type(e).__name__.encode()
        if status in (418, 429):
            until = time.monotonic() + (float(wait) if wait.isdecimal() else PAUSE)
            self._quiet_until = max(self._quiet_until, until)
        if len(body) > LARGEST:
            return 502, b'{"msg":"the answer is too long"}'
        return status, body

    def _get(self, target: str) -> tuple[int, str, bytes]:
        """An open connection is used again: that makes an answer about three times as fast."""
        while True:
            try:
                connection, fresh = self._idle.get_nowait(), False
            except queue.Empty:
                connection, fresh = (
                    http.client.HTTPSConnection(HOST, timeout=10, context=self._context),
                    True,
                )
            try:
                connection.request("GET", target, headers={"User-Agent": "valain"})
                answer = connection.getresponse()
                body = answer.read(LARGEST + 1)
                if answer.length and len(body) <= LARGEST:  # cut in the middle; read() says nothing
                    raise http.client.IncompleteRead(body, answer.length)
            except OSError, http.client.HTTPException:
                connection.close()
                if fresh:
                    raise
                self._idle = queue.LifoQueue()  # closed in the meantime, and so are the others
                continue
            if answer.will_close or len(body) > LARGEST:
                connection.close()
            else:
                self._idle.put(connection)
            return answer.status, answer.headers.get("Retry-After", ""), body
