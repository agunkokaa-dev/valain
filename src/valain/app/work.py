"""The page "Work on an idea" (P10.26): where its rules come from, what a run can take, and Run.

The page sends no rules. It names a place (an example, a draft of an agent, or an earlier run) and
the fingerprint of what it showed, so what runs is what was read. A run starts only through the
gate (D-043).
"""

import json
import math
from collections.abc import Mapping
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from valain.app import runs
from valain.data_guard.holdout import EXAM_START
from valain.data_guard.universe import universe
from valain.dsl.words import told
from valain.engine.base import Config
from valain.gate import drafts
from valain.gate.checks import Refused, lives, not_ready, parsed, snapshots, tunable
from valain.gate.gate import Gate
from valain.jobs import files
from valain.registry.ideas import overview
from valain.registry.limits import ALL, limits
from valain.validation.walk_forward import DAY

EXAMPLES = Path(__file__).resolve().parents[3] / "docs" / "examples"
LAST = (EXAM_START - DAY).date()  # of the practice days
MONEY = {"stake_amount": 1000, "wallet": 10000, "max_open_trades": 3}  # as the agent's tools
ASKED = {
    **{"place": str, "name": str, "fingerprint": str, "snapshot": str, "pairs": list},
    **{"first_day": str, "last_day": str, "newest": int, "drafts": int, "max_open_trades": int},
}


def state(home: Path) -> dict[str, Any]:
    """Everything the page can offer. ValueError if a log can't be read."""
    registry = home / "registry"
    known, most = overview(registry), limits(registry)
    keys = ("number", "coin", "reason", "tries", "made_up")
    ideas = [{k: i[k] for k in keys} | {"most": most.get(i["number"])} for i in known["ideas"]]
    return {
        "ideas": ideas,
        "tries": known["tries"],
        "most": most.get(ALL),
        "examples": sorted(p.stem for p in EXAMPLES.glob("*.dsl")),
        "jobs": runs.listed(home),
        "newest": max(files.numbers(home), default=0),
        "money": MONEY,
        **handed_in(home),
        **_data(home),
    }


def handed_in(home: Path) -> dict[str, Any]:
    """The drafts, newest first, without their rules. The page looks for new ones all the time."""
    keys = ("number", "time", "idea", "strategy")
    return {"drafts": [{k: getattr(d, k) for k in keys} for d in drafts.listed(home)]}


def _data(home: Path) -> dict[str, Any]:
    """The snapshots, newest first, each with the days on which its coins can be practised on. If
    there is none, or a list is missing, the page says why."""
    try:
        records = snapshots(home)
        waits = not_ready(home, universe()) if records else set()
        found = [_snapshot(home, name, record, waits) for name, record in records.items()]
    except (OSError, ValueError) as e:
        return {"snapshots": [], "no_data": f"{e}"}
    none = "there is no data yet. Run make data once, or make demo for made-up prices"
    return {"snapshots": found, "no_data": "" if found else none}


def _snapshot(home: Path, name: str, record: Mapping[str, Any], waits: set[str]) -> dict[str, Any]:
    made_up, coins = bool(record.get("made_up")), []
    for pair in sorted(record["pairs"]):
        first, last = _lived(home / "data" / "snapshots" / name, pair)
        last = last if made_up else min(last, LAST)
        why = "no practice days" if first > last else "not in the market list" * (pair in waits)
        coins.append({"pair": pair, "first": f"{first}", "last": f"{last}", "why": why})
    return {"name": name, "made_up": made_up, "coins": coins}


@lru_cache(maxsize=256)  # a snapshot never changes (Rule D3)
def _lived(snapshot: Path, pair: str) -> tuple[date, date]:
    return lives(Config(snapshot, (pair,), "1h", 1, 1, 1), pair)


def rules(home: Path, place: str, name: str) -> dict[str, Any]:
    """The rules at this place, with their fingerprint. ValueError if there are none to show."""
    source, idea, settings, draft = _source(home, place, name)
    found = {"place": place, "name": name, "source": source, "idea": idea, "settings": settings}
    if draft:
        found |= {"time": draft.time, "note": draft.note}
    try:
        strategy = parsed(source)
    except Refused as e:  # shown with its mistake, and Run stays off
        return {**found, "error": str(e)}
    (parts, terms), added = told(strategy), frozenset(draft.added if draft else ())
    return {
        **found,
        "parts": [
            {
                **{"label": p.label, "how": p.how, "there": p.there},
                "lines": [
                    {"text": x.text, "added": p.key in added or bool(x.names & added)}
                    for x in p.lines
                ],
            }
            for p in parts
        ],
        "terms": terms,
        "strategy": strategy.name,
        "fingerprint": strategy.hash(),
        "timeframe": strategy.timeframe,
        "tunable": {k: list(tree[1:]) for k, tree in tunable(strategy).items()},
    }


