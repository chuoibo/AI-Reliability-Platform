"""Database settings are opt-in and must not expose connection credentials."""

import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from reliability.config import DatabaseSettings

PASSWORD = "synthetic-marker"
URL = f"postgresql+asyncpg://tester:{PASSWORD}@localhost:5432/lab"


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for key in list(os.environ):
        if key.upper().startswith("RELIABILITY_"):
            monkeypatch.delenv(key)


def test_database_url_required_and_pool_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError, match="database_url"):
        DatabaseSettings()

    monkeypatch.setenv("RELIABILITY_DATABASE_URL", URL)
    settings = DatabaseSettings()
    assert settings.database_url.get_secret_value() == URL
    assert settings.db_pool_size == 5
    assert settings.db_max_overflow == 5
    assert settings.db_pool_timeout == 10
    assert settings.db_connect_timeout == 5
    assert settings.db_statement_timeout == 5
    assert settings.db_lock_timeout == 1
    for rendered in (str(settings), repr(settings), settings.model_dump_json()):
        assert PASSWORD not in rendered
        assert "postgresql" not in rendered


def test_environment_overrides_dotenv(monkeypatch: pytest.MonkeyPatch) -> None:
    Path(".env").write_text(f"RELIABILITY_DATABASE_URL={URL}\nRELIABILITY_DB_POOL_SIZE=4\n")
    monkeypatch.setenv("RELIABILITY_DB_POOL_SIZE", "2")
    monkeypatch.setenv("RELIABILITY_DB_MAX_OVERFLOW", "0")
    monkeypatch.setenv("RELIABILITY_DB_POOL_TIMEOUT", "0.25")
    monkeypatch.setenv("RELIABILITY_DB_CONNECT_TIMEOUT", "1.5")
    monkeypatch.setenv("RELIABILITY_DB_LOCK_TIMEOUT", "0.2")
    monkeypatch.setenv("RELIABILITY_DB_STATEMENT_TIMEOUT", "0.5")

    settings = DatabaseSettings()
    assert settings.database_url.get_secret_value() == URL
    assert settings.db_pool_size == 2
    assert settings.db_max_overflow == 0
    assert settings.db_pool_timeout == 0.25
    assert settings.db_connect_timeout == 1.5
    assert settings.db_lock_timeout == 0.2
    assert settings.db_statement_timeout == 0.5


@pytest.mark.parametrize(
    "url",
    [
        "",
        PASSWORD,
        URL.replace("+asyncpg", ""),
        URL.replace("asyncpg", "psycopg"),
        URL.replace("postgresql", "mysql"),
        URL.replace("localhost", ""),
        URL.replace("localhost", " "),
        URL.replace(PASSWORD, PASSWORD + "@suffix"),
        URL.replace("5432", "70000"),
        URL.replace("5432", PASSWORD),
        URL.removesuffix("lab"),
        URL + f"?password={PASSWORD}",
    ],
)
def test_invalid_url_errors_are_redacted(monkeypatch: pytest.MonkeyPatch, url: str) -> None:
    monkeypatch.setenv("RELIABILITY_DATABASE_URL", url)
    with pytest.raises(ValidationError, match="database_url") as exc:
        DatabaseSettings()
    for rendered in (str(exc.value), repr(exc.value), str(exc.value.errors()), exc.value.json()):
        assert PASSWORD not in rendered
        assert "tester:" not in rendered


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("DB_POOL_SIZE", "0"),
        ("DB_POOL_SIZE", "1.5"),
        ("DB_MAX_OVERFLOW", "-1"),
        ("DB_POOL_TIMEOUT", "0"),
        ("DB_POOL_TIMEOUT", "inf"),
        ("DB_CONNECT_TIMEOUT", "-1"),
        ("DB_CONNECT_TIMEOUT", "nan"),
    ],
)
def test_invalid_pool_settings(monkeypatch: pytest.MonkeyPatch, field: str, value: str) -> None:
    monkeypatch.setenv("RELIABILITY_DATABASE_URL", URL)
    monkeypatch.setenv("RELIABILITY_" + field, value)
    with pytest.raises(ValidationError, match=field.lower()) as exc:
        DatabaseSettings()
    assert PASSWORD not in str(exc.value)


@pytest.mark.parametrize(
    "lock,statement",
    [
        ("0", "5"),
        ("0.0001", "1"),
        ("inf", "5"),
        ("1", "nan"),
        ("5", "5"),
        ("2", "1"),
        ("0.0011", "0.0019"),
        ("1", "2147484"),
    ],
)
def test_invalid_ingest_timeouts(
    monkeypatch: pytest.MonkeyPatch, lock: str, statement: str
) -> None:
    monkeypatch.setenv("RELIABILITY_DATABASE_URL", URL)
    monkeypatch.setenv("RELIABILITY_DB_LOCK_TIMEOUT", lock)
    monkeypatch.setenv("RELIABILITY_DB_STATEMENT_TIMEOUT", statement)
    with pytest.raises(ValidationError) as error:
        DatabaseSettings()
    assert PASSWORD not in str(error.value)
