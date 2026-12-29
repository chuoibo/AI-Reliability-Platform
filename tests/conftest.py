"""Opt-in PostgreSQL fixtures for integration and storage contract tests."""

import asyncio
import os
import secrets
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from pydantic import SecretStr

from reliability.config import DatabaseSettings
from reliability.database.engine import database_engine


@pytest.fixture(scope="session")
def postgres_container() -> Iterator[tuple[str, SecretStr]]:
    password = secrets.token_urlsafe(24)
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "--detach",
            "--publish",
            "127.0.0.1::5432",
            "--env",
            "POSTGRES_PASSWORD",
            "postgres:16-alpine",
        ],
        env={**os.environ, "POSTGRES_PASSWORD": password},
        text=True,
    ).strip()
    try:
        address = subprocess.check_output(
            ["docker", "port", container, "5432/tcp"], text=True, timeout=10
        ).strip()
        # TCP becomes available after the image's temporary init server stops.
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            status = subprocess.run(
                ["docker", "exec", container, "pg_isready", "-h", "127.0.0.1", "-U", "postgres"],
                stdout=subprocess.DEVNULL,
                timeout=5,
            )
            if status.returncode == 0:
                break
            time.sleep(0.2)
        else:
            pytest.fail("PostgreSQL did not become ready within 30 seconds")

        yield container, SecretStr(f"postgresql+asyncpg://postgres:{password}@{address}/postgres")
    finally:
        subprocess.run(["docker", "rm", "--force", "--volumes", container], check=True, timeout=15)


@pytest.fixture(scope="session")
def postgres_url(postgres_container: tuple[str, SecretStr]) -> SecretStr:
    return postgres_container[1]


@pytest.fixture(scope="module")
def postgres_database(postgres_url: SecretStr) -> Iterator[DatabaseSettings]:
    """Give migration tests a database separate from data and pool tests."""
    admin = DatabaseSettings(
        _env_file=None,
        database_url=postgres_url,
        db_pool_size=2,
        db_max_overflow=0,
        db_connect_timeout=5,
        db_pool_timeout=5,
        db_statement_timeout=5,
        db_lock_timeout=1,
    )
    name = "test_" + secrets.token_hex(8)

    async def execute(sql: str) -> None:
        async with database_engine(admin) as engine, engine.connect() as connection:
            await connection.execution_options(isolation_level="AUTOCOMMIT")
            await connection.exec_driver_sql(sql)

    base = postgres_url.get_secret_value().rsplit("/", 1)[0]
    asyncio.run(execute(f"CREATE DATABASE {name}"))
    try:
        yield admin.model_copy(update={"database_url": SecretStr(f"{base}/{name}")})
    finally:
        asyncio.run(execute(f"DROP DATABASE {name}"))


@pytest.fixture(scope="module")
def migrate(
    postgres_database: DatabaseSettings, tmp_path_factory: pytest.TempPathFactory
) -> Callable[..., str]:
    """Run the real Alembic entry point with only the disposable database as its target."""
    config = Path(__file__).resolve().parents[1] / "alembic.ini"
    workdir = tmp_path_factory.mktemp("alembic")  # Never load the developer's .env.

    def run(*args: str) -> str:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("RELIABILITY_")}
        env["RELIABILITY_DATABASE_URL"] = postgres_database.database_url.get_secret_value()
        return subprocess.check_output(
            [sys.executable, "-m", "alembic", "-c", str(config), *args],
            cwd=workdir,
            env=env,
            text=True,
            timeout=30,
        )

    return run


@pytest.fixture(scope="module")
def migrated_database(
    postgres_database: DatabaseSettings, migrate: Callable[..., str]
) -> DatabaseSettings:
    migrate("upgrade", "head")
    return postgres_database
