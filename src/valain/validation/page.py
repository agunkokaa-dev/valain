"""The report page (P9.3): one verdict as a single HTML file, made from its JSON and nothing else.

It needs no server and no network, and its own policy forbids any. All text in it is escaped: a
strategy is written by somebody else. Every verdict gets one. To make one again:
python -m valain.validation.page reports/verdicts/NAME.json
"""

import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from html import escape
from itertools import accumulate, pairwise
from pathlib import Path
from typing import Any

from valain.validation.dsr import MIN_DAYS
from valain.validation.picks import average, picks

MARKS = {"PASS": "&#10003;", "NOT PROVEN": "&#8211;", "FAIL": "&#10005;", "PRACTICE": "&#8211;"}
GAPS = 10  # listed per coin and file

STYLE = """
:root{color-scheme:light dark;--page:light-dark(#f9f9f9,#0b0b0b);--card:light-dark(#fff,#191919);
--ink:light-dark(#191919,#efefef);--soft:light-dark(#666,#9c9c9c);--grid:light-dark(#e7e7e7,#303030);
--axis:light-dark(#c2c2c2,#474747);
--one:light-dark(#257de0,#338ced);--two:light-dark(#f47230,#e76624);
--minus:light-dark(#ec4647,#eb6263);--ok:light-dark(#006c10,#53c556);--bad:light-dark(#b92527,#f08182)}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.5 system-ui,"Segoe UI",sans-serif}
main{max-width:1080px;margin:auto;padding:24px 16px 64px}
h1{font-size:18px;font-weight:600;margin:0;overflow-wrap:anywhere}
h2{font-size:20px;margin:40px 0 4px}
h3{font-size:16px;margin:24px 0 4px}p{margin:8px 0;max-width:75ch}.soft{color:var(--soft)}
.answer{font-size:clamp(40px,9vw,72px);font-weight:700;line-height:1.1;margin:8px 0}
.answer.PASS{color:var(--ok)}.answer.FAIL{color:var(--bad)}
.why{font-size:20px;max-width:60ch}
.note{border:2px solid var(--ink);border-radius:6px;padding:10px 14px;margin:12px 0;max-width:none}
.card{background:var(--card);border-radius:8px;padding:16px;margin:12px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin:12px 0}
.tiles div{background:var(--card);border-radius:8px;padding:12px 16px}
.tiles b{display:block;font-size:24px;font-weight:600;overflow-wrap:anywhere}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{text-align:left;padding:7px 12px 7px 0;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--soft);font-weight:500}.wide td{white-space:nowrap}
.n{text-align:right;font-variant-numeric:tabular-nums}
.yes{color:var(--ok);white-space:nowrap}.no{color:var(--bad);font-weight:600;white-space:nowrap}
.meter{position:relative;height:8px;min-width:110px;margin-top:7px;border-radius:4px;
background:var(--grid)}
.meter i{position:absolute;inset:0 auto 0 0;border-radius:4px;background:var(--one)}
.meter u{position:absolute;top:-4px;bottom:-4px;border-left:2px solid var(--ink)}
.plot{position:relative;height:300px;margin:12px 0 28px 64px}
.plot svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
.plot path{fill:none;stroke-width:2;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.plot span{position:absolute;font-size:12px;color:var(--soft);white-space:nowrap}
.tick{right:100%;transform:translate(-8px,-50%)}.day{top:100%;padding-top:6px}
.line{position:absolute;left:0;right:0;border-top:1px solid var(--grid)}
.start{border-top:1.5px dashed var(--soft)}
.fall{position:absolute;top:0;bottom:0;background:color-mix(in srgb,var(--minus) 12%,transparent)}
.cross{position:absolute;top:0;bottom:0;border-left:1px solid var(--soft);pointer-events:none}
.tip{position:absolute;top:0;z-index:1;background:var(--card);
border:1px solid var(--axis);border-radius:6px;
padding:6px 10px;font-size:13px;pointer-events:none;white-space:pre}
.key::before{content:"";display:inline-block;width:18px;border-top:3px solid var(--k);
margin-right:6px;vertical-align:middle}.key{display:inline-block;margin-right:18px;font-size:14px;color:var(--soft)}
.bars{display:flex;gap:2px;height:200px;margin:12px 0 4px 64px;position:relative}
.bars>i{flex:1;position:relative}.bars i b{position:absolute;left:50%;width:min(24px,100%);
transform:translateX(-50%)}
.up{background:var(--one);border-radius:4px 4px 0 0}
.down{background:var(--minus);border-radius:0 0 4px 4px}
.part{position:relative;height:14px;min-width:120px;margin-top:4px}
.part b{position:absolute;top:0;bottom:0}.part .up{border-radius:0 4px 4px 0}
.part .down{border-radius:4px 0 0 4px}
.part u{position:absolute;top:-4px;bottom:-4px;border-left:1px solid var(--axis)}
pre{background:var(--card);border-radius:8px;padding:16px;overflow-x:auto;font-size:13px}
code{overflow-wrap:anywhere;font-size:13px}summary{cursor:pointer;padding:6px 0}
@media(max-width:480px){.meter,.roomy{display:none}}
"""

