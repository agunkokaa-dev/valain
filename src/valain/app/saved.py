"""The saved result of one run, for the Backtest page (P10.18): its trades, and the candles of one.

Everything comes from files that the run left in reports/. Nothing of an exam is told (D-034). The
report of a verdict is only used if it says itself that it used practice days (D-041).
"""

import json
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from valain.jobs import files

SCORES = ("dsr", "pbo", "flagged")  # the first three checks of a report, in this order
PARTS = {"before_costs": "before", **{k: k for k in ("fees", "funding", "impact", "liquidation")}}
DATA = '<script type="application/json" id="data">'  # as practice.page() writes it


def practice(home: Path, name: str, kind: str) -> Path | None:
    """A file of reports/practice, or nothing. Exams have none there."""
    path = home / "reports" / "practice" / f"{name}.{kind}"
    return path if re.fullmatch(r"[\w-]{1,200}", name) and path.is_file() else None


def trades(home: Path, number: int) -> dict[str, Any]:
    """The trades of a run and the words about holding the coins. For a practice verdict also its
    scores with their limits, and what each trade paid. ValueError if there is nothing to show."""
    _, doc, report = _result(home, number)
    scores, done = None, doc["trades"]
    try:
        if report is not None:
            scores = [
                {**check, "score": report["scores"][k], "limit": report["limits"][k]}
                for k, check in zip(SCORES, report["checks"], strict=False)
            ]
            same = [(t["pair"], t["opened"]) for t in done]
            if same == [(t["pair"], t["opened"]) for t in report["trades"]]:
                paid = [{b: t[a] for a, b in PARTS.items()} for t in report["trades"]]
                done = [{**t, "costs": x} for t, x in zip(done, paid, strict=True)]
        words = (doc.get("honest") or {}).get("words", [])
    except (KeyError, TypeError, AttributeError) as e:
        why = f"{type(e).__name__}: {e}"
        raise ValueError(f"the saved result of run {number} can't be shown: {why}") from None
    return {"trades": done, "scores": scores, "words": words}


def candles(home: Path, number: int, trade: int) -> dict[str, Any]:
    """The candles from before a trade until after it, as in the saved page: when each opens (in
    minutes since 1970), open, high, low, close, and its length in minutes. ValueError if there are
    none."""
    name, doc, _ = _result(home, number)
    if not 0 <= trade < len(doc["trades"]):
        raise ValueError(f"run {number} has no trade {trade}")
    if (page := practice(home, name, "html")) is None:
        raise ValueError("the saved page with the candles is gone")
    try:
        drawn = _drawn(page, page.stat().st_mtime_ns)
        t = doc["trades"][trade]
        coin = next(c for c in drawn["coins"] if c["pair"] == t["pair"])
        opened, closed = (_minute(t[k]) for k in ("opened", "closed"))
        step, rough = drawn["step"], drawn["rough"]
        room = max(30 * step, (closed - opened) * 2 // 5)
        start, end = opened - room, closed + step + room
        fine = _unpacked(coin["fine"], step, start, end)
        larger = _unpacked(coin["rough"], rough, start, end) if rough else []
    except (KeyError, IndexError, TypeError, StopIteration, OSError, ValueError) as e:
        why = f"{type(e).__name__}: {e}"
        raise ValueError(f"the saved page with the candles can't be read: {why}") from None
    # The larger ones are only for the time without candles of the strategy's own size.
    known = {c[0] // rough for c in fine} if rough else set()
    both = sorted(fine + [c for c in larger if c[0] // rough not in known])
    scale = 10 ** coin["digits"]
    return {
        "digits": coin["digits"],
        "candles": [[at, *(p / scale for p in prices), size] for at, *prices, size in both],
    }


def _result(home: Path, number: int) -> tuple[str, dict[str, Any], dict[str, Any] | None]:
    """The name of the saved result, the result, and the report of a practice verdict if it is
    still there."""
    job = files.load(home, number, whole=False)
    if job.asked["exam"] is not None:
        raise ValueError("nothing of an exam is shown")
    name = job.end.get("saved")
    if not isinstance(name, str):
        raise ValueError(f"run {number} saved no trades")
    if (path := practice(home, name, "json")) is None:
        raise ValueError(f"the saved result of run {number} is gone")
    try:
        doc = json.loads(path.read_bytes())
        report = None
        if doc["kind"] != "backtest":
            report = _report(home, doc["report"])
            gone = {"practice": doc["answer"] == "PRACTICE", "exam": None}
            told = gone if report is None else report
            if told["practice"] is not True or told["exam"] is not None:
                raise ValueError("only the trades of a practice verdict are shown")
        if not isinstance(doc["trades"], list):
            raise ValueError("it has no list of trades")
    except (OSError, KeyError, TypeError, ValueError) as e:
        why = f"{type(e).__name__}: {e}" if not isinstance(e, ValueError) else e
        raise ValueError(f"the saved result of run {number} can't be shown: {why}") from None
    return name, doc, report


def _report(home: Path, link: str) -> dict[str, Any] | None:
    """The report that a saved verdict names. Nothing if it is gone."""
    named = re.fullmatch(r"\.\./verdicts/([\w-]{1,200})\.html", link)
    if named is None:
        raise ValueError("it names no report")
    path = home / "reports" / "verdicts" / f"{named[1]}.json"
    if not path.is_file():
        return None
    found = json.loads(path.read_bytes())
    if not isinstance(found, dict):
        raise ValueError("its report can't be read")
    return found


def _minute(time: str) -> int:
    return int(datetime.fromisoformat(time).timestamp()) // 60


@lru_cache(maxsize=1)  # a page has up to 10 MB, and a human goes from trade to trade
def _drawn(page: Path, _: int) -> dict[str, Any]:
    text = page.read_text("utf-8")
    begin = text.index(DATA) + len(DATA)
    found: dict[str, Any] = json.loads(text[begin : text.index("</script>", begin)])
    return found


def _unpacked(runs: list[dict[str, Any]], step: int, start: int, end: int) -> list[tuple[int, ...]]:
    """The candles that lie in these minutes, from the packed ones of practice._packed()."""
    found: list[tuple[int, ...]] = []
    for run in runs:
        c, close = run["c"], 0
        for i in range(len(c) // 4):
            at = run["t"] + i * step
            if at >= end:
                break
            open_ = close + c[4 * i]
            close = open_ + c[4 * i + 3]
            if at + step > start:
                high = max(open_, close) + c[4 * i + 1]
                found.append((at, open_, high, min(open_, close) - c[4 * i + 2], close, step))
    return found
