UV ?= uv

.PHONY: setup check test

setup:
	$(UV) sync --locked

check:
	$(UV) run ruff check .
	$(UV) run ruff format --check .
	$(UV) run mypy
	$(UV) run pytest

test:
	$(UV) run pytest
