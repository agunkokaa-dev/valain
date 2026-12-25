"""Which folder the human chose for the backup, and how the last one went (P10.4)."""

import json
import os
import threading
from concurrent.futures import Future
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from valain.registry.backup import back_up
from valain.registry.trials import locked


class Backup:
    """Copies in a thread of its own, because a drive that is asleep or gone can take long.

    registry/backup.json holds the folder, and of each log the last good copy: when it was made,
    its entries and its last hash. So the page can tell them when the drive isn't there.
    """

    patience = 3.0  # seconds that state() waits for a copy that is still running

    def __init__(self, home: Path) -> None:
        self.home, self.registry = home, home / "registry"
        self._choice = self.registry / "backup.json"
        self._turn = threading.Lock()  # one copy after the other
        self.begin()  # at each start of the app

    def begin(self) -> None:
        last: Future[dict[str, Any]] = Future()

        def work() -> None:
            with self._turn:
                last.set_result(self._copy())

        self._last = last
        # daemon: a drive that hangs can't keep the app from closing. The old copy stays whole.
        threading.Thread(target=work, daemon=True).start()

    def state(self) -> dict[str, Any]:
        """How the last copy went. busy: it is still running, and this is what was known before."""
        try:
            return self._last.result(self.patience)
        except TimeoutError:
            return self._state(busy=True)

    def _copy(self) -> dict[str, Any]:
        problems: list[str] = []
        try:
            if not self._choice.exists():
                return self._state()
            # Two apps on one project: the slower one must not put an older log over a newer one
            with locked(self.registry / "backup.json.lock"):
                note = self._note()
                held, problems = back_up(self.registry, Path(note["folder"]))
                now = f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}"
                for name, (entries, head) in held.items():
                    note["logs"][name] = {"time": now, "entries": entries, "head": head}
                self._write(note)
        except Exception as e:  # whatever it is, the human must see that there is no good copy
            problems = [*problems, str(e) or type(e).__name__]
        return self._state(problems)

    def _state(self, problems: list[str] | None = None, busy: bool = False) -> dict[str, Any]:
        found = list(problems or [])
        note: dict[str, Any] = {"folder": "", "logs": {}}
        same = False
        try:
            if self._choice.exists():
                note = self._note()
                if not busy and Path(note["folder"]).is_dir():  # a drive that hangs isn't asked
                    same = os.stat(note["folder"]).st_dev == self.registry.stat().st_dev
        except (OSError, ValueError) as e:
            found += [] if str(e) in found else [str(e)]
        logs = [{"name": name, **log} for name, log in sorted(note["logs"].items())]
        return {
            "folder": note["folder"],
            "logs": logs,
            "problems": found,
            "same_drive": same,
            "busy": busy,
        }

    def _note(self) -> dict[str, Any]:
        """ValueError if it is damaged."""
        try:
            note = json.loads(self._choice.read_text("utf-8"))
            logs = {
                str(name): {
                    "time": str(log["time"]),
                    "entries": int(log["entries"]),
                    "head": str(log["head"]),
                }
                for name, log in note["logs"].items()
            }
            return {"folder": str(Path(note["folder"])), "logs": logs}
        except (AttributeError, KeyError, TypeError, ValueError) as e:
            raise ValueError(f"{self._choice} is damaged. Choose the folder again.") from e

    def _write(self, note: dict[str, Any]) -> None:
        new = self._choice.with_name("backup.json.part")
        new.write_text(json.dumps(note, indent=1), "utf-8")
        os.replace(new, self._choice)

    def choose(self, text: str) -> None:
        """ValueError if it can't be used. Nothing is copied yet."""
        folder = Path(text.strip().strip('"'))  # Windows copies a path with quotes
        str(folder).encode("utf-8")  # half a letter is a ValueError too
        if not folder.is_absolute():
            raise ValueError("write the whole path of the folder, from the drive on")
        if not folder.is_dir():
            raise ValueError(f"there is no folder {folder}. Make it first, or check the spelling")
        above = folder.resolve()
        if any(p.exists() and p.samefile(self.home) for p in (above, *above.parents)):
            raise ValueError("this is inside the project folder, so both would be lost together")
        self.registry.mkdir(exist_ok=True)
        if not self._turn.acquire(timeout=self.patience):
            raise ValueError("a copy is still running. If its drive hangs, start Valain again")
        try:
            self._choose(str(folder))
        finally:
            self._turn.release()

    def _choose(self, folder: str) -> None:
        with locked(self.registry / "backup.json.lock"):
            note: dict[str, Any] = {"folder": folder, "logs": {}}
            try:
                if (before := self._note())["folder"] == folder:
                    note = before
            except OSError, ValueError:
                pass  # none yet, or a damaged one: this one replaces it
            self._write(note)
