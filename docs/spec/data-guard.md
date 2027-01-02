# Data guard (L1) spec

Later tasks add sections here (quality checks P2.1, hashing P2.4, holdout split P2.5, snapshots P2.6).

## 1. Universe for the data audit (P1.1)

- Exchange: **Binance**, USDT-margined perpetual futures (`--trading-mode futures`). Freqtrade pair name: `<BASE>/USDT:USDT`.
- Approved by the human on 2026-12-13.
- All times UTC.

| Freqtrade pair | Binance symbol | Role | Listed (UTC) | Delisted: last traded minute (UTC) | Funding interval history |
|---|---|---|---|---|---|
| `BTC/USDT:USDT` | BTCUSDT | Benchmark, deepest order book | 2019-09-08 17:55 ¹ | active | 8h throughout |
| `SOL/USDT:USDT` | SOLUSDT | Large cap with a real interval change (P1.5) | 2020-09-14 07:00 | active | 8h → 4h on 2022-11-09 20:00 → 2h on 2022-11-10 06:00 → 8h on 2022-11-18 16:00 |
| `WIF/USDT:USDT` | WIFUSDT | Small-cap meme, thin order book (impact model, P6.1), listed in the middle of the period | 2024-01-18 14:15 | active | 4h since listing ² |
| `SXP/USDT:USDT` | SXPUSDT | **Delisted** after 5.4 years, still liquid to the end (≈ US$30M quote volume on its last day) | 2020-07-21 | **2025-12-05 09:00** | 8h throughout |
| `AERGO/USDT:USDT` | AERGOUSDT | **Delisted**, listed *and* delisted inside the period, small cap | 2024-09-10 | 2025-03-27 09:00, launched again on 2025-04-16 11:00 (§12), then **2026-07-23 23:59** in the archive ³ | 4h → 2h on 2025-04-16 18:00 → 4h on 2025-04-25 16:00 ² |

¹ The exchange's `onboardDate`. The Binance Vision archive only starts on 2020-01-01, so 2019-09-08 → 2019-12-31 has to come from the API (P1.2).
² Plus one missing funding row on 2026-06-24 (see §2).
³ The archive's last 1m candle is 2026-07-23 23:59 and it has no file for 07-24. The API's funding history still has varying rates at 07-24 00:00 and 04:00, and the 08:00 event is missing. So trading went on after the archive's end. Binance's notice gives the settlement: 07-24 06:30 (§12).

### How the dates were measured (2026-12-13)

Two sources, both read-only lookups. No data is stored in this repo, and archive use is personal only (Rule D5, D-009).

- **Listed, active pairs:** `onboardDate` from `fapi.binance.com/fapi/v1/exchangeInfo`. It matches the first archive candle for SOL and WIF.
- **Listed, delisted pairs:** first candle in the Binance Vision archive (`data/futures/um/{monthly,daily}/klines/<SYMBOL>/1d/`), because delisted symbols are removed from `exchangeInfo` (§2.6).
- **Delisted:** last 1m candle with volume > 0 in the archive (`.../daily/klines/<SYMBOL>/1m/`), checked against the last funding event with a varying rate from `fapi/v1/fundingRate`. Not the last file: see ghost candles in §2.
- **Funding interval:** gaps between consecutive events in `data/futures/um/monthly/fundingRate/<SYMBOL>/`, keeping only gaps of 1, 2, 4 or 8 hours. `fapi/v1/fundingInfo` confirms the current interval (BTC 8h, SOL 8h, WIF 4h).

## 2. Data problems found during P1.1 (input for P1.4, P1.5, P2.1)

1. **Ghost candles after delisting.** The archive keeps publishing flat, zero-volume daily candles after a perp is delisted: SXPUSDT has 217 after 2025-12-05, and HNTUSDT has 475 after 2023-03-20. Several delisted symbols seem to end on 2024-05-28, but that is an archive artifact, not a real date. Rule for L1: a pair's last trading day is its last candle with volume > 0, checked against its last funding event. Zero-volume runs at the end of a series must fail the quality check (P2.1), not pass as real prices.
2. **Ghost funding events.** HNTUSDT's funding series runs until 2024-08-15, 17 months after its last trade. Funding events after the last trading day must be dropped.
3. **Missing funding rows.** WIF, ORDI, TIA and AERGO each have one 8h gap on 2026-06-24 (08:00 → 12:00 → next event) in otherwise 4h series, so one event is missing. AERGOUSDT has no July 2026 funding file, though it traded until 2026-07-23. The funding-events table (P2.3) must report gaps against the expected interval, not silently use the observed one.
4. **No 1h interval seen** in the sampled symbols (BTC, ETH, SOL, XRP, DOGE, LINK, AVAX, 1000PEPE, WIF, ORDI, TIA, SUI, INJ, and 10 delisted). P1.5 tests the 8h → 4h → 2h case (SOL, Nov 2022) and 4h → 2h (AERGO, Apr 2025). A 1h case needs a symbol found later.
5. **Network access.** From the developer's machine on 2026-12-13, `fapi.binance.com` first returned NXDOMAIN from the ISP's DNS and `api.binance.com` timed out. A few hours later both answered. Access to Binance from this network is unreliable; P1.2 must fail loudly on network errors, never with half a download.
6. **Delisted symbols disappear from the API.** SXPUSDT and AERGOUSDT are missing from `exchangeInfo`, and `fapi/v1/klines` answers `Invalid symbol`. So the exchange API, and Freqtrade's `download-data` (which loads markets from it), likely cannot fetch their candles at all; P1.2 confirms. Only the archive still has them, and its licence restricts it to personal audit use (D5). This collides with Rule D4 (keep delisted pairs) for users and needs a human decision before P2.2.
7. **Ghost funding events in the API too.** `fapi/v1/fundingRate` keeps publishing events for delisted perps, up to today. SXPUSDT: real events end 2025-12-05 08:00. After a 6-month gap come 583 events from 2026-06-02 at a constant rate of 0.0001 and a constant mark price of 0.0000663, 1000× below the last real price (0.0656). AERGOUSDT: varying rates until 2026-07-24 04:00, then a flat 0.00005 with a still-moving mark price until 07-31, then frozen values until today, with no gap. Any funding event after the last traded minute must be dropped (P2.3).

