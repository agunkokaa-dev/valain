# Strategy language (L2): `dsl 1`

A small text language for trading rules. The AI agent writes this, never Python; the compiler (P4.3) turns it into a Freqtrade strategy. **Frozen since 2026-12-23** (D-014). The meaning of anything below may never change. New names may be added, because that leaves existing strategies and their hashes alone.

The examples show the language. They are not trading advice, and nothing is claimed about their results.

## 1. A strategy

```
dsl 1
strategy ema_cross
timeframe 1h

let n    = ??(5..20, default 9)   # tunable
let fast = ema(close, n)
let slow = ema(close, 50)

long when crosses_above(fast, slow)
short when crosses_below(fast, slow)
exit long when crosses_below(fast, slow)
exit short when crosses_above(fast, slow)

stoploss 5%
leverage 2
```

Lines come in this order:

| Line | Needed | Meaning |
|---|---|---|
| `dsl 1` | yes | Language version |
| `strategy NAME` | yes | Lowercase letters, digits, `_` |
| `timeframe 5m` or `1h` | yes | The candles that the rules run on |
| `let NAME = …` | no | Names a value. Defined once, before use; an unused name is an error |
| `long when …`, `short when …` | at least one | Entry rule, at most one per side |
| `exit long when …`, `exit short when …` | see below | Exit rule, at most one per side, only for a side that has an entry |
| `stoploss P%` | yes | Exit when the price moves P% against the entry price |
| `take_profit P%` | no | Exit once the price has moved P% in favour, plus the fees |
| `max_hold D` | no | Exit after this time: `30m`, `12h`, `3d`; a multiple of the timeframe |
| `leverage N` | no | Whole number from 1 to 10; 1 if left out. `P × N` of the stop must stay below 100 |

Every side with an entry needs an `exit` rule or a `max_hold`. Pairs, stake size, number of open trades and dates are not part of a strategy; they belong to the run (`Config`, `Timerange`).

## 2. When things happen

- Rules are evaluated when a candle closes. The order fills at the open of the next candle.
- A pair holds one position at a time. While it is open, entry rules are ignored.
- When an exit rule or `max_hold` closes a position at an open, the entry rule of the other side may open a new one at that same open (D-015). The same side waits for the next candle, and after a stop or take-profit inside a candle both sides do.
- If both sides want to enter on the same candle, or an entry and the exit of the same side are both true, nothing opens.
- `stoploss` and `take_profit` can trigger inside a candle.
- When the exchange delists a pair, an open position is settled at the last price: the close of the pair's last candle, unless something else ended it earlier in that candle. No position opens from that candle on. If the pair is launched again later, all values need a new warm-up first (P2.8).

## 3. Data

| Name | Type | Meaning |
|---|---|---|
| `open` `high` `low` `close` | price | The candle that just closed |
| `volume` | volume | Its volume in the base coin |
| `funding_rate` | number | The last rate settled before the candle's close: `0.0001` is 0.01% |
| `hour` `weekday` | number | UTC hour (0–23) and weekday (Monday = 0) at the candle's close |

In a `5m` strategy, `@1h` reads the 1-hour candles: `close@1h`, `volume@1h`, `atr(14)@1h`. It works on candle data and `atr` only, and always gives the last 1-hour candle that has **closed**. Functions of `@1h` values run on 1-hour candles: `ema(close@1h, 50)` spans 50 hours. When combined with 5m values, a 1h value stays the same until the next 1h candle closes.

## 4. Functions

`n` is a whole number: a literal or a name for one. Every window ends at, and includes, the candle that just closed (t).

| Function | n | Result | Definition |
|---|---|---|---|
| `ago(x, n)` | ≥ 1 | type of x | x, n candles earlier |
| `sma(x, n)` | ≥ 2 | type of x | Mean of the last n values |
| `ema(x, n)` | ≥ 2 | type of x | `e = a·x + (1−a)·e_before`, `a = 2/(n+1)`, starting at the first value |
| `stdev(x, n)` | ≥ 2 | type of x | Population standard deviation (÷ n) of the last n values |
| `highest(x, n)`, `lowest(x, n)` | ≥ 2 | type of x | Largest, smallest of the last n values |
| `rsi(x, n)` | ≥ 2 | number, 0–100 | `100·G/(G+L)`: G and L are the averages of rises and falls, as in `ema` but with `a = 1/n`. 50 if both are 0 |
| `atr(n)` | ≥ 2 | price | Average, with `a = 1/n`, of `max(high−low, abs(high−c), abs(low−c))`; c is the previous close |
| `abs(x)`, `min(x, y)`, `max(x, y)` | | type of x | |
| `crosses_above(x, y)` | | bool | `x > y` now, and `x ≤ y` one candle earlier |
| `crosses_below(x, y)` | | bool | `x < y` now, and `x ≥ y` one candle earlier |

