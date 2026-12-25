"""The most tries an idea may use (P10.7). Only the human sets it, in the app. The MCP server
refuses a run that would go past it. It changes no count and no result. The backup copies it.

registry/limits.json: {"3": 500}. An idea without a limit isn't in it.
"""

import json
from pathlib import Path

from valain.registry.ideas import Ideas
from valain.registry.trials import locked

MOST = 1_000_000
FILE = "limits.json"


def limits(registry: Path, name: str = FILE) -> dict[int, int]:
    """By number of the idea. ValueError if the file is damaged: no limit must get lost silently."""
    path = registry / name
    try:
        found = json.loads(path.read_text("utf-8"))
        checked = {int(idea): most for idea, most in found.items()}
        if not all(type(most) is int and 0 <= most <= MOST for most in checked.values()):
            raise ValueError("a limit is a whole number")
    except FileNotFoundError:
        return {}
    except (AttributeError, ValueError) as e:
        way = "The human can put its copy back from the backup, or delete it and set them again"
        raise ValueError(f"{path} is damaged ({e}). {way}") from e
    return checked


def limit(registry: Path, idea: int, most: int | None) -> None:
    """Set the limit of an idea; None takes it away. ValueError if there is no such idea."""
    if type(idea) is not int or not 1 <= idea <= len(Ideas(registry / "ideas.jsonl").verify()):
        raise ValueError(f"there is no idea {idea}")
    if most is not None and (type(most) is not int or not 0 <= most <= MOST):
        raise ValueError(f"the most tries must be a whole number from 0 to {MOST:,}")
    with locked(registry / f"{FILE}.lock"):
        now = {**limits(registry), idea: most}
        text = json.dumps({str(i): m for i, m in sorted(now.items()) if m is not None})
        new = registry / f"{FILE}.new"
        new.write_text(text + "\n", "utf-8", newline="\n")
        new.replace(registry / FILE)
