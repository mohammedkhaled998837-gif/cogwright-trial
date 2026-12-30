"""Configuration from the environment, injected rather than read deep in the code.

Nothing below the CLI reads `os.environ`. The CLI builds a `Settings` once and
hands it down, which is what makes a service testable without patching the
environment and what keeps the domain layer honest about its inputs.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cogwright.specs.errors import ConfigError
from cogwright.specs.money import exponent_of

LOG_LEVELS = ("debug", "info", "warning", "error")


@dataclass(frozen=True)
class Settings:
    """Everything the CLI needs to build a runtime."""

    db_path: Path
    currency: str = "USD"
    actor: str = ""
    log_level: str = "info"
    tax_rate_basis_points: int = 0
    quote_valid_days: int = 30
    sentry_dsn: str = ""
    environment: str = "production"
    timezone: str = "UTC"

    def __post_init__(self) -> None:
        exponent_of(self.currency)
        object.__setattr__(self, "currency", self.currency.strip().upper())
        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError) as invalid:
            raise ConfigError(
                "timezone must be a known IANA zone, such as Africa/Cairo", zone=self.timezone
            ) from invalid
        if self.log_level not in LOG_LEVELS:
            raise ConfigError(
                "log level must be one of: " + ", ".join(LOG_LEVELS), level=self.log_level
            )
        if len(self.actor) > 80:
            raise ConfigError("actor must be at most 80 characters")
        if isinstance(self.tax_rate_basis_points, bool) or not isinstance(
            self.tax_rate_basis_points, int
        ):
            raise ConfigError("the tax rate is expressed in basis points as an integer")
        if not 0 <= self.tax_rate_basis_points <= 100_000:
            raise ConfigError(
                "the tax rate must be between 0 and 100000 basis points",
                tax_rate_basis_points=self.tax_rate_basis_points,
            )
        if self.quote_valid_days < 1:
            raise ConfigError("a quotation stays open for at least one day")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        """Read COGWRIGHT_* variables, applying documented defaults."""
        source = os.environ if environ is None else environ
        raw_path = source.get("COGWRIGHT_DB", "./cogwright.db").strip()
        if not raw_path:
            raise ConfigError("COGWRIGHT_DB must not be empty")
        return cls(
            db_path=Path(raw_path).expanduser(),
            currency=source.get("COGWRIGHT_CURRENCY", "USD").strip() or "USD",
            actor=source.get("COGWRIGHT_ACTOR", "").strip(),
            log_level=(source.get("COGWRIGHT_LOG_LEVEL", "info").strip() or "info").lower(),
            tax_rate_basis_points=_int_setting(source, "COGWRIGHT_TAX_RATE_BP", 0),
            quote_valid_days=_int_setting(source, "COGWRIGHT_QUOTE_VALID_DAYS", 30),
            timezone=(source.get("COGWRIGHT_TZ", "UTC").strip() or "UTC"),
            sentry_dsn=source.get("COGWRIGHT_SENTRY_DSN", "").strip(),
            environment=(source.get("COGWRIGHT_ENV", "production").strip() or "production"),
        )


def _int_setting(source: Mapping[str, str], name: str, default: int) -> int:
    raw = source.get(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as invalid:
        raise ConfigError(f"{name} must be a whole number", value=raw) from invalid
