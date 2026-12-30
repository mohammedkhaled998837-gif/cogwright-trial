"""Configuration comes from the environment, with documented defaults and refusals."""

from __future__ import annotations

from pathlib import Path

import pytest

from cogwright.config import Settings
from cogwright.specs.errors import ConfigError, MoneyError


def test_defaults_apply_when_nothing_is_set() -> None:
    settings = Settings.from_env({})
    assert settings.db_path == Path("cogwright.db")
    assert settings.currency == "USD"
    assert settings.actor == ""
    assert settings.log_level == "info"


def test_values_are_read_and_normalised() -> None:
    settings = Settings.from_env(
        {
            "COGWRIGHT_DB": "/tmp/x.db",
            "COGWRIGHT_CURRENCY": "eur",
            "COGWRIGHT_ACTOR": "  ops  ",
            "COGWRIGHT_LOG_LEVEL": "DEBUG",
        }
    )
    assert settings.db_path == Path("/tmp/x.db")
    assert settings.currency == "EUR"
    assert settings.actor == "ops"
    assert settings.log_level == "debug"


def test_an_empty_database_path_is_refused() -> None:
    with pytest.raises(ConfigError, match="COGWRIGHT_DB"):
        Settings.from_env({"COGWRIGHT_DB": "   "})


def test_an_unknown_log_level_is_refused() -> None:
    with pytest.raises(ConfigError, match="log level"):
        Settings.from_env({"COGWRIGHT_LOG_LEVEL": "loud"})


def test_an_unknown_currency_is_refused() -> None:
    with pytest.raises(MoneyError, match="ISO 4217"):
        Settings.from_env({"COGWRIGHT_CURRENCY": "ZZZ"})


def test_an_overlong_actor_is_refused() -> None:
    with pytest.raises(ConfigError, match="actor"):
        Settings.from_env({"COGWRIGHT_ACTOR": "x" * 81})


def test_the_home_directory_is_expanded() -> None:
    settings = Settings.from_env({"COGWRIGHT_DB": "~/shop.db"})
    assert not str(settings.db_path).startswith("~")


def test_the_tax_rate_must_be_a_sane_integer() -> None:
    with pytest.raises(ConfigError, match="whole number"):
        Settings.from_env({"COGWRIGHT_TAX_RATE_BP": "fourteen"})
    with pytest.raises(ConfigError, match="between 0 and 100000"):
        Settings.from_env({"COGWRIGHT_TAX_RATE_BP": "200000"})
    with pytest.raises(ConfigError, match="at least one day"):
        Settings.from_env({"COGWRIGHT_QUOTE_VALID_DAYS": "0"})


def test_tax_and_validity_are_read_from_the_environment() -> None:
    settings = Settings.from_env(
        {"COGWRIGHT_TAX_RATE_BP": "1450", "COGWRIGHT_QUOTE_VALID_DAYS": "14"}
    )
    assert settings.tax_rate_basis_points == 1450
    assert settings.quote_valid_days == 14
