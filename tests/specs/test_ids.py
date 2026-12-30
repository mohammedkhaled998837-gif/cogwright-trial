"""Identifiers are deterministic when injected and ordered by creation time."""

from __future__ import annotations

import pytest

from cogwright.specs.errors import ValidationError
from cogwright.specs.ids import ALPHABET, is_ulid, new_id, new_ulid, parse_id

FIXED_ENTROPY = bytes(range(10))


def test_ulid_is_26_crockford_characters() -> None:
    value = new_ulid(timestamp_ms=1_700_000_000_000, entropy=FIXED_ENTROPY)
    assert len(value) == 26
    assert set(value) <= set(ALPHABET)
    # 1_700_000_000_000 ms encodes to the first ten characters; the rest is the
    # injected entropy, so the whole identifier is reproducible.
    assert value == "01HF7YAT00000G40R40M30E209"
    assert is_ulid(value)


def test_same_inputs_give_the_same_ulid() -> None:
    first = new_ulid(timestamp_ms=1_700_000_000_123, entropy=FIXED_ENTROPY)
    second = new_ulid(timestamp_ms=1_700_000_000_123, entropy=FIXED_ENTROPY)
    assert first == second


def test_later_timestamps_sort_after_earlier_ones() -> None:
    early = new_ulid(timestamp_ms=1_600_000_000_000, entropy=FIXED_ENTROPY)
    late = new_ulid(timestamp_ms=1_700_000_000_000, entropy=FIXED_ENTROPY)
    assert early < late


def test_prefixed_identifier_round_trips_through_parse() -> None:
    identifier = new_id("cus", timestamp_ms=1_700_000_000_000, entropy=FIXED_ENTROPY)
    assert identifier.startswith("cus_")
    assert parse_id(identifier, "cus") == identifier


@pytest.mark.parametrize(
    "value",
    ["cus_01HF7Y2S00", "ord_01HF7Y2S00ABCDEFGHJKMNPQRS", "cus_01hf7y2s00abcdefghjkmnpqrs"],
)
def test_parse_rejects_malformed_identifiers(value: str) -> None:
    with pytest.raises(ValidationError):
        parse_id(value, "cus")


def test_parse_rejects_the_wrong_prefix() -> None:
    identifier = new_id("cus", timestamp_ms=1_700_000_000_000, entropy=FIXED_ENTROPY)
    with pytest.raises(ValidationError, match="prefix"):
        parse_id(identifier, "ord")


def test_first_character_above_seven_would_overflow() -> None:
    assert not is_ulid("81HF7Y2S00ABCDEFGHJKMNPQRS")


def test_timestamp_range_is_enforced() -> None:
    with pytest.raises(ValidationError, match="out of range"):
        new_ulid(timestamp_ms=1 << 48)


def test_entropy_length_is_enforced() -> None:
    with pytest.raises(ValidationError, match="10 bytes"):
        new_ulid(timestamp_ms=1, entropy=b"short")


@pytest.mark.parametrize("prefix", ["C", "customer", "cu1", "CUS"])
def test_prefixes_are_short_and_lowercase(prefix: str) -> None:
    with pytest.raises(ValidationError, match="prefixes"):
        new_id(prefix, timestamp_ms=1, entropy=FIXED_ENTROPY)