SCRIPT = """{
const plot=document.querySelector('.plot'),data=document.getElementById('days');
if(plot&&data){const rows=JSON.parse(data.textContent),cross=document.createElement('div'),
tip=document.createElement('div');cross.className='cross';tip.className='tip';
cross.hidden=tip.hidden=true;plot.append(cross,tip);let at=rows.length-1;
const two={minimumFractionDigits:2,maximumFractionDigits:2};
const usd=x=>x==null?'not run':x.toLocaleString('en',two)+' USDT';
const show=i=>{at=Math.max(0,Math.min(rows.length-1,i));
const[d,a,b]=rows[at],x=at/Math.max(1,rows.length-1);
cross.hidden=tip.hidden=false;cross.style.left=x*100+'%';
tip.textContent=d+'\\n'+usd(a)+'  after real costs\\n'+usd(b)+'  at double fees';
tip.style.left=x<.5?x*100+'%':'auto';tip.style.right=x<.5?'auto':(1-x)*100+'%'};
const hide=()=>{cross.hidden=tip.hidden=true};
plot.addEventListener('pointermove',e=>{const r=plot.getBoundingClientRect();
show(Math.round((e.clientX-r.left)/r.width*(rows.length-1)))});
plot.addEventListener('pointerleave',hide);plot.addEventListener('blur',hide);
plot.addEventListener('focus',()=>show(at));
plot.addEventListener('keydown',e=>{const s={ArrowLeft:-1,ArrowRight:1}[e.key];
if(s){e.preventDefault();show(at+s*(e.shiftKey?30:1))}})}}
"""


def page(doc: Mapping[str, Any]) -> str:
    """The HTML for what validation.verdict.results() returns."""
    name, answer = doc["strategy"]["name"], doc["answer"]
    final = "" if doc["final"] or doc.get("practice") else " (not final)"
    parts = [
        f"<h1>Verdict on {_t(name)}</h1>",
        f'<p class="soft">Tested days: {" to ".join(map(_t, doc["tested"]))}</p>',
        f'<p class="answer {answer.split()[0]}">{MARKS[answer]} {answer}{final}</p>',
        f'<p class="why">{_t(doc["reason"])}</p>',
        *_notes(doc),
        *_checks(doc),
        *_balance(doc),
        *honest(doc),
        *_windows(doc),
        *_picks(doc),
        *_sources(doc),
        *_attempts(doc),
        *_data(doc),
        *_record(doc),
    ]
    made_up = "Made-up data: " if doc["made_up"] else ""
    return html(f"{made_up}{name}, {answer}{final}", parts, STYLE, SCRIPT)


def html(title: str, parts: Iterable[str], style: str, script: str) -> str:
    """One file that loads nothing. The parts are HTML already, the title isn't."""
    policy = "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
    return "\n".join(
        [
            '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">',
            f'<meta http-equiv="Content-Security-Policy" content="{policy}">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            f"<title>{_t(title)}</title>",
            f"<style>{style}</style>\n</head>\n<body>\n<main>",
            *parts,
            f"</main>\n<script>{script}</script>\n</body>\n</html>\n",
        ]
    )


