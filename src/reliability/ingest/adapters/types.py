"""Lossless PostgreSQL storage for identifiers and the v1 event payload."""

from collections.abc import Callable

from sqlalchemy import LargeBinary, TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Dialect


class StorageID(TypeDecorator[str]):
    """Store exact UTF-8 bytes, including embedded NULs, without a length limit."""

    impl = LargeBinary
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> bytes | None:
        return value.encode("utf-8") if value is not None else None

    def process_result_value(self, value: bytes | None, dialect: Dialect) -> str | None:
        return value.decode("utf-8") if value is not None else None


def _escape(text: str) -> str:
    return text.replace("~", "~0").replace("\x00", "~1")


def _unescape(text: str) -> str:
    return text.replace("~1", "\x00").replace("~0", "~")


def _map_strings(value: object, transform: Callable[[str], str]) -> object:
    if isinstance(value, str):
        return transform(value)
    if isinstance(value, dict):
        return {transform(k): _map_strings(v, transform) for k, v in value.items()}
    if isinstance(value, list):
        return [_map_strings(item, transform) for item in value]
    return value


class EventPayload(TypeDecorator[object]):
    """Escape JSONB strings and keys. JSON path projections can also return scalars."""

    impl = JSONB(none_as_null=True)
    cache_ok = True

    def process_bind_param(self, value: object, dialect: Dialect) -> object:
        return _map_strings(value, _escape)

    def process_result_value(self, value: object, dialect: Dialect) -> object:
        return _map_strings(value, _unescape)
