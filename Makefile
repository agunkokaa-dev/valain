UV ?= uv

.PHONY: setup check test test-integration ft-smoke ft-download markets margin-tiers vision-download audit quality funding snapshot

COMPOSE = docker compose -f freqtrade/docker-compose.yml run --rm
FT = $(COMPOSE) freqtrade

# Gitignored local folders (CLAUDE.md §5). data/holdout stays outside every --datadir (Rule D2).
DIRS = build/strategies build/results data/raw data/snapshots data/markets data/holdout registry/main registry/dev reports

setup:
	$(UV) sync --locked
	mkdir -p $(DIRS)

check:
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run mypy
	$(UV) run pytest

test:
	$(UV) run pytest

# Synthetic data only (Rule D5). Needs Docker and network (Freqtrade loads Gate's market list).
ft-smoke:
	$(UV) run python tests/fixtures/make_ohlcv.py build/smoke
	$(FT) backtesting --config /ft/config/smoke.json --strategy SmokeStrategy \
		--strategy-path /ft/fixtures/strategies --datadir /ft/build/smoke

# Integration tests run the pinned Freqtrade in Docker (P1.5 funding test, later P3.2).
test-integration: ft-smoke
	$(UV) run pytest tests/integration

# Raw download for the data audit (P1.2). Writes data/raw only. Delisted pairs are skipped
# silently by Freqtrade (docs/spec/data-guard.md §3), so always check coverage after it.
ft-download:
	$(COMPOSE) download download-data --config /ft/config/binance-futures.json \
		--datadir /ft/raw/binance --include-inactive-pairs --timerange 20190901- -t 1m 5m 1h

# Save Binance's futures market list (P3.5): tick sizes, order limits, listed pairs. The engine reads
# only the saved file, never Binance. An existing file is kept; curl adds a number to the new name.
markets:
	mkdir -p data/markets
	curl -fsS --no-clobber https://fapi.binance.com/fapi/v1/exchangeInfo \
		-o data/markets/binance-$$(date -u +%F).json

# Binance's maintenance margin per pair and position size (P6.3), as shipped with the pinned
# Freqtrade: Binance itself gives this table only to holders of an API key (Rule S1).
margin-tiers:
	mkdir -p data/markets
	$(COMPOSE) -T --entrypoint cat offline \
		/freqtrade/freqtrade/exchange/binance_leverage_tiers.json > data/markets/margin-tiers.part
	mv data/markets/margin-tiers.part data/markets/margin-tiers.json

# Binance Vision archive for the personal audit only (P1.3, Rule D5): never ship or host it.
# shortcut: pair list duplicated from freqtrade/config/binance-futures.json, until the universe file (P2.2).
SYMBOLS = BTCUSDT SOLUSDT WIFUSDT SXPUSDT AERGOUSDT
vision-download:
	$(UV) run python -m valain.data_guard.vision --out data/raw/binance_vision $(SYMBOLS)

# Compare both downloads row by row (P1.4); one report per pair in reports/audit/.
audit:
	$(UV) run python -m valain.data_guard.audit --freqtrade data/raw/binance/futures \
		--vision data/raw/binance_vision --out reports/audit $(SYMBOLS)

# Quality checks on Freqtrade's download (P2.1); one report per pair in reports/quality/.
# Exits non-zero on any ERROR (data-guard.md §7).
quality:
	$(UV) run python -m valain.data_guard.quality --data data/raw/binance/futures \
		--out reports/quality $(SYMBOLS)

# Real funding-events table per pair (P2.3): CSV and interval history in reports/funding/.
funding:
	$(UV) run python -m valain.data_guard.funding --data data/raw/binance/futures \
		--out reports/funding $(SYMBOLS)

# Freeze the snapshot Freqtrade may read (P2.6). Without SXP and AERGO until D-009 is decided.
# The human cuts the holdout once by adding "--cut-holdout data/holdout" (Rule D2, §11).
snapshot:
	$(UV) run python -m valain.data_guard.snapshot --raw data/raw/binance \
		--snapshots data/snapshots BTCUSDT SOLUSDT WIFUSDT