def _notes(doc: Mapping[str, Any]) -> list[str]:
    notes = []
    if doc["made_up"]:
        notes += ["<b>Made-up data.</b> A test run. It says nothing about the strategy (Rule I2)."]
    if doc["answer"] == "NOT PROVEN":
        notes += [
            "The test days earned money after real costs, but the evidence isn't enough to rule "
            "out luck. It is no PASS and no reason to trade."
        ]
    if doc.get("practice"):  # neither key is in a file from before P7.9
        notes += [
            "<b>Practice.</b> An idea may be changed on practice days as often as one likes, until "
            "it fits them. So a good result here proves nothing, can't be a PASS and is no reason "
            "to trade."
        ]
    if (exam := doc.get("exam")) is not None:
        notes += [
            f"<b>Exam number {exam:,}.</b> All ideas together took {exam - 1:,} before this one, "
            "crashed ones included.",
            "<b>Not final.</b> The practice days in it may have been fitted, and no rule that "
            "judges the exam days alone has been accepted yet.",
        ]
    if doc["missing"]:
        coins = ", ".join(f"{k} (delisted {v})" if v else k for k, v in doc["missing"].items())
        notes += [
            f"<b>Not final.</b> These coins traded in the tested days but are missing here: "
            f"{_t(coins)}. Leaving out coins, above all delisted ones, can make a result look "
            "better than it was."
        ]
    if not doc["made_up"]:
        notes += [
            "<b>Hand-picked coins.</b> The coins are no fair sample of all perps, so even a "
            'verdict without "not final" can carry selection bias.'
        ]
    return [
        *(f'<p class="note">{n}</p>' for n in notes),
        "<p>This judges how honestly the strategy was found, on past data. It says nothing about "
        "what it will earn.</p>",
    ]


def _checks(doc: Mapping[str, Any]) -> list[str]:
    scores = [(doc["scores"][k], doc["limits"][k]) for k in ("dsr", "pbo", "flagged")]
    rows = []
    for i, check in enumerate(doc["checks"]):
        score, limit = scores[i] if i < len(scores) else (None, None)
        bar = ""
        if score is not None:
            bar = (
                f'<div class="meter"><i style="width:{min(max(score, 0), 1):.2%}"></i>'
                f'<u style="left:{limit:.2%}"></u></div>'
            )
        met = '<span class="yes">&#10003; met</span>'
        missed = '<span class="no">&#10005; not met</span>'
        rows.append(
            [
                _t(check["name"]),
                _t(check["result"]),
                bar,
                _t(check["needed"]),
                met if check["met"] else missed,
            ]
        )
    problems = "".join(f"<li>{_t(p)}</li>" for p in doc["problems"])
    return [
        "<h2>The checks</h2>",
        '<p class="soft">A PASS needs all of them, on real data. <span class="roomy">The bars run '
        "from 0 to 1, and the upright line is the limit.</span></p>",
        _table(["Check", "Result", "", "Needed", ""], rows),
        f"<h3>Problems</h3><ul>{problems}</ul>" if problems else "",
    ]


