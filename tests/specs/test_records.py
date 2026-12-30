"""Records refuse to exist in an impossible state."""

from __future__ import annotations

import pytest

from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.specs.records import CUSTOMER_PREFIX, Customer
from tests.factories import make_customer, make_model, make_site, make_unit


def test_a_valid_customer_round_trips_through_json() -> None:
    customer = make_customer()
    payload = customer.to_json()
    assert payload["code"] == "ACME"
    assert payload["terms"] == "net_30"
    assert payload["created_at"] == "2026-03-04T05:06:07.890Z"


def test_customer_code_must_be_uppercase_and_short() -> None:
    with pytest.raises(ValidationError, match="A-Z"):
        make_customer(code="acme")
    with pytest.raises(ValidationError, match="A-Z"):
        make_customer(code="A")
    with pytest.raises(ValidationError, match="at most 16"):
        make_customer(code="A" * 17)


def test_customer_name_must_not_be_blank() -> None:
    with pytest.raises(ValidationError, match="name"):
        make_customer(name="   ")


def test_customer_currency_must_be_known() -> None:
    with pytest.raises(MoneyError, match="ISO 4217"):
        make_customer(currency="ZZZ")


def test_customer_id_must_carry_the_customer_prefix() -> None:
    with pytest.raises(ValidationError, match="prefix"):
        make_customer(id="site_01HF7YAT00000G40R40M30E209")


def test_customer_notes_are_trimmed_and_bounded() -> None:
    assert make_customer(notes="  keeps spares  ").notes == "keeps spares"
    with pytest.raises(ValidationError, match="notes"):
        make_customer(notes="x" * 2001)


def test_site_country_is_two_letters_and_uppercased() -> None:
    site = make_site(make_customer().id, country="eg")
    assert site.country == "EG"
    with pytest.raises(ValidationError, match="alpha-2"):
        make_site(make_customer().id, country="Egypt")


def test_site_timezone_must_be_a_known_zone() -> None:
    with pytest.raises(ValidationError, match="IANA"):
        make_site(make_customer().id, timezone="Mars/Olympus")


def test_site_must_reference_a_customer() -> None:
    with pytest.raises(ValidationError, match="prefix"):
        make_site("not-a-customer")


def test_model_needs_a_positive_service_interval() -> None:
    with pytest.raises(ValidationError, match="positive"):
        make_model(service_interval=Hours.zero())


def test_model_ratings_must_be_non_negative_integers() -> None:
    with pytest.raises(ValidationError, match="non-negative"):
        make_model(rated_power_watts=-1)
    with pytest.raises(ValidationError, match="non-negative"):
        make_model(rated_speed_rpm=True)


def test_model_json_carries_the_interval_in_both_forms() -> None:
    payload = make_model().to_json()
    assert payload["service_interval"] == {"hundredths": 400_000, "rendered": "4000.00"}


def test_unit_serial_number_is_required() -> None:
    customer = make_customer()
    site = make_site(customer.id)
    model = make_model()
    with pytest.raises(ValidationError, match="serial_number"):
        make_unit(model.id, site.id, serial_number="   ")


def test_unit_warranty_and_running_hours_are_non_negative() -> None:
    customer = make_customer()
    site = make_site(customer.id)
    model = make_model()
    with pytest.raises(ValidationError, match="warranty_months"):
        make_unit(model.id, site.id, warranty_months=-1)
    with pytest.raises(ValidationError, match="running hours"):
        make_unit(model.id, site.id, running=Hours(-1))


def test_unit_json_reports_the_status_by_name() -> None:
    customer = make_customer()
    site = make_site(customer.id)
    unit = make_unit(make_model().id, site.id)
    assert unit.to_json()["status"] == "in_service"
    assert unit.to_json()["running"] == {"hundredths": 0, "rendered": "0.00"}


def test_a_customer_built_directly_needs_the_expected_prefix() -> None:
    assert (
        Customer(id=f"{CUSTOMER_PREFIX}_01HF7YAT00000G40R40M30E209", code="AB", name="Ab").code
        == "AB"
    )


def test_text_fields_must_be_text() -> None:
    with pytest.raises(ValidationError, match="must be text"):
        make_customer(name=123)


def test_warranty_months_must_be_a_real_integer() -> None:
    customer = make_customer()
    site = make_site(customer.id)
    model = make_model()
    with pytest.raises(ValidationError, match="integer"):
        make_unit(model.id, site.id, warranty_months=True)
