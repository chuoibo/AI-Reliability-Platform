"""Opt-in PostgreSQL fixtures for integration and storage contract tests."""

import os
import secrets
import subprocess
import time
from collections.abc import Iterator

import pytest
from pydantic import SecretStr


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[SecretStr]:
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

        yield SecretStr(f"postgresql+asyncpg://postgres:{password}@{address}/postgres")
    finally:
        subprocess.run(["docker", "rm", "--force", "--volumes", container], check=True, timeout=15)
