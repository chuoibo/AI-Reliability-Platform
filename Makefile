.PHONY: setup dev demo format lint typecheck test test-postgres check build export-contracts

setup:
	uv sync --locked

export-contracts:
	@schema=$$(uv run --locked python -m reliability.ingest.schemas) && \
		printf '%s\n' "$$schema" > contracts/events/v1/event.schema.json

dev:
	uv run --locked uvicorn reliability.api.app:create_app --factory \
		--reload --reload-dir src --host 127.0.0.1 --port 8000 --no-access-log

demo:
	uv run --locked pytest -q -s --tb=short tests/scenarios/test_ingest_demo.py

format:
	uv run --locked ruff format src tests

lint:
	uv run --locked ruff check src tests

typecheck:
	uv run --locked mypy

test:
	uv run --locked pytest

test-postgres:
	uv run --locked pytest -m postgres

check: lint typecheck test
	uv run --locked ruff format --check src tests

# Verify exactly the new wheel with only the locked runtime dependencies.
build:
	@set -eu; \
	tmp=$$(mktemp -d); \
	trap 'rm -rf "$$tmp"' EXIT; \
	export UV_LINK_MODE=copy; \
	python="$$tmp/venv/bin/python"; \
	uv build --wheel --out-dir "$$tmp"; \
	UV_PROJECT_ENVIRONMENT="$$tmp/venv" uv sync --locked --no-dev --no-install-project; \
	uv pip install --python "$$python" --no-deps "$$tmp"/*.whl; \
	uv pip check --python "$$python"; \
	"$$python" -I -c 'from reliability.api.app import create_app; import reliability.database.engine; create_app()'; \
	mkdir -p dist; \
	mv "$$tmp"/*.whl dist/
