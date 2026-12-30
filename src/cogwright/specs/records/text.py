"""Field-level format rules shared by every record.

Keeping them in one module is what stops "is this a code" from having two answers
in two record types.
"""

from __future__ import annotations

import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cogwright.specs.errors import ValidationError

CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,15}$")
COUNTRY_PATTERN = re.compile(r"^[A-Z]{2}$")


def require_text(value: str, field_name: str, *, maximum: int, allow_empty: bool = False) -> str:
    """Trimmed text that is not blank unless the field allows it, and not too long."""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be text", field=field_name)
    cleaned = value.strip()
    if not cleaned and not allow_empty:
        raise ValidationError(f"{field_name} must not be blank", field=field_name)
    if len(cleaned) > maximum:
        raise ValidationError(
            f"{field_name} must be at most {maximum} characters",
            field=field_name,
            length=len(cleaned),
        )
    return cleaned


def require_code(value: str, field_name: str) -> str:
    """A short uppercase identifier such as a customer or model code."""
    cleaned = require_text(value, field_name, maximum=16)
    if not CODE_PATTERN.fullmatch(cleaned):
        raise ValidationError(
            f"{field_name} is 2-16 characters of A-Z, 0-9, dash or underscore",
            field=field_name,
            value=value,
        )
    return cleaned


def require_country(value: str) -> str:
    """Two letters, uppercased. Checked as a pattern first so the error says what is wrong."""
    cleaned = (value or "").strip().upper()
    if not COUNTRY_PATTERN.fullmatch(cleaned):
        raise ValidationError("country is an ISO 3166-1 alpha-2 code", value=value)
    return cleaned


def require_timezone(value: str) -> str:
    """A timezone the system can actually resolve."""
    cleaned = require_text(value, "timezone", maximum=64)
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError) as invalid:
        raise ValidationError("timezone is not a known IANA zone", value=value) from invalid
    return cleaned