def _source(
    home: Path, place: str, name: str
) -> tuple[str, int | None, dict[str, Any] | None, drafts.Draft | None]:
    """The text, the idea it belongs to, what an earlier run took, and the draft if it is one."""
    if place == "example" and name in {p.stem for p in EXAMPLES.glob("*.dsl")}:
        return (EXAMPLES / f"{name}.dsl").read_text("utf-8"), None, None, None
    number = name.isascii() and name.isdigit()
    if place == "draft" and number:
        draft = drafts.load(home, int(name))
        return draft.source, draft.idea, None, draft
    if place == "run" and number:
        asked = files.load(home, int(name), whole=False).asked
        if asked["exam"] is not None:
            raise ValueError("nothing of an exam is shown")
        keys = ("snapshot", "pairs", "days", *MONEY)
        return asked["source"], asked["idea"], {k: asked.get(k) for k in keys}, None
    raise ValueError(f"there are no rules at {place} {name}")


def run(gate: Gate, sent: bytes) -> tuple[int, dict[str, Any]]:
    """Start one backtest on practice days. The status and the answer for the page: the number of
    the job, or why there is none."""
    try:
        given = _checked(json.loads(sent))
        shown = rules(gate.home, given["place"], given["name"])
        idea = shown["idea"]
        if idea is not None and given["idea"] not in (None, idea):
            raise ValueError(f"these rules belong to idea {idea}")
    except (OSError, ValueError, RecursionError) as e:
        return 400, {"error": f"Not started: {e}"}
    if newer := _newer(gate.home, shown, given):
        why = "Your agent has handed in new rules since you opened these. Nothing was started."
        return 409, {"error": why, "kind": "changed", "rules": newer}
    if shown.get("fingerprint") != given["fingerprint"]:
        why = "These are not the rules that you read: they have changed since. Nothing was started."
        return 409, {"error": why, "kind": "changed", "rules": shown}
    days, money = (given["first_day"], given["last_day"]), (given["stake_amount"], given["wallet"])
    try:
        started = gate.backtest(
            *(shown["source"], given["snapshot"], given["pairs"], *days, *money),
            most=given["max_open_trades"],
            idea=given["idea"] if idea is None else idea,
            seen=given["fingerprint"],
            newest=given["newest"],
        )
    except Refused as e:
        return 409, {"error": _why(e), "kind": e.kind, **e.facts}
    except (OSError, ValueError) as e:
        return 500, {"error": f"It isn't clear if a run has started ({e}). Look at Backtest first."}
    return 200 if started.again else 201, {"job": started.number, "again": started.again}


def _newer(home: Path, shown: Mapping[str, Any], given: Mapping[str, Any]) -> dict[str, Any] | None:
    """The rules that an agent has handed in for the same idea since the page showed these. drafts:
    the last draft that the page knew of then, so older rules can still run if they are opened on
    purpose. Without an idea, only a draft of the same name takes the place of another draft."""
    draft_, idea = given["place"] == "draft", shown["idea"]
    idea = idea if draft_ or idea is not None else given["idea"]
    for draft in drafts.listed(home):
        same = idea is not None or (draft_ and draft.strategy == shown.get("strategy"))
        if draft.number > given["drafts"] and draft.idea == idea and same:
            return rules(home, "draft", str(draft.number))
    return None


def _checked(given: Any) -> dict[str, Any]:
    if not isinstance(given, dict) or set(given) != {*ASKED, "idea", "stake_amount", "wallet"}:
        raise ValueError("a run needs rules, a snapshot, coins, days and money")
    if wrong := [k for k, kind in ASKED.items() if type(given[k]) is not kind]:
        raise ValueError(f"{', '.join(wrong)} can't be read")
    if not all(isinstance(pair, str) for pair in given["pairs"]):
        raise ValueError("coins are texts")
    if given["idea"] is not None and type(given["idea"]) is not int:
        raise ValueError("an idea is a number")
    for k in ("stake_amount", "wallet"):
        if type(given[k]) not in (int, float) or not math.isfinite(given[k]):
            raise ValueError("money is a number")
    return given


def _why(e: Refused) -> str:
    """The same refusal as the agent gets, in words for the human."""
    f = e.facts
    if e.kind == "busy":
        return "Another run is going, and only one goes at a time. Nothing was started."
    if e.kind == "limit":
        whose = "All runs together have" if f["idea"] is None else f"Idea {f['idea']} has"
        used = f"{whose} used {f['used']:,} tries, and you allow {f['most']:,}"
        return f"{used}. Nothing was started."
    if e.kind == "engine":
        return f"{f['todo']}, then press Run again. Nothing was started, and no try was used."
    if e.kind == "failed":
        return f"Job {f['job']} could not be started: {e.__cause__}."
    return f"Not started: {e}."
