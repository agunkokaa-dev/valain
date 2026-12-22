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
| `AERGO/USDT:USDT` | AERGOUSDT | **Delisted**, listed *and* delisted inside the period, small cap | 2024-09-10 | **2026-07-23 23:59** in the archive; ≈ 2026-07-24 08:00 per the API ³ | 4h → 2h on 2025-04-16 18:00 → 4h on 2025-04-25 16:00 ² |

¹ The exchange's `onboardDate`. The Binance Vision archive only starts on 2020-01-01, so 2019-09-08 → 2019-12-31 has to come from the API (P1.2).
² Plus one missing funding row on 2026-06-24 (see §2).
³ The archive's last 1m candle is 2026-07-23 23:59 and it has no file for 07-24. The API's funding history still has varying rates at 07-24 00:00 and 04:00, and the 08:00 event is missing. So trading probably continued until about 07-24 08:00 and the archive lacks the last hours. P1.4 resolves this.

### How the dates were measured (2026-12-13)

Two sources, both read-only lookups. No data is stored in this repo, and archive use is personal audit only (Rule D5, D-006).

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

- Command: `make ft-download`, which runs `freqtrade download-data --config /ft/config/binance-futures.json --datadir /ft/raw/binance --include-inactive-pairs --timerange 20190901- -t 1m 5m 1h` in the `download` compose service. That service is the only one that mounts `data/raw` (writable) and mounts no snapshots or holdout.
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

Personal audit use only (Rule D5, CC BY-NC-SA 4.0). Never ship, host or redistribute these files.

- Command: `make vision-download`, which runs `python -m valain.data_guard.vision --out data/raw/binance_vision <symbols>`. Pure stdlib, no new dependency.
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

1. **The archive is the only source for delisted pairs.** SXP and AERGO are complete here (apart from the AERGO gap) and absent from the API (§3.1). Who may use this data is D-009.
2. **Monthly files can be incomplete; daily files can too.** SOL 2022-02 monthly is truncated (36,000 rows missing); SXP 1m has one day only in daily and another only in monthly. Never trust one granularity alone.
3. **Whole-day gaps remain** after the union: BTC mark price 2019-12-25 … 12-30, AERGO everything 2025-04-16 00:00 … 10:59 (the day its funding interval changed to 2h, §1). P1.4 checks whether the API has them.
4. **Funding lags.** Funding exists only as monthly files, so it ends at the last full month (2026-11-30), while candles reach 2026-12-20. Recent funding must come from the API.
5. **The archive starts later than the API for BTC.** Candles start 2019-12-31, funding 2020-01-01; the API has both from 2019-09. Funding counts match the API's (§3) once the different date ranges are allowed for (BTC: 7,954 − ≈338 before 2020 − ≈39 after 11-30 ≈ 7,578); P1.4 compares them event by event.
