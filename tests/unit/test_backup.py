"""P10.4: a copy of the record can be put back, and a good one is never replaced by a worse one."""

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from valain.registry import backup
from valain.registry.backup import COPY, back_up
from valain.registry.ideas import Ideas
from valain.registry.limits import limit, limits
from valain.registry.trials import Registry, locked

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
        assert files(folder / COPY) == logs and len(logs) == 4  # nothing else, no leftovers
        trials.start(TRIAL)  # still running at the next copy
    head = trials.verify()[-1]["hash"]
    back_up(registry, folder)
    shutil.rmtree(registry)
    shutil.copytree(folder / COPY, registry)
    entries = Registry(registry / "main" / "trials.jsonl").verify(head)
    assert entries[-1]["hash"] == head and len(entries) == 5
    Registry(registry / "main" / "trials.jsonl").start(TRIAL)  # and it goes on
    held, problems = back_up(registry, folder)
    assert not problems and held["main/trials.jsonl"][0] == 6


def test_a_copy_is_never_replaced_by_a_worse_log(registry: Path, folder: Path) -> None:
    back_up(registry, folder)
    good, ideas = files(folder), "valain-backup/registry/ideas.jsonl"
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
        (lambda: log.write_bytes(whole.replace(b"ok", b"no")), "Its copy is fine, so put it back."),
        (
            lambda: log.write_bytes(whole + b"{}\n"),
            "line 3: the chain is broken. It was not copied.",
        ),
        (lambda: log.write_bytes(whole[:-1]), "is shorter than its copy"),
        (lambda: log.write_bytes(whole + first[:50]), "the last line is incomplete"),
    ):
        damage()
        Ideas(registry / "ideas.jsonl").add("SOL", 123.0, "5s", "one more")
        held, problems = back_up(registry, folder)
        assert len(problems) == 1 and why in problems[0] and str(log) in problems[0], problems
        now = files(folder)
        assert now.pop(ideas) != good[ideas]  # the others go on
        assert now == {k: v for k, v in good.items() if k != ideas}
        assert "main/trials.jsonl" not in held and len(held) == 3
        log.write_bytes(whole)
    assert back_up(registry, folder)[1] == []


def test_the_limits_come_back_with_the_record(registry: Path, folder: Path) -> None:
    """P10.10. They may change at any time, also to less, so the copy is the last whole file."""
    log, here, copy = (registry / "ideas.jsonl", registry / "limits.json", folder / COPY)
    Ideas(log).add("BTC", 1.0, "1m", "two")
    for most in ({1: 500, 2: 70}, {1: 5}, {}, {1: 500}):
        for idea in (1, 2):
            limit(registry, idea, most.get(idea))
        held, problems = back_up(registry, folder)
        assert not problems and held["limits.json"] == (len(most), "")
        assert limits(copy) == most
    shutil.rmtree(registry)
    shutil.copytree(copy, registry)
    assert limits(registry) == {1: 500} and back_up(registry, folder)[1] == []

    good, ideas = here.read_bytes(), log.read_bytes()
    for damaged in (
        b"",
        b"{",
        good[:-3],
        b"\xff",
        b"[]",
        b'{"1": "500"}',
        b'{"1": -5}',
        b"\0" * 11,
    ):
        here.write_bytes(damaged)
        held, (problem,) = back_up(registry, folder)
        assert "limits.json is damaged" in problem and problem.endswith("It was not copied.")
        assert ".part" not in problem and "limits.json" not in held and len(held) == 4
        assert files(copy)["limits.json"] == good and not list(copy.glob("*.part"))
    here.unlink()
    (problem,) = back_up(registry, folder)[1]
    assert f"{here} is gone. Put its copy" in problem and files(copy)["limits.json"] == good
    # Those of another project, or of a record that starts again, belong to other ideas.
    log.unlink()
    Ideas(log).add("ETH", 1.0, "1m", "another first idea")
    limit(registry, 1, 9)
    problems = back_up(registry, folder)[1]
    assert len(problems) == 2 and "because ideas.jsonl was not" in problems[1]
    assert files(copy)["limits.json"] == good
    # A damaged copy never stays if the file here is whole.
    log.write_bytes(ideas)
    (copy / "limits.json").write_bytes(b"{")
    assert back_up(registry, folder)[1] == [] and limits(copy) == {1: 9}


