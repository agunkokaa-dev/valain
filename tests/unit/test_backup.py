"""P10.4, P10.15: a copy of the record can be put back, and a good one is never replaced by a worse
one."""

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from test_forward import LOCKED, OVER, answer, by_hand, rehearsal

from valain.jobs.__main__ import _told as told
from valain.jobs.files import RUNNING
from valain.registry import backup
from valain.registry.backup import COPY, back_up, back_up_results
from valain.registry.forward import Forward
from valain.registry.ideas import Ideas
from valain.registry.limits import ALL, limit, limits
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


def test_a_ceiling_is_copied_without_any_idea(registry: Path, folder: Path) -> None:
    """P10.16. The human may set it before the first idea is saved."""
    (registry / "ideas.jsonl").unlink()
    for most in (8300, 5):
        limit(registry, ALL, most)
        held, problems = back_up(registry, folder)
        assert not problems and held["limits.json"] == (1, "")
        assert limits(folder / COPY) == {ALL: most}
    Ideas(registry / "ideas.jsonl").add("SOL", 1.0, "5s", "the first")
    limit(registry, 1, 70)
    assert back_up(registry, folder)[1] == [] and limits(folder / COPY) == {ALL: 5, 1: 70}
    (registry / "ideas.jsonl").unlink()  # now its limit would belong to no idea
    assert len(back_up(registry, folder)[1]) == 2


