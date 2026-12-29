"""Ingest storage model. Original IDs are authoritative, keys bound index size."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    PrimaryKeyConstraint,
    SmallInteger,
    Table,
    Text,
    UniqueConstraint,
)

from reliability.database.metadata import metadata
from reliability.ingest.adapters.types import EventPayload, StorageID

_RUN_KEY = ("project_key", "workload_key", "run_key")


def _key(name: str) -> Column[bytes]:
    return Column(
        f"{name}_key", LargeBinary, Computed(f"sha256({name}_id)", persisted=True), nullable=False
    )


def _nonempty(column: str) -> CheckConstraint:
    return CheckConstraint(f"octet_length({column}) > 0", name=column)


runs = Table(
    "runs",
    metadata,
    Column("project_id", StorageID, nullable=False),
    Column("workload_id", StorageID, nullable=False),
    Column("run_id", StorageID, nullable=False),
    Column("task_id", StorageID, nullable=False),
    Column("release_id", StorageID, nullable=False),
    _key("project"),
    _key("workload"),
    _key("run"),
    _key("release"),
    Column("first_started_at", DateTime(timezone=True)),
    Column("last_completed_at", DateTime(timezone=True)),
    Column(
        "run_at",
        DateTime(timezone=True),
        Computed("COALESCE(first_started_at, last_completed_at)", persisted=True),
    ),
    PrimaryKeyConstraint(*_RUN_KEY),
    _nonempty("project_id"),
    _nonempty("workload_id"),
    _nonempty("run_id"),
    _nonempty("task_id"),
    _nonempty("release_id"),
    Index("ix_runs_by_time", "project_key", "workload_key", "run_at", "run_key"),
    Index(
        "ix_runs_by_release_time", "project_key", "workload_key", "release_key", "run_at", "run_key"
    ),
    schema="ingest",
)

# Compare the whole envelope to reject extra fields. Inner validation belongs to the domain.
_PAYLOAD_SHAPE = """
CASE event_type
    WHEN 'run.started' THEN payload = '{}'::jsonb
    WHEN 'run.completed' THEN
        payload = jsonb_build_object('execution', payload -> 'execution')
        AND jsonb_typeof(payload -> 'execution') = 'object'
    WHEN 'evaluation.recorded' THEN
        payload = jsonb_build_object('evaluation', payload -> 'evaluation')
        AND jsonb_typeof(payload -> 'evaluation') = 'object'
    ELSE TRUE
END
"""

events = Table(
    "events",
    metadata,
    Column("project_key", LargeBinary, nullable=False),
    Column("workload_key", LargeBinary, nullable=False),
    Column("run_key", LargeBinary, nullable=False),
    Column("source_id", StorageID, nullable=False),
    Column("event_id", StorageID, nullable=False),
    _key("source"),
    _key("event"),
    Column("schema_version", SmallInteger, nullable=False),
    Column("event_type", Text, nullable=False),
    Column("write_sequence", BigInteger, nullable=False),
    Column("occurred_at", DateTime(timezone=True), nullable=False),
    Column("received_at", DateTime(timezone=True), nullable=False),
    Column("payload", EventPayload, nullable=False),
    PrimaryKeyConstraint("project_key", "source_key", "event_key"),
    ForeignKeyConstraint(_RUN_KEY, [f"ingest.runs.{key}" for key in _RUN_KEY], ondelete="RESTRICT"),
    UniqueConstraint(*_RUN_KEY, "write_sequence", name="uq_events_run_sequence"),
    _nonempty("source_id"),
    _nonempty("event_id"),
    CheckConstraint("schema_version = 1", name="schema_version"),
    CheckConstraint(
        "event_type IN ('run.started', 'run.completed', 'evaluation.recorded')", name="event_type"
    ),
    CheckConstraint("write_sequence > 0", name="write_sequence"),
    CheckConstraint(_PAYLOAD_SHAPE, name="payload"),
    schema="ingest",
)
