"""Fixed SQLAlchemy Core statements. Runtime input only supplies bind values."""

from sqlalchemy import and_, bindparam, func, literal, select, update
from sqlalchemy.dialects.postgresql import insert

from reliability.ingest.adapters.tables import events, runs

_r = runs.c
_e = events.c
_run = and_(
    _r.project_key == bindparam("p_project"),
    _r.workload_key == bindparam("p_workload"),
    _r.run_key == bindparam("p_run"),
)
_history = and_(
    _e.project_key == bindparam("p_project"),
    _e.workload_key == bindparam("p_workload"),
    _e.run_key == bindparam("p_run"),
)
_identity = (_r.project_id, _r.workload_id, _r.run_id, _r.task_id, _r.release_id)
_snapshot = select(
    *_identity,
    _e.source_id,
    _e.event_id,
    _e.schema_version,
    _e.event_type,
    _e.occurred_at,
    _e.received_at,
    _e.payload,
).select_from(events.join(runs))

GET_EVENT = _snapshot.where(
    _e.project_key == bindparam("p_project"),
    _e.source_key == bindparam("p_source"),
    _e.event_key == bindparam("p_event"),
)
LIST_EVENTS = _snapshot.where(_history).order_by(_e.write_sequence)

# Only a freshly inserted run feeds the first event. Keep the two RETURNING
# results distinct so an event conflict cannot leave an empty run behind.
_new_run = (
    insert(runs)
    .values(
        {
            column: bindparam(column.name)
            for column in (*_identity, _r.first_started_at, _r.last_completed_at)
        }
    )
    .on_conflict_do_nothing(constraint="pk_runs")
    .returning(_r.project_key, _r.workload_key, _r.run_key)
    .cte("new_run")
)
_fields = (
    _e.source_id,
    _e.event_id,
    _e.schema_version,
    _e.event_type,
    _e.occurred_at,
    _e.received_at,
    _e.payload,
)
_first_event = (
    insert(events)
    .from_select(
        [_e.project_key, _e.workload_key, _e.run_key, _e.write_sequence, *_fields],
        select(*_new_run.c, literal(1), *(bindparam(c.name, type_=c.type) for c in _fields)),
    )
    .on_conflict_do_nothing(constraint="pk_events")
    .returning(_e.write_sequence)
    .cte("first_event")
)
START_HISTORY = select(*_new_run.c, select(_first_event.c.write_sequence).scalar_subquery())
LOCK_RUN = (
    select(*_identity, _r.first_started_at, _r.last_completed_at).where(_run).with_for_update()
)
LATEST_SEQUENCE = (
    select(_e.write_sequence).where(_history).order_by(_e.write_sequence.desc()).limit(1)
)

APPEND_EVENT = (
    insert(events)
    .values(
        project_key=bindparam("p_project"),
        workload_key=bindparam("p_workload"),
        run_key=bindparam("p_run"),
        write_sequence=func.coalesce(LATEST_SEQUENCE.scalar_subquery(), 0) + 1,
    )
    .on_conflict_do_nothing(constraint="pk_events")
    .returning(_e.write_sequence)
)
SET_START = update(runs).where(_run).values(first_started_at=bindparam("at"))
SET_END = update(runs).where(_run).values(last_completed_at=bindparam("at"))