A window includes the current candle, so `close > highest(high, 20)` can never be true. For a breakout, write `close > ago(highest(high, 20), 1)`.

Common indicators need no function of their own: MACD is `ema(close, 12) - ema(close, 26)`, and the upper Bollinger band is `sma(close, 20) + 2 * stdev(close, 20)`.

**Operators,** from weakest to strongest: `or`, `and`, `not`, `< <= > >=` (no chaining), `+ -`, `* /`, unary `-`. There is no equality test.

## 5. Types

Every value is a `price`, `volume`, `number` or `bool`. Mixing them is an error, because such a rule means something different for each coin.

| Expression | Rule |
|---|---|
| `a + b`, `a - b`, `min`, `max`, comparisons, `crosses_…` | Both sides have the same type |
| `a * b` | At least one side is a number; the result has the other side's type |
| `a / b` | Same types give a number; anything divided by a number keeps its type |
| `and`, `or`, `not`, rules | bool only |

- The literal `0` fits every type, so `ema(close, 12) - ema(close, 26) > 0` is fine. `close > 100` is an error.
- **Missing values:** a value is missing during its warm-up and after a division by zero. A calculation or comparison with a missing value is missing. `and`, `or` and `not` give a result only if the missing part can't change it. A rule that ends up missing counts as false. A window with a missing value in it is missing; `ema`, `rsi` and `atr` are missing until a full warm-up has passed after it (D-015).

**Warm-up:** `sma`, `stdev`, `highest`, `lowest` need n candles; `ago` and `crosses_…` add n and 1; `ema` needs 5n; `rsi` and `atr` need 10n, so that the starting value has faded. Nested functions add up, and a tunable n counts with its largest value. The total may be at most 2,494 candles on each timeframe, which is Freqtrade's limit for Binance futures. The generator adds the 1h candles and funding rates that lie under the 5m warm-up, so it can refuse a strategy that is only just inside the limit.

## 6. Tunable values: `??`

`let NAME = ??(LOW..HIGH, default D)` marks a value for the optimiser. Only this form is allowed: alone in a `let`, so that every tunable value has a name.

- `??(5..20, default 9)` tries whole numbers. `??(1.0..3.0, default 2.0)` tries steps of 0.1: all three numbers have the same number of decimals, and that sets the step.
- `LOW ≤ D ≤ HIGH` and `LOW < HIGH`. A plain backtest uses the default.
- Every combination tried is a trial (Rule I1), so more `??` makes the Deflated Sharpe Ratio stricter.
- `stoploss`, `take_profit`, `max_hold` and `leverage` are not tunable in version 1.

## 7. No looking ahead

The language can't express a value from the future, so the checker rejects these instead of having to guess:

| Rejected | Why |
|---|---|
| `ago(close, -1)`, `ago(close, 0)` | n must be at least 1 |
| `let n = ??(-5..5, default 1)` used in `ago` | The smallest value counts |
| `highest(high)` | A window over all data includes the future; n is required |
| `close@1h` in a `1h` strategy; `@4h`, `@1d` | Not a slower timeframe in the snapshot |
| `date`, `year`, a candle number | No name gives the position in history, so a rule can't be fitted to known events |
| Entry price, profit, open positions | Not part of the language; rules depend on market data only |
| Any unknown name or function, any Python | Only the names in this file exist |

Two proofs follow: P4.3 checks that changing later candles never changes an earlier signal, and P5.1 runs Freqtrade's own bias analysis on every compiled strategy.

## 8. Grammar

