"""Equipment rules: meters only move forward, statuses follow the graph."""

from __future__ import annotations

import pytest

from cogwright.domain.customers import CustomerService
from cogwright.domain.equipment import ALLOWED_TRANSITIONS, EquipmentService
from cogwright.domain.sites import SiteService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import UnitStatus
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.specs.hours import Hours
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def equipment(database: Database, clock: FixedClock, audit: AuditTrail) -> EquipmentService:
    return EquipmentService(database, clock, audit)


@pytest.fixture
def installed(
    database: Database, clock: FixedClock, audit: AuditTrail, equipment: EquipmentService
) -> tuple[str, str, str]:
    """A customer, site, model and unit already in place: (model, site, unit) ids."""
    customer = CustomerService(database, clock, audit).create(
        actor="ops", code="ACME", name="Acme Water"
    )
    site = SiteService(database, clock, audit).create(
        actor="ops", customer_id=customer.id, code="MAIN", name="Main", country="EG"
    )
    model = equipment.register_model(
        actor="ops",
        manufacturer="Grundfos",
        model_code="NK-65",
        service_interval=Hours.parse("4000"),
        rated_power_watts=15000,
    )
    unit = equipment.register_unit(
        actor="ops", model_id=model.id, site_id=site.id, serial_number="SN-1001"
    )
    return model.id, site.id, unit.id


def test_registering_a_model_audits_it(equipment: EquipmentService, audit: AuditTrail) -> None:
    model = equipment.register_model(
        actor="ops",
        manufacturer="Grundfos",
        model_code="NK-65",
        service_interval=Hours.parse("4000"),
    )
    assert equipment.model_by_code("nk-65") == model
    assert audit.history(entity="equipment_model", entity_id=model.id)[0].action == (
        "equipment_model.register"
    )


def test_a_duplicate_model_code_is_refused(equipment: EquipmentService) -> None:
    equipment.register_model(
        actor="ops",
        manufacturer="Grundfos",
        model_code="NK-65",
        service_interval=Hours.parse("4000"),
    )
    with pytest.raises(RuleViolationError, match="already registered"):
        equipment.register_model(
            actor="ops",
            manufacturer="Other",
            model_code="NK-65",
            service_interval=Hours.parse("1000"),
        )


def test_an_unknown_model_code_is_reported(equipment: EquipmentService) -> None:
    with pytest.raises(RuleViolationError, match="no model"):
        equipment.model_by_code("MISSING")


