"""Exercise the async connection pool independently of the API and ingest schema."""

import asyncio
import socket
from contextlib import nullcontext

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import TimeoutError as PoolTimeout

from reliability.config import DatabaseSettings
from reliability.database.engine import create_database_engine, database_engine

pytestmark = pytest.mark.anyio


def settings(url: SecretStr) -> DatabaseSettings:
    return DatabaseSettings(
        _env_file=None,
        database_url=url,
        db_pool_size=1,
        db_max_overflow=0,
        db_pool_timeout=0.1,
        db_connect_timeout=1,
        db_statement_timeout=5,
        db_lock_timeout=1,
    )


@pytest.mark.parametrize("listening", [False, True], ids=["refused", "no-response"])
async def test_unavailable_database_is_bounded(listening: bool) -> None:
    # Reserve the port throughout the test. A listening socket never answers the handshake.
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        if listening:
            server.listen()
        port = server.getsockname()[1]
        url = SecretStr(f"postgresql+asyncpg://tester:synthetic@127.0.0.1:{port}/lab")
        engine = create_database_engine(settings(url))
        try:
            assert not engine.echo
            assert engine.sync_engine.hide_parameters
            assert "synthetic" not in repr(engine.url)
            async with asyncio.timeout(3):
                with pytest.raises(TimeoutError if listening else ConnectionRefusedError) as exc:
                    await engine.connect()
            assert "synthetic" not in str(exc.value)
            assert "postgresql+asyncpg" not in str(exc.value)
        finally:
            await engine.dispose()


@pytest.mark.postgres
async def test_returns_and_reuses_a_live_connection(postgres_url: SecretStr) -> None:
    async with database_engine(settings(postgres_url)) as engine:
        async with engine.connect() as first:
            assert await first.scalar(text("SELECT 1")) == 1
            pid = await first.scalar(text("SELECT pg_backend_pid()"))
        async with engine.connect() as second:
            assert await second.scalar(text("SELECT pg_backend_pid()")) == pid


@pytest.mark.postgres
async def test_checkout_replaces_a_stale_connection(postgres_url: SecretStr) -> None:
    async with database_engine(settings(postgres_url)) as engine:
        async with engine.connect() as first:
            driver = (await first.get_raw_connection()).driver_connection
            assert driver is not None
        # Simulate a network disconnect while the connection is idle in the pool.
        await driver.close()
        async with engine.connect() as second:
            assert await second.scalar(text("SELECT 1")) == 1


@pytest.mark.postgres
async def test_checkout_times_out_then_recovers(postgres_url: SecretStr) -> None:
    async with database_engine(settings(postgres_url)) as engine:
        async with engine.connect(), asyncio.timeout(3):
            with pytest.raises(PoolTimeout):
                async with engine.connect():
                    pytest.fail("Pool exceeded the configured connection limit")
        async with engine.connect() as connection:
            assert await connection.scalar(text("SELECT 1")) == 1


@pytest.mark.postgres
@pytest.mark.parametrize("fail", [False, True], ids=["normal", "exception"])
async def test_context_closes_physical_connections(postgres_url: SecretStr, fail: bool) -> None:
    with pytest.raises(RuntimeError, match="synthetic failure") if fail else nullcontext():
        async with database_engine(settings(postgres_url)) as engine:
            async with engine.connect() as connection:
                driver = (await connection.get_raw_connection()).driver_connection
                assert driver is not None
                if fail:
                    raise RuntimeError("synthetic failure")
            assert not driver.is_closed()
    assert driver.is_closed()


@pytest.mark.postgres
@pytest.mark.parametrize("for_ingest", [False, True])
async def test_only_ingest_connections_set_timeouts(
    postgres_url: SecretStr, for_ingest: bool
) -> None:
    config = settings(postgres_url)
    async with database_engine(config, for_ingest=for_ingest) as engine, engine.connect() as conn:
        assert await conn.scalar(text("SHOW statement_timeout")) == ("5s" if for_ingest else "0")
        assert await conn.scalar(text("SHOW lock_timeout")) == ("1s" if for_ingest else "0")
        assert await conn.scalar(text("SHOW transaction_isolation")) == "read committed"
