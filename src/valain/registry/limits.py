"""The most tries an idea may use (P10.7), and a ceiling for all tries on real data (P10.16). Only
the human sets them, in the app. The MCP server refuses a run that would go past one. They change no
count and no result. The backup copies them.

registry/limits.json: {"3": 500, "all": 8300}. What has no limit isn't in it.
"""

import json
from pathlib import Path

from valain.registry.ideas import Ideas
from valain.registry.trials import locked

MOST = 1_000_000
FILE = "limits.json"
ALL = "all"  # the ceiling: every try on real data, with an idea or without


def limits(registry: Path, name: str = FILE) -> dict[int | str, int]:
    """By number of the idea, and the ceiling under ALL. ValueError if the file is damaged: no limit
    must get lost silently."""
    path = registry / name
    try:
        found = json.loads(path.read_text("utf-8"))
        checked = {ALL if idea == ALL else int(idea): most for idea, most in found.items()}
        if not all(type(most) is int and 0 <= most <= MOST for most in checked.values()):
            raise ValueError("a limit is a whole number")
    except FileNotFoundError:
        return {}
    except (AttributeError, ValueError) as e:
        way = "The human can put its copy back from the backup, or delete it and set them again"
        raise ValueError(f"{path} is damaged ({e}). {way}") from e
    return checked


def limit(registry: Path, idea: int | str, most: int | None) -> None:
    """Set the limit of an idea, or the ceiling with ALL; None takes it away. ValueError if there is
    no such idea."""
    if idea != ALL and (
        type(idea) is not int or not 1 <= idea <= len(Ideas(registry / "ideas.jsonl").verify())
    ):
        raise ValueError(f"there is no idea {idea}")
    if most is not None and (type(most) is not int or not 0 <= most <= MOST):
        raise ValueError(f"the most tries must be a whole number from 0 to {MOST:,}")
    registry.mkdir(exist_ok=True)  # a ceiling needs no idea and no run
    with locked(registry / f"{FILE}.lock"):
        now = {**limits(registry), idea: most}
        ordered = sorted(now.items(), key=lambda item: (item[0] == ALL, item[0]))
        text = json.dumps({str(i): m for i, m in ordered if m is not None})
        new = registry / f"{FILE}.new"
        new.write_text(text + "\n", "utf-8", newline="\n")
        new.replace(registry / FILE)
