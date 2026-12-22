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
