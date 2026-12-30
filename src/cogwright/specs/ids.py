"""Identifier generation and validation.

Records are identified by a ULID with a short type prefix, for example
``cus_01J8Z0K4M2V7Q3R5T9W2X4Y6ZB``. A ULID is 26 characters of Crockford base32:
48 bits of millisecond timestamp followed by 80 bits of randomness. Lexicographic
order therefore matches creation order, which makes an audit trail readable in the
order things happened without a second sort key.

Generation is injectable: a test can pass the timestamp and the entropy bytes and
get a fixed identifier, so fixtures never depend on the wall clock.
"""

from __future__ import annotations

import secrets
import time

from cogwright.specs.errors import ValidationError

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
ULID_LENGTH = 26
_MAX_TIMESTAMP_MS = (1 << 48) - 1
_ENTROPY_BYTES = 10


def _encode(value: int, length: int) -> str:
    digits = ["0"] * length
    for index in range(length - 1, -1, -1):
        digits[index] = ALPHABET[value & 0x1F]
        value >>= 5
    return "".join(digits)


def new_ulid(*, timestamp_ms: int | None = None, entropy: bytes | None = None) -> str:
    """Build a ULID from a millisecond timestamp and 80 bits of randomness."""
    stamp = int(time.time() * 1000) if timestamp_ms is None else timestamp_ms
    if not 0 <= stamp <= _MAX_TIMESTAMP_MS:
        raise ValidationError("timestamp out of range for a ULID", timestamp_ms=stamp)
    raw = secrets.token_bytes(_ENTROPY_BYTES) if entropy is None else entropy
    if len(raw) != _ENTROPY_BYTES:
        raise ValidationError("ULID entropy must be exactly 10 bytes", length=len(raw))
    return _encode(stamp, 10) + _encode(int.from_bytes(raw, "big"), 16)


def is_ulid(value: str) -> bool:
    """Whether the text is a syntactically valid ULID."""
    if len(value) != ULID_LENGTH:
        return False
    if any(character not in ALPHABET for character in value):
        return False
    # 26 base32 characters carry 130 bits; the first character may only use 3 of
    # its 5 bits, so anything above '7' would overflow the 128-bit value.
    return value[0] <= "7"


def new_id(prefix: str, *, timestamp_ms: int | None = None, entropy: bytes | None = None) -> str:
    """A prefixed identifier, e.g. ``cus_`` + ULID."""
    _check_prefix(prefix)
    return f"{prefix}_{new_ulid(timestamp_ms=timestamp_ms, entropy=entropy)}"


def parse_id(value: str, prefix: str) -> str:
    """Return `value` unchanged when it is a well-formed identifier of `prefix`."""
    _check_prefix(prefix)
    head, separator, body = value.partition("_")
    if separator != "_" or head != prefix:
        raise ValidationError(
            f"expected an identifier with prefix '{prefix}'",
            value=value,
            prefix=prefix,
        )
    if not is_ulid(body):
        raise ValidationError("identifier body is not a valid ULID", value=value)
    return value


def _check_prefix(prefix: str) -> None:
    if not 2 <= len(prefix) <= 6 or not prefix.isalpha() or not prefix.islower():
        raise ValidationError(
            "identifier prefixes are 2-6 lowercase letters",
            prefix=prefix,
        )