def test_the_forward_tests_are_copied_by_their_own_rules(registry: Path, folder: Path) -> None:
    """L.2. A file with a good chain that breaks them isn't copied, and is told if it is gone."""
    log, copy = registry / "forward.jsonl", folder / COPY / "forward.jsonl"
    by_hand(log, ("lock", rehearsal(), LOCKED))
    held, problems = back_up(registry, folder)
    assert not problems and held["forward.jsonl"] == (1, Forward(log).verify()[0]["hash"])
    good = copy.read_bytes()
    assert good == log.read_bytes()
    by_hand(log, ("lock", rehearsal(), LOCKED), ("stop", {"number": 1, "reason": "why"}, OVER))
    longer = log.read_bytes()
    by_hand(log, ("lock", rehearsal(), LOCKED), ("answer", answer(), OVER))
    (problem,) = back_up(registry, folder)[1]
    assert f"{log}, line 2: forward test 1 has no data yet. It was not copied." in problem
    log.unlink()
    (problem,) = back_up(registry, folder)[1]
    assert "(0 lines) is shorter than its copy" in problem and copy.read_bytes() == good
    log.write_bytes(longer)
    assert back_up(registry, folder)[1] == [] and copy.read_bytes() == longer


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


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A project with a file of each kind that has results, and files that stay out of the copy."""
    home = tmp_path / "home"
    for name in (
        *RESULTS,
        "reports/practice/a.html",
        "reports/index.json",
        "build/jobs/000001.txt",
    ):
        (home / name).parent.mkdir(parents=True, exist_ok=True)
        (home / name).write_bytes(f"{name}\n".encode())
    return home


def copied(home: Path, folder: Path) -> tuple[dict[str, tuple[int, str]], list[str]]:
    found = back_up_results(home, folder)
    assert found is not None
    return found


RESULTS = (
    "build/jobs/000001.jsonl",
    "registry/forward/abc.json",
    "reports/forward/1.json",
    "reports/forward/1.md",
    "reports/practice/a.json",
    "reports/rounds/01.md",
    "reports/verdicts/b.json",
    "reports/verdicts/b.md",
)
COUNTS = {"build/jobs": 1, "reports/practice": 1, "reports/rounds": 1, "reports/verdicts": 2}
COUNTS |= {"reports/forward": 2, "registry/forward": 1}


def test_the_results_are_copied_and_a_changed_one_never_replaces_its_copy(
    home: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copies = folder / COPY.parent
    held, problems = copied(home, folder)
    assert not problems and {k: n for k, (n, _) in held.items()} == COUNTS
    good = files(copies)
    assert good == {name: (home / name).read_bytes() for name in RESULTS}  # and nothing else
    with monkeypatch.context() as m:
        m.setattr(backup.os, "replace", lambda *_: pytest.fail("written again"))
        assert copied(home, folder) == (held, [])

    for name in (n for n in RESULTS if n.split("/")[1] in ("forward", "practice", "verdicts")):
        for change in (b"", good[name] + b"more", good[name].replace(b"r", b"R")):
            (home / name).write_bytes(change)
            held, (problem,) = copied(home, folder)
            kind, _, file = name.rpartition("/")
            assert str(home / kind) in problem and f", {file} differ from the copy" in problem
            assert files(copies) == good and (home / name).read_bytes() == change  # both stay
            assert held.get(kind, (0, ""))[0] == COUNTS[kind] - 1
        (home / name).write_bytes(good[name])

    # A job grows like a log.
    job, copy = home / "build/jobs/000001.jsonl", copies / "build/jobs/000001.jsonl"
    job.write_bytes(good["build/jobs/000001.jsonl"] + b"one more step\n")
    assert copied(home, folder)[1] == [] and copy.read_bytes() == job.read_bytes()
    longer = copy.read_bytes()
    for change in (longer[:-5], b"", b"another job with this number\n" * 9):
        job.write_bytes(change)
        (problem,) = copied(home, folder)[1]
        assert "000001.jsonl differ from the copy" in problem and copy.read_bytes() == longer
    copy.rename(copy.with_name("old one"))  # what the page says to do
    assert copied(home, folder)[1] == [] and copy.read_bytes() == job.read_bytes()

    # Of a round file the newest version counts, but not an empty one.
    note, copy = home / "reports/rounds/01.md", copies / "reports/rounds/01.md"
    for text in (b"this text is longer than before\n", b"short\n"):
        note.write_bytes(text)
        assert copied(home, folder)[1] == [] and copy.read_bytes() == text
    # A shorter one may be another round with this number: the older one stays under another name.
    (older,) = copy.parent.glob("01.md.before-*")
    assert older.read_bytes() == b"this text is longer than before\n"
    for text in (b"", b"\0" * 50, b" \n"):
        note.write_bytes(text)
        assert "01.md differ" in copied(home, folder)[1][0]
        assert copy.read_bytes() == b"short\n"
    note.write_bytes(b"short\n")

    before = files(copies)
    (home / "reports/practice/a.json").unlink()  # the human may delete a result
    assert copied(home, folder)[1] == [] and files(copies) == before


def test_no_result_is_copied_while_a_run_may_be_writing_it(home: Path, folder: Path) -> None:
    with locked(home / RUNNING):
        assert back_up_results(home, folder) is None and not files(folder)
    assert len(copied(home, folder)[0]) == len(COUNTS)


def test_the_page_hears_of_a_result_and_of_one_that_waits(home: Path, folder: Path) -> None:
    (home / "registry").mkdir(exist_ok=True)
    here = backup.Backup(home)

    def state() -> tuple[list[str], bool, str]:
        here.begin()
        now = here.state()
        return now["problems"], now["waits"], told(now)

    here.choose(str(folder))
    assert state() == ([], False, "done")
    (home / "reports/practice/a.json").write_text("changed")
    (problem,), waits, said = state()
    assert ", a.json differ from the copy" in problem and not waits and said == problem
    with locked(home / RUNNING):  # a run that is going doesn't make it right
        assert state() == ([problem], True, problem)
    (home / "reports/practice/a.json").write_bytes(b"reports/practice/a.json\n")
    assert state() == ([], False, "done")
    with locked(home / RUNNING):
        problems, waits, said = state()
        assert not problems and waits and "the results wait for the end of the run" in said
    shutil.rmtree(folder)  # its drive is gone: that is said once
    (problem,), _, _ = state()
    assert "There is no folder" in problem and not folder.exists()


def test_one_bad_file_does_not_keep_the_others_from_being_copied(
    home: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("b", "c", "d"):
        (home / f"reports/practice/{name}.json").write_text("{}")
    copies = folder / COPY.parent / "reports/practice"
    real = Path.read_bytes

    def broken(path: Path) -> bytes:
        if path in (home / "reports/practice/b.json", copies / "c.json"):
            raise PermissionError(13, "Permission denied")
        return real(path)

    monkeypatch.setattr(Path, "read_bytes", broken)
    held, (problem,) = copied(home, folder)
    assert held["reports/practice"] == (2, "") and (copies / "d.json").exists()
    source = home / "reports/practice/b.json"
    assert problem == f"{source} could not be read: Permission denied, and 1 more like it. " + (
        "It is tried again later."
    )


def test_many_results_with_one_fault_are_one_problem(
    home: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for n in range(5):
        (home / f"reports/practice/{n}.json").write_text("{}")

    def full(_: int) -> None:
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as m:
        m.setattr(backup.os, "fsync", full)
        held, problems = copied(home, folder)
    assert not held and len(problems) == len(COUNTS) and not files(folder)  # one per kind
    assert "0.json could not be written: No space left on device. It is tried again" in problems[1]
    assert copied(home, folder)[1] == []
    for n in range(5):
        (home / f"reports/practice/{n}.json").write_text("[]")
    held, (problem,) = copied(home, folder)
    assert "0.json, 1.json, 2.json and 2 more differ" in problem
    assert held["reports/practice"] == (1, "")