## 3. Raw download with Freqtrade (P1.2)

- Command: `make ft-download`, which runs `freqtrade download-data --config /ft/config/binance-futures.json --datadir /ft/raw/binance --include-inactive-pairs --timerange 20190901-20270101 -t 1m 5m 1h` in the `download` compose service. That service is the only one that mounts `data/raw` (writable) and mounts no snapshots or holdout.
- The days of a forward test come in another way: the service `new-days` writes them into `data/forward/<number>/` and never sees `data/raw` ([forward.md](forward.md) §3).
- The end date (since L.7) isn't exact: Freqtrade asks for whole blocks, so the last one can bring rows of 2027 along. The split drops them (§10).
- Output: `data/raw/binance/futures/<PAIR>-<tf>-{futures,mark,funding_rate}.feather`. Freqtrade stores mark price and funding at 1h, its funding timeframe for Binance.
- Run on 2026-12-13, Freqtrade 2026.11: 41 minutes, 224 MB, exit 0. Log: `reports/p1.2-download-20261213.log` (local only).

### Coverage (rows = expected on a gap-free grid unless noted)

| Pair | Candles 1m / 5m / 1h | Mark price (1h) | Funding events |
|---|---|---|---|
| BTC | 2019-09-08 17:55 → 2026-12-13; 5m and 1h complete; **1m missing one candle: 2019-09-08 19:00** | from **2019-12-23 11:00** only (none for the first 3.5 months) | 7,954 from 2019-09-10 08:00; all gaps 8h |
| SOL | 2020-09-14 07:00 → 2026-12-13; complete | from 2020-09-13 11:00 (20 h *before* listing) | 6,921 from 2020-09-13 16:00 (before listing); gaps 8h, plus 2h × 98 and 4h × 3 in Nov 2022 |
| WIF | 2024-01-18 14:15 → 2026-12-13; complete | from 2024-01-18 08:00 (before listing) | 6,358 from 2024-01-18 16:00; gaps 4h, plus one 8h gap ending 2026-06-24 08:00 |
| SXP | **nothing**: Freqtrade cannot download it | nothing | nothing |
| AERGO | **nothing**: Freqtrade cannot download it | nothing | nothing |

### Findings

1. **Freqtrade silently skips delisted pairs.** Even with `--include-inactive-pairs`, SXP and AERGO are dropped. The only sign is one warning, "No pairs available for download", and the exit code is 0. They aren't in Binance's market list any more (§2.6), so the API has no way to serve them. L1 must compare the files on disk with the universe and **fail loudly** on any pair without data (Rule D4). Data source for delisted pairs: D-009.
2. **The 2026-06-24 funding gap is real, not an archive bug.** The exchange API shows the same 8h gap for WIF as the archive (§2.3), so Binance skipped that event. P2.3 must keep it as a gap, not fill it.
3. **Mark price and funding exist before the first trade** (SOL, WIF). For BTC, mark price only starts 3.5 months after listing. Cost overlay (P6) must not assume mark data exists for every candle.
4. **Archive fast path not used.** Freqtrade tries `data.binance.vision` first, finds no BTC file for 2019-09-08 (the archive starts in 2020) and falls back to the REST API for everything. The download still worked, just slowly. Splitting the range (`-20200101`, then `20200101-`) would make it faster.
5. **Flaky network handled.** 110 requests to `fapi.binance.com` failed (108 `ExchangeNotAvailable`, 2 `RequestTimeout`), and Freqtrade's retries recovered all of them. The coverage check above confirms nothing was lost. This proof must be repeated on every download: Freqtrade's exit code alone isn't enough.

## 4. Binance Vision archive (P1.3)

Personal, non-commercial use only (Rule D5, CC BY-NC-SA 4.0). Never ship, host or redistribute these files.

- Command: `make vision-download`, which runs `python -m valain.data_guard.vision --out data/raw/binance_vision <symbols>`. No new dependency. Files from 2027 on are left out (D-036).
- Datasets: `klines` 1m / 5m / 1h, `markPriceKlines` 1h, `fundingRate` (monthly only, the archive has no daily funding files).
- Layout: `data/raw/binance_vision/futures/um/{monthly,daily}/<dataset>/<SYMBOL>/[<tf>/]<file>.zip`, each next to its `.CHECKSUM`, plus `NOTICE.txt` with the licence.
- Integrity: every zip is checked against Binance's SHA-256 `.CHECKSUM` before it is kept; it is written to `.part` and renamed, so an interrupted run leaves no half file. A rerun skips files whose hash already matches, and replaces one that changed upstream.
- **Both monthly and daily files are downloaded.** Monthly files can be truncated: SOLUSDT `klines/1m` 2022-02 ends 2022-02-25 23:59 although the daily files for 02-26 to 02-28 exist. The audit (P1.4) uses the union of both and reports where they disagree.
- Run on 2026-12-22: 36,182 zips (BTC 10,555, SOL 9,476, WIF 4,447, SXP 8,866, AERGO 2,838), 1.3 GB, all checksums verified, no `.part` left. The run was killed twice by the OS for low memory (unrelated to the script) and resumed. Log: `reports/p1.3-vision-20261222.log`; coverage: `reports/p1.3-coverage-20261222.txt` (local only).

