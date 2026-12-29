"""A deterministic workload shared by EXPLAIN and the repository benchmark."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncEngine

from reliability.ingest.domain import Event, EventType, SourceContext

RUNS = 20_000
EVENTS = 5 * RUNS
AT = datetime(2026, 12, 29, tzinfo=UTC)


def started(i: int) -> Event:
    return Event(
        SourceContext(f"p{i % 10}", "device"),
        1,
        f"start-r{i}",
        EventType.RUN_STARTED,
        "assistant",
        "v1",
        f"t{i}",
        f"r{i}",
        AT,
    )


async def seed(engine: AsyncEngine) -> None:
    """Reset only the test fixture's disposable database outside measured sections."""
    async with engine.begin() as conn:
        await conn.exec_driver_sql("TRUNCATE ingest.events, ingest.runs")
        await conn.exec_driver_sql(
            """
            INSERT INTO ingest.runs (project_id, workload_id, run_id, task_id, release_id,
                                     first_started_at, last_completed_at)
            SELECT convert_to('p' || i % 10, 'UTF8'), 'assistant', convert_to('r' || i, 'UTF8'),
                   convert_to('t' || i, 'UTF8'), 'v1',
                   '2026-12-29 00:00Z', '2026-12-29 00:01Z'
            FROM generate_series(1, $1::integer) AS i
        """,
            (RUNS,),
        )
        await conn.exec_driver_sql("""
            INSERT INTO ingest.events (project_key, workload_key, run_key, source_id, event_id,
                schema_version, event_type, write_sequence, occurred_at, received_at, payload)
            SELECT project_key, workload_key, run_key, 'device',
                   convert_to((CASE WHEN n=1 THEN 'start-' ELSE n || '-' END)
                              || convert_from(run_id, 'UTF8'), 'UTF8'),
                   1, CASE n WHEN 1 THEN 'run.started' WHEN 2 THEN 'run.completed'
                             ELSE 'evaluation.recorded' END, n, at_time, at_time,
                   CASE n WHEN 1 THEN '{}'::jsonb
                          WHEN 2 THEN '{"execution":{"status":"success","duration_ms":60000}}'
                          ELSE '{"evaluation":{"kind":"ai_quality","metric_name":"quality",
                            "evaluator_version":"v1","source":"rule","status":"known",
                            "evaluated_at":"2026-12-29T00:02:00+00:00","label":"pass"}}'
                   END
            FROM ingest.runs CROSS JOIN (
                SELECT n, timestamptz '2026-12-29 00:00Z' + (n-1) * interval '1 minute' AS at_time
                FROM generate_series(1, 5) AS n
            ) AS steps
        """)
        await conn.exec_driver_sql("ANALYZE ingest.runs")
        await conn.exec_driver_sql("ANALYZE ingest.events")
