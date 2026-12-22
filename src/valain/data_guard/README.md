# data_guard (L1)

## Data audit (P1.4)

Compares the Freqtrade download (P1.2) with the Binance Vision archives (P1.3), pair by
pair: candles 1m/5m/1h, mark price 1h and funding events. One report per pair goes to
`reports/p1.4-audit-<SYMBOL>.md`.

    PYTHONPATH=src uv run --with pyarrow python -m valain.data_guard --archive <P1.3 folder>

- `pyarrow` reads Freqtrade's feather files. It is not a project dependency; adding it
  needs a DECISIONS entry. `--with` only adds it for that one run.
- Archive files are found by name. Mark-price files must sit below a `markPriceKlines`
  folder, or they clash with the kline files of the same name.
- A `.CHECKSUM` file beside a `.zip` is verified.
- Exit code 1: some series has no data in one source (expected for SXP and AERGO, which
  Freqtrade cannot download, D-009), or an input could not be read.
- SXP and AERGO have only the archive, so their reports also flag an archive that starts
  late or ends early compared with the listing and delisting dates.
- Tolerances: prices 1e-9 relative, volume 1e-6 relative, funding rate 1e-12 absolute.
- Not covered: AERGO's possible trading after 2026-07-23 23:59 shows up only as
  "after delisting" counts.
