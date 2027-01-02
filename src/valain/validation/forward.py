"""The replay of a forward test and its answer (L.9). When its last day is over, the locked strategy
trades the locked days once, and the locked mark decides.

Only the human runs this (D-046). Costs and scores are those of the verdict. Rules and limits:
docs/spec/forward.md §4. Run: python -m valain.validation.forward NUMBER [--home DIR]
"""

import argparse
import io
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from valain import engine
from valain.costs.data import read
from valain.costs.fragility import score
from valain.dsl.codegen import write
from valain.dsl.parser import parse
from valain.engine.base import Config, Engine, Result, Timerange, is_real, log_folder
from valain.jobs.files import RUNNING
from valain.registry import trials
from valain.registry.forward import (
    DAY,
    ROOT,
    TABLES,
    Forward,
    ForwardTest,
    _back_up,
    _hash,
    _kind,
    _midnight,
    _published,
    _tests,
    code_hash,
)
from valain.registry.trials import Registry, busy, locked
from valain.validation.dsr import deflated_sharpe, track
from valain.validation.honest import full_stop
from valain.validation.verdict import (
    MAX_FLAGGED,
    NOT_PROVEN,
    Costs,
    Priced,
    _json,
    _paid,
    after_costs,
    cost_stress,
    cost_table,
    day_rows,
    trade_row,
)

COMMAND = "uv run python -m valain.validation.forward"
MADE_UP = "made-up data never gives a PASS (Rule I2)"
BLIND = (  # docs/spec/forward-rule.md §3, "What no mark can see"
    "A big loss that didn't come in these days. At most one full stop loss is added.",
    "Several open trades that lose at once, or a price that jumps past the stop.",
    "Days that depend on each other. Then the true chance of luck is larger than the one above.",
    "Whether the market itself did the work. Nothing here compares the strategy with simply "
    "holding the coins.",
    "The days that come next. The answer is about the days of the test only.",
)


def luck(changes: Sequence[float]) -> float | None:
    """The chance of so good a Sharpe ratio if the true one is 0: the formula of the DSR with one
    trial (docs/spec/exam-rule.md §1). None if it can't be worked out."""
    try:
        return 1 - deflated_sharpe(track(changes), 1, 1.0)
    except ValueError:
        return None


def with_a_stop(changes: Sequence[float], stop: float) -> float | None:
    """The same if one more trade had lost its full stop, on a day of its own. The worse of the two
    counts."""
    plain, stopped = luck(changes), luck([*changes, -stop])
    return None if plain is None or stopped is None else max(plain, stopped)


def decide(lock: Mapping[str, Any], found: Mapping[str, Any], problem: str = "") -> tuple[str, str]:
    """The answer, and a sentence that says which check decided: the table in forward.md §4.

    found: trades, profit, luck and flagged, as in the body of the answer. problem: why the costs
    couldn't be worked out, if they couldn't.
    """
    trades, profit, chance, flagged = (found[k] for k in ("trades", "profit", "luck", "flagged"))
    money = f"{profit:,.2f} USDT after real costs"
    trouble = f"there was a problem ({' '.join(problem.split())})"
    if lock["kind"] == "rehearsal":
        shown = trouble if problem else f"{trades:,} trades and {money}"
        return (
            "REHEARSAL",
            f"This is a REHEARSAL, so it proves nothing about the strategy: {shown}.",
        )

    mark = lock["mark"]
    extra = " with one more full stop loss" if mark["stop"] else ""
    why, missed = [], []
    if problem:
        why = [trouble]
    elif not trades:
        why = ["there was no trade"]
    else:
        if not flagged <= MAX_FLAGGED:
            why += [
                f"{flagged:.4%} of the trades were flagged by the cost stress, not "
                f"{MAX_FLAGGED:.0%} or less"
            ]
        if not profit > 0:
            why += [f"the test days made no money after real costs ({profit:,.2f} USDT)"]
        if chance is None:
            why += [f"the chance of luck{extra} can't be worked out"]
        elif not chance <= mark["luck"]:
            missed += [
                f"the chance of luck{extra}, which is {_percent(chance)} and not {_most(mark)} or "
                "less"
            ]
        if trades < mark["trades"]:
            missed += [
                f"the number of trades, which is {trades:,} and not {mark['trades']:,} or more"
            ]
    if not why and not missed:
        met = (
            f"{money}, a chance of luck of {_percent(chance)}{extra}, {trades:,} trades, and "
            f"{flagged:.4%} of them flagged by the cost stress"
        )
        if not lock["made_up"]:
            return "PASS", f"This is a PASS because every check was met: {met}."
        why = [f"{MADE_UP}, although every check was met: {met}"]
    if not why and lock["made_up"]:
        why = [f"{MADE_UP}, and it missed {' and '.join(missed)}"]
    if why:
        return "FAIL", f"This is a FAIL because {' and '.join(why)}."
    return "NOT PROVEN", f"This is NOT PROVEN because of {' and '.join(missed)}."


