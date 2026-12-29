import pytest

from reliability.ingest.adapters.memory import InMemoryEventRepository
from reliability.ingest.ports import EventRepository


@pytest.fixture
def repository() -> EventRepository:
    return InMemoryEventRepository()
