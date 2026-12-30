UV ?= uv

.PHONY: setup check test test-integration ft-smoke app ft-download markets margin-tiers vision-download audit quality funding delisted snapshot listing data uncut demo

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

# The local app (P10.1). On Windows, double-click Valain.cmd instead.
app:
	$(UV) run python -m valain.app

# Synthetic data only (Rule D5). Needs Docker and network (Freqtrade loads Gate's market list).
ft-smoke:
	$(UV) run python tests/fixtures/make_ohlcv.py build/smoke
	$(FT) backtesting --config /ft/config/smoke.json --strategy SmokeStrategy \
		--strategy-path /ft/fixtures/strategies --datadir /ft/build/smoke

# Integration tests run the pinned Freqtrade in Docker (P1.5 funding test, later P3.2).
test-integration: ft-smoke
	$(UV) run pytest tests/integration

# Raw download for the data audit (P1.2). Writes data/raw only. Delisted pairs are skipped
# silently by Freqtrade (docs/spec/data-guard.md §3), so always check coverage after it. It adds the
# newest days on every call, so it needs `uncut`. Days from 2027 on are for forward tests only (D-036).
# The container has a user of its own, and `delisted` writes here as well: both must be able to.
ft-download: uncut
	mkdir -p data/raw/binance/futures
	chmod a+rwx data/raw/binance data/raw/binance/futures
	$(COMPOSE) download --config /ft/config/binance-futures.json \
		--datadir /ft/raw/binance --include-inactive-pairs --timerange 20190901-20270101 -t 1m 5m 1h

# Save Binance's futures market list (P3.5): tick sizes, order limits, listed pairs. The engine reads
# only the saved file, never Binance. An existing file is kept.
markets:
	mkdir -p data/markets
	file=data/markets/binance-$$(date -u +%F).json; test -e $$file || { \
		curl -fsS https://fapi.binance.com/fapi/v1/exchangeInfo -o $$file.part && \
		mv $$file.part $$file; }

# Binance's maintenance margin per pair and position size (P6.3), as shipped with the pinned
# Freqtrade: Binance itself gives this table only to holders of an API key (Rule S1).
margin-tiers:
	mkdir -p data/markets
	$(COMPOSE) -T --entrypoint cat offline \
		/freqtrade/freqtrade/exchange/binance_leverage_tiers.json > data/markets/margin-tiers.part
	mv data/markets/margin-tiers.part data/markets/margin-tiers.json

# Every pair of the universe, delisted ones included (P2.2, src/valain/data_guard/universe.json).
SYMBOLS = $(shell $(UV) run python -m valain.data_guard.universe)

# Binance Vision archive, for personal, non-commercial use only (Rule D5): never ship or host it.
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

# Freqtrade's files for the delisted pairs, which it can't download itself (P2.2, D-009). They come from
# the archive that `make vision-download` put on this machine.
delisted:
	$(UV) run python -m valain.data_guard.delisted --vision data/raw/binance_vision --raw data/raw/binance

# Freeze the snapshot Freqtrade may read (P2.6).
# The human cuts the holdout once by adding "--cut-holdout data/holdout" (Rule D2, §11).
snapshot:
	$(UV) run python -m valain.data_guard.snapshot --raw data/raw/binance \
		--snapshots data/snapshots $(SYMBOLS)

# The market list and the margin table once more, with the delisted pairs in them, so that Freqtrade can
# trade those too (P2.8, D-026). Their tick sizes come from the newest snapshot, or from SNAPSHOT=DIR.
# Never from one of a forward test: its record has the key "forward".
SNAPSHOT ?= $(basename $(shell ls -t data/snapshots/*.json 2>/dev/null | xargs -r grep -L '"forward":' | head -1))
listing:
	$(UV) run python -m valain.data_guard.listing --snapshot $(SNAPSHOT) --markets data/markets

# All of the above, from nothing to a frozen snapshot (P2.7). It stops at the first error. The quality
# checks run inside `snapshot`, on the days that are kept.
data: uncut
	for step in margin-tiers markets vision-download ft-download delisted audit snapshot listing; do \
		$(MAKE) $$step || exit 1; \
	done

# Refuse to download newer days while the holdout of a snapshot is still in the raw files: it could never
# be cut after that (docs/spec/data-guard.md §11). A human who has cut it adds HOLDOUT_CUT=yes.
uncut:
	@if test -z "$(HOLDOUT_CUT)" && ls data/snapshots/*.json >/dev/null 2>&1; then \
		echo "There is a snapshot already, so nothing was downloaded."; \
		echo "A human has to cut its holdout first: docs/spec/data-guard.md, section 11."; \
		exit 1; \
	fi

# A project folder with made-up data in build/demo, to try the MCP server without a download (P8.3).
# Its mcp.json connects an agent to it. An older folder is never written over.
demo:
	$(UV) run python tests/fixtures/make_demo.py build/demo