def _most(mark: Mapping[str, Any]) -> str:
    return f"{100 * mark['luck']:.10g}%"


def _percent(chance: float) -> str:
    return "less than 0.0001%" if chance < 1e-6 else f"{chance:.4%}"


def replay(home: Path, number: int, tool: Engine | None = None) -> dict[str, Any]:
    """Trade the days of this test and write its answer down. Returns all that is behind it.

    If the locked version has answered before, the answer must be the same, and nothing is written.
    tool: the engine, for tests; the pinned one if left out.
    """
    log = Forward(home / "registry" / "forward.jsonl")
    entries = log.verify()
    test = _ready(_tests(entries), number)
    lock, code = test.lock, code_hash(ROOT)
    assert test.data is not None
    decides = code == lock["code"]
    public = _published(home) or {}
    how = _how(home, test, public.get(test.hash, "COMMIT"))

    def same(what: str, here: str, locked: str) -> None:
        if here == locked:
            return
        why = (
            "The code is the locked one, so this must not happen. Run `uv sync --locked` and try "
            "again. If that doesn't help, find out why first: nothing was run"
            if decides
            else f"The code has changed since the lock, so nothing can be compared. {how}"
        )
        raise ValueError(f"{what} is not the locked one: {here}, not {locked}. {why}")

    settings = lock["config"]
    config = Config(
        home / "data" / "snapshots" / test.data["snapshot"],
        tuple(settings["pairs"]),
        settings["timeframe"],
        settings["max_open_trades"],
        settings["stake_amount"],
        settings["wallet"],
    )
    if is_real(config.snapshot) == lock["made_up"]:
        raise ValueError(
            f"snapshot {config.snapshot.name} is {'not ' * lock['made_up']}marked as made-up data "
            f"in its record, and forward test {number} is a {_kind(lock)} (Rule I2)"
        )
    markets, tiers = (
        _table(home, what, lock[key])
        for what, key in (("market list", "markets"), ("margin table", "tiers"))
    )
    # The name in the lock says whether that margin table was laid over the engine's own (D-026).
    engines = [tool] if tool else [engine.default(markets, tiers), engine.default(markets)]
    run = next((e for e in engines if e.name() == lock["engine"]), engines[0])
    same("the engine", run.name(), lock["engine"])
    s = parse(lock["strategy"]["source"])
    build = home / "build" / "strategies" / f"{datetime.now(UTC):%Y%m%dT%H%M%S%f}"
    build.mkdir(parents=True)
    path = write(s, build)
    same("the compiled strategy", _hash(path.read_bytes()), lock["strategy"]["file"])

    first, last = map(_midnight, lock["days"])
    days = Timerange(first, last + DAY)
    for pair in config.pairs:
        hours = read(config, pair, "1h-futures", [])["time"]
        a, b = (datetime.fromtimestamp(hours[i] / 1000, UTC) for i in (0, -1))
        if a > _midnight(lock["data_from"]) or b < days.end - timedelta(hours=1):
            raise ValueError(
                f"snapshot {config.snapshot.name} has {pair} only from {a:%Y-%m-%d %H:%M} to "
                f"{b:%Y-%m-%d %H:%M}, and forward test {number} needs {lock['data_from']} to "
                f"{lock['days'][1]}"
            )
    if busy(home / RUNNING):
        raise ValueError("a run is going on now. Wait for its end, and try again (D-037)")
    print(f"Forward test {number} trades its days now, at normal and at double fees.", flush=True)
    with locked(home / RUNNING):  # so that no job starts beside it
        runs = run.run(path, config, days, home / "registry", forward=number)
    problems: list[str] = []

    def priced(result: Result) -> Priced:
        try:
            return after_costs(result, s, config, days, tiers)
        except ValueError as e:  # as in a verdict: the run happened, and this can't be a PASS
            problems.append(str(e))
            return (), []

    normal, double = map(priced, runs)
    costs = cost_stress(normal, double)
    _, after, twice = costs.values()
    stop = None  # what one more full stop loss would have cost, at most
    if lock["mark"] and lock["mark"]["stop"]:
        stop = max((full_stop(r.trade, s) for r in normal[0]), default=0.0)
    plain = luck(normal[1])
    found: dict[str, Any] = {
        "trades": len(runs[0].trades),
        "profit": after.profit,
        "double_fees": twice.profit,
        "luck": plain if stop is None else with_a_stop(normal[1], stop),
        "flagged": score(normal[0]) if normal[0] else None,
    }
    answer, reason = decide(lock, found, problems[0] if problems else "")
    body = {"number": number, "decides": decides, "code": code, "snapshot": config.snapshot.name}
    body |= {"answer": answer, "reason": reason, **found}

    before = next((a for a in test.answers if a["decides"]), None) if decides else None
    if before is None:
        log.answer(body)
    elif other := [k for k in body if body[k] != before[k]]:
        raise ValueError(
            f"forward test {number} has an answer already, and this run gave another one. Nothing "
            "was written. Find out why before you trust either. "
            + " ".join(f"{k}: {before[k]!r} then, {body[k]!r} now." for k in other)
        )
    runs_log = Registry(log_folder(home / "registry", config.snapshot) / "trials.jsonl").verify()
    return {
        "format": 1,
        "lock": next(e for e in entries if e["hash"] == test.hash),
        "data": dict(test.data),
        "answer": body,
        "repeated": before is not None,  # the same answer was there already
        "how_to_decide": "" if decides else how,
        "published": test.hash in public,  # on the page in this folder: it can't see GitHub
        "problems": problems,
        "chances": {
            "plain": plain,
            "stop": stop,
            "with_stop": None if stop is None else found["luck"],
        },
        "max_flagged": MAX_FLAGGED,
        "costs": [{"name": name, **asdict(c)} for name, c in costs.items()],
        "days": day_rows(first, normal[1], double[1]),
        "trades": [trade_row(t) for t in _paid(1, normal[0], config)],
        "registry_head": runs_log[-1]["hash"],
    }


