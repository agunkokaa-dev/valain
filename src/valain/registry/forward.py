"""Forward tests (L.2): one strategy is locked before its days exist, and then it trades them once.

Same chain as the trial registry, in a file of its own: registry/forward.jsonl. Lines are only ever
added. Only the human runs these commands (D-046). Format and rules: docs/spec/forward.md §2.
Run: python -m valain.registry.forward lock FILE ... | stop NUMBER --why TEXT | list
"""

import argparse
import hashlib
import io
import json
import math
import re
import secrets
import subprocess
import sys
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any

from valain.data_guard.holdout import EXAM_START, HOLDOUT_END
from valain.data_guard.universe import universe
from valain.dsl.codegen import class_name, generate, lead
from valain.dsl.parser import parse
from valain.registry import trials
from valain.registry.trials import GENESIS, Log, Registry

ROOT = Path(__file__).resolve().parents[3]
DAY = timedelta(days=1)
REHEARSAL = 30  # D-046: days. A real test has 12 months
MOST = {"2027": 2}  # D-046: real tests that may start in a year. Other years have no decision yet
MARK: dict[str, Any] | None = None  # L.6, D-046: the human hasn't chosen it yet
LUCK = 0.025  # D-046: only to show how likely a PASS would be, for a rehearsal
NO_MARK = (
    "no real test can be locked yet: the human must first choose the mark of a PASS from the study "
    "(docs/spec/forward-rule.md, D-046)"
)
OPENS = f"{HOLDOUT_END:%Y-%m-%d}"  # the first day that a forward test may use
DECIDES = ("costs", "data_guard", "dsl", "engine", "registry", "validation")  # folders of the code
FILES = ("src/valain/__init__.py", "freqtrade/docker-compose.yml", "uv.lock")  # and these
PAGE = Path("docs", "forward-tests.md")  # the public table of the fingerprints
TABLES = Path("registry", "forward")  # a copy of each locked market list and margin table
ANSWERS = ("REHEARSAL", "PASS", "NOT PROVEN", "FAIL")
NORMAL = NormalDist()

type Shape = Mapping[str, Callable[[Any], bool] | Shape]


def _count(x: Any) -> bool:
    return type(x) is int and x > 0


def _yes_or_no(x: Any) -> bool:
    return type(x) is bool


def _amount(x: Any) -> bool:
    return type(x) in (int, float) and -math.inf < x < math.inf


def _money(x: Any) -> bool:
    return _amount(x) and x > 0


def _share(x: Any) -> bool:
    return x is None or (_amount(x) and 0 <= x <= 1)


def _text(x: Any) -> bool:
    return isinstance(x, str) and x != "" and x == x.strip()


def _sha256(x: Any) -> bool:
    return isinstance(x, str) and re.fullmatch("[0-9a-f]{64}", x) is not None


def _day(x: Any) -> bool:
    try:
        return isinstance(x, str) and str(date.fromisoformat(x)) == x and x < "2100"
    except ValueError:
        return False


def _coins(x: Any) -> bool:
    good = isinstance(x, list) and all(isinstance(c, str) for c in x)
    return good and len(x) == len({*x}) > 0 and all(re.fullmatch("[A-Z0-9]+USDT", c) for c in x)


