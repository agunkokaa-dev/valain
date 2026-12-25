"""The practice page (P9.4): every trade of a practice result on candles, in one HTML file, and the
result as JSON beside it. Both are local only: they hold prices of the snapshot (Rule D5).

No exam day and no day of the holdout of real data is ever drawn (D-033): chart() refuses before it
reads a price. Like the report page, it needs no server and no network, and all text is escaped.
Rules and limits: docs/spec/practice.md.
"""

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from itertools import chain, pairwise
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import polars as pl

from valain.costs.data import read
from valain.costs.fragility import Repriced, levels
from valain.data_guard.holdout import EXAM_START, HOLDOUT_START
from valain.data_guard.listing import decimals
from valain.data_guard.quality import PRICES, STEP
from valain.dsl.codegen import tuned
from valain.dsl.parser import Strategy
from valain.engine.base import Config, Timerange, is_real
from valain.registry.trials import Registry
from valain.validation import honest
from valain.validation import page as page_of_a_verdict
from valain.validation.dsr import count_trials
from valain.validation.lines import lines, text, values
from valain.validation.page import STYLE, _n, _script, _t, _table, html
from valain.validation.verdict import Priced, Verdict, cost_stress, results

MAX_BYTES = 10_000_000  # of a page
ROOM = 2_000_000  # numbers in the candles and lines, to begin with: about 7 MB
AROUND = (60, 30, 10)  # candles of the strategy's own size before and after a trade
ROUGH = (60, 240, 1440)  # minutes: larger candles for the time between the trades
MAX_TRADES = 20_000  # on the page; the JSON has all
MAX_LINES = 6  # as many colours as can be told apart
DAY = timedelta(days=1)
EXITS = {
    "exit_signal": "exit rule",
    "stop_loss": "stop",
    "liquidation": "liquidated",
    "delisted": "delisted",
    "force_exit": "end of the period",
}


@dataclass(frozen=True)
class Part:
    """Days that were traded with one set of values: a whole backtest, or one test window."""

    days: Timerange
    strategy: Strategy
    params: Mapping[str, float]


def trades(priced: Iterable[Repriced], s: Strategy) -> list[dict[str, Any]]:
    """What a person wants to know of each trade. Times and prices as the engine traded them, the
    profit after real costs. flag: how it would have ended another way at real costs."""
    found = []
    for r in priced:
        t = r.trade
        stop, target = levels(t, s)
        ended = EXITS.get(t.exit_reason, t.exit_reason)
        if t.exit_reason == "roi":  # the engine's word for two things (dsl.md §2)
            late = s.max_hold is not None and t.close_time - t.open_time >= timedelta(
                minutes=s.max_hold
            )
            ended = "longest time" if late else "take-profit"
        found.append(
            {
                "pair": t.pair,
                "side": "short" if t.is_short else "long",
                "opened": f"{t.open_time:%Y-%m-%dT%H:%MZ}",
                "closed": f"{t.close_time:%Y-%m-%dT%H:%MZ}",
                "amount": t.amount,
                "open_price": t.open_price,
                "close_price": t.close_price,
                "stop": stop,
                "take_profit": target,
                "exit": ended,
                "profit": r.profit,
                "flag": r.change,
            }
        )
    return found