def _ready(tests: Sequence[ForwardTest], number: int) -> ForwardTest:
    """The test, or ValueError if it can't be replayed now."""
    if not 1 <= number <= len(tests):
        raise ValueError(
            f"there is no forward test {number}. This shows all of them: "
            "uv run python -m valain.registry.forward list"
        )
    test = tests[number - 1]
    if test.stop:
        raise ValueError(f"forward test {number} was stopped, so it gets no answer")
    last = test.lock["days"][1]
    if trials.now() < _midnight(last) + DAY:
        raise ValueError(
            f"the last day of forward test {number}, {last}, isn't over (UTC). Nobody looks at its "
            "result before that"
        )
    if not test.data:
        raise ValueError(
            f"forward test {number} has no data yet. This command comes first: "
            f"uv run python -m valain.data_guard.new_days {number}"
        )
    return test


def _table(home: Path, what: str, sha256: str) -> Path:
    """The copy that the lock kept, or a file with the same content. A later download is newer, or
    has the same name."""
    kept, folder = home / TABLES, home / "data" / "markets"
    for path in (kept / f"{sha256}.json", *sorted(folder.glob("*.json"))):
        if path.is_file() and _hash(path.read_bytes()) == sha256:
            return path
    raise ValueError(
        f"the {what} of the lock is missing: no file in {kept} or {folder} has the SHA-256 "
        f"{sha256}. Put that file back, for example from the backup. A new download is another file"
    )


COMMIT = """
COMMIT is the version beside the fingerprint of this test in docs/forward-tests.md on GitHub.
"""


def _how(home: Path, test: ForwardTest, commit: str) -> str:
    """How to run the version that decides. commit: the one beside its fingerprint."""
    number = test.lock["number"]
    return f"""Only the locked version of Valain decides. This is how you run it, from {home}:

    git worktree add ../valain-test-{number} {commit}
    cd ../valain-test-{number}
    uv sync --locked
    {COMMAND} {number} --home "{home}"
{COMMIT if commit == "COMMIT" else ""}"""


