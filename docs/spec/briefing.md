# Market briefing (P10.30, P10.31, P10.34)

One page, the first one of the app. It answers five questions about one coin, always in the same order, each with a short answer, one sentence, one picture and one next step. It explains the market. It never says buy or sell, gives no score, and nothing on it is a result (Rule S3). The decision behind it: D-045.

**This page is the contract between the parts.** `static/briefing.mjs` does the arithmetic and the words and touches no page. `static/briefing.html` and `briefing.js` show them, and `towers.mjs` draws the last 24 hours in 3D. `app/market.py` is the fence to Binance.

## 1. Which days

- Questions 1 to 3 use hours from **2027-01-01 00:00 UTC** on and none before: 2026 is held back (D-036) and 2024 and 2025 are exam days (D-033). `FRESH` in `market.py` and in `briefing.mjs`. The server refuses to ask Binance for older ones, whatever the page says.
- So they have no answer until there are 28 days: the first one comes on 29 January 2027. Until then the page says it once for all three, with the reason, the days that are left, and how many of the 28 are over.
- Questions 4 and 5 use what the Live market page already shows, at most 25 hours.
- Nothing is saved, and nothing here becomes test data (D-035).

## 2. Words used below

- **Hour c:** the end of the last hour that has closed. Every answer to questions 1 to 3 is "as of c". Binance's last candle is still running, so it is always left out.
- **Normal** is the average of the last 28 days = 672 hours. It is the same for every question that has room for it.
- `close`, `volume` (in the coin), `funding_rate` and `sma` mean what they mean in [dsl.md](dsl.md) §3 and §4, on `1h` candles. The text for the form always holds what its rule says. It also says more: by how much, or who pays.
- A window with a missing hour in it has no answer. The page says so.

## 3. The five questions

Each has a **short answer**, which is the largest thing on the page, and a **sentence**. What the short answer has said isn't said again under it: question 1 shows the two prices there, and question 2 what the state means. The sentence then opens the words that a screen reader gets for the picture.

### 1. Which way over the last weeks?

`change = close / ago(close, 672) − 1`

| | Sentence | Rule |
|---|---|---|
| above 0 | Higher than 28 days ago, by 6.2%. | `close > ago(close, 672)` |
| below 0 | Lower than 28 days ago, by 6.2%. | `close < ago(close, 672)` |
| 0 | At the same price as 28 days ago. | none |

Short: "Higher by 6.2%", "Lower by 6.2%" or "The same price". One decimal. Under 0.05% it says "by less than 0.1%". Needs 673 closed hours.

### 2. Calm or wild? Quiet or busy?

- `moves = sma(m, 24) / sma(m, 672)` with `m = abs(close / ago(close, 1) − 1)`
- `trading = sma(volume, 24) / sma(volume, 672)`
- **Wild** if `moves ≥ 1`, else **calm**. **Busy** if `trading ≥ 1`, else **quiet**.

Two decimals. What is below normal never shows as 1.00, but as 0.99. Short, and with a full stop the sentence: "Calm and busy" and so on. The rule says both halves, for example
`sma(abs(close / ago(close, 1) - 1), 24) < sma(abs(close / ago(close, 1) - 1), 672) and sma(volume, 24) >= sma(volume, 672)`. Needs 673 closed hours. If nothing was traded or nothing moved in 28 days, there is no answer.

The drawing "Market state" used an exponential average of 240 hours. In our language that needs 1,200 hours of warm-up, and the volume of one hour against its day says mostly what time it is. Whole days against 28 days have neither problem.

### 3. Is one side too crowded?

- `rate = sma(funding_rate, 24)` at c: the average of the rates that held in the last 24 hours. A rate counts from the candle that closes after it was settled (dsl.md §3).
- The same at c − 24 h, c − 48 h, … c − 648 h: the 27 days before.
- `less`: on how many of those 27 days that side paid less than now. `same`: on how many it paid the same (within 1e-12).

| | Sentence |
|---|---|
| rate above 0 | Longs pay shorts 0.0100% every 8 hours, more than on 25 of the 27 days before. |
| rate below 0 | Shorts pay longs 0.0100% every 8 hours, more than on 25 of the 27 days before. |
| 0 | Neither side pays the other. |

Short: "Longs pay", "Shorts pay" or "Neither side". If `same` isn't 0: "…, more than on 20 of the 27 days before and the same as on 5." A day on which the other side paid counts as less. Four decimals; a rate that would show as 0.0000% is "less than 0.0001%".

