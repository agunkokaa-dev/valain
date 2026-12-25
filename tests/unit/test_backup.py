"""P10.4: a copy of the record can be put back, and a good one is never replaced by a worse one."""

import shutil
from pathlib import Path

import pytest

from valain.registry import backup
from valain.registry.backup import back_up
from valain.registry.ideas import Ideas
from valain.registry.trials import Registry

TRIAL = {"kind": "backtest", "strategy": {}, "config": {}, "snapshot": "", "timerange": []}


@pytest.fixture
def registry(tmp_path: Path) -> Path:
    registry = tmp_path / "home" / "registry"
    for log in ("main/trials", "main/bias", "dev/trials"):
        trials = Registry(registry / f"{log}.jsonl")
        trials.finish(trials.start(TRIAL), "ok", {"log": log})
    Ideas(registry / "ideas.jsonl").add("SOL", 123.0, "5s", "why")
    (registry / "backup.json").write_text("{}")
    return registry


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "stick").mkdir()
    return tmp_path / "stick"


def files(top: Path) -> dict[str, bytes]:
    return {p.relative_to(top).as_posix(): p.read_bytes() for p in top.rglob("*") if p.is_file()}


def test_a_restored_copy_has_the_same_last_hash(registry: Path, folder: Path) -> None:
    trials = Registry(registry / "main" / "trials.jsonl")
    for _ in range(3):
        held, problems = back_up(registry, folder)
        assert not problems
        logs = {k: v for k, v in files(registry).items() if k.endswith(".jsonl")}
        assert files(folder / "registry") == logs and len(logs) == 4  # nothing else, no leftovers
        trials.start(TRIAL)  # still running at the next copy
    head = trials.verify()[-1]["hash"]
    back_up(registry, folder)
    shutil.rmtree(registry)
    shutil.copytree(folder / "registry", registry)
    entries = Registry(registry / "main" / "trials.jsonl").verify(head)
    assert entries[-1]["hash"] == head and len(entries) == 5
    Registry(registry / "main" / "trials.jsonl").start(TRIAL)  # and it goes on
    held, problems = back_up(registry, folder)
    assert not problems and held["main/trials.jsonl"][0] == 6


def test_a_copy_is_never_replaced_by_a_worse_log(registry: Path, folder: Path) -> None:
    back_up(registry, folder)
    good = files(folder)
    log = registry / "main" / "trials.jsonl"
    whole = log.read_bytes()
    first = whole.splitlines(keepends=True)[0]

    def new_one() -> None:
        log.unlink()
        Registry(log).start(TRIAL | {"kind": "other"})
        Registry(log).start(TRIAL)
        Registry(log).start(TRIAL)

    for damage, why in (
        (lambda: log.write_bytes(first), "(1 lines) is shorter than its copy"),
        (log.unlink, "(0 lines) is shorter than its copy"),
        (new_one, "(3 lines) differs from its copy"),
        (lambda: log.write_bytes(whole.replace(b"ok", b"no")), "(2 lines) differs from its copy"),
        (
            lambda: log.write_bytes(whole + b"{}\n"),
            "line 3: the chain is broken. It was not copied",
        ),
        (lambda: log.write_bytes(whole[:-1]), "is shorter than its copy"),
        (lambda: log.write_bytes(whole + first[:50]), "the last line is incomplete"),
    ):
        damage()
        Ideas(registry / "ideas.jsonl").add("SOL", 123.0, "5s", "one more")
        held, problems = back_up(registry, folder)
        assert len(problems) == 1 and why in problems[0] and str(log) in problems[0], problems
        now = files(folder)
        assert now.pop("registry/ideas.jsonl") != good["registry/ideas.jsonl"]  # the others go on
        assert now == {k: v for k, v in good.items() if k != "registry/ideas.jsonl"}
        assert "main/trials.jsonl" not in held and len(held) == 3
        log.write_bytes(whole)
    assert back_up(registry, folder)[1] == []


def test_a_write_that_fails_leaves_the_old_copy(
    registry: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    back_up(registry, folder)
    good = files(folder)
    Registry(registry / "main" / "trials.jsonl").start(TRIAL)

    def full(_: int) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr(backup.os, "fsync", full)
    assert back_up(registry, folder)[1] == ["the disk is full"] * 4
    assert files(folder) == good


def test_a_missing_folder_is_told_and_not_made(registry: Path, tmp_path: Path) -> None:
    held, problems = back_up(registry, tmp_path / "gone")
    assert not held and "there is no folder" in problems[0] and not (tmp_path / "gone").exists()
