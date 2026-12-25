"""Which folder the human chose for the backup, and how the last one went (P10.4)."""

import json
import os
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from valain.registry.backup import back_up


class Backup:
    """Copies in a thread of its own, because a drive that is asleep or gone can take long."""

    def __init__(self, home: Path) -> None:
        self.home, self.registry = home, home / "registry"
        self._choice = self.registry / "backup.json"
        self._worker = ThreadPoolExecutor(1)  # one copy after the other
        self.begin()  # at each start of the app

    def begin(self) -> None:
        self._last: Future[dict[str, Any]] = self._worker.submit(self._copy)

    def state(self) -> dict[str, Any]:
        """How the last copy went. Waits for it if it is still running."""
        return self._last.result()

    def _copy(self) -> dict[str, Any]:
        folder, same = None, False
        logs: dict[str, tuple[int, str]] = {}
        problems: list[str] = []
        try:
            if folder := self._folder():
                logs, problems = back_up(self.registry, folder)
                same = folder.is_dir() and folder.stat().st_dev == self.home.stat().st_dev
        except Exception as e:  # whatever it is, the human must see that there is no good copy
            problems = [*problems, str(e) or type(e).__name__]
        return {
            "folder": str(folder or ""),
            "time": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
            "logs": [{"name": n, "entries": k, "head": h} for n, (k, h) in logs.items()],
            "problems": problems,
            "same_drive": same,
        }

    def _folder(self) -> Path | None:
        """The chosen folder. ValueError if the note about it is damaged."""
        if not self._choice.exists():
            return None
        try:
            return Path(json.loads(self._choice.read_text("utf-8"))["folder"])
        except (KeyError, TypeError, ValueError) as e:
            raise ValueError(f"{self._choice} is damaged. Choose the folder again") from e

    def choose(self, text: str) -> None:
        """ValueError if it can't be used. Nothing is copied yet."""
        folder = Path(text.strip().strip('"'))  # Windows copies a path with quotes
        if not folder.is_absolute():
            raise ValueError("write the whole path of the folder, from the drive on")
        if not folder.is_dir():
            raise ValueError(f"there is no folder {folder}. Make it first, or check the spelling")
        target = (folder / "registry").resolve()
        if self.home.resolve() in (target, *target.parents):
            raise ValueError("this is inside the project folder, so both would be lost together")
        self.registry.mkdir(exist_ok=True)
        new = self._choice.with_name("backup.json.part")
        new.write_text(json.dumps({"folder": str(folder)}), "utf-8")
        os.replace(new, self._choice)