### Coverage (union of monthly and daily; gaps against a gap-free grid)

| Pair | Candles 1m / 5m / 1h | Mark price (1h) | Funding events |
|---|---|---|---|
| BTC | **2019-12-31 00:00** → 2026-12-20 23:59; complete | 2019-12-23 11:00 →; **missing 2019-12-25 00:00 … 12-30 23:00** (144 h) | 7,578, 2020-01-01 → 2026-11-30 16:00 |
| SOL | 2020-09-14 07:00 → 2026-12-20; complete | from 2020-09-13 11:00; complete | 6,883 → 2026-11-30 16:00 |
| WIF | 2024-01-18 14:15 → 2026-12-20; complete | from 2024-01-18 08:00; complete | 6,283 → 2026-11-30 20:00 |
| SXP | 2020-07-21 09:00 → 2026-06-01 23:59 (ghosts); **last volume 2025-12-05 09:00** | 2020-07-21 03:00 → 2026-06-01; complete | 5,890 → 2025-12-05 08:00 |
| AERGO | 2024-09-10 12:15 → 2026-07-23 23:59; **missing 2025-04-16 00:00 … 10:59** (in every timeframe and in mark price) | from 2024-09-10 11:00 | 4,002 → **2026-06-30 20:00** (no July file) |

### Findings

1. **The archive is the only source for delisted pairs.** SXP and AERGO are complete here (apart from the AERGO gap) and absent from the API (§3.1). Each user may download it for personal use (D-009).
2. **Monthly files can be incomplete; daily files can too.** SOL 2022-02 monthly is truncated (36,000 rows missing); SXP 1m has one day only in daily and another only in monthly. Never trust one granularity alone.
3. **Whole-day gaps remain** after the union: BTC mark price 2019-12-25 … 12-30, AERGO everything 2025-04-16 00:00 … 10:59 (the end of a pause: it was delisted since 2025-03-27, §12). P1.4 checks whether the API has them.
4. **Funding lags.** Funding exists only as monthly files, so it ends at the last full month (2026-11-30), while candles reach 2026-12-20. Recent funding must come from the API.
5. **The archive starts later than the API for BTC.** Candles start 2019-12-31, funding 2020-01-01; the API has both from 2019-09. Funding counts match the API's (§3) once the different date ranges are allowed for (BTC: 7,954 − ≈338 before 2020 − ≈39 after 11-30 ≈ 7,578); P1.4 compares them event by event.

## 5. Audit: Freqtrade download vs Vision archive (P1.4)

- Command: `make audit`, which runs `python -m valain.data_guard.audit --freqtrade data/raw/binance/futures --vision data/raw/binance_vision --out reports/audit <symbols>`. One Markdown report per pair: `reports/audit/<SYMBOL>.md` (local only).
- What it compares: candles 1m / 5m / 1h (open, high, low, close, volume), mark price 1h (open, high, low, close) and funding events (rate), matched on the open time (funding: `calc_time` rounded to the minute, as it has a few ms of jitter). Values are compared **exactly**: both sources come from the same exchange, so any difference is a real difference.
- What it reports per dataset: rows in each source, rows in both, runs of rows only in one source, runs of rows whose values differ, gaps in both, the last candle with volume > 0 (where trading ends for a delisted pair), and timestamps where Vision's monthly and daily files disagree. A pair with no Freqtrade file is marked **no file** (the delisted-data gap of §3.1).
- Vision's monthly and daily files are merged; **on a conflict the daily file wins**, because monthly files can hold flat zero-volume filler candles where the daily file and the API have real trades (BTC 1m 2023-11-10 15:06–16:45: 99 of 100 daily candles equal Freqtrade's, the monthly ones are flat).
- It works one year at a time, so memory stays flat even for BTC 1m. Run on 2026-12-22: about 10 minutes for the 5 pairs.

### Results (2026-12-22)

| Pair | Candles | Mark price | Funding |
|---|---|---|---|
| BTC | 1m: 3,656,761 in both, **115 differ** in 11 runs; 5m: 29 differ; 1h: 8 differ. Only Freqtrade: 2019-09-08 → 2019-12-30 (archive starts later). Only Vision: after 2026-12-13 10:00 (Freqtrade download ends). Gap in both: 1m 2019-09-08 19:00 | identical where both exist; only Freqtrade has 2019-12-25 … 12-30 (§4.3) | identical; Freqtrade has 338 extra before 2020, 38 after 2026-11-30 |
| SOL | 1m and 5m identical; **1h: 7 differ** | identical | identical; 38 extra in Freqtrade after 2026-11-30 |
| WIF | 1m and 5m identical; **1h: 7 differ** | identical | identical; 75 extra in Freqtrade after 2026-11-30 |
| SXP | Freqtrade: no file. Vision only; last volume 2025-12-05 09:00, ghost candles to 2026-06-01 | Vision only | Vision only, 5,890 events |
| AERGO | Freqtrade: no file. Vision only; last volume 2026-07-23; gap 2025-04-16 00:00–10:59 | Vision only, same gap | Vision only, 4,002 events (no July 2026) |

