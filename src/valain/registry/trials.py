"""Trial registry (P3.3): an append-only, hash-chained log of every backtest (Rules I1, I2).

A run is two lines: "start" before it begins and "finish" after it. A start without a finish is
an aborted run, and still counts as a trial. Format: docs/spec/registry.md. It is frozen: a new
format needs a new SCHEME name (CLAUDE.md §9).
Run: python -m valain.registry.trials FILE [--head HASH]
"""

import argparse
import hashlib
import json
import os
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEME = "valain-registry-v1"
GENESIS = "0" * 64
KEYS = {"scheme", "seq", "time", "event", "body", "prev", "hash"}
START_KEYS = {"kind", "strategy", "config", "snapshot", "timerange"}


def _canonical(doc: Mapping[str, Any]) -> bytes:
    text = json.dumps(
        doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return text.encode("utf-8")


def _hash(entry: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical({k: v for k, v in entry.items() if k != "hash"})).hexdigest()


@contextmanager
def locked(path: Path, wait: bool = True) -> Iterator[None]:
    """One process at a time. The system releases the lock if the process dies.

    wait=False: raises OSError at once if somebody else has it.
    """
    with path.open("ab") as f:
        if sys.platform == "win32":
            import msvcrt

            f.seek(0)
            # LK_LOCK gives up with OSError after 10 s
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK if wait else msvcrt.LK_NBLCK, 1)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield


class Registry:
    def __init__(self, path: Path) -> None:
        self.path = path
        # What the last append checked: the file, its entries, the trials still running
        self._known: tuple[bytes, list[dict[str, Any]], set[int]] = (b"", [], set())

    def verify(self, head: str | None = None) -> list[dict[str, Any]]:
        """Every entry, or ValueError if any line was changed, removed, added or reordered.

        The chain can't show that lines were cut off the end or that everything was rebuilt. For
        that, pass a head hash that was written down elsewhere: it must still be in the chain.
        """
        _, entries, _ = self._check(b"", [], set())
        if head is not None and head not in {GENESIS, *(e["hash"] for e in entries)}:
            raise ValueError(f"{self.path}: {head} is gone, so entries were removed or rebuilt")
        return entries

    def _check(
        self, known: bytes, entries: list[dict[str, Any]], running: set[int]
    ) -> tuple[bytes, list[dict[str, Any]], set[int]]:
        """Check the lines after `known`, which was checked before and gave the other two."""
        raw = self.path.read_bytes() if self.path.exists() else b""
        if not raw.startswith(known):
            raise ValueError(f"{self.path}: entries were changed or removed since the last append")
        lines = raw[len(known) :].split(b"\n")
        if lines.pop() != b"":
            raise ValueError(f"{self.path}: the last line is incomplete")
        entries, running = [*entries], {*running}
        prev = entries[-1]["hash"] if entries else GENESIS
        for seq, line in enumerate(lines, len(entries)):
            where = f"{self.path}, line {seq + 1}"
            try:
                e = json.loads(line)
                intact = (
                    set(e) == KEYS
                    and e["scheme"] == SCHEME
                    and e["seq"] == seq
                    and e["prev"] == prev
                    and e["hash"] == _hash(e)
                    and _canonical(e) == line
                )
            except (ValueError, TypeError) as error:
                raise ValueError(f"{where}: not a registry entry") from error
            if not intact:
                raise ValueError(f"{where}: the chain is broken")
            if e["event"] == "start":
                running.add(seq)
            elif e["event"] == "finish" and e["body"]["trial"] in running:
                running.remove(e["body"]["trial"])
            else:
                raise ValueError(f"{where}: finishes a trial that is not running")
            prev = e["hash"]
            entries.append(e)
        return raw, entries, running

    def start(self, trial: Mapping[str, Any]) -> int:
        """Log a run before it begins. Returns its trial number, for finish()."""
        if missing := START_KEYS - set(trial):
            raise ValueError(f"trial has no {sorted(missing)}")
        return self._append("start", trial)

    def finish(self, trial: int, status: str, result: Mapping[str, Any]) -> None:
        """Log how a run ended: "ok" with its result, or "failed" with the error."""
        if status not in ("ok", "failed"):
            raise ValueError(f"unknown status {status!r}")
        self._append("finish", {"trial": trial, "status": status, "result": result})

    def _append(self, event: str, body: Mapping[str, Any]) -> int:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with locked(self.path.with_name(self.path.name + ".lock")):
            self._known = self._check(*self._known)
            _, entries, running = self._known
            if event == "finish" and body["trial"] not in running:
                raise ValueError(f"trial {body['trial']} is not running")
            entry = {
                "scheme": SCHEME,
                "seq": len(entries),
                "time": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
                "event": event,
                "body": body,
                "prev": entries[-1]["hash"] if entries else GENESIS,
            }
            line = _canonical({**entry, "hash": _hash(entry)})
            if _canonical(json.loads(line)) != line:  # e.g. numbers used as keys
                raise ValueError("body can't be stored exactly as JSON")
            with self.path.open("ab") as f:
                f.write(line + b"\n")
                f.flush()
                os.fsync(f.fileno())
        return len(entries)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check a trial registry.")
    ap.add_argument("file", type=Path)
    ap.add_argument("--head", help="a head hash noted earlier, to detect removed entries")
    args = ap.parse_args(argv)
    if not args.file.is_file():
        print(f"ERROR: no registry at {args.file}")
        return 1
    try:
        entries = Registry(args.file).verify(args.head)
    except ValueError as e:
        print(f"ERROR: {e}")
        return 1
    ends = [e["body"]["status"] for e in entries if e["event"] == "finish"]
    trials = len(entries) - len(ends)
    print(
        f"OK: {trials} trials ({ends.count('ok')} ok, {ends.count('failed')} failed, "
        f"{trials - len(ends)} running or aborted)"
    )
    print(f"head: {entries[-1]['hash'] if entries else GENESIS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