MARKS: Shape = {
    "luck": lambda x: type(x) is float and 0 < x < 1,
    "trades": _count,
    "stop": _yes_or_no,  # whether it must also pass if one more trade had lost its full stop
}
SHAPES: Mapping[str, Shape] = {
    "lock": {
        "number": _count,
        "kind": lambda x: x in ("rehearsal", "real"),
        "made_up": _yes_or_no,
        "strategy": {
            "name": _text,
            "source": lambda x: isinstance(x, str),
            "dsl": _sha256,
            "file": _sha256,
        },
        "config": {
            "pairs": _coins,
            "timeframe": _text,
            "max_open_trades": _count,
            "stake_amount": _money,
            "wallet": _money,
        },
        "days": lambda x: isinstance(x, list) and len(x) == 2 and all(map(_day, x)),
        "data_from": _day,
        "mark": lambda x: x is None or not _misfit(x, MARKS),
        "engine": _text,
        "markets": _sha256,
        "tiers": _sha256,
        "code": _sha256,
        "author": _text,
        "salt": lambda x: isinstance(x, str) and re.fullmatch("[0-9a-f]{32}", x) is not None,
    },
    "data": {"number": _count, "snapshot": _sha256},
    "stop": {"number": _count, "reason": _text},
    "answer": {
        "number": _count,
        "decides": _yes_or_no,
        "code": _sha256,
        "snapshot": _sha256,
        "answer": lambda x: x in ANSWERS,
        "reason": _text,
        "trades": lambda x: type(x) is int and x >= 0,
        "profit": _amount,
        "double_fees": _amount,
        "luck": _share,
        "flagged": _share,
    },
}


@dataclass
class ForwardTest:
    lock: Mapping[str, Any]  # the body of its lock line, like the three below
    time: str  # of the lock line
    hash: str  # of the lock line: the fingerprint
    data: Mapping[str, Any] | None = None
    stop: Mapping[str, Any] | None = None
    answers: list[Mapping[str, Any]] = field(default_factory=list)
    stopped: str = ""  # the time of its stop line

    @property
    def state(self) -> str:
        """locked, has data, stopped or answered. An answer that doesn't decide changes nothing."""
        if self.stop:
            return "stopped"
        if any(a["decides"] for a in self.answers):
            return "answered"
        return "has data" if self.data else "locked"


class Forward(Log):
    scheme = "valain-forward-v1"

    def _check(
        self, known: bytes, entries: list[dict[str, Any]], running: set[int]
    ) -> tuple[bytes, list[dict[str, Any]], set[int]]:
        self._before: list[Mapping[str, Any]] = [*entries]  # what _follow() compares with
        return super()._check(known, entries, running)

    def _follow(self, entry: Mapping[str, Any], running: set[int]) -> str:
        problem = _problem(entry, _tests(self._before))
        if not problem and self._before and entry["time"] < (last := self._before[-1]["time"]):
            problem = f"{entry['time']} is before the last line, {last}. Is the clock right?"
        self._before.append(entry)
        return problem

    def refused(self, lock: Mapping[str, Any]) -> str:
        """Why a lock with this body would be refused now, or nothing. It writes nothing.

        Year and mark of a real test are only compared here and not in _follow(): after a later
        decision, the version of the code that a test was locked with must still read this log.
        """
        self.verify()
        time = f"{trials.now():%Y-%m-%dT%H:%M:%SZ}"
        problem = self._follow({"event": "lock", "time": time, "body": lock}, set())
        if problem or lock["kind"] == "rehearsal":
            return problem
        year = lock["days"][0][:4]
        if not lock["made_up"] and year not in MOST:
            return f"no real test can start in {year}: only {', '.join(MOST)} is decided (D-046)"
        if MARK is None:
            return NO_MARK
        return "" if lock["mark"] == MARK else f"the mark of a real test is {MARK}"

    def lock(self, body: Mapping[str, Any]) -> str:
        """Returns the fingerprint."""
        if problem := self.refused(body):
            raise ValueError(problem)
        return trials._hash(self._append("lock", lambda _: body))

    def data(self, number: int, snapshot: str) -> None:
        self._append("data", lambda _: {"number": number, "snapshot": snapshot})

    def stop(self, number: int, reason: str) -> None:
        for kind in ("main", "dev"):
            log = Registry(self.path.parent / kind / "trials.jsonl").verify()
            if any(log[seq]["body"].get("forward") == number for seq in _done(log)):
                raise ValueError(
                    f"forward test {number} has traded its days already, so it can't be stopped "
                    "any more. Run the replay again to get its answer"
                )
        self._append("stop", lambda _: {"number": number, "reason": reason})

    def answer(self, body: Mapping[str, Any]) -> None:
        self._append("answer", lambda _: body)