def _balance(doc: Mapping[str, Any]) -> list[str]:
    title = "<h2>The account over the tested days</h2>"
    wallet, days = float(doc["settings"]["wallet"]), doc["days"]
    if not days:
        return [title, "<p>No test window was finished, so there is no balance.</p>"]
    normal = list(accumulate((d["normal"] for d in days), initial=wallet))
    known = [d["double"] for d in days if d["double"] is not None]
    double = list(accumulate(known, initial=wallet))
    top, low, fall = deepest_fall(normal)
    start, end = map(date.fromisoformat, doc["tested"])
    planned = (end - start).days + 1
    joined = (
        "All test windows joined"
        if len(days) == planned
        else f"The test broke off: only {len(days):,} of {planned:,} days were tested. They are "
        "joined here"
    )
    twice = f"{double[-1] - wallet:,.2f}" if len(known) == planned else "not complete"
    dates = ["Start", *(d["day"] for d in days)]
    ticks = _ticks(min(normal + double), max(normal + double))
    bottom, height, last = ticks[0], ticks[-1] - ticks[0], len(days)

    def y(value: float) -> float:
        return 100 * (1 - (value - bottom) / height)

    def line(values: Sequence[float]) -> str:
        return "M" + "L".join(f"{100 * i / last:.3f} {y(v):.3f}" for i, v in enumerate(values))

    sharpe = doc["costs"][1]["sharpe"]
    tiles = [
        ("USDT after real costs", f"{normal[-1] - wallet:,.2f}"),
        ("USDT at double fees", twice),
        ("Sharpe ratio per year", "not calculated" if sharpe is None else f"{sharpe:.2f}"),
        ("USDT, deepest fall", f"{0 - fall:,.2f}"),
        ("Trades", f"{len(doc['trades']):,}"),
        ("Attempts counted", f"{doc['trials']['counted']:,}"),
    ]
    rows = [
        [dates[i], normal[i], double[i] if i < len(double) else None]
        for i in range(len(normal))
    ]  # fmt: skip
    fell = (
        f"The deepest fall was {_usd(fall)}, or {fall / normal[top]:.1%} of the highest balance "
        f"before it: from {_when(dates[top])} to {_when(dates[low])} (shaded)."
        if fall
        else "The balance never fell below an earlier one."
    )
    marks = [0, last // 2, last] if last > 1 else [last]
    return [
        title,
        f"<p>{joined}, at the end of each day. {_t(fell)} Each window starts with {_usd(wallet)} "
        "again, and every trade has the same stake. So the joined balance can even fall below "
        "zero.</p>",
        '<div class="tiles">',
        *(f'<div><span class="soft">{a}</span><b>{_t(b)}</b></div>' for a, b in tiles),
        '</div>\n<div class="card">',
        '<span class="key" style="--k:var(--one)">After real costs</span>'
        '<span class="key" style="--k:var(--two)">After real costs, at double fees</span>',
        '<div class="plot" tabindex="0" role="img" aria-label="Balance of the account over the '
        f"tested days. {_t(fell)} The table of the windows has the balance after each one. "
        'Arrow keys move through the days.">',
        *(
            f'<div class="line" style="top:{y(v):.2f}%"></div>'
            f'<span class="tick" style="top:{y(v):.2f}%">{v:,.{_digits(ticks)}f}</span>'
            for v in ticks
        ),
        f'<div class="fall" style="left:{100 * top / last:.2f}%;'
        f'width:{100 * (low - top) / last:.2f}%"></div>'
        if fall
        else "",
        f'<div class="line start" style="top:{y(wallet):.2f}%"></div>',
        '<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">'
        f'<path d="{line(double)}" stroke="var(--two)"/>'
        f'<path d="{line(normal)}" stroke="var(--one)"/></svg>',
        *(
            f'<span class="day" style="left:{100 * i / last:.2f}%;'
            f'transform:translateX(-{100 * i / last:.0f}%)">{_t(dates[i])}</span>'
            for i in marks
        ),
        "</div>\n</div>",
        f'<script type="application/json" id="days">{_script(rows)}</script>',
    ]


def honest(doc: Mapping[str, Any]) -> list[str]:
    """The idea next to holding the same coins, and its risk (honest.py). Also for practice.py."""
    if (h := doc.get("honest")) is None:  # a file from before P9.5
        return []
    head = "<h2>Next to simply holding the coins</h2>"
    words = [f'<p class="note">{_t(x)}</p>' for x in h["words"]]
    if "stops" not in h:  # it could not be calculated, and the words say why
        return [head, *words]
    held, stops = h["holding"], h["stops"]
    tiles = [
        ("USDT, the idea after real costs", f"{h['result']:,.2f}"),
        ("USDT, simply holding", f"{held['profit']:,.2f}" if "profit" in held else "not known"),
        ("Trades", f"{h['trades']:,}"),
        ("Losing trades in a row, at most", f"{h['losing_streak']:,}"),
        ("USDT, deepest fall", f"{0 - h['deepest_fall']:,.2f}"),
        ("USDT, if all open stops were hit", f"{0 - stops['loss']:,.2f}"),
    ]
    parts = [
        head,
        '<p class="soft">For information. No check uses these numbers.</p>',
        *words,
        '<div class="tiles">',
        *(f'<div><span class="soft">{a}</span><b>{_t(b)}</b></div>' for a, b in tiles),
        "</div>",
    ]
    if "coins" in held:
        rows = [
            [
                *(_t(pair), _t(c["from"]), _t(c["to"])),
                *(_n(f"{c[k]:.10g}") for k in ("bought", "sold")),
                *(_n(f"{x:,.2f}") for x in (0 - c["fees"], c["funding"], c["profit"])),
            ]
            for pair, c in held["coins"].items()
        ]
        columns = ["Coin held", "From", "To"]
        numbers = ("Bought at", "Sold at", "Fees", "Funding", "Result (USDT)")
        parts += [
            f"<p>Holding means: {_usd(held['money'])} in equal parts, bought at the first price "
            "and sold at the last, long, without leverage, after fees and real funding. That is "
            "the most the idea could have in its trades at the same time. With the whole wallet of "
            f"{_usd(held['wallet'])} it would have been {_usd(held['with_wallet'])}. Market impact "
            "isn't in it; the idea pays it.</p>",
            '<div class="wide">',
            _table([*columns, *map(_n, numbers)], rows),
            "</div>",
        ]
    at = (
        f" That was on {_t(stops['when'][:10])}, with {stops['trades']} open."
        if stops["when"]
        else ""
    )
    largest = ""  # not known for an exam, and in a file from before P9.6
    if (share := h.get("worst_fall_share")) is not None:
        other = share > h["deepest_fall_share"] + 1e-9
        largest = (
            f" The largest fall in percent is {share:.2%}. That is another one, from a time when "
            "the account was smaller."
            if other
            else f" It is also the largest fall in percent: {share:.2%}."
        )
    return [
        *parts,
        f"<p>The deepest fall is {h['deepest_fall_share']:.1%} of the highest balance before it, "
        f"at the end of a day.{largest} If every trade open at one time had hit its stop, about "
        f"{_usd(stops['loss'])} would have been lost at once, {stops['share']:.1%} of the wallet."
        f"{at} Fees are in it, but no market impact, no funding and no price that jumps past a "
        "stop. So a real loss can be larger.</p>",
        *_survival(h),
    ]


def _survival(h: Mapping[str, Any]) -> list[str]:
    """How accounts that started in different months would have done (P9.6)."""
    if (s := h.get("survival")) is None:  # an exam, or a file from before P9.6
        return []
    head, watched = "<h3>Account survival</h3>", s["watched"]
    if not s["starts"]:
        return [
            head,
            f"<p>Not known: each account is watched for {watched} days, and only "
            f"{_in_days(s['tested'])} {'was' if s['tested'] == 1 else 'were'} tested.</p>",
        ]
    fees = {"": s} | ({" at double fees": s["double"]} if s["double"] else {})
    rows = [
        [
            f"{same[0]['limit']}%",
            *(
                _n(x)
                for row in same
                for x in (
                    f"{row['hit']} of {s['starts']}",
                    "never" if row["quickest"] is None else _in_days(row["quickest"]),
                )
            ),
        ]
        for same in zip(*(f["limits"] for f in fees.values()), strict=True)
        if same[0]["limit"] % 5 == 0
    ]
    columns = [_n(f"{x}{at}") for at in fees for x in ("Starts that hit it", "Quickest")]
    worst = " ".join(
        f"The worst start{at} was {_t(f['worst']['start'])}: it fell {f['worst']['share']:.2%}."
        if f["worst"]["share"]
        else f"No start{at} fell below its highest balance."
        for at, f in fees.items()
    )
    asked = "What if you had started in another month? "
    overlap = "The starts overlap, so {0} starts are not {0} separate proofs. ".format(s["starts"])
    if s["starts"] == 1:
        asked = overlap = ""
    return [
        head,
        f"<p>{asked}A fresh account of {_usd(s['wallet'])} starts on the first tested day, and "
        f"one on the first day of each month after it. Each is watched for {watched} days. Starts "
        f"with fewer days left aren't counted, and that leaves {s['starts']}. An account hits a "
        "limit when it has fallen that far from its own highest balance, at the end of a day.</p>",
        _table(["Limit", *columns], rows),
        f"<p>{worst} The JSON file next to this page has every whole percent from "
        f"{s['limits'][0]['limit']}% to {s['limits'][-1]['limit']}%.</p>",
        f"<p>{overlap}Even an idea without skill can show 0: this describes pain, not skill. It "
        f"also depends on the wallet and the {_usd(s['stake'])} per trade: with a larger wallet "
        "and the same money per trade, every fall looks smaller.</p>",
    ]


def _in_days(days: int) -> str:
    return f"{days} day{'s' * (days != 1)}"


def _windows(doc: Mapping[str, Any]) -> list[str]:
    windows = doc["windows"]
    if not windows:
        return []
    profits = [w["profit"] for w in windows]
    ticks = _ticks(min(0, *profits), max(0, *profits))
    bottom, height = ticks[0], ticks[-1] - ticks[0]
    after = accumulate(profits, initial=float(doc["settings"]["wallet"]))
    next(after)
    bars, rows = [], []
    for w, balance in zip(windows, after, strict=True):
        p, days = w["profit"], " to ".join(w["test"])
        side = "up" if p >= 0 else "down"
        place = 100 * (min(p, 0) - bottom) / height
        bars.append(
            f'<i title="{_t(days)}: {_t(_usd(p))}"><b class="{side}" '
            f'style="bottom:{place:.2f}%;height:{100 * abs(p) / height:.2f}%"></b></i>'
        )
        rows.append(
            [
                _t(" to ".join(w["train"])),
                _t(days),
                _t(", ".join(w["pairs"])),
                _t(_values(w["params"])),
                _n(f"{w['trades']:,}"),
                _n(f"{p:,.2f}"),
                _n(f"{balance:,.2f}"),
            ]
        )
    head = ["Training", "Test", "Coins", "Values found", *map(_n, ("Trades", "Result", "Balance"))]
    return [
        "<h2>The windows</h2>",
        "<p>In each window the strategy was tuned on the training days and then traded the test "
        "days once, with the values found. In USDT, after real costs.</p>",
        '<div class="card"><div class="bars" aria-hidden="true">',
        *(
            f'<div class="line" style="bottom:{100 * (v - bottom) / height:.2f}%;'
            f'border-color:var({"--axis" if v == 0 else "--grid"})"></div>'
            f'<span class="tick soft" style="position:absolute;font-size:12px;transform:'
            f'translate(-8px,50%);bottom:{100 * (v - bottom) / height:.2f}%">'
            f"{v:,.{_digits(ticks)}f}</span>"
            for v in ticks
        ),
        *bars,
        '</div></div>\n<div class="wide">',
        _table(head, rows),
        "</div>",
    ]


def _picks(doc: Mapping[str, Any]) -> list[str]:
    """How the winner of each window did on the days after it was picked (P9.7). Not for an exam or
    a file from before P7.9: those can hold exam days."""
    if not (doc.get("practice") or doc["made_up"]):
        return []
    head = "<h2>Did the pick stay on top?</h2>"
    try:
        found, short = picks(doc)
    except ValueError as e:
        return [head, f"<p>{_t(e)}</p>"]
    except Exception as e:  # the page must not be lost for it
        return [head, f"<p>It could not be worked out: {_t(type(e).__name__)}: {_t(e)}.</p>"]

    def bar(place: float) -> str:
        return f'<div class="meter"><i style="width:{place:.2%}"></i><u style="left:50%"></u></div>'

    rows = [
        [
            _t(" to ".join(p.test) + " *" * bool(p.new)),
            _t(_values(p.params)),
            bar(p.place),
            _n(f"{p.place:.2f}"),
        ]
        for p in found
    ]
    luck = "With fewer than 5 such windows an average would say little, so there is none."
    if (of_all := average(found)) is not None:
        mean, spread = of_all
        rows.append([f"<b>Average of {len(found)}</b>", "", bar(mean), _n(f"<b>{mean:.2f}</b>")])
        luck = (
            f"The average place is {mean:.2f}. If picking helped nothing, it would be between "
            f"{0.5 - spread:.2f} and {0.5 + spread:.2f} in 95% of the cases. That is a rough "
            "guide: it takes the windows as independent."
        )
    left_out = (
        f" Left out: {short} without a Sharpe ratio, which takes {MIN_DAYS} days that aren't all "
        "the same."
        if short
        else ""
    )
    new = sorted({pair for p in found for pair in p.new})
    marked = (
        "<p>* In these days the random combinations could already trade "
        f"{_t(' and '.join(new))}, but the pick couldn't: a coin first needs a whole training. "
        "That alone can move the place up or down, and the average with it.</p>"
        if new
        else ""
    )
    return [
        head,
        '<p class="soft">For information. No check uses these numbers.</p>',
        "<p>Each window picked a winner on its training days. Here it is compared with the "
        f"{len(doc['configurations'])} random combinations of this verdict, on the test days after "
        "them, by Sharpe ratio after real costs. If it is one of them itself, that one isn't "
        "counted. Its place goes from 0, behind all, to 1, ahead of all. "
        f'<span class="roomy">The upright line is 0.5, the middle.</span>{left_out}</p>',
        f"<p>{luck}</p>",
        _table(["Test", "Values picked", "", _n("Place")], rows),
        marked,
        "<p>About 0.5 means that picking the winner was no better than picking at random. That is "
        "no fault of an idea that works with every value. Clearly above 0.5 means that picking "
        "helped on later days, clearly below that the winners fell behind. A single window says "
        "little: its days are few.</p>",
    ]


def _values(params: Mapping[str, float]) -> str:
    return ", ".join(f"{k[2:]} = {v:.10g}" for k, v in params.items())


def _sources(doc: Mapping[str, Any]) -> list[str]:
    trades = doc["trades"]
    if not trades:
        return ["<h2>Where the result comes from</h2>", "<p>No trades.</p>"]

    def split(title: str, key: str, names: Iterable[str]) -> list[str]:
        groups = [(n, [t for t in trades if t[key] == n]) for n in names]
        most = max(abs(_sum(g, "profit")) for _, g in groups) or 1
        rows = [
            [
                _t(n),
                _part(_sum(g, "profit") / most),
                _n(f"{_sum(g, 'profit'):,.2f}"),
                _n(f"{len(g):,}"),
                _n(f"{sum(t['profit'] > 0 for t in g):,}"),
                _n(f"{sum(bool(t['flag']) for t in g):,}"),
            ]
            for n, g in groups
        ]
        head = ["", "", *map(_n, ("Result (USDT)", "Trades", "Earned", "Flagged"))]
        return [f"<h3>{title}</h3>", _table(head, rows)]

    costs = [
        ("Before any costs", _sum(trades, "before_costs")),
        ("Fees", 0 - _sum(trades, "fees")),
        ("Funding", _sum(trades, "funding")),
        ("Market impact", 0 - _sum(trades, "impact")),
        ("Liquidations", _sum(trades, "liquidation")),
        ("After real costs", _sum(trades, "profit")),
    ]
    most = max(abs(x) for _, x in costs) or 1
    rows = [[a, _part(x / most), _n(f"{x:,.2f}")] for a, x in costs]
    return [
        "<h2>Where the result comes from</h2>",
        '<p class="soft">All trades of the test windows, at normal fees.</p>',
        *split("By coin", "pair", doc["settings"]["pairs"]),
        *split("Long and short", "side", ("long", "short")),
        "<h3>By kind of cost</h3>",
        _table(["", "", _n("USDT")], rows),
    ]


def _attempts(doc: Mapping[str, Any]) -> list[str]:
    trials, tried = doc["trials"], doc["configurations"]
    before = (
        f"{trials['before']:,} of them were made before this verdict, the first on "
        f"{trials['first']}."
        if trials["before"]
        else "The registry was empty before this verdict."
    )
    earned = sum(c["profit"] > 0 for c in tried)
    return [
        "<h2>The attempts</h2>",
        f"<p><b>{trials['counted']:,} attempts</b> are in the registry, failed ones too. "
        f"{_t(before)} The more there are, the higher the bar for the DSR. Attempts made elsewhere "
        "aren't counted, and then a verdict is too lenient.</p>",
        f"<p>Of {len(tried)} random combinations of values over all tested days, {earned} earned "
        "something after real costs.</p>"
        if tried
        else "",
    ]


def _data(doc: Mapping[str, Any]) -> list[str]:
    rows, lists = [], []
    for pair, coin in doc["coins"].items():
        counts = [f"{kind}: {len(g):,}" for kind, g in coin["gaps"].items() if g]
        rows.append(
            [
                _t(pair),
                _t(coin["first"][:10]),
                _t(coin["last"][:10]),
                _t(", ".join(counts) or "none"),
            ]
        )
        for kind, gaps in coin["gaps"].items():
            if gaps:
                longest = sorted(gaps, key=lambda g: -g["candles"])[:GAPS]
                items = "".join(
                    f"<li>{_t(g['from'])} to {_t(g['to'])}: {g['candles']:,} candles</li>"
                    for g in longest
                )
                shown = f", the {GAPS} longest" if len(gaps) > GAPS else ""
                lists.append(
                    f"<details><summary>{_t(pair)}, {_t(kind)}: {len(gaps):,} gaps{shown}"
                    f"</summary><ul>{items}</ul></details>"
                )
    absent = [[_t(k), _t(v or "still trading")] for k, v in doc["missing"].items()]
    return [
        "<h2>The data</h2>",
        '<p class="soft">Gaps are candles that are missing in the snapshot. They are for '
        "information; no check uses them.</p>",
        _table(["Coin", "First day", "Last day", "Gaps per file"], rows),
        *lists,
        "<h3>Missing coins</h3>",
        _table(["Coin", "Delisted"], absent)
        if absent
        else "<p>None that is known.</p>"
        if not doc["made_up"]
        else "<p>Made-up coins, so none can be missing.</p>",
    ]


def _record(doc: Mapping[str, Any]) -> list[str]:
    settings = json.dumps(doc["settings"], sort_keys=True)
    # a browser would show a lone \r as a new line, and so a comment as a rule (as in report())
    source = doc["strategy"]["source"].replace("\r", "").strip()
    rows = [
        *(
            [_t(k.replace("_", " ").capitalize()), f"<code>{_t(v)}</code>"]
            for k, v in doc["hashes"].items()
        ),
        ["Engine", f"<code>{_t(doc['engine'])}</code>"],
        ["Settings", f"<code>{_t(settings)}</code>"],
    ]
    return [
        "<h2>To check it</h2>",
        "<p>The hashes of everything that went in. The JSON file next to this page holds every "
        "day, trade and random combination.</p>",
        _table(["", ""], rows),
        "<h3>The strategy</h3>",
        f"<pre>{_t(source)}</pre>",
    ]


def deepest_fall(balance: Sequence[float]) -> tuple[int, int, float]:
    """Where the largest fall from an earlier high starts and ends, and how much it is."""
    best, top = (0, 0, 0.0), 0
    for i, value in enumerate(balance):
        if value > balance[top]:
            top = i
        if balance[top] - value > best[2]:
            best = (top, i, balance[top] - value)
    return best


def _ticks(low: float, high: float) -> list[float]:
    """Round numbers around these two, about five of them."""
    span = (high - low) or abs(high) or 1
    power = 10 ** math.floor(math.log10(span / 4))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= span / 4)
    first, last = math.floor(low / step), math.ceil(high / step)
    return [step * i for i in range(first, max(last, first + 1) + 1)]


