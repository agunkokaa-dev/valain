import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pytest

from valain.registry.trials import GENESIS, Registry, main

TRIAL = {
    "kind": "backtest",
    "strategy": {"name": "Söme", "sha256": "ab"},
    "config": {"pairs": ["XYZUSDT"], "stake_amount": 100.0},
    "snapshot": "cd",
    "timerange": ["2025-12-01T00:00:00Z", "2025-12-03T00:00:00Z"],
}


@pytest.fixture
def log(tmp_path: Path) -> Registry:
    """Three trials: one ok, one failed, one aborted."""
    r = Registry(tmp_path / "dev" / "trials.jsonl")
    r.finish(r.start(TRIAL), "ok", {"metrics": {"profit": -1.5e-07}})
    r.finish(r.start(TRIAL), "failed", {"error": "boom"})
    r.start(TRIAL)
    return r


def test_runs_are_logged_and_counted(log: Registry, capsys: pytest.CaptureFixture[str]) -> None:
    entries = log.verify()
    assert [(e["seq"], e["event"]) for e in entries] == [
        (0, "start"), (1, "finish"), (2, "start"), (3, "finish"), (4, "start"),
    ]  # fmt: skip
    assert entries[0]["body"] == TRIAL and entries[0]["prev"] == GENESIS
    assert main([str(log.path), "--head", entries[1]["hash"]]) == 0
    out = capsys.readouterr().out
    assert "3 trials (1 ok, 1 failed, 1 running or aborted)" in out and entries[4]["hash"] in out


def test_hash_follows_the_written_rule(log: Registry) -> None:
    """Recomputed as docs/spec/registry.md describes it, without the module's own code."""
    line = log.path.read_text("utf-8").splitlines()[1]
    entry = json.loads(line)
    stored = entry.pop("hash")
    text = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert hashlib.sha256(text.encode("utf-8")).hexdigest() == stored


def test_editing_any_line_breaks_the_chain(log: Registry, monkeypatch: pytest.MonkeyPatch) -> None:
    raw = log.path.read_bytes()
    content = raw
    monkeypatch.setattr(Path, "read_bytes", lambda _: content)  # thousands of writes are slow
    assert len(log.verify()) == 5
    for i in range(len(raw)):  # every single byte, newlines included
        content = raw[:i] + bytes([raw[i] ^ 1]) + raw[i + 1 :]
        with pytest.raises(ValueError):
            log.verify()
    lines = raw.splitlines(keepends=True)
    for bad in [
        lines[1:],  # first removed
        lines[:2] + lines[3:],  # one removed
        [lines[0], lines[2], lines[1], *lines[3:]],  # reordered
        [*lines, lines[-1]],  # duplicated
        [lines[0].replace(b":", b": ", 1), *lines[1:]],  # only the spacing changed
    ]:
        content = b"".join(bad)
        with pytest.raises(ValueError):
            log.verify()


def test_an_edited_line_with_a_new_hash_still_breaks_the_next_one(log: Registry) -> None:
    lines = log.path.read_text("utf-8").splitlines()
    entry = json.loads(lines[1])
    entry["body"]["result"]["metrics"]["profit"] = 99.0
    del entry["hash"]
    text = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    entry["hash"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    lines[1] = json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    log.path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="line 3: the chain is broken"):
        log.verify()


def test_a_cut_off_end_needs_the_noted_head(log: Registry) -> None:
    head = log.verify()[-1]["hash"]
    log.path.write_bytes(b"".join(log.path.read_bytes().splitlines(keepends=True)[:-1]))
    assert len(log.verify()) == 4  # the chain alone can't see it
    with pytest.raises(ValueError, match="is gone"):
        log.verify(head)
    assert main([str(log.path), "--head", head]) == 1


def test_a_damaged_log_is_never_extended_or_repaired(log: Registry) -> None:
    raw = log.path.read_bytes()[:-10]  # a write cut short, e.g. by a power failure
    log.path.write_bytes(raw)
    with pytest.raises(ValueError, match="incomplete"):
        Registry(log.path).start(TRIAL)
    assert log.path.read_bytes() == raw


def test_changes_between_two_appends_are_noticed(log: Registry) -> None:
    """A long hyperopt checks only the new lines, but still sees that an old one changed."""
    lines = log.path.read_bytes().splitlines(keepends=True)
    for bad in (lines[:-3], [lines[0].replace(b"XYZ", b"ABC"), *lines[1:]]):
        log.path.write_bytes(b"".join(bad))
        with pytest.raises(ValueError, match="changed or removed"):
            log.start(TRIAL)
    log.path.write_bytes(b"".join(lines))
    Registry(log.path).start(TRIAL)  # someone else may add lines
    assert log.start(TRIAL) == 6 and len(log.verify()) == 7


def test_bad_entries_are_refused(log: Registry) -> None:
    raw = log.path.read_bytes()
    with pytest.raises(ValueError, match="snapshot"):
        log.start({k: v for k, v in TRIAL.items() if k != "snapshot"})
    for trial in (0, 1, 99):  # finished already, not a start, unknown
        with pytest.raises(ValueError, match="not running"):
            log.finish(trial, "ok", {})
    with pytest.raises(ValueError, match="unknown status"):
        log.finish(4, "great", {})
    for result in ({"x": float("nan")}, {2: "b", 10: "a"}):
        with pytest.raises(ValueError):
            log.finish(4, "ok", result)  # type: ignore[arg-type]
    assert log.path.read_bytes() == raw


def _run(path: Path) -> None:
    for _ in range(5):
        r = Registry(path)
        r.finish(r.start(TRIAL), "ok", {})


def test_parallel_runs_do_not_break_the_chain(tmp_path: Path) -> None:
    path = tmp_path / "trials.jsonl"
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(_run, [path] * 3))
    assert len(Registry(path).verify()) == 30
