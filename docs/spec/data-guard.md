# Data guard (L1) spec

Later tasks add sections here (quality checks P2.1, hashing P2.4, holdout split P2.5, snapshots P2.6).

## 1. Universe for the data audit (P1.1)

- Exchange: **Binance**, USDT-margined perpetual futures (`--trading-mode futures`). Freqtrade pair name: `<BASE>/USDT:USDT`.
- Approved by the human on 2026-12-13.
- All times UTC.

| Freqtrade pair | Binance symbol | Role | Listed (first candle) | Delisted (last candle with volume > 0) | Funding interval history |
|---|---|---|---|---|---|
| `BTC/USDT:USDT` | BTCUSDT | Benchmark, deepest order book | 2020-01-01 ¹ | active | 8h throughout |
| `SOL/USDT:USDT` | SOLUSDT | Large cap with a real interval change (P1.5) | 2020-09-14 | active | 8h → 4h on 2022-11-09 20:00 → 2h on 2022-11-10 06:00 → 8h on 2022-11-18 16:00 |
| `WIF/USDT:USDT` | WIFUSDT | Small-cap meme, thin order book (impact model, P6.1), listed in the middle of the period | 2024-01-18 | active | 4h since listing ² |
| `SXP/USDT:USDT` | SXPUSDT | **Delisted** after 5.4 years, still liquid to the end (≈ US$30M quote volume on its last day) | 2020-07-21 | **2025-12-05** | 8h throughout |
| `AERGO/USDT:USDT` | AERGOUSDT | **Delisted**, listed *and* delisted inside the period, small cap | 2024-09-10 | **2026-07-23** | 4h → 2h on 2025-04-16 18:00 → 4h on 2025-04-25 16:00 ² |

¹ First candle in the Binance Vision archive, which starts on 2020-01-01. Binance's own listing of BTCUSDT is earlier (2019). P1.2 confirms it against the exchange's `onboardDate`.
² Plus one missing funding row on 2026-06-24 (see §2).

### How the dates were measured (2026-12-13)

The futures API (`fapi.binance.com`) could not be resolved from the developer's machine, so the dates come from the Binance Vision archive index. This is personal audit use only (Rule D5, D-006); no archive data is stored in this repo.

- **Listed:** open time of the first candle in `data/futures/um/{monthly,daily}/klines/<SYMBOL>/1d/`.
- **Delisted:** open time of the last 1d candle with quote volume > 0. Not the last file: see ghost candles in §2.
- **Funding interval:** gaps between consecutive events in `data/futures/um/monthly/fundingRate/<SYMBOL>/`, keeping only gaps of 1, 2, 4 or 8 hours.
- P1.2 cross-checks these dates against the exchange API (`onboardDate`, `deliveryDate`) and Freqtrade's download. Any difference goes into the P1.4 audit report.

## 2. Data problems found during P1.1 (input for P1.4, P1.5, P2.1)

1. **Ghost candles after delisting.** The archive keeps publishing flat, zero-volume daily candles after a perp is delisted: SXPUSDT has 217 after 2025-12-05, and HNTUSDT has 475 after 2023-03-20. Several delisted symbols seem to end on 2024-05-28, but that is an archive artifact, not a real date. Rule for L1: a pair's last trading day is its last candle with volume > 0, checked against its last funding event. Zero-volume runs at the end of a series must fail the quality check (P2.1), not pass as real prices.
2. **Ghost funding events.** HNTUSDT's funding series runs until 2024-08-15, 17 months after its last trade. Funding events after the last trading day must be dropped.
3. **Missing funding rows.** WIF, ORDI, TIA and AERGO each have one 8h gap on 2026-06-24 (08:00 → 12:00 → next event) in otherwise 4h series, so one event is missing. AERGOUSDT has no July 2026 funding file, though it traded until 2026-07-23. The funding-events table (P2.3) must report gaps against the expected interval, not silently use the observed one.
4. **No 1h interval seen** in the sampled symbols (BTC, ETH, SOL, XRP, DOGE, LINK, AVAX, 1000PEPE, WIF, ORDI, TIA, SUI, INJ, and 10 delisted). P1.5 tests the 8h → 4h → 2h case (SOL, Nov 2022) and 4h → 2h (AERGO, Apr 2025). A 1h case needs a symbol found later.
5. **Network access for P1.2.** From the developer's machine on 2026-12-13, `fapi.binance.com` returned NXDOMAIN from the ISP's DNS, and `api.binance.com` timed out. `data.binance.vision` works. `freqtrade download-data` needs both APIs, so P1.2 must solve network access first.
