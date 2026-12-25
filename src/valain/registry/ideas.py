"""Saved ideas (P10.3): what the human saw, and why it should work, written down before any test.

Same chain as the trial registry, in a file of its own: registry/ideas.jsonl. Lines are only ever
added. Format: docs/spec/ideas.md.
Run: python -m valain.registry.ideas FILE [--head HASH]
"""

import argparse
import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from valain.registry.trials import GENESIS, Log

CANDLES = ("5s", "1m", "5m")
LONGEST = 2000  # letters of a reason


class Ideas(Log):
    scheme = "valain-ideas-v1"

    def _follow(self, entry: Mapping[str, Any], running: set[int]) -> str:
        if entry["event"] != "idea" or not isinstance(entry["body"], dict):
            return "not an idea"
        return _problem(entry["body"], entry["seq"] + 1)

    def add(self, coin: str, price: float, candle: str, reason: str) -> dict[str, Any]:
        """Save an idea with the time of now. ValueError if something in it can't be right."""
        idea = {"coin": coin, "price": price, "candle": candle, "reason": reason}
        return self._append("idea", lambda before: {"number": before + 1, **idea})


def _problem(idea: Mapping[str, Any], number: int) -> str:
    if set(idea) != {"number", "coin", "price", "candle", "reason"} or idea["number"] != number:
        return f"not idea number {number}"
    coin, price, reason = idea["coin"], idea["price"], idea["reason"]
    if not isinstance(coin, str) or not re.fullmatch("[A-Z0-9]{1,20}", coin):
        return f"{coin!r} is no coin"
    if type(price) is not float or not 0 < price < math.inf:
        return f"{price!r} is no price"
    if idea["candle"] not in CANDLES:
        return f"the candle length must be one of {', '.join(CANDLES)}"
    if not isinstance(reason, str) or reason != reason.strip() or not reason:
        return "an idea needs a reason, without spaces around it"
    if len(reason) > LONGEST:
        return f"the reason is longer than {LONGEST:,} letters"
    return ""


def count_tries(trials: Iterable[Mapping[str, Any]]) -> Counter[int | None]:
    """How many tries each idea has in a trial registry; None: those that name no idea."""
    return Counter(e["body"].get("idea") for e in trials if e["event"] == "start")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check the log of saved ideas.")
    ap.add_argument("file", type=Path)
    ap.add_argument("--head", help="a head hash noted earlier, to detect removed ideas")
    args = ap.parse_args(argv)
    if not args.file.is_file():
        print(f"ERROR: no ideas at {args.file}")
        return 1
    try:
        entries = Ideas(args.file).verify(args.head)
    except ValueError as e:
        print(f"ERROR: {e}")
        return 1
    print(f"OK: {len(entries)} ideas\nhead: {entries[-1]['hash'] if entries else GENESIS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
