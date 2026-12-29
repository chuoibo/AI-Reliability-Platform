.PHONY: setup dev demo format lint typecheck test test-postgres check build export-contracts
.PHONY: db-upgrade db-current db-history db-check
.PHONY: benchmark-postgres explain-postgres

PYTHON_DIRS := src tests migrations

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
	uv run --locked ruff format $(PYTHON_DIRS)

lint:
	uv run --locked ruff check $(PYTHON_DIRS)

typecheck:
	uv run --locked mypy

test:
	uv run --locked pytest

test-postgres:
	uv run --locked pytest -m postgres

benchmark-postgres:
	uv run --locked pytest -q -s -m performance tests/performance/test_benchmark.py

explain-postgres:
	uv run --locked pytest -q -s -m performance tests/performance/test_explain.py

db-upgrade:
	uv run --locked alembic upgrade head

db-current:
	uv run --locked alembic current

db-history:
	uv run --locked alembic history

db-check:
	uv run --locked alembic check

check: lint typecheck test
	uv run --locked ruff format --check $(PYTHON_DIRS)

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
	"$$python" -I -c 'from reliability.api.app import create_app; import reliability.database.engine, reliability.ingest.adapters.postgres; create_app()'; \
	mkdir -p dist; \
	mv "$$tmp"/*.whl dist/