The rule compares with normal: `sma(funding_rate, 24) > sma(funding_rate, 672)`, or `<`. That isn't the same as the 27 days: one wild day can lift the average above a rate that is more than on 25 of them. So the numbers below the sentence, and the text for the form, also say "The rate is above its average of 28 days, 0.0072%.", or "below". If both are the same (within 1e-12) there is none. Needs a rate for each of the 672 hours. Settlement times are rounded to the full hour. If the time between payments changed in these 28 days, or one is missing, the rates can't be compared, and there is no answer.

### 4. Who is pushing now?

From the closed 5-minute candles of the live feed: the newest 288 of them are 24 blocks of one hour. A gap in them, or a newest one that ended more than 10 minutes ago, and there is no answer. For each block:

- `net = (bought − sold) / (bought + sold)`, in dollars, 0 if nothing was traded
- `move = last close / first open − 1`

A usual hour is the median of the 23 blocks before, without the sign. The last hour is **even** if its `net` is at most half of a usual one, and the price is **flat** if its `move` is at most half of a usual one.

| | flat | rose | fell |
|---|---|---|---|
| more bought | More bought than sold in the last hour, but the price is flat. | …, and the price rose. | …, but the price fell. |
| more sold | More sold than bought in the last hour, but the price is flat. | …, but the price rose. | …, and the price fell. |
| even | About as much bought as sold in the last hour, and the price is flat. | …, but the price rose. | …, but the price fell. |

Short: "Buyers", "Sellers" or "Neither side".

### 5. Where could it jump?

From the order book of the live feed. `mid` is the middle between the best two prices.

- **Step:** the largest of 0.01%, 0.02%, 0.05% and 0.1% with which ten steps reach at most half as far as the book was known when it was loaded (`reach`). So the scale stands still while the price moves. If even the smallest is too large, a side is empty, or the price has moved so far that the tenth step isn't known, there is no answer.
- **Ten steps to each side.** Above, step k holds the sell orders with a price below `mid × (1 + (k+1) × step)`, and not those of a step before. Below, it holds the buy orders above `mid × (1 − (k+1) × step)` in the same way. In dollars. The steps up to 0.1% add up to "Waiting within 0.1% of the price" on the Live market page.
- The largest of the 20 **stands out** if it holds at least three times the median of all 20.

| | Sentence |
|---|---|
| it stands out, above | Many sell orders wait 0.3% to 0.4% above the price. |
| it stands out, below | Many buy orders wait 0.3% to 0.4% below the price. |
| none does | No price stands out within 1% above and below. |

Short: where the step begins, "0.3% above" or "0.3% below". For the step next to the price "Right above" or "Right below", and if none stands out "No place stands out".

Under it: the forced closes seen since the page began to watch, longs and shorts apart. In a crash the feed keeps only the newest 1,000 or more, and then the page says since when. Always with the note that Binance reports at most one per second and coin, so a crash looks smaller than it was, and that waiting orders can be taken back at any time.

## 4. The next step

**Questions 1 to 3: "Make an idea from this"** opens the form beside the live chart (P10.14) with **What I saw** filled in, and with the data ticked. The text is the hour it is about in UTC, the sentence, its numbers and "As a rule on 1-hour candles: …". The live chart has other candles, and 672 of those are not 28 days. The rest is the human's, and nothing is saved until they press Save there. It is handed over in `sessionStorage` under `valain-from`: `{ coin, saw, data }`, read once.

It is off, with the reason under it, if there is no answer, if there is no rule, or if `badge()` in `words.mjs` says that the coin or the data can't be tested today.

**Questions 4 and 5: "Watch it on Live market"** opens that page, which keeps the coin. No idea can be made from them, because the test data has neither buyers minus sellers nor waiting orders, and the page says so in one line. When it has them (P10.8, P10.9), the button of the others belongs here too.

## 5. The interface of `briefing.mjs`

```js
export const H = 3600e3, FRESH = Date.UTC(2027, 0, 1), WINDOW = 672;
export const EARLY = '…';                  // why questions 1 to 3 have no answer yet
export const opens = (now) => ({ over, left }); // of the first 28 days how many are over, and in how many days the first answer comes
export const from = (now) => …;            // startTime for the candles: 1,400 hours before the running hour, never before FRESH
export const paidFrom = (now) => …;        // startTime for the rates: 721 hours before the running hour, never before FRESH
export function hours(klines) => [{ t, c, v }]       // Binance's rows without the running one. t: open time
export function rates(rows) => [{ t, r }]            // t: rounded to the full hour
export const end = (bars) => bars.at(-1).t + H;      // c

trend(bars, now), mood(bars, now), crowd(events, c), push(m5, now), jump(market)
```

