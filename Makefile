UV ?= uv

.PHONY: setup check test test-integration ft-smoke

FT = docker compose -f freqtrade/docker-compose.yml run --rm freqtrade

# Gitignored local folders (CLAUDE.md §5). data/holdout stays outside every --datadir (Rule D2).
DIRS = build/strategies data/raw data/snapshots data/holdout registry/main registry/dev reports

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

# pytest integration tests join here from P3.2 on.
test-integration: ft-smoke
