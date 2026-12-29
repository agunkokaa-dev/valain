"""Rules that an agent hands in for the human to read (P10.27). A draft starts nothing.

Each is a file of its own in build/drafts/, written once and never changed. The human sees it in
plain words in the app, and only their press on Run starts it. Format: README.md in this folder.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from valain.dsl.parser import Strategy
from valain.gate.checks import Refused, parsed
from valain.registry.ideas import Ideas
from valain.registry.trials import locked

FORMAT = "valain-draft-v1"
PARTS = (
    *("timeframe", "long", "short", "exit long", "exit short"),
    *("stoploss", "take_profit", "max_hold", "leverage"),
)
MAX_SOURCE, MAX_NOTE = 20_000, 1000  # letters


@dataclass(frozen=True)
class Draft:
    number: int
    time: str
    idea: int | None
    strategy: str
    source: str
    added: tuple[str, ...]  # what the agent says that the idea doesn't have: parts, or `let` names
    note: str  # its own words to the human


def _path(home: Path, number: int) -> Path:
    return home / "build" / "drafts" / f"{number:06}.json"


def numbers(home: Path) -> list[int]:
    return sorted(int(p.stem) for p in _path(home, 0).parent.glob("*.json") if p.stem.isdigit())


def hand_in(
    home: Path, source: str, idea: int | None, added: Sequence[str] = (), note: str = ""
) -> Draft:
    """Write it down for the human, or Refused. The very same again gives the same draft."""
    if len(source) > MAX_SOURCE or len(note) > MAX_NOTE:
        raise Refused(
            f"a draft has at most {MAX_SOURCE:,} letters, and its note {MAX_NOTE:,}", "rules"
        )
    strategy = parsed(source)
    _known(strategy, added)
    if idea is not None:
        try:
            saved = len(Ideas(home / "registry" / "ideas.jsonl").verify())
        except ValueError as e:
            raise Refused(f"the saved ideas can't be read: {e}", "record") from e
        if not 1 <= idea <= saved:
            raise Refused(f"there is no idea {idea}; list_ideas shows what there is")
    try:
        note.encode("utf-8")
    except UnicodeEncodeError as e:
        raise Refused(f"the note can't be saved: {e}") from e
    folder = _path(home, 0).parent
    folder.mkdir(parents=True, exist_ok=True)
    with locked(folder / "lock"):  # two agents may hand in at the same moment
        there = numbers(home)
        content = (idea, strategy.name, source, tuple(dict.fromkeys(added)), note.strip())
        if there and (last := _last(home, there[-1])) and _content(last) == content:
            return last
        now = f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}"
        draft = Draft(max(there, default=0) + 1, now, *content)
        text = json.dumps({"format": FORMAT, **asdict(draft)}, indent=1) + "\n"
        with _path(home, draft.number).open("x", encoding="utf-8", newline="\n") as f:
            f.write(text)
    return draft


def _content(draft: Draft) -> tuple[Any, ...]:
    return draft.idea, draft.strategy, draft.source, draft.added, draft.note


def _last(home: Path, number: int) -> Draft | None:
    try:
        return load(home, number)
    except ValueError:
        return None


def _known(strategy: Strategy, added: Sequence[str]) -> None:
    there = {"timeframe", "stoploss", *strategy.rules, *(name for name, _ in strategy.lets)}
    there |= {"take_profit"} if strategy.take_profit else set()
    there |= {"max_hold"} if strategy.max_hold else set()
    there |= {"leverage"} if strategy.leverage > 1 else set()
    if odd := sorted(set(added) - there):
        raise Refused(
            f"added names {odd}, which these rules don't have. It can name {sorted(there)}", "rules"
        )


def load(home: Path, number: int) -> Draft:
    """ValueError if there is no such draft, or its file can't be read."""
    try:
        found = json.loads(_path(home, number).read_bytes().decode("utf-8"))
        if found.pop("format") != FORMAT:
            raise ValueError(f"its format is not {FORMAT}")
        draft = Draft(**{**found, "added": tuple(found["added"])})
        texts = (draft.time, draft.strategy, draft.source, draft.note, *draft.added)
        if (
            draft.number != number
            or not all(isinstance(t, str) for t in texts)
            or type(draft.idea) not in (int, type(None))
        ):
            raise ValueError("a line is not as it should be")
    except FileNotFoundError:
        raise ValueError(f"there is no draft {number}") from None
    except (OSError, KeyError, TypeError, AttributeError, ValueError) as e:
        raise ValueError(f"draft {number} can't be read: {type(e).__name__}: {e}") from None
    return draft


def listed(home: Path, most: int = 100) -> list[Draft]:
    """The newest ones, newest first. One that can't be read is left out."""
    found = (_last(home, n) for n in reversed(numbers(home)[-most:]))
    return [draft for draft in found if draft]
