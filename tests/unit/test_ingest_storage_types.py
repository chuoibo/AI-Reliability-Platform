"""Storage codecs must round-trip v1 data without normalizing identifiers."""

import pytest
from sqlalchemy.engine.default import DefaultDialect

from reliability.ingest.adapters.types import EventPayload, StorageID

DIALECT = DefaultDialect()


@pytest.mark.parametrize("value", ["é", "e\u0301", "  run ", "\x00", "🎯" * 4100, None])
def test_identifier_keeps_exact_utf8_bytes(value: str | None) -> None:
    codec = StorageID()
    raw = codec.process_bind_param(value, DIALECT)
    assert raw == (value.encode("utf-8") if value is not None else None)
    assert codec.process_result_value(raw, DIALECT) == value


def test_payload_escapes_strings_without_mutating_the_original() -> None:
    codec = EventPayload()
    value = {"evaluation": {"label": "Đạt\x00~1~0", "score": 0, "unit": "ratio"}}
    encoded = codec.process_bind_param(value, DIALECT)
    assert encoded == {"evaluation": {"label": "Đạt~1~01~00", "score": 0, "unit": "ratio"}}
    assert value["evaluation"]["label"] == "Đạt\x00~1~0"
    assert codec.process_result_value(encoded, DIALECT) == value


def test_payload_preserves_distinct_keys_nulls_and_literal_escapes() -> None:
    codec = EventPayload()
    value = {"~1": [None, 1.5, False, "~01"], "\x00": {"~0": "\\u0000", "x": "~~\x00"}}
    encoded = codec.process_bind_param(value, DIALECT)
    assert encoded == {"~01": [None, 1.5, False, "~001"], "~1": {"~00": "\\u0000", "x": "~0~0~1"}}
    assert codec.process_result_value(encoded, DIALECT) == value
    assert codec.process_bind_param(None, DIALECT) is None
    assert codec.process_result_value(None, DIALECT) is None