```
file      = "dsl" "1" NL "strategy" NAME NL "timeframe" ("5m" | "1h") NL
            { let } rule { rule } "stoploss" PERCENT NL
            [ "take_profit" PERCENT NL ] [ "max_hold" DURATION NL ] [ "leverage" INT NL ]
let       = "let" NAME "=" ( tune | expr ) NL
tune      = "??" "(" [ "-" ] NUM ".." [ "-" ] NUM "," "default" [ "-" ] NUM ")"
rule      = [ "exit" ] ( "long" | "short" ) "when" expr NL
expr      = and { "or" and }
and       = not { "and" not }
not       = "not" not | compare
compare   = sum [ ( "<" | "<=" | ">" | ">=" ) sum ]
sum       = product { ( "+" | "-" ) product }
product   = unary { ( "*" | "/" ) unary }
unary     = "-" unary | primary
primary   = NUM | "(" expr ")" | NAME [ "(" expr { "," expr } ")" ] [ "@1h" ]

NAME      = [a-z][a-z0-9_]*           (not a word used by the language)
NUM       = ( "0" | [1-9][0-9]* ) ( "." [0-9]+ )?      (no leading zeros)
PERCENT   = NUM "%"                   DURATION = [0-9]+ ( "m" | "h" | "d" )
```

`#` starts a comment. Empty lines are ignored, and so are line breaks inside parentheses.

## 9. DSL hash

SHA-256 of the canonical JSON (rule in `registry.md` §2) of the parsed strategy. Spaces, comments and extra parentheses don't change it; any change of meaning, name or `??` range does.

| Key | Value |
|---|---|
| `scheme` | `valain-dsl-v1` |
| `strategy`, `timeframe` | As written |
| `lets` | List of `[name, expression]`, in the order written |
| `rules` | Object with `long`, `short`, `exit long`, `exit short`; only the rules present |
| `stoploss`, `take_profit` | The number as written, as text without `%`; `null` if left out |
| `max_hold` | Minutes; `null` if left out |
| `leverage` | Whole number; 1 if left out |

An **expression** is a text (a name, or a number as written) or a list `[operator or function, argument, …]`. `ema(close@1h, 50)` is `["ema", ["@1h", "close"], "50"]`; a minus sign is `["-", x]`; `a or b or c` is `["or", ["or", a, b], c]`; `??(5..20, default 9)` is `["??", "5", "20", "9"]`. Numbers keep their spelling, so `5` and `5.0` give different hashes.

**Limits of the parser** (`src/valain/dsl/parser.py`): numbers have at most 15 digits, and an expression at most 100 levels. Among the functions, only `ago` also accepts a condition: `ago(close > open, 1)`.

## 10. More examples

Pullback in a rising 1-hour trend:

```
dsl 1
strategy trend_pullback
timeframe 5m

let dip   = ??(20..40, default 30)
let trend = ema(close@1h, 50)

long when close > trend and crosses_above(rsi(close, 14), dip)
exit long when rsi(close, 14) > 65 or close < trend

stoploss 3%
max_hold 12h
```

Channel breakout with a volume filter, both sides:

```
dsl 1
strategy channel_breakout
timeframe 1h

let n    = ??(20..100, default 55)
let busy = volume > 1.5 * sma(volume, 24)

long when close > ago(highest(high, n), 1) and busy
short when close < ago(lowest(low, n), 1) and busy
exit long when close < ago(lowest(low, 20), 1)
exit short when close > ago(highest(high, 20), 1)

stoploss 8%
leverage 2
```

Fading expensive funding: short when longs pay a lot and the price is stretched:

```
dsl 1
strategy funding_fade
timeframe 1h

let limit   = ??(0.0002..0.0020, default 0.0005)
let stretch = (close - sma(close, 48)) / atr(24)

short when funding_rate > limit and stretch > 2
exit short when funding_rate <= 0 or stretch < 0

stoploss 6%
take_profit 6%
max_hold 3d
```

Return to the average, in quiet markets on weekdays only:

```
dsl 1
strategy quiet_reversion
timeframe 5m

let k     = ??(1.5..3.0, default 2.0)
let mid   = sma(close, 48)
let band  = k * stdev(close, 48)
let quiet = atr(14)@1h / close < 0.01 and weekday < 5

long when quiet and close < mid - band
short when quiet and close > mid + band
exit long when close >= mid
exit short when close <= mid

stoploss 1.5%
max_hold 8h
```