### Findings

1. **The two sources agree almost everywhere.** Mark price and funding are identical wherever both exist; SOL and WIF 1m and 5m candles are identical over 3.3 M and 1.5 M candles.
2. **1h candles differ at the same hours for every pair**: 2024-03-27 12:00, 2024-03-28 10:00–11:00 (BTC to 12:00), 2024-10-28 20:00–21:00, 2025-01-14 13:00 and 15:00. These are exchange-wide events, not one coin's problem. At 2024-10-28 20:00 the SOL and WIF 1m candles are flat with zero volume until 21:13 in both sources (BTC: only in Vision; Freqtrade's BTC 1m candles have trades, found by P2.1), yet Freqtrade's (the API's) 1h candle shows a full hour of trading (BTC volume 5,537), and Vision's 21:00 1h open is not its own first 1m open. So **1h candles are not always the aggregate of the 1m candles**, in either source. P2.1 must check that higher timeframes match the 1m aggregation, and the cost overlay must not mix timeframes blindly (`--timeframe-detail` 1m would see a flat hour where the 1h candle shows trading).
3. **BTC 1m differs in 11 short runs** (2023-11-14 11:38–11:42, 2024-03-27 12:26–12:32, 2024-10-28 20:00–21:14, 2025-01-29 01:22–01:37, …). In some, one side is flat at one price with volume 0 while the other has trades (2023-11-14: Vision flat; see also the monthly filler above); in others both have trades with different values (2024-03-27). Without a third source we can't say which is right. P2.1 flags flat zero-volume runs inside otherwise active trading.
4. **No unexplained missing data.** Every "only in one source" run is explained by the different date ranges (archive starts 2019-12-31 for BTC; Freqtrade download ends 2026-12-13; archive funding ends 2026-11-30), except the BTC mark-price days 2019-12-25 … 12-30, which only Freqtrade has. The one 1m candle missing in both (BTC 2019-09-08 19:00) and AERGO's 2025-04-16 gap (its relaunch, §12) are real gaps.
5. **Delisted pairs exist only in the archive.** For SXP and AERGO the report can only describe the archive; nothing confirms it. They are used all the same (D-009, §12), because leaving them out would be worse.

## 6. Funding in Freqtrade backtests (P1.5)

How the pinned Freqtrade (2026.11) charges funding in a backtest, read from its source (`Exchange.combine_funding_and_mark`, `Exchange.calculate_funding_fees`, `Backtesting._run_funding_fees`) and proven by `tests/integration/test_funding_intervals.py` (`make test-integration`). That test runs a backtest on synthetic data: one long held 2026-01-01 00:00 → 01-05 00:00 through funding every 8h, then 4h, then **1h**, then 8h again, each segment with a different rate, so the fee shows exactly which events were charged.

**Mechanism.** On load, the funding events (stored at the 1h funding timeframe, times floored to the second) are inner-joined with the 1h mark-price candles on the hour. A trade pays, per unit held, the sum of `rate × mark open` over every joined row with `open_date ≤ time ≤ close_date`; longs pay positive rates, shorts receive them. There is no fixed schedule (no `funding_fee_times`), so the interval is whatever the event rows say.

| Question | Answer | Verdict |
|---|---|---|
| Interval changes 8h → 4h → 1h → 8h | Every event row is charged, at any spacing (test: 2 + 6 + 24 + 2 events, exact). The real SOL Nov 2022 change (8h → 4h → 2h → 8h) is in Freqtrade's download as event rows (§3), so it is charged the same way. | **Correct** |
| Which price | Mark price open at the event, not the last price. | **Correct** |
| Event exactly at the open or the close | Both charged. A backtest fills at the candle open, so a trade opened on a funding hour pays that hour. Freqtrade's live code does the same on purpose: `funding_fee_cutoff` assumes Binance still charges positions opened up to 15 s after the hour. | Correct by Freqtrade's convention. The cost overlay checks the engine by the same rule, but doesn't count such a payment as income (D-019) |
| Mark candle missing at an event (inside the data) | The gap is filled with the previous mark close (`ohlcv_fill_up_missing_data`; logged only if > 1 % is missing), so the event is charged at a stale mark price. | Acceptable; L1 must report mark gaps (§4.3) |
| Events before the first mark candle | **Silently dropped** by the inner join. Real case: Freqtrade's BTC download has funding from 2019-09-10 but mark price only from 2019-12-23 (§3.3), so a BTC backtest before 2019-12-23 pays no funding at all, with no warning. | **Wrong → workaround** |
| `futures_funding_rate` set in the config | (Source only, not tested.) Leading hours without funding rows get the flat rate at **every mark hour**, i.e. hourly, and with no funding data at all every hour is charged. | **Never set it** (Rule D4) |