def chart(
    config: Config, parts: Sequence[Part], done: Sequence[Mapping[str, Any]], room: int = ROOM
) -> dict[str, Any]:
    """The candles and price lines of the page, and what was left out. done: from trades().

    room: how many numbers they may hold. With too many candles, those of the strategy's own size
    are only there around the trades, and larger ones in between.
    """
    start, end = _allowed(config, parts, done)
    every = lines(parts[0].strategy)
    drawn, step = every[:MAX_LINES], STEP[config.timeframe] // 60_000
    wide = len(PRICES) + len(drawn)
    tables = {pair: _candles(config, pair, parts, drawn) for pair in config.pairs}
    held: dict[str, list[tuple[int, int]]] = {pair: [] for pair in config.pairs}
    for t in done:
        held[t["pair"]].append((_minute(t["opened"]), _minute(t["closed"])))
    left_out = []
    if len(every) > len(drawn):
        names = ", ".join(map(text, every[MAX_LINES:]))
        left_out += [f"Only {MAX_LINES} price lines are drawn. Not drawn: {names}."]

    fine: dict[str, list[tuple[int, int]]] = {}  # rows of the table, from and up to
    rough = 0
    if sum(map(len, tables.values())) * wide <= room:
        fine = {pair: [(0, len(df))] for pair, df in tables.items()}
    else:
        larger = [m for m in ROUGH if m > step]
        days = sum((len(df) * step) for df in tables.values())
        rough = next((m for m in larger if days / m * wide <= room / 2), larger[-1])
        most = (room - days / rough * wide) / wide  # candles of the strategy's own size
        shown = 0
        for around in AROUND:
            fine, shown = _around(tables, held, around * step, rough, most)
            if shown == len(done):
                break
        size = {60: "1-hour", 240: "4-hour", 1440: "daily"}[rough]
        note = (
            f"The {config.timeframe} candles are only there around the trades: {around} before and "
            f"after each entry and exit. In between there are {size} candles."
        )
        if shown < len(done):
            note += f" The last {len(done) - shown:,} of {len(done):,} trades only have those."
        left_out += [note]
    coins = []
    for pair, df in tables.items():
        digits = decimals(pl.concat([df[c] for c in PRICES])) if len(df) else 0
        whole = df.with_columns(
            (pl.exclude("time") * 10**digits).round().cast(pl.Int64), time=pl.col("time") // 60_000
        )
        coins.append(
            {
                "pair": pair,
                "digits": digits,
                "fine": [r for a, b in fine[pair] for r in _packed(whole[a:b], step)],
                "rough": _packed(_larger_candles(whole, rough), rough) if rough else [],
            }
        )
    return {
        "timeframe": config.timeframe,
        "step": step,
        "rough": rough,
        "days": [int(start.timestamp()) // 60, int(end.timestamp()) // 60],
        "parts": [
            [
                int(p.days.start.timestamp()) // 60,
                ", ".join(f"{k[2:]} = {v:.10g}" for k, v in p.params.items()),
            ]
            for p in parts
        ],
        "lines": [text(tree) for tree in drawn],
        "coins": coins,
        "left_out": left_out,
    }


def _allowed(
    config: Config, parts: Sequence[Part], done: Sequence[Mapping[str, Any]]
) -> tuple[datetime, datetime]:
    """The first and last moment of the parts. Refuses what must never be in a file."""
    start, end = parts[0].days.start, max(p.days.end for p in parts)
    if is_real(config.snapshot) and end > EXAM_START:
        raise ValueError(
            f"no candles of real data from {EXAM_START:%Y-%m-%d} on are drawn: the days up to "
            f"{HOLDOUT_START - DAY:%Y-%m-%d} are exam days, and then comes the holdout (D-033)"
        )
    if any(_minute(t["closed"]) * 60 > end.timestamp() for t in done):
        raise ValueError(f"a trade ends after {end:%Y-%m-%d %H:%M}, when these days are over")
    return start, end


def _filled(df: pl.DataFrame, step: int) -> pl.DataFrame:
    """As the engine sees it: a pause in the data is filled with candles at the last close."""
    if df.is_empty() or df["time"][-1] - df["time"][0] == (len(df) - 1) * step:
        return df
    every = pl.int_range(df["time"][0], df["time"][-1] + 1, step, dtype=pl.Int64, eager=True)
    return (
        pl.DataFrame({"time": every})
        .join(df, on="time", how="left", maintain_order="left")
        .with_columns(pl.col("close").forward_fill())
        .with_columns(pl.col("open", "high", "low").fill_null(pl.col("close")))
    )


def _candles(config: Config, pair: str, parts: Sequence[Part], trees: tuple[Any, ...]) -> Any:
    """time, the prices and each line (l0, l1, ...) in the days of the parts."""
    own = {k: read(config, pair, f"{k}-futures", PRICES) for k in {config.timeframe, "1h"}}
    kinds = {k: _filled(df, STEP[k]) for k, df in own.items()}
    found = []
    for part in parts:
        a, b = (int(t.timestamp() * 1000) for t in (part.days.start, part.days.end))
        # An average on the strategy's own candles can hold 1h values, so those start earlier still.
        warmup, first = part.strategy.warmup, a
        starts = {}
        for k in (config.timeframe, "1h"):
            starts[k] = first = first - (warmup.get(k, 0) + 2) * STEP[k]
        base, hour = (
            kinds[k].filter(pl.col("time") >= starts[k], pl.col("time") < b)
            for k in (config.timeframe, "1h")
        )
        columns = {
            f"l{i}": x for i, x in enumerate(values(trees, part.strategy, base, hour))
        }  # fmt: skip
        found.append(base.with_columns(**columns).filter(pl.col("time") >= a))
    return pl.concat(found).join(own[config.timeframe], on="time", how="semi")


def _around(
    tables: Mapping[str, pl.DataFrame],
    held: Mapping[str, Sequence[tuple[int, int]]],
    margin: int,
    rough: int,
    most: float,
) -> tuple[dict[str, list[tuple[int, int]]], int]:
    """The rows around each trade, in order of time, until there are `most`; and for how many
    trades. They begin and end with a larger candle, so that the two fit together."""
    rows: dict[str, list[tuple[int, int]]] = {pair: [] for pair in tables}
    times = {pair: df["time"] // 60_000 for pair, df in tables.items()}
    spent = shown = 0
    for opened, closed, pair in sorted((a, b, pair) for pair, x in held.items() for a, b in x):
        spans = [(opened - margin, closed + margin)]
        if closed - opened > 4 * margin:  # the middle of a long trade says little
            spans = [(t - margin, t + margin) for t in (opened, closed)]
        there, end = len(rows[pair]), rows[pair][-1:]
        for a, b in spans:
            first = times[pair].search_sorted(a // rough * rough)
            last = times[pair].search_sorted((b // rough + 1) * rough)
            # Entries come in order of time, so only the end of what is there can overlap. The part
            # around a late exit can lie further on: then what is between is filled as well.
            if rows[pair] and first <= rows[pair][-1][1]:
                before = rows[pair].pop()
                spent -= before[1] - before[0]
                first, last = min(first, before[0]), max(last, before[1])
            rows[pair].append((first, last))
            spent += last - first
        if spent > most:  # this one has to do without them
            rows[pair][max(0, there - 1) :] = end
            break
        shown += 1
    return rows, shown


def _larger_candles(df: pl.DataFrame, minutes: int) -> pl.DataFrame:
    return (
        df.group_by((pl.col("time") // minutes * minutes).alias("time"), maintain_order=True)
        .agg(
            pl.col("open").first(),
            pl.col("high").max(),
            pl.col("low").min(),
            pl.exclude("time", "open", "high", "low").last(),
        )
        .select(df.columns)
    )


def _packed(df: pl.DataFrame, step: int) -> list[dict[str, Any]]:
    """Runs of candles without a gap. t: when the first one opens, in minutes. c: four numbers per
    candle, in price steps: the open less the close before it, the high above and the low below the
    body, the close less the open. l: each line, less its value before."""
    if df.is_empty():
        return []
    top, bottom = pl.max_horizontal("open", "close"), pl.min_horizontal("open", "close")
    times = df["time"].to_list()
    cuts = [0, *(i for i, (a, b) in enumerate(pairwise(times), 1) if b - a != step), len(times)]
    found = []
    for a, b in pairwise(cuts):
        run = df[a:b]
        candles = run.select(
            pl.col("open") - pl.col("close").shift(1).fill_null(0),
            high=pl.col("high") - top,
            low=bottom - pl.col("low"),
            close=pl.col("close") - pl.col("open"),
        )
        found.append(
            {
                "t": times[a],
                "c": list(chain.from_iterable(candles.iter_rows())),
                "l": [
                    (x - x.forward_fill().shift(1).fill_null(0)).to_list()
                    for x in run.iter_columns()
                    if x.name not in ("time", *PRICES)
                ],
            }
        )
    return found


def _minute(time: str) -> int:
    return int(datetime.fromisoformat(time).timestamp()) // 60


def page(doc: Mapping[str, Any], drawn: Mapping[str, Any]) -> str:
    """The HTML for a result and its chart()."""
    name, kind = doc["strategy"]["name"], doc["kind"]
    coins = {coin["pair"]: i for i, coin in enumerate(drawn["coins"])}
    done = doc["trades"][:MAX_TRADES]
    exits = sorted({t["exit"] for t in done})
    flags = ["", *sorted({t["flag"] for t in done} - {""})]
    left_out = list(drawn["left_out"])
    if len(doc["trades"]) > len(done):
        left_out += [
            f"The first {len(done):,} of {len(doc['trades']):,} trades are on this page. The "
            "JSON file next to it has all."
        ]
    data = {
        **{k: v for k, v in drawn.items() if k != "left_out"},
        "exits": exits,
        "flags": flags,
        "trades": [
            [
                *(coins[t["pair"]], int(t["side"] == "short")),
                *(_minute(t["opened"]), _minute(t["closed"])),
                *(t["open_price"], t["close_price"], _short(t["stop"]), _short(t["take_profit"])),
                *(exits.index(t["exit"]), round(t["profit"], 2), flags.index(t["flag"])),
            ]
            for t in done
        ],
    }
    first, last = doc["days"]
    title = f"Practice: {'backtest of' if kind == 'backtest' else 'test trades of'} {name}"
    head = ["", "Coin", "Side", "Opened (UTC)", "Closed (UTC)"]
    numbers = ["Entry", "Exit", "Stop", "Take-profit"]
    parts = [
        f"<h1>{_t(title)}</h1>",
        f'<p class="soft">{_t(first)} to {_t(last)}, {_t(drawn["timeframe"])} candles, '
        f"{_t(', '.join(coins))}</p>",
        *_notes(doc),
        *_result(doc),
        *page_of_a_verdict.honest(doc),
        "<h2>Trades on candles</h2>",
        '<div class="card">\n<div class="row">',
        '<select id="coin" aria-label="Coin"></select>',
        '<button id="before">Trade before</button><button id="after">Next trade</button>',
        '<button id="in">Zoom in</button><button id="out">Zoom out</button>',
        '<button id="left">Earlier</button><button id="right">Later</button>',
        '<button id="whole">All days</button></div>',
        '<p id="one" aria-live="polite">Choose a trade in the list below, or go through them with '
        "the buttons.</p>",
        '<p id="seen" class="soft"></p>',
        '<div id="box"><canvas id="chart" tabindex="0" role="img" aria-label="Candles with the '
        "trades and price lines of the strategy. The table below has every trade. Arrow keys move, "
        'plus and minus zoom."></canvas></div>',
        '<p id="read"></p>',
        "<p>",
        *(
            f'<span class="key" style="--k:var(--l{i})">{_t(line)}</span>'
            for i, line in enumerate(drawn["lines"])
        ),
        "</p>",
        '<p class="soft">&#9651; long, &#9661; short, &#10005; exit. Dashed: stop (red) and '
        "take-profit (green). A hollow candle closed higher than it opened, a full one lower. The "
        "lines are the prices in the strategy's rules, at the close of each candle.</p>",
        "</div>",
        "<noscript><p>The chart and the list need JavaScript. The JSON file next to this page has "
        "every trade.</p></noscript>",
        f"<h3>Left out</h3><ul>{''.join(f'<li>{_t(x)}</li>' for x in left_out)}</ul>"
        if left_out
        else "<p>Nothing was left out: every candle and trade of these days is here.</p>",
        "<h2>All trades</h2>",
        "<p>Entry and exit are the prices at which the engine traded. Stop and take-profit are "
        "worked out from the entry; the engine rounds them. The result is after real costs, in "
        "USDT. The last column says if a trade would have ended another way at real costs.</p>",
        '<div class="row"><select id="which" aria-label="Trades of"><option value="all">All coins'
        '</option></select><button id="back">Back</button><button id="next">Next</button>'
        '<span id="page" class="soft"></span></div>',
        '<div class="wide">',
        _table([*head, *map(_n, numbers), "Ended by", _n("Result"), "At real costs"], []).replace(
            "<tbody>", '<tbody id="rows">'
        ),
        "</div>",
        *_record(doc),
        f'<script type="application/json" id="data">{_script(data)}</script>',
    ]
    made_up = "Made-up data: " if doc["made_up"] else ""
    style, script = (Path(__file__).with_suffix(x).read_text("utf-8") for x in (".css", ".js"))
    return html(made_up + title, parts, STYLE + style, script)


def _short(price: float | None) -> float | None:
    """Ten digits are more than any price has."""
    return None if price is None else float(f"{price:.10g}")


def _notes(doc: Mapping[str, Any]) -> list[str]:
    notes = [
        "<b>Made-up data.</b> A test run. It says nothing about the strategy (Rule I2)."
        if doc["made_up"]
        else "<b>Practice.</b> An idea may be changed on practice days as often as one likes, "
        "until it fits them. So a good result here proves nothing and is no reason to trade."
    ]
    if doc["report"]:
        notes += [
            f"These are the trades of the test windows of a verdict: {_t(doc['answer'])}. The "
            f'checks are in <a href="{_t(doc["report"])}">its report</a>.'
        ]
    return [f'<p class="note">{n}</p>' for n in notes]


def _result(doc: Mapping[str, Any]) -> list[str]:
    rows = [
        [
            _t(c["name"]),
            _n(f"{c['trades']:,}"),
            _n(f"{c['profit']:,.2f}"),
            _n("not calculated" if c["sharpe"] is None else f"{c['sharpe']:.2f}"),
        ]
        for c in doc["costs"]
    ]
    head = ["", *map(_n, ("Trades", "Result (USDT)", "Sharpe ratio per year"))]
    return ["<h2>The result</h2>", _table(head, rows)]


def _record(doc: Mapping[str, Any]) -> list[str]:
    settings = json.dumps(doc["settings"], sort_keys=True)
    source = doc["strategy"]["source"].replace("\r", "").strip()  # as in page.py
    rows = [
        *([_t(k.capitalize()), f"<code>{_t(v)}</code>"] for k, v in doc["hashes"].items()),
        ["Engine", f"<code>{_t(doc['engine'])}</code>"],
        ["Settings", f"<code>{_t(settings)}</code>"],
        ["Attempts counted so far", f"{doc['trials']:,}"],
    ]
    return ["<h2>To check it</h2>", _table(["", ""], rows), f"<pre>{_t(source)}</pre>"]


def of_backtest(
    s: Strategy,
    config: Config,
    days: Timerange,
    normal: Priced,
    double: Priced,
    engine: str,
    margin_tiers: Path,
    log: Path,
) -> tuple[dict[str, Any], list[Part]]:
    """The result of a backtest, as the JSON has it, and its parts. log: its registry."""
    entries = Registry(log).verify()
    defaults = {f"p_{name}": float(str(x[3])) for name, x in s.lets if x[0] == "??"}
    doc = {
        **_common(s, config, "backtest", days),
        "answer": None,
        "report": None,
        "settings": {
            "pairs": list(config.pairs),
            "timeframe": config.timeframe,
            "max_open_trades": config.max_open_trades,
            "stake_amount": config.stake_amount,
            "wallet": config.wallet,
        },
        "hashes": {
            "snapshot": config.snapshot.name,
            "strategy": s.hash(),
            "margin table": hashlib.sha256(margin_tiers.read_bytes()).hexdigest(),
            "registry head": entries[-1]["hash"],
        },
        "engine": engine,
        "trials": count_trials(entries),
        "costs": [{"name": name, **asdict(c)} for name, c in cost_stress(normal, double).items()],
        "trades": trades(normal[0], s),
        "honest": honest.numbers(s, config, dict.fromkeys(config.pairs, days), *normal),
    }
    return doc, [Part(days, s, defaults)]


def of_verdict(v: Verdict, config: Config, report: Path) -> tuple[dict[str, Any], list[Part]]:
    """The test trades of a verdict. report: its file in reports/verdicts/."""
    parts = [Part(x.window.test, tuned(v.strategy, x.params), x.params) for x in v.steps]
    if not parts:
        raise ValueError("no test window was finished, so there is nothing to draw")
    found = results(v)
    doc = {
        **_common(
            v.strategy, config, "verdict", Timerange(parts[0].days.start, parts[-1].days.end)
        ),
        "answer": v.decision()[0],
        "report": f"../verdicts/{report.with_suffix('.html').name}",
        **{key: found[key] for key in ("settings", "hashes", "engine", "costs", "honest")},
        "trials": v.trials,
        "trades": trades([t.trade for t in v.trades], v.strategy),
    }
    return doc, parts


def _common(s: Strategy, config: Config, kind: str, days: Timerange) -> dict[str, Any]:
    return {
        "format": 1,
        "kind": kind,
        "saved": f"{datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ}",
        "strategy": {"name": s.name, "source": s.source},
        "made_up": not is_real(config.snapshot),
        "days": [f"{days.start:%Y-%m-%d}", f"{days.end - DAY:%Y-%m-%d}"],
    }


def save(
    doc: Mapping[str, Any], config: Config, parts: Sequence[Part], folder: Path, name: str
) -> Path:
    """Write NAME.json and NAME.html, never over older ones. Returns the path of the page.

    The JSON file comes first, so that the trades are kept if the page can't be drawn.
    """
    _allowed(config, parts, doc["trades"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.html"
    _new(path.with_suffix(".json"), json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n")
    room, text = ROOM, ""
    while not text or len(text.encode("utf-8")) > MAX_BYTES:
        if not room:
            raise ValueError(f"even with daily candles the page is over {MAX_BYTES:,} bytes")
        text = page(doc, chart(config, parts, doc["trades"], room))
        room = room * 3 // 4
    _new(path, text)
    return path


def _new(file: Path, content: str) -> None:
    with file.open("x", encoding="utf-8", newline="\n") as f:
        f.write(content)


def overview(folder: Path) -> Path:
    """index.html: every result of the folder, newest first. It ranks nothing: whoever picks the
    highest number of many picks the luckiest."""
    # shortcut: it reads every JSON file again, each time. Keep a short list of its own once
    # hundreds of results make that slow.
    folder.mkdir(parents=True, exist_ok=True)
    found, broken = [], []
    for file in folder.glob("*.json"):
        try:
            doc = json.loads(file.read_text("utf-8"))
            found.append((str(doc["saved"]), file.stem, _overview_row(doc, file)))
        except Exception:  # one odd file must not hide all the others
            broken.append(file.name)
    head = ["Saved (UTC)", "Idea", "Days", "Coins", "Data"]
    numbers = ("Trades", "Result (USDT)", "Simply holding (USDT)", "Trials by then")
    parts = [
        "<h1>Practice results</h1>",
        '<p class="note">Newest first. This is no ranking: of many attempts, one always looks good '
        "by luck, and the last column counts them. A good result on practice days proves nothing "
        "and is no reason to trade.</p>",
        '<div class="wide">',
        _table([*head, *map(_n, numbers)], [row for *_, row in sorted(found, reverse=True)]),
        "</div>",
        '<p class="soft">Results are after real costs. Holding: the same coins and days, long, '
        "without leverage, after fees and real funding. The page of each result says with how much "
        "money.</p>",
        f"<p>Could not be read: {_t(', '.join(sorted(broken)))}</p>" if broken else "",
    ]
    path, new = folder / "index.html", folder / f"index.{uuid4().hex}.part"
    text = html("Practice results", parts, STYLE, "")
    try:
        new.write_bytes(text.encode("utf-8", "replace"))
        new.replace(path)  # so that nobody ever sees half a page
    finally:
        new.unlink(missing_ok=True)
    return path


def _overview_row(doc: Mapping[str, Any], file: Path) -> list[str]:
    h = doc["honest"]
    held = h["holding"].get("profit")
    kind = "backtest" if doc["kind"] == "backtest" else f"verdict: {doc['answer']}"
    wrap = '<span style="white-space:normal;overflow-wrap:anywhere">'
    name = _t(doc["strategy"]["name"])
    if file.with_suffix(".html").exists():  # not if it couldn't be drawn
        name = f'<a href="{_t(quote(file.stem))}.html">{name}</a>'
    return [
        _t(doc["saved"][:16].replace("T", " ")),
        f"{wrap}{name}, {_t(kind)}</span>",
        _t(" to ".join(doc["days"])),
        f"{wrap}{_t(', '.join(doc['settings']['pairs']))}</span>",
        "made up" if doc["made_up"] else "real",
        _n(f"{h['trades']:,}"),
        _n(f"{h['result']:,.2f}"),
        _n("not known" if held is None else f"{held:,.2f}"),
        _n(f"{doc['trials']:,}"),
    ]