def report(doc: Mapping[str, Any]) -> str:
    """For the human, in plain words. The JSON file beside it has everything."""
    line, a, chances = doc["lock"], doc["answer"], doc["chances"]
    lock = line["body"]
    mark, (first, last) = lock["mark"], lock["days"]
    length = (_midnight(last) - _midnight(first)).days + 1

    def shown(x: float | None, form: Callable[[float], str] = _percent) -> str:
        return "can't be worked out" if x is None else form(x)

    title = f"{a['answer']}{'' if a['decides'] else ' (does not decide)'}"
    lines = [f"# Forward test {lock['number']} of {lock['strategy']['name']}: {title}", ""]
    lines += [f"{a['reason']} {NOT_PROVEN}" if a["answer"] == "NOT PROVEN" else a["reason"], ""]
    if not a["decides"]:
        lines += [f"**This run doesn't decide.** {doc['how_to_decide']}", ""]
    if doc["repeated"]:
        lines += ["This test had its answer already. This run gave the same one, in every figure."]
        lines += [""]
    if lock["made_up"]:
        lines += [
            "**A test of Valain itself on made-up data. It says nothing about the strategy** "
            "(Rule I2).",
            "",
        ]
    if not mark:
        lines += [
            f"**A rehearsal.** It tests Valain, not the strategy. {length} days are far too few, "
            "so the figures below mean nothing, whether they look good or bad.",
            "",
        ]
    lines += [
        "This says how the locked rules did on days that nobody had seen when they were locked. It "
        "says nothing about what they will earn.",
        "",
        "**What proves the date:** only the time at which GitHub got the fingerprint, not the "
        "clock of this PC."
        + ("" if doc["published"] else " And it isn't in docs/forward-tests.md here, so look."),
        "",
        f"- Days: {first} to {last}, {length} days (UTC).",
        f"- Coins: {', '.join(lock['config']['pairs'])}, {lock['config']['timeframe']} candles. "
        "Chosen by hand, and still traded at the lock: coins that survived are no fair sample "
        "(D-046).",
        f"- Money: {lock['config']['wallet']:,.10g} USDT in the wallet, "
        f"{lock['config']['stake_amount']:,.10g} USDT per trade.",
        "",
    ]
    if not doc["problems"]:  # or they would show 0 for what isn't known
        most = mark and f"{_most(mark)} or less"
        rows = [
            ["", "Result", "Needed for a PASS"],
            ["---"] * 3,
            ["Trades", f"{a['trades']:,}", mark and f"{mark['trades']:,} or more"],
            ["Profit after real costs", f"{a['profit']:,.2f} USDT", "more than 0"],
            ["Chance of luck", shown(chances["plain"]), most],
        ]
        if chances["stop"] is not None:
            more = f"With one more full stop loss, {chances['stop']:,.2f} USDT, if that is worse"
            rows += [[more, shown(chances["with_stop"]), most]]
        rows += [
            [
                "Trades flagged by the cost stress",
                shown(a["flagged"], "{:.4%}".format),
                f"{doc['max_flagged']:.0%} or less",
            ]
        ]
        lines += [f"| {' | '.join(row if mark else row[:2])} |" for row in rows]
        lines += [
            "",
            "- **Chance of luck:** how likely so good a result is if the strategy has no skill.",
            "- **Flagged:** the trade would have ended another way at real costs.",
            "",
            *cost_table(
                {c["name"]: Costs(c["trades"], c["profit"], c["sharpe"]) for c in doc["costs"]}
            ),
            "",
        ]
    if mark:
        lines += ["## What this answer can't show", "", *(f"- {x}" for x in BLIND)]
        lines += [""]
    lines += [
        "## Record",
        "",
        "| | |",
        "|---|---|",
        f"| Fingerprint | `{line['hash']}` |",
        f"| Locked | {line['time']} |",
        f"| Snapshot | `{a['snapshot']}` |",
        f"| Strategy | `{lock['strategy']['dsl']}` |",
        f"| Engine | {lock['engine']} |",
        f"| Code | `{a['code']}`: {'the locked one' if a['decides'] else 'not the locked one'} |",
        f"| Registry head | `{doc['registry_head']}` |",
        "| Rules | docs/spec/forward.md §4 |",
    ]
    return "\n".join(lines) + "\n"


def save(doc: Mapping[str, Any], folder: Path) -> Path:
    """Write the JSON and the report beside it, under a new name. Returns the path of the report."""
    folder.mkdir(parents=True, exist_ok=True)
    lock = doc["lock"]["body"]
    name = f"{lock['number']}-{lock['strategy']['name']}-{datetime.now(UTC):%Y%m%dT%H%M%S%fZ}"
    path = folder / f"{name}.md"
    for file, text in ((path.with_suffix(".json"), _json(doc) + "\n"), (path, report(doc))):
        with file.open("x", encoding="utf-8", newline="\n") as f:  # never over an older one
            f.write(text)
    return path


def main(argv: Sequence[str] | None = None, tool: Engine | None = None) -> int:
    ap = argparse.ArgumentParser(description="Replay a forward test after its last day.")
    ap.add_argument("number", type=int, help="the number of the test")
    ap.add_argument("--home", type=Path, default=ROOT, help="project folder")
    args = ap.parse_args(argv)
    home = args.home.resolve()
    try:
        doc = replay(home, args.number, tool)
        a = doc["answer"]
        sure = "" if a["decides"] else " (does not decide)"
        print(f"\nForward test {args.number}: {a['answer']}{sure}\n{a['reason']}")
        if doc["repeated"]:
            print("It had this answer already, and every figure is the same. No line was added.")
        if not a["decides"]:
            print(f"\nThis run doesn't decide. {doc['how_to_decide']}\n")
        print(f"Report: {save(doc, home / 'reports' / 'forward')}")
    except (OSError, ValueError, RuntimeError) as e:
        print(f"ERROR: {e}")
        return 1
    _back_up(home)
    return 0


if __name__ == "__main__":
    for out in (sys.stdout, sys.stderr):
        if isinstance(out, io.TextIOWrapper):  # a file or a pipe on Windows may not know "≥"
            out.reconfigure(errors="replace")
    raise SystemExit(main())