def test_registering_a_unit_requires_a_real_model_and_site(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    _, site_id, _ = installed
    with pytest.raises(Exception, match="no such equipment model"):
        equipment.register_unit(
            actor="ops",
            model_id="mdl_01HF7YAT00000G40R40M30E209",
            site_id=site_id,
            serial_number="SN-2002",
        )


def test_a_duplicate_serial_is_refused(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    model_id, site_id, _ = installed
    with pytest.raises(RuleViolationError, match="already registered"):
        equipment.register_unit(
            actor="ops", model_id=model_id, site_id=site_id, serial_number="SN-1001"
        )


def test_meter_readings_must_not_go_backwards(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    _, _, unit_id = installed
    equipment.record_running_hours(unit_id, actor="ops", reading=Hours.parse("100"))
    updated = equipment.record_running_hours(unit_id, actor="ops", reading=Hours.parse("150.5"))
    assert updated.running == Hours.parse("150.5")
    with pytest.raises(RuleViolationError, match="cannot be lower") as raised:
        equipment.record_running_hours(unit_id, actor="ops", reading=Hours.parse("149"))
    assert raised.value.context["previous"] == "150.50"


def test_the_same_reading_twice_is_accepted(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    _, _, unit_id = installed
    equipment.record_running_hours(unit_id, actor="ops", reading=Hours.parse("100"))
    assert equipment.record_running_hours(
        unit_id, actor="ops", reading=Hours.parse("100")
    ).running == (Hours.parse("100"))


def test_service_points_are_cumulative_multiples_of_the_interval(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    _, _, unit_id = installed
    equipment.record_running_hours(unit_id, actor="ops", reading=Hours.parse("1200"))
    assert equipment.service_due_at(unit_id) == Hours.parse("4000")
    assert equipment.service_remaining(unit_id) == Hours.parse("2800")


def test_a_unit_sitting_on_a_service_point_is_due_at_the_next_one(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    _, _, unit_id = installed
    equipment.record_running_hours(unit_id, actor="ops", reading=Hours.parse("8000"))
    assert equipment.service_due_at(unit_id) == Hours.parse("12000")
    assert equipment.service_remaining(unit_id) == Hours.parse("4000")


def test_status_moves_along_the_graph(
    equipment: EquipmentService, installed: tuple[str, str, str], audit: AuditTrail
) -> None:
    _, _, unit_id = installed
    in_shop = equipment.change_status(unit_id, actor="ops", status=UnitStatus.IN_SHOP)
    assert in_shop.status is UnitStatus.IN_SHOP
    back = equipment.change_status(unit_id, actor="ops", status=UnitStatus.IN_SERVICE)
    assert back.status is UnitStatus.IN_SERVICE
    assert audit.history(entity="equipment_unit", entity_id=unit_id)[0].payload == {
        "from": "in_shop",
        "to": "in_service",
    }


def test_a_scrapped_unit_cannot_return(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    _, _, unit_id = installed
    equipment.change_status(unit_id, actor="ops", status=UnitStatus.SCRAPPED)
    with pytest.raises(RuleViolationError, match="not allowed") as raised:
        equipment.change_status(unit_id, actor="ops", status=UnitStatus.IN_SERVICE)
    assert raised.value.context["allowed"] == []


def test_the_same_status_twice_is_refused(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    _, _, unit_id = installed
    with pytest.raises(RuleViolationError, match="already in that status"):
        equipment.change_status(unit_id, actor="ops", status=UnitStatus.IN_SERVICE)


def test_every_status_has_a_declared_transition_set() -> None:
    assert set(ALLOWED_TRANSITIONS) == set(UnitStatus)
    assert ALLOWED_TRANSITIONS[UnitStatus.SCRAPPED] == frozenset()


def test_relocating_a_unit_changes_its_site(
    equipment: EquipmentService,
    installed: tuple[str, str, str],
    database: Database,
    clock: FixedClock,
    audit: AuditTrail,
) -> None:
    _, site_id, unit_id = installed
    customer_id = equipment.unit(unit_id).site_id
    assert customer_id == site_id
    site = database.scalar("SELECT customer_id FROM sites WHERE id = ?", (site_id,))
    second = SiteService(database, clock, audit).create(
        actor="ops", customer_id=str(site), code="NORTH", name="North works", country="EG"
    )
    moved = equipment.relocate(unit_id, actor="ops", site_id=second.id)
    assert moved.site_id == second.id
    with pytest.raises(RuleViolationError, match="already at that site"):
        equipment.relocate(unit_id, actor="ops", site_id=second.id)


def test_every_path_refuses_a_scrapped_unit_the_same_way(
    equipment: EquipmentService,
    installed: tuple[str, str, str],
    database: Database,
    clock: FixedClock,
    audit: AuditTrail,
) -> None:
    """A scrapped machine is gone, and the meter is as much a claim as a relocation."""
    _, site_id, unit_id = installed
    customer_id = str(database.scalar("SELECT customer_id FROM sites WHERE id = ?", (site_id,)))
    second = SiteService(database, clock, audit).create(
        actor="ops", customer_id=customer_id, code="NORTH", name="North works", country="EG"
    )
    equipment.change_status(unit_id, actor="ops", status=UnitStatus.SCRAPPED)

    with pytest.raises(RuleViolationError, match="cannot be relocated"):
        equipment.relocate(unit_id, actor="ops", site_id=second.id)
    with pytest.raises(RuleViolationError, match="cannot be metered"):
        equipment.record_running_hours(unit_id, actor="ops", reading=Hours.parse("99"))


def test_a_scrapped_unit_cannot_be_relocated(
    equipment: EquipmentService,
    installed: tuple[str, str, str],
    database: Database,
    clock: FixedClock,
    audit: AuditTrail,
) -> None:
    _, site_id, unit_id = installed
    customer_id = str(database.scalar("SELECT customer_id FROM sites WHERE id = ?", (site_id,)))
    second = SiteService(database, clock, audit).create(
        actor="ops", customer_id=customer_id, code="NORTH", name="North works", country="EG"
    )
    equipment.change_status(unit_id, actor="ops", status=UnitStatus.SCRAPPED)
    with pytest.raises(RuleViolationError, match="cannot be relocated"):
        equipment.relocate(unit_id, actor="ops", site_id=second.id)


def test_a_blank_actor_is_refused_everywhere(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    _, _, unit_id = installed
    with pytest.raises(ValidationError, match="actor"):
        equipment.record_running_hours(unit_id, actor="", reading=Hours.parse("1"))


def test_listing_helpers_return_the_registered_rows(
    equipment: EquipmentService, installed: tuple[str, str, str]
) -> None:
    model_id, site_id, _ = installed
    assert [model.model_code for model in equipment.models()] == ["NK-65"]
    assert len(equipment.units_at_site(site_id)) == 1
    assert len(equipment.units_of_model(model_id)) == 1
    assert equipment.unit_by_serial("SN-1001").model_id == model_id


def test_an_unknown_serial_is_reported(equipment: EquipmentService) -> None:
    with pytest.raises(RuleViolationError, match="no unit with that serial"):
        equipment.unit_by_serial("NOPE")


def test_a_blank_actor_is_refused_when_registering_a_model(
    equipment: EquipmentService,
) -> None:
    with pytest.raises(ValidationError, match="actor"):
        equipment.register_model(
            actor=" ", manufacturer="X", model_code="Y-1", service_interval=Hours.parse("10")
        )