def test_a_write_that_fails_leaves_the_old_copy(
    registry: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    back_up(registry, folder)
    good = files(folder)
    Registry(registry / "main" / "trials.jsonl").start(TRIAL)

    def full(_: int) -> None:
        raise OSError("the disk is full")

    monkeypatch.setattr(backup.os, "fsync", full)
    (problem,) = back_up(registry, folder)[1]
    assert "trials.jsonl could not be written: the disk is full" in problem
    assert files(folder) == good


def test_a_copy_that_is_open_elsewhere_stays_whole(
    registry: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    back_up(registry, folder)
    good = files(folder)
    log = Registry(registry / "main" / "trials.jsonl")
    log.start(TRIAL)
    real, tries = backup.os.replace, []

    def held(new: Path, target: Path) -> None:
        tries.append(target)
        if len(tries) <= busy:
            raise PermissionError(13, "Access is denied")
        real(new, target)

    monkeypatch.setattr(backup.os, "replace", held)
    monkeypatch.setattr(backup.time, "sleep", lambda _: None)
    busy = 99
    (problem,) = back_up(registry, folder)[1]
    assert "trials.jsonl could not be written: Access is denied. It is tried again" in problem
    assert files(folder) == good
    tries.clear()
    busy = 2  # a cloud program has it for a moment only
    assert back_up(registry, folder)[1] == [] and files(folder) != good


def test_what_was_written_is_read_again(
    registry: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stick that loses the end of a file: what is left is a good chain, but not the whole log."""
    part = folder / COPY / "main" / "trials.jsonl.part"

    def lose(_: int) -> None:
        if part.exists():
            part.write_bytes(part.read_bytes().splitlines(keepends=True)[0])

    monkeypatch.setattr(backup.os, "fsync", lose)
    (problem,) = back_up(registry, folder)[1]
    assert "could not be written correctly" in problem
    assert not (folder / COPY / "main" / "trials.jsonl").exists() and not part.exists()


def test_a_log_is_read_under_its_lock(
    registry: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An agent's run may append at this moment."""
    limit(registry, 1, 5)
    real, seen = backup.locked, []

    def locked(path: Path) -> object:
        seen.append(path.relative_to(registry).as_posix())
        return real(path)

    monkeypatch.setattr(backup, "locked", locked)
    back_up(registry, folder)
    logs = (
        "dev/trials.jsonl",
        "ideas.jsonl",
        "limits.json",
        "main/bias.jsonl",
        "main/trials.jsonl",
    )
    assert seen == [f"{log}.lock" for log in logs]


@pytest.mark.parametrize(
    ("change", "advice"),
    [
        (lambda log: None, True),
        (lambda log: Registry(log).start(TRIAL), True),
        (Path.unlink, False),  # then the damaged copy may be all that is left
        (lambda log: log.write_bytes(log.read_bytes().replace(b"ok", b"no")), False),
    ],
)
def test_a_damaged_copy_is_told(
    registry: Path, folder: Path, change: Callable[[Path], object], advice: bool
) -> None:
    back_up(registry, folder)
    copy = folder / COPY / "main" / "trials.jsonl"
    copy.write_bytes(damaged := copy.read_bytes().replace(b"main", b"mein"))
    change(registry / "main" / "trials.jsonl")
    (problem,) = back_up(registry, folder)[1]
    assert "The copy is damaged: " in problem and "line 2" in problem
    assert ("Your log is fine. Give the copy another name" in problem) == advice
    assert copy.read_bytes() == damaged
    if advice:
        copy.rename(copy.with_name("damaged"))
        assert back_up(registry, folder)[1] == []


def test_nothing_is_written_if_nothing_changed(
    registry: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = back_up(registry, folder)
    monkeypatch.setattr(backup.os, "replace", lambda *_: pytest.fail("written again"))
    monkeypatch.setattr(backup.os, "fsync", lambda *_: pytest.fail("written again"))
    assert back_up(registry, folder) == held


def test_files_of_a_cloud_program_do_no_harm(registry: Path, folder: Path) -> None:
    held = back_up(registry, folder)
    stray = folder / COPY / "main" / "trials-MYPC.jsonl"
    stray.write_text("{}\n")
    assert back_up(registry, folder) == held and stray.exists()


def test_a_busy_log_is_told(registry: Path, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def busy(_: Path) -> None:
        raise OSError(36, "Resource deadlock avoided")

    monkeypatch.setattr(backup, "locked", busy)
    held, problems = back_up(registry, folder)
    assert not held and len(problems) == 4 and "a run may be writing to it" in problems[0]


def test_choosing_a_folder_does_not_wait_for_ever(registry: Path, folder: Path) -> None:
    """The runner's copy may hang for 10 minutes on a drive that is gone."""
    here = backup.Backup(registry.parent)
    here.patience = 0.3
    with locked(registry / "backup.json.lock"), pytest.raises(ValueError, match="still running"):
        here.choose(str(folder))
    here.patience = 30
    here.choose(str(folder))
    assert here.state()["folder"] == str(folder)


def test_a_copy_can_not_land_in_the_record_of_a_project(registry: Path, tmp_path: Path) -> None:
    """The home of another project is chosen as the folder, by mistake."""
    project = tmp_path / "project"
    Registry(project / "registry" / "main" / "trials.jsonl").start(TRIAL)
    before = files(project / "registry")
    assert back_up(registry, project)[1] == [] and files(project / "registry") == before


def test_a_missing_folder_is_told_and_not_made(registry: Path, tmp_path: Path) -> None:
    held, problems = back_up(registry, tmp_path / "gone")
    assert not held and "There is no folder" in problems[0] and not (tmp_path / "gone").exists()
