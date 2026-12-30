"""The gate (P10.26): checks a run that is asked for, writes the job down and starts the runner.

Whoever asks comes through here, so the same rules give the same job. Nothing else starts a runner.
"""

import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path

from valain import engine
from valain.data_guard.universe import Period
from valain.dsl.parser import Strategy
from valain.engine.base import Config, check_config, is_real, log_folder
from valain.gate.checks import Refused, covered, ends, not_ready, parsed, period, snapshots
from valain.jobs import files
from valain.jobs.start import start as start_runner
from valain.registry.ideas import Ideas, overview
from valain.registry.limits import ALL, limits
from valain.registry.trials import busy, locked

LISTING = "a human has to add the delisted coins to the market list first (make listing)"


@dataclass(frozen=True)
class Started:
    number: int
    what: str  # a line for people
    alone: bool  # whether it goes on without the program that asked for it
    again: bool = False  # it was there already: somebody pressed Run twice


class Gate:
    def __init__(
        self,
        home: Path,
        coins: Mapping[str, Sequence[Period]],
        start_job: Callable[[Path, int], bool] = start_runner,
        ready: Callable[[], str] = engine.ready,
    ) -> None:
        """home: the project folder. coins: when each coin of the research traded. start_job:
        starts the runner, valain.jobs, and says if it goes on without us. ready: what the engine
        still needs from the human, if anything. Tests have their own of both."""
        self.home, self.coins, self.start_job, self.ready = home, coins, start_job, ready
        self.registry = home / "registry"

    def backtest(
        self,
        source: str,
        snapshot: str,
        pairs: Sequence[str],
        first_day: str,
        last_day: str,
        stake: float,
        wallet: float,
        most: int,
        idea: int | None,
        seen: str | None = None,
        newest: int | None = None,
    ) -> Started:
        """One backtest with the default values of the rules. It counts as one try.

        seen: the fingerprint (DSL hash) of the rules that the human has read. Others are refused.
        newest: the last job that the human knew of when they pressed Run, see start()."""
        strategy, config = self.prepare(source, snapshot, pairs, stake, wallet, most)
        if seen is not None and strategy.hash() != seen:
            raise Refused("the rules are not the ones that were read", "changed")
        days = period(first_day, last_day)
        covered(config, days)
        asked = {"days": ends(days)}
        return self.start("backtest", strategy, config, idea, lambda: 1, newest, **asked)

    def prepare(
        self,
        source: str,
        name: str,
        pairs: Sequence[str],
        stake: float,
        wallet: float,
        most: int,
    ) -> tuple[Strategy, Config]:
        """What every job needs, or Refused. Opens no data, so a pair can't lead elsewhere."""
        strategy = parsed(source)
        if name not in snapshots(self.home):
            raise Refused(f"there is no snapshot {name!r}; list_data shows what there is")
        path = self.home / "data" / "snapshots" / name
        config = Config(path, tuple(pairs), strategy.timeframe, most, stake, wallet)
        try:
            check_config(config)
            log_folder(self.registry, path)
        except ValueError as e:
            raise Refused(str(e)) from e
        if gone := sorted(not_ready(self.home, self.coins) & set(pairs)):
            raise Refused(f"the engine can't trade {gone} yet: {LISTING}, or leave them out")
        return strategy, config

    def start(
        self,
        kind: str,
        strategy: Strategy,
        config: Config,
        idea: int | None,
        needs: Callable[[], int],
        newest: int | None = None,
        **asked: object,
    ) -> Started:
        """Write the job down and start the runner. One at a time: an engine run needs most of the
        memory. needs: how many tries it takes, for the limits that the human has set. newest: if a
        later job than this one asked for just the same, it is given back and nothing starts."""
        home, exam = self.home, asked.get("exam")
        what = f"{kind} {'on' if kind == 'verdict' else 'of'} {strategy.name}{self.named(idea)}"
        job = {
            "kind": kind,
            "what": f"exam number {exam}: {what}" if exam else what,
            "strategy": strategy.name,
            "source": strategy.source,
            "snapshot": config.snapshot.name,
            "made_up": not is_real(config.snapshot),
            "pairs": list(config.pairs),
            "timeframe": config.timeframe,
            "max_open_trades": config.max_open_trades,
            "stake_amount": config.stake_amount,
            "wallet": config.wallet,
            "idea": idea,
            "exam": None,
            **asked,
        }
        if todo := self.ready():  # before anything is written: it would cost a failed job
            raise Refused(f"{todo}. Nothing was started, and no try was used", "engine", todo=todo)
        (home / "build").mkdir(exist_ok=True)
        with locked(home / files.STARTING):  # two may ask at the same moment
            if newest is not None and (same := _same(home, job, newest)):
                return Started(same, str(job["what"]), alone=True, again=True)
            until = time.monotonic() + 2  # a runner that has just ended is gone in a moment
            while busy(home / files.RUNNING):
                if time.monotonic() > until:
                    running, name = _newest(home)
                    text = f"{name} is still running; one at a time"
                    raise Refused(text, "busy", job=running)
                time.sleep(0.1)
            self.within(config, idea, kind, needs)
            number = files.create(home, job)
            try:
                alone = self.start_job(home, number)
            except Exception as e:
                files.path(home, number, "txt").write_text(str(e), "utf-8")
                files.add(home, number, "end", state="failed", **({} if exam else {"why": str(e)}))
                text = f"job {number} could not be started: {e}"
                raise Refused(text, "failed", job=number) from e
        return Started(number, str(job["what"]), alone)

    def named(self, idea: int | None) -> str:
        """For the name of a job. Refused if there is no such idea."""
        if idea is None:
            return ""
        try:
            saved = len(Ideas(self.registry / "ideas.jsonl").verify())
        except ValueError as e:
            raise Refused(f"the saved ideas can't be read: {e}", "record") from e
        if not 1 <= idea <= saved:
            raise Refused(f"there is no idea {idea}; list_ideas shows what there is")
        return f" for idea {idea}"

    def within(self, config: Config, idea: int | None, kind: str, needs: Callable[[], int]) -> None:
        """Refused if this run would go past the most tries that the human allows: for its idea,
        and on real data for all runs together, with an idea or without."""
        real = is_real(config.snapshot)
        if idea is None and not real:
            return
        try:
            allowed = limits(self.registry)
            most = None if idea is None else allowed.get(idea)
            ceiling = allowed.get(ALL) if real else None
            if most is None and ceiling is None:
                return
            found, need = overview(self.registry), needs()
        except ValueError as e:
            whose = "this run" if idea is None else f"idea {idea}"
            raise Refused(f"it isn't clear if {whose} may use more tries: {e}", "record") from e
        needed = f"this {kind} needs up to {need:,} tries."
        ask = (
            "Nothing was started. Tell the human what you found so far, and ask how to go on. Only "
            "they can change the limit, in the app."
        )
        if ceiling is not None and (used := found["tries"]) + need > ceiling:
            raise Refused(
                f"{needed} All runs on real data together have used {used:,}, and the "
                f"human allows {ceiling:,}. {ask}",
                "limit",
                idea=None,
                used=used,
                most=ceiling,
            )
        if idea is None or most is None:
            return
        used = found["ideas"][idea - 1]["tries" if real else "made_up"]
        if used + need > most:
            raise Refused(
                f"{needed} Idea {idea} has used {used:,}, and the human allows {most:,}. {ask} "
                "Don't leave the number of the idea out to get around it.",
                "limit",
                idea=idea,
                used=used,
                most=most,
            )


def _same(home: Path, job: Mapping[str, object], after: int) -> int | None:
    """A job after this number that asked for the same, and goes on or is done. One that failed or
    was stopped is no answer, so it can be asked for again."""
    going = busy(home / files.RUNNING)  # a runner that was started has begun, or it has ended
    for n in files.numbers(home):
        if n > after:
            with suppress(ValueError):
                there = files.load(home, n, whole=False)
                alive = there.end.get("state") == "done" if there.end else going
                if alive and all(there.asked.get(k) == v for k, v in job.items()):
                    return n
    return None


def _newest(home: Path) -> tuple[int | None, str]:
    """The job that runs, for people. Its file may be gone: somebody can delete build/jobs."""
    for n in files.numbers(home)[-1:]:
        with suppress(ValueError):
            if not (job := files.load(home, n)).end:
                return n, f"job {n} ({job.asked['what']})"
    return None, "a job whose file is gone"