def _digits(ticks: Sequence[float]) -> int:
    step = min(b - a for a, b in pairwise(ticks))
    return next(d for d in range(12) if math.isclose(round(step, d), step, rel_tol=1e-6))


def _table(head: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    """The cells are HTML already; those from _n() are numbers."""

    def row(cells: Sequence[str], tag: str) -> str:
        return "".join(
            f'<{tag} class="n">{c[1:]}</{tag}>' if c.startswith("\0") else f"<{tag}>{c}</{tag}>"
            for c in cells
        )

    title = f"<thead><tr>{row(head, 'th')}</tr></thead>" if any(head) else ""
    body = "".join(f"<tr>{row(r, 'td')}</tr>" for r in rows)
    return f'<div class="scroll"><table>{title}<tbody>{body}</tbody></table></div>'


def _n(text: str) -> str:
    return "\0" + text


def _part(share: float) -> str:
    """A bar to the right of the middle for a gain, to the left for a loss."""
    side, width = ("up", "left:50%") if share >= 0 else ("down", "right:50%")
    return (
        f'<div class="part"><b class="{side}" style="{width};width:{50 * abs(share):.2f}%"></b>'
        '<u style="left:50%"></u></div>'
    )


def _sum(trades: Iterable[Mapping[str, Any]], key: str) -> float:
    return math.fsum(t[key] for t in trades)


def _usd(x: float) -> str:
    return f"{x:,.2f} USDT"


def _when(date: str) -> str:
    return "the start" if date == "Start" else date


def _t(text: object) -> str:
    return escape(str(text))


def _script(rows: object) -> str:
    """JSON that can't end the script element it is in."""
    return json.dumps(rows, separators=(",", ":")).replace("<", "\\u003c")


def write(doc: Mapping[str, Any], path: Path) -> None:
    text = page(doc)  # first, so that a mistake in here leaves no empty file
    with path.open("x", encoding="utf-8", newline="\n") as f:  # never over an older one
        f.write(text)


def main(argv: Sequence[str]) -> None:
    for name in argv:
        path = Path(name)
        write(json.loads(path.read_text("utf-8")), path.with_suffix(".html"))
        print(path.with_suffix(".html"))


if __name__ == "__main__":
    main(sys.argv[1:])