**Workarounds (inputs for P2.3, P2.6, P6.2).**
1. A snapshot must only cover the time where both funding events and mark candles exist, or the L1 check must fail loudly on any funding event without a mark candle.
2. Mark-price gaps are reported (P2.1), never silently left to Freqtrade's fill-up.
3. Our cost overlay re-prices funding from the real funding-events table (P2.3), and compares it with Freqtrade's `funding_fees` per trade by the same both-ends-included rule: a difference means a data problem. Done in P6.2 (cost-overlay.md §2).
4. `futures_funding_rate` stays unset in every config; the engine adapter (P3.1) should reject a config that sets it.

## 7. Quality checks (P2.1)

- Command: `make quality`, which runs `python -m valain.data_guard.quality --data data/raw/binance/futures --out reports/quality <symbols>`. Input: Freqtrade's futures files (`<PAIR>-{1m,5m,1h}-futures`, `-1h-mark`, `-1h-funding_rate`, Feather). One Markdown report per pair in `reports/quality/` (local only). **Exit code 1 if any pair has an ERROR.**
- This check, the audit, the funding table and the snapshot refuse a folder of the holdout (Rule D2).
- **ERROR** means the data is corrupt, or Freqtrade would silently mishandle it. A snapshot (P2.6) must not be built from it. **WARN** means a market or exchange quirk that the snapshot must record but that doesn't block it.