Each of the five gives `{ none: why }`, with a sentence for the page, or an answer:

| All | `short`: the short answer. `say`: the sentence. `more`: the numbers behind it. `data`: for `badge()`. `rule`: text or `null`. `saw(coin)`: for the form |
|---|---|
| trend | `change`, `mark` (the price 28 days ago), `line`: change against `mark` at each hour |
| mood | `name`, `text` (what it means), `moves`, `trading`, `line`: `{ moves, trading }` at each hour, or `null` |
| crowd | `rate`, `every` (hours between payments), `less`, `same`, `usual`: `{ low, mid, high }` (the quartiles of `line`), `line`: `sma(funding_rate, 24)` at each hour, or `null` |
| push | `net`, `move`, `usualNet`, `usualMove`, `bought`, `sold` (dollars of the last hour), `blocks`: 24 × `{ from, to, bought, sold, net, move }`, the last one is the last hour, `line`: 288 × `{ t, move, bought, sold }`: close time, price against the first open, and the dollars of these five minutes |
| jump | `step`, `above`, `below`: ten sums each, nearest first, `usual` (the median), `out`: `null` or `{ side: 'above' or 'below', k }` |

`line` of the first three has 673 places, from c − 672 h to c, so one place is the same hour in each. Quartiles and medians interpolate linearly between the two nearest values.

## 6. The page

**Two groups, one time line in each.** Questions 1 to 3 stand side by side over 28 days, questions 4 and 5 over the last 24 hours. In a wide window the short answers stand in one row, their pictures in the next. In a narrow one each question has its picture under it. As long as questions 1 to 3 can't have an answer, they are one line at the end of the page, so that it opens with what is known.

| Question | Picture |
|---|---|
| 1 | The price against its start 28 days ago. What lies above is violet, what lies below white |
| 2 | The map with four corners: grey dots for the hours of the 28 days, a white line for the way in the last 24, a ring for the hour that is chosen |
| 3 | The rate as a line, the 27 days before as dots on it, and a dashed line at the rate of now. The dots that the sentence counts are violet. Behind them the band with half of all hours, and its middle |
| 4 | The price as a line. For each of the 24 hours a bar pushes against it: from below violet if more was bought, from above white if more was sold. Its length is `net` without the sign. Above it, what was bought and sold in the last hour, as two ends of one rope |
| 5 | The 20 steps as bars, sell orders above the price and buy orders below it. The one that stands out has its sum beside it. In a wide window the picture of question 4 opens into it like a lens, because it is the same price much closer |

- **Hour:** pointing at a picture, or moving a slider, shows that hour in every picture that has it, with its numbers in words. The answers stay about now. An hour of question 4 is one of its blocks, and the other pictures then show the full hour that ended in it. In the picture of question 5 one points at a step, or goes there with the arrow keys.
- **Play** goes through the hours of its group once. What comes later is covered. Then the page is as it was.
- **3D:** question 4 can also show the 24 hours as towers, one for every five minutes, twelve side by side for each hour, the last hour in front. The height is what was traded, in dollars, and nothing is smoothed. Violet if more was bought, white if more was sold, the stronger the more one side leads. It is a second view of the same numbers. The page remembers which one was open.
- **Trades of this moment** fly to the price, from below if a buyer took an order, from above if a seller did. They are only for the eye, and nothing moves if the system asks for less motion (D-042).
- Violet is bought or up, and white is sold or down, as on the Live market page.
- Scales don't zoom by themselves. They are the smallest fixed one that holds everything: ±10, 20, 50, 100, 200, 500% for the price of question 1, ±0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5% for funding, ±2, 3, 5, 10, 20, 50, 100% for the price of question 4, 10, 20, 50, 100% for its longest bar, and 2, 5 or 10 and zeros for the dollars of question 5. The map goes from a third to three times normal, and what is outside stands at its edge.
- No green, no red, no orange for a state of the market. Orange means that something is wrong with the page or the data.
- If one source fails, only its questions go blank, and they say why.
- Limits: it looks at one coin at a time. "Normal" is only 28 days long, so after four wild weeks wild is normal.
