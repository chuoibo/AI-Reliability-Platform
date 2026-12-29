"""Create the ingest schema, run identities and ordered event histories."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

_RUN_KEY = ("project_key", "workload_key", "run_key")


def _key(name: str) -> sa.Column[bytes]:
    return sa.Column(
        f"{name}_key",
        sa.LargeBinary(),
        sa.Computed(f"sha256({name}_id)", persisted=True),
        nullable=False,
    )


def _nonempty(table: str, column: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(f"octet_length({column}) > 0", name=op.f(f"ck_{table}_{column}"))


def upgrade() -> None:
    op.execute(sa.schema.CreateSchema("ingest"))
    op.create_table(
        "runs",
        sa.Column("project_id", sa.LargeBinary(), nullable=False),
        sa.Column("workload_id", sa.LargeBinary(), nullable=False),
        sa.Column("run_id", sa.LargeBinary(), nullable=False),
        sa.Column("task_id", sa.LargeBinary(), nullable=False),
        sa.Column("release_id", sa.LargeBinary(), nullable=False),
        _key("project"),
        _key("workload"),
        _key("run"),
        _key("release"),
        sa.Column("first_started_at", sa.DateTime(timezone=True)),
        sa.Column("last_completed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "run_at",
            sa.DateTime(timezone=True),
            sa.Computed("COALESCE(first_started_at, last_completed_at)", persisted=True),
        ),
        sa.PrimaryKeyConstraint(*_RUN_KEY, name=op.f("pk_runs")),
        _nonempty("runs", "project_id"),
        _nonempty("runs", "workload_id"),
        _nonempty("runs", "run_id"),
        _nonempty("runs", "task_id"),
        _nonempty("runs", "release_id"),
        schema="ingest",
    )
    op.create_index(
        "ix_runs_by_time",
        "runs",
        ["project_key", "workload_key", "run_at", "run_key"],
        schema="ingest",
    )
    op.create_index(
        "ix_runs_by_release_time",
        "runs",
        ["project_key", "workload_key", "release_key", "run_at", "run_key"],
        schema="ingest",
    )
    op.create_table(
        "events",
        sa.Column("project_key", sa.LargeBinary(), nullable=False),
        sa.Column("workload_key", sa.LargeBinary(), nullable=False),
        sa.Column("run_key", sa.LargeBinary(), nullable=False),
        sa.Column("source_id", sa.LargeBinary(), nullable=False),
        sa.Column("event_id", sa.LargeBinary(), nullable=False),
        _key("source"),
        _key("event"),
        sa.Column("schema_version", sa.SmallInteger(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("write_sequence", sa.BigInteger(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
        sa.PrimaryKeyConstraint("project_key", "source_key", "event_key", name=op.f("pk_events")),
        sa.ForeignKeyConstraint(
            _RUN_KEY,
            [f"ingest.runs.{key}" for key in _RUN_KEY],
            name=op.f("fk_events_runs"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(*_RUN_KEY, "write_sequence", name=op.f("uq_events_run_sequence")),
        _nonempty("events", "source_id"),
        _nonempty("events", "event_id"),
        sa.CheckConstraint("schema_version = 1", name=op.f("ck_events_schema_version")),
        sa.CheckConstraint(
            "event_type IN ('run.started', 'run.completed', 'evaluation.recorded')",
            name=op.f("ck_events_event_type"),
        ),
        sa.CheckConstraint("write_sequence > 0", name=op.f("ck_events_write_sequence")),
        sa.CheckConstraint(
            """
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
            """,
            name=op.f("ck_events_payload"),
        ),
        schema="ingest",
    )


def downgrade() -> None:
    op.drop_table("events", schema="ingest")
    op.drop_table("runs", schema="ingest")
    op.execute(sa.schema.DropSchema("ingest"))