| Severity | Check | Applies to |
|---|---|---|
| ERROR | file missing or empty (a pair of the universe without data, Rule D4) | all |
| ERROR | missing or non-finite value; price ≤ 0; negative volume | candles, mark (volume: candles) |
| ERROR | high below max(open, close) or low above min(open, close) | candles, mark |
| ERROR | timestamp off the candle grid; duplicate timestamp; not sorted | candles, mark, funding |
| ERROR | zero-volume run of **a day or more**: ghost candles after a delisting (§2.1), also in the middle of the data, when the pair was launched again later (§12) | candles |
| ERROR | funding event not on a full hour (after Freqtrade's flooring to the second), or **outside the mark-price data**: Freqtrade drops both silently (§6) | funding |
| WARN | gap (missing candles), listed as runs | candles, mark |
| WARN | zero-volume candles (all other runs) | candles |
| WARN | outlier move: `max(|log(close / previous close)|, log(high / low))` is more than **20×** the median of that move over the previous day **and** more than **0.03** | candles, mark |
| WARN | 5m or 1h candle differs from the aggregate of its 1m candles (prices exact, volume to 1e-6 relative); only complete hours/5-minute blocks are compared (P1.4 finding 2) | candles 5m, 1h |
| WARN | funding event in a mark-price gap (charged at the previous mark close, §6) | funding |
| WARN | funding event after the last candle with volume > 0 (ghost funding, §2.7) | funding |
| WARN | funding gap longer than both neighbouring gaps: a likely missing event (§2.3). A change of interval is a step, so it is not flagged | funding |

- The structural ERROR checks run first. If one fails, the WARN checks of that file are skipped, because they assume clean, sorted data. The zero-volume ERRORs don't stop them.
- The outlier and zero-volume thresholds are heuristics for WARN only. They don't feed a verdict, so changing them needs no DECISIONS entry. Verdict thresholds stay under Rule I7.

### Results on Freqtrade's download (2026-12-22, 7 s)

| Pair | Result | Notes |
|---|---|---|
| BTC | **FAIL** (1 error, 10 warnings) | ERROR: 313 funding events 2019-09-10 08:00 … 2019-12-23 08:00 lie before the first mark candle. WARN: 1m gap 2019-09-08 19:00; zero-volume runs (longest 171 min on 2019-09-09, the second day of trading); outliers on known crash days (2020-03-12, 2021-05-19, 2025-10-10, …); 1h/5m candles that differ from the 1m aggregate (19 / 30) |
| SOL | PASS (8 warnings) | zero-volume run 2024-10-28 20:00–21:13; outliers; 1h/5m aggregate differences (19 / 38). The real interval changes of Nov 2022 are not flagged |
| WIF | PASS (9 warnings) | same 2024-10-28 run; the missing funding event before 2026-06-24 08:00 is flagged |
| SXP, AERGO | **FAIL** (5 errors) | no files (§3.1). Since P2.2 they have files and pass (§12) |

Exchange-wide events show up in every pair: zero volume 2025-08-29 06:19–06:36 (BTC, SOL, WIF) and 2024-10-28 20:00–21:13 (SOL, WIF). A snapshot of BTC must start at 2019-12-23 11:00 or later (P2.6), or it fails.

## 8. Funding-events table (P2.3)

- Command: `make funding`, which runs `python -m valain.data_guard.funding --data data/raw/binance/futures --out reports/funding <symbols>`. Output per pair: `<SYMBOL>.csv` (the table) and `<SYMBOL>.md` (interval history, missing events). Exit code 1 if a pair has no funding or 1m candle file (Rule D4). The CSV ends before 2026-01-01, because agents may read reports.
- Built from the funding file in `data/raw`. For a delisted pair that file comes from the archive (§12), so its table is for personal use only, too (Rule D5). The cost overlay (P6.2) uses the same function, `events()`, on the snapshot's funding file.

| Column | Meaning |
|---|---|
| `time`, `utc` | event time, floored to the second (Unix ms, and ISO 8601) |
| `rate` | funding rate as published; longs pay positive rates |
| `interval_h` | hours since the previous event, i.e. the period the payment covers. First event: hours to the next one. After a missing event: the shorter of the two neighbouring gaps |
| `missing_before` | events that should have come between the previous event and this one, else 0 |

- **Missing event or interval change?** A gap longer than both neighbouring gaps is a missing event; a lasting step is an interval change. Limit: a missing event right next to an interval change, or at the very end of the data, can't be told apart from the change.
- Missing events are **counted, never filled**: Binance skipped them (§3.2), so nothing was paid. The time between a delisting and a relaunch (§12) has no missing events.
- Events after the last candle with volume > 0 are ghosts and dropped (§2.2, §2.7).
- An interval other than 1, 2, 4 or 8 h raises an error.

### Check against exchange history (2026-12-22)

Every event was compared with Binance's archive (personal audit), including its own `funding_interval_hours` column. BTC, SOL and WIF use our table, which comes from the API. SXP and AERGO have no Freqtrade data, so there only the interval logic was tested, on the archive's own rows.

| Pair | Events compared | Time or rate differs | Interval differs | Missing events |
|---|---|---|---|---|
| BTC | 7,578 | 0 | 0 | 0 |
| SOL | 6,883 | 0 | 1: 2022-11-10 04:00 (ours 4h, Binance 2h) | 0 |
| WIF | 6,283 | 0 | 0 | 1, before 2026-06-24 08:00 |
| SXP (logic only) | 5,890 | – | 0 | 0 |
| AERGO (logic only) | 4,002 | – | 2: 2025-04-16 16:00 (4h, 2h), 2025-04-25 12:00 (2h, 4h) | 1 |

The 3 interval differences are one of definition: each is the last event before a change, which Binance already labels with the **new** interval. Our value is the time actually covered. No cost depends on it, because funding is charged per event (§6). Not compared: events after 2026-11-30 (archive funding ends there) and BTC before 2020. The live API answered HTTP 403 on 2026-12-22.

## 9. Dataset hash (P2.4)

One SHA-256 identifies a whole data folder. It names the snapshot folder (`data/snapshots/<hash>/`, P2.6) and goes into every trial and verdict (Rule I5). Code: `dataset_hash()` in `src/valain/data_guard/dataset_hash.py`.

**The rule, `valain-dataset-v1`:**
1. For every file under the folder, at any depth, take the SHA-256 of its raw bytes (lowercase hex).
2. Build the JSON object `{"files": {"<path>": "<sha256>", …}, "scheme": "valain-dataset-v1"}`. Paths are relative to the folder and use `/`.
3. Write it as canonical JSON: keys sorted, no spaces (`,` and `:` as separators), non-ASCII characters kept, UTF-8.
4. The dataset hash is the SHA-256 of that text (lowercase hex).

So one changed candle, a renamed, added or removed file, or a file in another folder gives a new hash. The folder's own name, location and file dates don't count. The hash is not stored inside the folder, because it would change it.

- **It never changes silently.** A different rule needs a new scheme name. `test_hash_follows_the_written_rule` locks this one against a value built by hand.
- **It fails** on an empty or missing folder, on a folder it can't read, on links and junctions (their target could change), and on any folder that is, or contains, `holdout` (Rule D2). The holdout check happens before anything inside it is listed.
- **Limit:** it hashes bytes, not values. Writing the same candles again with the same library version gives the same hash (tested), but another polars or Freqtrade version may write the same values as different bytes, and so give a new hash. That errs on the safe side: equal hashes always mean equal data. To compare values, use the audit (§5).

## 10. Holdout split (P2.5)

- **The holdout is the year 2026:** from 2026-01-01 00:00 UTC (D-011) until 2027-01-01 00:00 UTC (D-036), the same for every pair. A row before it is research data. A row after it is neither: those days are for watching live and for forward tests only ([forward.md](forward.md) §1). The last research candle is the one that opens just before midnight, and it closes at the split. The funding event at 00:00 is holdout.
- Code: `src/valain/data_guard/holdout.py`. Both dates are constants, so no command can move them.
  - `split_folder(src, research, holdout)` cuts every file in two and leaves out the days after the holdout. Both target folders must be new, so a holdout is never overwritten. They get their final names only when everything is written; a crash leaves `*.part` folders.
  - `check_no_holdout(datadir)` raises if any file has a row from the holdout period, or if the folder has days from before and from after it, also in different files. It also refuses what it can't check: files other than Feather, rows without a date, links, and the holdout folder itself. P2.6 and the engine adapter (P3.1) must call it on every `--datadir` before Freqtrade runs.
- **Freqtrade can't reach the holdout:** the `freqtrade` service mounts only config, build and fixtures, and `new-days` only config and one folder of `data/forward`. `test_freqtrade_never_mounts_the_holdout_or_any_real_data` locks that list.
- **The real holdout isn't cut yet.** It is cut once, from the same input as the frozen snapshot (P2.6). Rule D2 lets no code touch `data/holdout/` before the vault (L.1) exists, so the human runs that command.
- **`data/raw` still holds the holdout period.** Freqtrade never sees it (Rule D1). Research must use snapshots only; `data/raw` is for the L1 data checks, never for looking at prices to design a strategy. Agents never open it, and only the human runs the L1 tools (Rule D2, D-029).

Checked on Freqtrade's download (2026-12-22, 3 s, in a temporary folder): in all 15 files the two halves add up exactly to the original (it had no day of 2027), the research half passes `check_no_holdout`, and the unsplit folder is refused. Research data left: BTC 3.3 M, SOL 2.8 M and WIF 1.0 M 1m candles.

## 11. Frozen snapshot (P2.6)

- Command: `make snapshot`, which runs `python -m valain.data_guard.snapshot --raw data/raw/binance --snapshots data/snapshots <symbols>`. Code: `freeze()` and `verify_snapshot()` in `src/valain/data_guard/snapshot.py`.
- Steps, all in a temporary folder until the end:
  1. **Trim** each pair to start at its first mark-price candle, because Freqtrade silently drops funding before it (§6). For BTC that is 2019-12-23 11:00.
  2. **Split** at the holdout dates (§10).
  3. **Quality checks** (§7) on the research half. Any ERROR stops the freeze, and so does a pair without data (Rule D4).
  4. **Hash** (§9) and store as `data/snapshots/<hash>/futures/*.feather`.
- Only the engine adapter hands it to Freqtrade, mounted read-only for one run. The compose service for tests doesn't have it, and the two for downloads (`download`, `new-days`) only run `download-data`. So no command in this repo starts a backtest on real data that is missing from the registry (P8.2).
- **The record** `data/snapshots/<hash>.json` sits next to the folder: the snapshot and holdout hashes, holdout date, hash scheme, each pair's start, and the quality warnings.
- **Made-up data** is frozen with `freeze(..., made_up=True)`, which writes `"made_up": true` into the record. Every other snapshot counts as real, wherever it lies, so its runs go to `registry/main/` of the project folder that holds it (P7.4, D-028).
- **The snapshot of a forward test** has only days from 2027 on, and `"forward": true` in its record ([forward.md](forward.md) §3). The engine takes it only for the run of a forward test. `python -m valain.data_guard.new_days` makes it, from `data/forward/<number>/`. `make snapshot` never makes one, `make listing` never takes one, and the MCP server neither lists nor takes one.
- **Freezing again** from the same download gives the same hash and changes nothing. `verify_snapshot()` recomputes the hash and checks for holdout rows. The engine adapter (P3.1) must call it before every run and accept no other `--datadir`.
- The funding-events table (§8) isn't stored; the cost overlay builds it from the snapshot's funding file.

**Cutting the real holdout (human only, Rule D2).** The record already holds the holdout's hash, fixed before any research. The human runs this once, before downloading raw data again:

```
uv run python -m valain.data_guard.snapshot --raw data/raw/binance --snapshots data/snapshots --cut-holdout data/holdout BTCUSDT SOLUSDT WIFUSDT SXPUSDT AERGOUSDT
```

It writes `data/holdout/<snapshot hash>/`. It stops if that folder exists, or if the raw holdout period no longer matches the recorded hash. A new snapshot (for example with delisted pairs) gets its own cut, at the same date.

Until then `make data` and `make ft-download` refuse to run, because Freqtrade adds the newest days to the raw files on every call. After the cut, a human who wants newer data adds `HOLDOUT_CUT=yes` to the command. No agent does that.

### First real snapshot (2026-12-22, 10 s)

`0446ba9e802556b4ca4f4d5874360a6ccfaa8aff5133a19edce63387fe23e392`, holdout hash `dc0ba987ed098eac313034d6dc28b2abd75b713ea982a28407f722d666bb7465`.

| Pair | 1m candles | Funding events |
|---|---|---|
| BTC | 3,168,780, 2019-12-23 11:00 → 2025-12-31 23:59 | 6,601 |
| SOL | 2,785,980, 2020-09-14 07:00 → 2025-12-31 23:59 | 5,881 |
| WIF | 1,027,305, 2024-01-18 14:15 → 2025-12-31 23:59 | 4,280 |

**It isn't fit for a verdict:** SXP and AERGO are missing, so it has survivorship bias (Rule D4). The snapshot of §12 replaces it. It stays, because a snapshot is never changed (Rule D3) and its bias checks are in the registry.

## 12. Universe with delisted pairs (P2.2)

`src/valain/data_guard/universe.json` lists every pair of the research with the periods in which it traded: BTC, SOL and WIF, which still trade, and SXP and AERGO, which don't (§1). It is the only list of pairs: the Makefile reads it, and a test compares it with the config of the raw download.

A date is the first or last minute **with a trade in our data**. Two of them differ a little from the exchange's own:
- BTC: 2019-09-08 17:57. Binance gives 17:55 as the time of listing.
- AERGO: 2026-07-23 23:59, because the archive ends there. Binance settled it on [2026-07-24 at 06:30](https://www.binance.com/id/square/post/347397269696433), so the last hours are missing. They are in the holdout period.

**AERGO was delisted twice.** Its last trade before a long pause was on 2025-03-27 at 09:00, and the next one on 2025-04-16 at 11:00, at five times the price (0.067 and 0.328). In between, the archive has the same ghost data as after any delisting: 28,259 flat candles without volume and a funding rate that no longer changes. Press reports of the time confirm the settlement on March 27 at 09:00 UTC ([one](https://nairametrics.com/2025/03/21/binance-delists-five-cryptocurrencies-following-routine-assessment), [two](https://coingape.com/binance-to-delist-these-5-major-crypto-price-crash-imminent)). So it has two periods in the list, and a trade that is open after a delisting is refused by the engine interface (`src/valain/engine/README.md`). Without that, a long position over the pause would show a gain of 390% that nobody could have made.

**Files for delisted pairs** (`make delisted`, `src/valain/data_guard/delisted.py`). Freqtrade can't download them, so we make the same five files from the user's own copy of the Binance Vision archive (§4, D-009):
- Daily and monthly files are merged as in the audit: the daily file wins (§5).
- Everything after a delisting is dropped, until the next launch if there is one: ghost candles, mark prices and ghost funding (§2). What the archive has from before the first listing stays, as in Freqtrade's own files: a few hours of mark prices, and one funding event of SXP.
- The periods with trades in the archive must be exactly those in `universe.json`, or nothing is written. A day or more without a trade ends a period.
- None of the five files may have a hole inside a period, or nothing is written. A hole in the holdout period is only a warning.
- Then the pair goes through the same quality checks, hash and freeze as the others (§7, §9, §11).

The whole path, on the user's machine: `make data`. It also saves the market list and the margin table, and runs the audit. Once there is a snapshot it refuses to run, so that nobody loses the holdout by downloading newer days (§11).

**These files, and every snapshot and funding table made from them, hold archive data.** They are for the user's personal use only: never share, host or publish them (Rule D5).

### Result (2026-12-23)

Both pairs pass the quality checks (SXP 9 warnings, AERGO 14). The new snapshot with all five pairs is `e54bb92606af25c02d7115c5172adf8719054db153a54f94b01b2fb70ae51f06`, holdout hash `2659ad554b4eff92d4a25caba77354238b711f8776b5c3d96c4c811a9e855e1e`. The human cuts its holdout with the command in §11.

| Pair | 1m candles | Funding events |
|---|---|---|
| SXP | 2,826,721, 2020-07-21 09:00 → 2025-12-05 09:00 | 5,890 |
| AERGO | 658,666, 2024-09-10 12:15 → 2025-12-31 23:59, without the pause | 2,797 |

- The snapshot `57a3177f…` from earlier the same day still has AERGO's ghost data. Don't use it. No run ever used it.
- AERGO's archive has no funding for July 2026 (§4). `make delisted` warns about it. It only concerns the holdout, but whoever opens that must know: AERGO's last three weeks there would look free of funding.
- `make audit` can't check these two pairs: it would compare the archive with itself. Its report says so.

**Limits**
- Freqtrade needs more than the candles to trade them: §13.
- The human picked these five pairs by hand (§1). Two of five are delisted, but the list is no fair sample of all Binance perps, of which there have been many hundreds.

## 13. Trading delisted pairs (P2.8)

Freqtrade trades only pairs that are in Binance's market list and in its own margin table. Both only have today's pairs. So we add SXP and AERGO to both, as data files (D-026). Freqtrade's code stays as it is (Rule F1), and the hash of each file is in every report and in the registry.

```bash
make listing
```

It is the last step of `make data`, and takes the newest snapshot that isn't one of a forward test. For the snapshot of §12 it is this command:

```bash
uv run python -m valain.data_guard.listing --snapshot data/snapshots/e54bb92606af25c02d7115c5172adf8719054db153a54f94b01b2fb70ae51f06 --markets data/markets
```

On Windows without `make` and `uv`, write `.venv\Scripts\python` instead of `uv run python`. It reads the newest `binance-DATE.json` and `margin-tiers.json`, and writes two new files beside them: `binance-DATE_with-delisted.json` and `margin-tiers_with-delisted.json`. Existing files are never changed. Neither is the entry of a pair that still trades; one that is listed but no longer trades gets a new entry. After a newer `make markets`, run it once more. The MCP server takes the new files by itself.

| What | Where it comes from |
|---|---|
| Tick size and lot size | The finest that the prices and volumes of the snapshot's 1m candles show. Binance's own values of that time aren't in our data. For the other pairs, today's values apply to old candles too |
| Smallest order | 5 USDT, as for 973 of the 983 markets in the list of 2026-12-23 |
| Maintenance margin and largest leverage | [`delisted_tiers.json`](../../src/valain/data_guard/delisted_tiers.json), copied from the table in the official image `freqtradeorg/freqtrade:2025.11`, digest `sha256:ea479552f58daf13bc79d236f79f975dd9d1a0a5937e152903b26cd06ed2a3b0`. That file has the SHA-256 `3429aa8ad354f7a0cb8962f32d715af3415a0ae1ea0c176ea0fc8dfddef4dc1e`. The image was built on 2025-11-30, five days before SXP was delisted, and was only used to read this file. Freqtrade is GPL-3.0, like this project |

**What happens at a delisting** (dsl.md §2):
- A trade that is open in the pair's last candle ends at the close of that candle, the last price in our data. That price isn't rounded to a tick size, because a settlement is no order. If its stop, take-profit or `max_hold`, an exit rule or a liquidation comes earlier in that candle, that counts.
- Its money is free from that candle on. It pays the same fee and market impact as any exit.
- Nothing opens from the last candle on. AERGO may trade again after its second launch (2025-04-16 11:00) and a new warm-up.

**Proof,** in the pinned Freqtrade with made-up prices under these names: `tests/integration/test_delisting.py`.

**Limits**
- Binance settles at a price that it works out itself, not at the last trade. That price isn't in our data.
- Binance announces a delisting days ahead (AERGO: §12), and may refuse new positions before it. The backtest trades until the last candle, as if nobody knew.
- The time of a result is the open of the last candle. So the money is free up to one candle too early: a minute or less for both pairs here, because both were delisted at 09:00 sharp.
- The margin table is one from late 2025. Binance changes these values, for all pairs.
- After an update of Freqtrade (G.1), delete `margin-tiers_with-delisted.json` and its market list, and make them again. Otherwise the old margins stay in use for all pairs.
