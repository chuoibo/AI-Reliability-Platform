"""Storage contract for the ingest use cases."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from reliability.ingest.domain import Event, EventKey, RunKey, normalize_utc


@dataclass(frozen=True, slots=True)
class StoredEvent:
    """An event paired with its first receipt time in UTC."""

    event: Event
    received_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(self, "received_at", normalize_utc(self.received_at))


class SaveResult(StrEnum):
    CREATED = "created"
    DUPLICATE = "duplicate"
    EVENT_CONFLICT = "event_conflict"
    RUN_CONFLICT = "run_conflict"
    CAPACITY_EXCEEDED = "capacity_exceeded"


class RepositoryError(Exception):
    """Storage failed or returned inconsistent data."""


class RepositoryUnavailable(RepositoryError):
    """A transient failure. A write may already have committed."""


class EventRepository(Protocol):
    async def save(self, event: Event, *, received_at: datetime) -> SaveResult:
        """Atomically check event identity, run consistency and capacity, in that order."""
        ...

    async def get_by_key(self, key: EventKey) -> StoredEvent | None:
        """Return the first accepted record for this event key, if any."""
        ...

    async def list_by_run(self, key: RunKey) -> tuple[StoredEvent, ...]:
        """Return a snapshot in successful write order, empty for an unknown run."""
        ...