def tests(registry: Path) -> list[ForwardTest]:
    """Every forward test in the order of the numbers, or ValueError if the log is damaged."""
    return _tests(Forward(registry / "forward.jsonl").verify())


def _tests(entries: Iterable[Mapping[str, Any]]) -> list[ForwardTest]:
    found: list[ForwardTest] = []
    for e in entries:
        event, body = e["event"], e["body"]
        if event == "lock":
            found.append(ForwardTest(body, e["time"], e["hash"]))
            continue
        test = found[body["number"] - 1]
        if event == "data":
            test.data = body
        elif event == "stop":
            test.stop, test.stopped = body, e["time"]
        else:
            test.answers.append(body)
    return found


def _misfit(body: Any, shape: Shape, name: str = "the body") -> str:
    if not isinstance(body, dict) or set(body) != set(shape):
        return f"{name} must have the keys {', '.join(shape)}, and no others"
    for key, good in shape.items():
        if isinstance(good, Mapping):
            if problem := _misfit(body[key], good, key):
                return problem
        elif not good(body[key]):
            return f"{key} can't be {body[key]!r}"
    return ""


def _problem(entry: Mapping[str, Any], before: Sequence[ForwardTest]) -> str:
    """What is wrong with this entry after those tests, or nothing."""
    event, body = entry["event"], entry["body"]
    if not isinstance(event, str) or event not in SHAPES:
        return f"{event!r} is nothing that happens to a forward test"
    if problem := _misfit(body, SHAPES[event]):
        return problem
    try:
        time = datetime.strptime(entry["time"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except TypeError, ValueError:
        return f"{entry['time']!r} is no time"
    number = body["number"]
    if event == "lock":
        if number != len(before) + 1:
            return f"the next forward test is number {len(before) + 1}, not {number}"
        return _locked(body, time, before)
    if number > len(before):
        return f"there is no forward test {number}"
    test = before[number - 1]
    if test.stop:
        return f"forward test {number} was stopped"
    if event == "answer":
        return _answered(body, test)
    if event == "stop":
        # Also not after an answer that doesn't decide: by then its result was seen.
        return (
            f"forward test {number} has an answer, so it can't be stopped" if test.answers else ""
        )
    if test.data:
        return f"forward test {number} has its data already"
    if time < _midnight(last := test.lock["days"][1]) + DAY:
        return f"the last day of forward test {number}, {last}, isn't over (UTC)"
    return ""


def _locked(lock: Mapping[str, Any], time: datetime, before: Sequence[ForwardTest]) -> str:
    kind, s, (first, last) = lock["kind"], lock["strategy"], lock["days"]
    try:
        strategy = parse(s["source"])
    except ValueError as e:
        return f"the strategy can't be read: {e}"
    if still := [name for name, tree in strategy.lets if tree[0] == "??"]:
        return (
            f"the value of {', '.join(still)} is still open (??). Write a number in its place, and "
            "run one practice backtest with that text"
        )
    config = lock["config"]
    if (strategy.name, strategy.hash()) != (s["name"], s["dsl"]):
        return "name or hash of the strategy are not those of its text"
    if strategy.timeframe != config["timeframe"]:
        return f"the strategy trades {strategy.timeframe} candles, not {config['timeframe']}"
    if kind == "rehearsal":
        if lock["mark"] is not None:
            return "a rehearsal has no mark"
    elif lock["mark"] is None:
        return "a real test needs a mark"
    elif not lock["made_up"]:
        year = first[:4]
        real = [t.lock for t in before if t.lock["kind"] == "real" and not t.lock["made_up"]]
        if sum(r["days"][0][:4] == year for r in real) >= MOST.get(year, math.inf):
            return (
                f"there are {MOST[year]} real tests that start in {year}, and no more are allowed "
                "(D-046). A stopped one counts too"
            )
    if last != str(_last(kind, date.fromisoformat(first))):
        return f"a {kind} test from {first} on can't end on {last}"
    if time >= _midnight(first):
        return f"its first day, {first}, has begun (UTC). Choose a later one"
    needs = lock["data_from"]
    if needs < OPENS:
        earliest = HOLDOUT_END + (_midnight(first) - _midnight(needs))
        return (
            f"it needs candles from {needs} on, and all days before {OPENS} are closed (D-036). "
            f"The first day can be {earliest:%Y-%m-%d} at the earliest"
        )
    return "" if needs < first else "it must have candles from before its first day"


def _answered(body: Mapping[str, Any], test: ForwardTest) -> str:
    number, lock = body["number"], test.lock
    if not test.data:
        return f"forward test {number} has no data yet"
    if body["snapshot"] != test.data["snapshot"]:
        return f"forward test {number} has other data: snapshot {test.data['snapshot']}"
    if (body["answer"] == "REHEARSAL") != (lock["kind"] == "rehearsal"):
        return f"a {lock['kind']} test can't have the answer {body['answer']}"
    if body["answer"] == "PASS" and lock["made_up"]:
        return "made-up data can never have a PASS (Rule I2)"
    if body["answer"] == "PASS":
        mark, chance = lock["mark"], body["luck"]
        good = body["profit"] > 0 and body["trades"] >= mark["trades"] and chance is not None
        if not good or chance > mark["luck"]:
            return "a PASS must meet its mark, and these figures don't"
    if body["decides"] and any(a["decides"] for a in test.answers):
        return f"forward test {number} has its answer already"
    if body["decides"] and body["code"] != lock["code"]:
        return "only the locked version of the code decides"
    return ""


def _done(log: Sequence[Mapping[str, Any]]) -> set[int]:
    """The runs of a trial registry that have a result."""
    ends = [e["body"] for e in log if e["event"] == "finish"]
    return {b["trial"] for b in ends if b["status"] == "ok"}


def _midnight(day: str) -> datetime:
    return datetime.fromisoformat(day).replace(tzinfo=UTC)


def _last(kind: str, first: date) -> date:
    """The last day of a test, included."""
    if kind == "rehearsal":
        return first + (REHEARSAL - 1) * DAY
    return first.replace(year=first.year + 1) - DAY


def code_hash(root: Path) -> str:
    """Hash of the code that decides, in this project folder. Windows and Linux end their lines in
    different ways, so that doesn't count."""
    files = [root / name for name in FILES]
    for name in DECIDES:
        folder = root / "src" / "valain" / name
        found = [p for p in folder.rglob("*") if p.suffix in (".py", ".json")]
        if not found:
            raise ValueError(f"there is no code in {folder}. Run this in the project folder")
        files += found
    hashes = {
        p.relative_to(root).as_posix(): _hash(p.read_bytes().replace(b"\r\n", b"\n")) for p in files
    }
    return _hash(trials._canonical(hashes))


def _commit(root: Path) -> str:
    """The commit that has the code that decides as it is now, or ValueError if there is none."""

    def git(*args: str) -> str:
        command = ["git", "-C", str(root), *args]
        try:
            ran = subprocess.run(command, capture_output=True, text=True, check=True)
        except (OSError, subprocess.CalledProcessError) as e:
            why = (getattr(e, "stderr", "") or str(e)).strip()
            raise ValueError(f"git can't say whether the code in {root} is committed: {why}") from e
        return ran.stdout.strip()

    paths = [f"src/valain/{name}" for name in DECIDES]
    if changed := git("status", "--porcelain", "--", *paths, *FILES):
        raise ValueError(
            "no commit has the code as it is now, so nobody could get back to the version that "
            f"decides. Commit these files first, or undo the changes:\n{changed}"
        )
    return git("rev-parse", "HEAD")


def _published(home: Path) -> dict[str, str] | None:
    """The fingerprints on the public page and the commit beside each, or None without a page."""
    try:
        text = (home / PAGE).read_text("utf-8")
    except FileNotFoundError:
        return None
    return dict(re.findall(r"^\|.*\| `([0-9a-f]{64})` \| `([0-9a-f]{40})` \|$", text, re.M))


def _hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def chance(sharpe: float, days: int, luck: float = LUCK) -> float:
    """How likely a test of so many days has at most this chance of luck, if this Sharpe ratio per
    year is all skill."""
    return NORMAL.cdf(sharpe * math.sqrt(days / 365) - NORMAL.inv_cdf(1 - luck))


# The commands. They import the engine and the jobs only when they run: those need the backup, and
# the backup needs this log.


def _lock(args: argparse.Namespace) -> None:
    from valain import engine
    from valain.jobs.work import listing
    from valain.registry.backup import _put

    home, first = args.home, args.first
    if args.kind == "real" and MARK is None:
        raise ValueError(NO_MARK)
    s = parse(_text_of(args.file))
    markets, tiers = listing(home)
    # As for a job: a table with delisted coins isn't the engine's own (D-026).
    run = engine.default(markets, tiers if tiers.name != "margin-tiers.json" else None)
    log = Forward(home / "registry" / "forward.jsonl")
    body = {
        "number": len(tests(home / "registry")) + 1,
        "kind": args.kind,
        "made_up": args.made_up,
        "strategy": {
            "name": s.name,
            "source": s.source,
            "dsl": s.hash(),
            "file": _hash(generate(s).encode("utf-8")),  # as codegen.write() saves it
        },
        "config": {
            "pairs": args.coins,
            "timeframe": s.timeframe,
            "max_open_trades": args.open_trades,
            "stake_amount": args.stake,
            "wallet": args.wallet,
        },
        "days": [str(first), str(_last(args.kind, first))],
        "data_from": f"{_midnight(str(first)) - lead(s):%Y-%m-%d}",
        "mark": MARK if args.kind == "real" else None,
        "engine": run.name(),
        "markets": _hash(markets.read_bytes()),
        "tiers": _hash(tiers.read_bytes()),
        "code": code_hash(ROOT),
        "author": args.author,
        "salt": secrets.token_hex(16),
    }
    if problem := log.refused(body):
        raise ValueError(problem)
    _check_coins(args.coins, _midnight(str(first)), args.made_up)
    _check_practised(home, class_name(s), body)
    found = _practice_result(home, body)
    sharpe = found[1]["sharpe"] if found else None
    if args.kind == "real" and sharpe is None:
        raise ValueError(
            f"{home / 'reports' / 'practice'} has no result with a Sharpe ratio for this text, "
            "these coins and this money, so nobody could say how likely a PASS is. Run the "
            "practice backtest again"
        )
    shown, locked = _published(home), [t.hash for t in tests(home / "registry")]
    if shown is not None and [*shown] != locked:
        raise ValueError(
            f"{home / PAGE} doesn't have the same fingerprints as the record, which has "
            f"{', '.join(locked) or 'none'}. Get the newest version of the page, or add the row "
            "that is missing. If the record lost a line, put its copy back from the backup"
        )
    commit = _commit(ROOT)
    print("\n".join(_summary(body, found)))
    if not args.go:
        print("\nNothing was written. To lock it, run the same command again with --go at the end.")
        return
    for table in (markets, tiers):  # `make margin-tiers` writes over its file
        raw = table.read_bytes()
        _put(raw, home / TABLES / f"{_hash(raw)}.json")
    fingerprint = log.lock(body)
    print(f"\nLocked. The fingerprint is {fingerprint}")
    _publish(home, body, fingerprint, commit)
    _back_up(home)


def _text_of(file: Path) -> str:
    """The rules in a text file, or those of a saved practice result: there they are letter by
    letter the ones that were tried."""
    try:
        text = file.read_text("utf-8-sig")
        return str(json.loads(text)["strategy"]["source"]) if file.suffix == ".json" else text
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError) as e:
        raise ValueError(
            f"{file} has no rules that can be read ({e!r}). Give a saved practice result, "
            "reports/practice/NAME.json, or a text file in UTF-8"
        ) from e


def _check_coins(coins: Sequence[str], first: datetime, made_up: bool) -> None:
    lives = universe()
    for coin in coins:
        periods = lives.get(coin, ())
        if made_up and not periods:
            continue
        if not any(p.listed <= first and (not p.delisted or first < p.delisted) for p in periods):
            raise ValueError(
                f"{coin} doesn't trade on {first:%Y-%m-%d}: it is delisted, or not in "
                "src/valain/data_guard/universe.json"
            )
        if not made_up and periods[0].listed >= EXAM_START:
            raise ValueError(
                f"{coin} has no practice days: it was listed on {periods[0].listed:%Y-%m-%d}, and "
                f"they end on {EXAM_START - DAY:%Y-%m-%d} (D-033)"
            )


def _check_practised(home: Path, name: str, lock: Mapping[str, Any]) -> None:
    """The same file must have had a practice backtest with these settings, and passed the gates."""
    from valain.engine.base import _check_gates

    folder = home / "registry" / ("dev" if lock["made_up"] else "main")
    file, config = lock["strategy"]["file"], lock["config"]
    log = Registry(folder / "trials.jsonl").verify()
    if log and log[-1]["time"] > (now := f"{trials.now():%Y-%m-%dT%H:%M:%SZ}"):
        raise ValueError(f"it is {now}, and the last run was at {log[-1]['time']}. Set the clock")
    done = _done(log)
    # The engine has the hash of the market list in its name: the coins have worked with that one.
    wanted, others = {"file": file, "engine": lock["engine"], **config}, set()
    for e in log:
        if e["seq"] not in done or (b := e["body"])["kind"] != "backtest":
            continue
        if not lock["made_up"] and b["timerange"][1] > f"{EXAM_START:%Y-%m-%dT%H:%M:%SZ}":
            continue
        had = {"file": b["strategy"].get("sha256"), "engine": b.get("engine"), **b["config"]}
        if had == wanted:
            break
        if b["strategy"].get("name") == name:
            text = "another text, perhaps only in a comment or at a line end"
            different = [k for k in wanted if had.get(k) != wanted[k]]
            others.add(", ".join(text if k == "file" else f"{k} {had.get(k)}" for k in different))
    else:
        tried = "".join(f"\n- it was tried with: {x}" for x in sorted(others))
        raise ValueError(
            f"{folder / 'trials.jsonl'} has no finished practice backtest of {name} with exactly "
            f"this text, these coins in this order, this money and this market list.{tried}\nRun "
            "one first, or give the saved result in reports/practice as the file"
        )
    trial = {"strategy": {"name": name, "sha256": file}, "config": config}
    _check_gates(Registry(folder / "bias.jsonl"), trial, must_pass=True)


def _practice_result(home: Path, lock: Mapping[str, Any]) -> tuple[str, Mapping[str, Any]] | None:
    """The newest saved result with this text, coins and money: its name, and what it says after
    real costs."""
    from valain.validation.verdict import REAL_COSTS

    config, found = lock["config"], []
    for path in (home / "reports" / "practice").glob("*.json"):
        try:
            doc = json.loads(path.read_text("utf-8"))
            same = {k: doc["settings"][k] for k in config} == config
            same &= doc["strategy"]["source"] == lock["strategy"]["source"]
            if same and doc["made_up"] == lock["made_up"]:
                costs = next(c for c in doc["costs"] if c["name"] == REAL_COSTS)
                found.append((doc["saved"], path.stem, {**costs, "days": doc["days"]}))
        except Exception:  # one odd file must not hide all the others, as in practice.overview()
            continue
    return max(found, key=lambda f: f[:2])[1:] if found else None


def _summary(lock: Mapping[str, Any], found: tuple[str, Mapping[str, Any]] | None) -> list[str]:
    """What would be locked, in plain words."""
    from valain.validation.verdict import MAX_FLAGGED

    config, (first, last) = lock["config"], lock["days"]
    length = (_midnight(last) - _midnight(first)).days + 1
    lines = [
        f"Forward test {lock['number']}: {_kind(lock)} of {lock['strategy']['name']}",
        f"Days: {first} to {last}, {length} days (UTC). It needs candles from {lock['data_from']}.",
        f"Coins: {', '.join(config['pairs'])}, {config['timeframe']} candles.",
        f"Money: {config['wallet']:,.10g} USDT in the wallet, {config['stake_amount']:,.10g} USDT "
        f"per trade, at most {config['max_open_trades']} open trades.",
        f"Written by: {lock['author']}",
        f"Engine: {lock['engine']}",
        "Rules, with all their values:",
        *(f"    {line}" for line in lock["strategy"]["source"].strip().splitlines()),
    ]
    if mark := lock["mark"]:
        lines += [
            f"Mark: money earned after real costs, a chance of luck of at most {mark['luck']:.1%}, "
            f"at least {mark['trades']} trades, and at most {MAX_FLAGGED:.0%} of them flagged by "
            "the cost stress."
        ]
        if mark["stop"]:
            lines += ["It must also pass if one more trade had lost its full stop."]
    else:
        lines += ["Mark: none. A rehearsal tests Valain, not the strategy, and is never a PASS."]
    unknown = "So how likely a PASS would be isn't known."
    if not found:
        return [*lines, f"Practice: no saved result with this text, coins and money. {unknown}"]
    name, c = found
    lines += [
        f"Practice: {name}, {' to '.join(c['days'])}: {c['trades']:,} trades, {c['profit']:,.2f} "
        "USDT after real costs."
    ]
    if c["sharpe"] is None:
        return [*lines, f"It has no Sharpe ratio. {unknown}"]
    luck = mark["luck"] if mark else LUCK
    odds = f"{100 * chance(c['sharpe'], length, luck):.0f} of 100 tests of {length} days"
    return [
        *lines,
        f"Its Sharpe ratio is {c['sharpe']:.2f} per year. If all of that were skill, about {odds} "
        f"would pass, with {luck:.1%} luck allowed. Practice results look better than they are, so "
        "expect fewer.",
    ]


def _kind(lock: Mapping[str, Any]) -> str:
    kind = "rehearsal" if lock["kind"] == "rehearsal" else "real test"
    return f"{kind} on made-up data" if lock["made_up"] else kind


def _publish(home: Path, lock: Mapping[str, Any], fingerprint: str, commit: str) -> None:
    """The row for the page on GitHub. The line is written, so nothing here may look like a "no"."""
    first, last = lock["days"]
    row = f"| {lock['number']} | {_kind(lock)} | {first} | {last} | `{fingerprint}` | `{commit}` |"
    page = home / PAGE
    print(row)
    try:
        text = page.read_text("utf-8").rstrip()  # an empty line would end the table
        page.write_text(f"{text}\n{row}\n", "utf-8", newline="\n")
        print(f"This row was added to {page}.")
    except (OSError, ValueError) as e:
        print(f"Add this row at the end of {page} yourself. It could not be done here: {e}")
    here = f"{_midnight(first).astimezone():%Y-%m-%d %H:%M}"
    print(
        f"Now put it on GitHub before {first}, 00:00 UTC ({here} on the clock of this "
        "PC). Only the time of that push proves that the rules are older "
        f"than the days. From {home}:\n\n"
        f"    git add {PAGE.as_posix()}\n"
        f'    git commit -m "Forward test {lock["number"]}"\n'
        "    git push\n"
    )


def _back_up(home: Path) -> None:
    """As the runner does after a job."""
    from valain.jobs.__main__ import LAST, _told
    from valain.registry.backup import Backup

    backup = Backup(home)
    backup.patience = LAST
    print("Backup:", _told(backup.state()))


def _stop(args: argparse.Namespace) -> None:
    if not args.go:
        print(
            f"Nothing was written. Forward test {args.number} would be stopped for good, and a "
            "real one keeps its place in its year. To do that, add --go at the end."
        )
        return
    Forward(args.home / "registry" / "forward.jsonl").stop(args.number, args.why)
    print(f"Forward test {args.number} is stopped for good. It stays in the list.")
    _back_up(args.home)


def _list(args: argparse.Namespace) -> None:
    entries = Forward(args.home / "registry" / "forward.jsonl").verify()
    for t in _tests(entries):
        name = f"{_kind(t.lock)} of {t.lock['strategy']['name']}"
        print(f"{t.lock['number']}. {name}, {' to '.join(t.lock['days'])}: {t.state}")
        print(f"   Locked {t.time}, fingerprint {t.hash}")
        if t.stop:
            print(f"   Stopped {t.stopped}: {t.stop['reason']}")
        for a in t.answers:
            print(f"   {a['answer']}{'' if a['decides'] else ' (does not decide)'}: {a['reason']}")
    print(f"OK: {len(_tests(entries))} forward tests")
    print(f"head: {entries[-1]['hash'] if entries else GENESIS}")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Forward tests: lock one, stop one, or list them.")
    ways = ap.add_subparsers(required=True)
    lock = ways.add_parser("lock", help="show what would be locked; with --go, lock it")
    lock.add_argument("file", type=Path, help="reports/practice/NAME.json, or the rules as text")
    lock.add_argument("--kind", choices=("rehearsal", "real"), required=True)
    lock.add_argument("--coins", nargs="+", required=True, metavar="COIN", help="e.g. BTCUSDT")
    lock.add_argument("--first", type=date.fromisoformat, required=True, help="e.g. 2027-02-01")
    lock.add_argument("--wallet", type=float, required=True, help="USDT")
    lock.add_argument("--stake", type=float, required=True, help="USDT per trade")
    lock.add_argument("--open-trades", type=int, required=True, help="the most at the same time")
    lock.add_argument("--author", required=True, help="who wrote the idea, you or which AI model")
    lock.add_argument("--made-up", action="store_true", help="only to test Valain on made-up data")
    lock.add_argument("--go", action="store_true", help="write it down. It can't be changed later")
    lock.set_defaults(do=_lock)
    stop = ways.add_parser("stop", help="end a test without an answer")
    stop.add_argument("number", type=int)
    stop.add_argument("--why", required=True)
    stop.add_argument("--go", action="store_true", help="write it down. It can't be undone")
    stop.set_defaults(do=_stop)
    every = ways.add_parser("list", help="every test, stopped ones too")
    every.set_defaults(do=_list)
    for way in (lock, stop, every):
        way.add_argument("--home", type=Path, default=ROOT, help="project folder")
    args = ap.parse_args(argv)
    args.home = args.home.resolve()
    try:
        if not args.home.is_dir():
            raise ValueError(f"there is no folder {args.home}")
        args.do(args)
    except (OSError, ValueError) as e:
        print(f"ERROR: {e}")
        return 1
    return 0


if __name__ == "__main__":
    for out in (sys.stdout, sys.stderr):
        if isinstance(out, io.TextIOWrapper):  # a file or a pipe on Windows may not know "≥"
            out.reconfigure(errors="replace")
    raise SystemExit(main())
