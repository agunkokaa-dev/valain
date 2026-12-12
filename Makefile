UV ?= uv

.PHONY: setup check test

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
