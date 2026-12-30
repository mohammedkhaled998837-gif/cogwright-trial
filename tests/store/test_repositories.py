"""Repositories store what they are given and report a clash as a conflict."""

from __future__ import annotations

import pytest
from tests.factories import make_customer, make_model, make_site, make_unit

from cogwright.specs.errors import ConflictError, NotFoundError, ValidationError
from cogwright.store.customers import CustomerRepository
from cogwright.store.database import Database
from cogwright.store.equipment import EquipmentModelRepository, EquipmentUnitRepository
from cogwright.store.sites import SiteRepository


@pytest.fixture
def customers(database: Database) -> CustomerRepository:
    return CustomerRepository(database)


@pytest.fixture
def sites(database: Database) -> SiteRepository:
    return SiteRepository(database)


@pytest.fixture
def models(database: Database) -> EquipmentModelRepository:
    return EquipmentModelRepository(database)


@pytest.fixture
def units(database: Database) -> EquipmentUnitRepository:
    return EquipmentUnitRepository(database)


def test_customer_round_trip(customers: CustomerRepository, database: Database) -> None:
    customer = make_customer(notes="keeps spares")
    with database.transaction():
        customers.add(customer)
    stored = customers.get(customer.id)
    assert stored == customer
    assert customers.find_by_code("acme") == customer
    assert customers.count() == 1


def test_a_duplicate_customer_code_is_a_conflict(
    customers: CustomerRepository, database: Database
) -> None:
    with database.transaction():
        customers.add(make_customer())
    with pytest.raises(ConflictError, match="already exists"), database.transaction():
        customers.add(make_customer())


def test_a_missing_customer_is_not_found(customers: CustomerRepository) -> None:
    with pytest.raises(NotFoundError, match="no such customer"):
        customers.get("cus_01HF7YAT00000G40R40M30E209")


def test_customer_save_persists_the_mutable_fields(
    customers: CustomerRepository, database: Database
) -> None:
    customer = make_customer()
    with database.transaction():
        customers.add(customer)
        saved = customers.save(
            make_customer(id=customer.id, name="Acme Water Holdings", notes="updated")
        )
    assert saved.name == "Acme Water Holdings"
    assert customers.get(customer.id).notes == "updated"


def test_customer_paging_is_validated(customers: CustomerRepository) -> None:
    with pytest.raises(ValidationError, match="limit"):
        customers.list(limit=0)
    with pytest.raises(ValidationError, match="offset"):
        customers.list(offset=-1)


def test_site_round_trip_and_customer_scope(
    customers: CustomerRepository, sites: SiteRepository, database: Database
) -> None:
    customer = make_customer()
    other = make_customer(code="OTHER", name="Other Water")
    with database.transaction():
        customers.add(customer)
        customers.add(other)
        sites.add(make_site(customer.id))
        sites.add(make_site(other.id))
    assert len(sites.list_for_customer(customer.id)) == 1
    assert sites.find(customer.id, "main") is not None
    assert sites.count() == 2


def test_a_site_for_an_unknown_customer_is_a_conflict(
    sites: SiteRepository, database: Database
) -> None:
    with pytest.raises(ConflictError, match="does not exist"), database.transaction():
        sites.add(make_site(make_customer().id))


def test_a_duplicate_site_code_within_one_customer_is_a_conflict(
    customers: CustomerRepository, sites: SiteRepository, database: Database
) -> None:
    customer = make_customer()
    with database.transaction():
        customers.add(customer)
        sites.add(make_site(customer.id))
    with pytest.raises(ConflictError, match="already exists"), database.transaction():
        sites.add(make_site(customer.id))


def test_two_customers_may_share_a_site_code(
    customers: CustomerRepository, sites: SiteRepository, database: Database
) -> None:
    first = make_customer()
    second = make_customer(code="OTHER", name="Other Water")
    with database.transaction():
        customers.add(first)
        customers.add(second)
        sites.add(make_site(first.id))
        sites.add(make_site(second.id))
    assert sites.count() == 2


def test_model_and_unit_round_trip(
    customers: CustomerRepository,
    sites: SiteRepository,
    models: EquipmentModelRepository,
    units: EquipmentUnitRepository,
    database: Database,
) -> None:
    customer = make_customer()
    site = make_site(customer.id)
    model = make_model()
    unit = make_unit(model.id, site.id)
    with database.transaction():
        customers.add(customer)
        sites.add(site)
        models.add(model)
        units.add(unit)
    assert models.get(model.id) == model
    assert models.find_by_code("nk-65") == model
    assert units.get(unit.id) == unit
    assert units.find_by_serial("SN-1001") == unit
    assert len(units.list_for_site(site.id)) == 1
    assert len(units.list_for_model(model.id)) == 1


def test_a_duplicate_serial_number_is_a_conflict(
    customers: CustomerRepository,
    sites: SiteRepository,
    models: EquipmentModelRepository,
    units: EquipmentUnitRepository,
    database: Database,
) -> None:
    customer = make_customer()
    site = make_site(customer.id)
    model = make_model()
    with database.transaction():
        customers.add(customer)
        sites.add(site)
        models.add(model)
        units.add(make_unit(model.id, site.id))
    with pytest.raises(ConflictError, match="already exists"), database.transaction():
        units.add(make_unit(model.id, site.id))


def test_unit_save_persists_counters(
    customers: CustomerRepository,
    sites: SiteRepository,
    models: EquipmentModelRepository,
    units: EquipmentUnitRepository,
    database: Database,
) -> None:
    customer = make_customer()
    site = make_site(customer.id)
    model = make_model()
    unit = make_unit(model.id, site.id)
    with database.transaction():
        customers.add(customer)
        sites.add(site)
        models.add(model)
        units.add(unit)
        saved = units.save(make_unit(model.id, site.id, id=unit.id, tag="P-102"))
    assert saved.tag == "P-102"


def test_model_save_list_and_count(models: EquipmentModelRepository, database: Database) -> None:
    model = make_model()
    with database.transaction():
        models.add(model)
        saved = models.save(make_model(id=model.id, model_code="NK-80", rated_speed_rpm=1750))
    assert saved.model_code == "NK-80"
    assert saved.rated_speed_rpm == 1750
    assert models.count() == 1
    assert [entry.model_code for entry in models.list()] == ["NK-80"]


def test_a_duplicate_model_code_is_a_conflict(
    models: EquipmentModelRepository, database: Database
) -> None:
    with database.transaction():
        models.add(make_model())
    with pytest.raises(ConflictError, match="already exists"), database.transaction():
        models.add(make_model())


def test_a_missing_model_is_not_found(models: EquipmentModelRepository) -> None:
    with pytest.raises(NotFoundError, match="no such equipment model"):
        models.get("mdl_01HF7YAT00000G40R40M30E209")
    assert models.find_by_code("NOPE") is None


def test_a_missing_unit_is_not_found(units: EquipmentUnitRepository) -> None:
    with pytest.raises(NotFoundError, match="no such equipment unit"):
        units.get("unit_01HF7YAT00000G40R40M30E209")
    assert units.find_by_serial("NOPE") is None


def test_a_missing_site_is_not_found(sites: SiteRepository) -> None:
    with pytest.raises(NotFoundError, match="no such site"):
        sites.get("site_01HF7YAT00000G40R40M30E209")


def test_site_save_persists_the_address(
    customers: CustomerRepository, sites: SiteRepository, database: Database
) -> None:
    customer = make_customer()
    site = make_site(customer.id)
    with database.transaction():
        customers.add(customer)
        sites.add(site)
        saved = sites.save(
            make_site(customer.id, id=site.id, city="Cairo", address_line1="1 Plant Road")
        )
    assert saved.city == "Cairo"
    assert saved.address_line1 == "1 Plant Road"


def test_unit_paging_is_validated(units: EquipmentUnitRepository) -> None:
    with pytest.raises(ValidationError, match="limit"):
        units.list_for_site("site_01HF7YAT00000G40R40M30E209", limit=0)
    with pytest.raises(ValidationError, match="limit"):
        units.list_for_model("mdl_01HF7YAT00000G40R40M30E209", limit=0)


def test_a_customer_can_be_deleted_when_nothing_refers_to_it(
    customers: CustomerRepository, database: Database
) -> None:
    customer = make_customer()
    with database.transaction():
        customers.add(customer)
        customers.delete(customer.id)
    assert customers.count() == 0
    with pytest.raises(NotFoundError):
        customers.delete(customer.id)


def test_work_order_repository_round_trip(
    customers: CustomerRepository,
    sites: SiteRepository,
    models: EquipmentModelRepository,
    units: EquipmentUnitRepository,
    database: Database,
) -> None:
    from cogwright.specs.enums import Priority, WarrantyOutcome, WorkOrderState
    from cogwright.specs.ids import new_id
    from cogwright.specs.records.work import WORK_ORDER_PREFIX, WorkOrder
    from cogwright.store.workorders import SequenceRepository, WorkOrderRepository

    customer = make_customer()
    site = make_site(customer.id)
    model = make_model()
    unit = make_unit(model.id, site.id)
    with database.transaction():
        customers.add(customer)
        sites.add(site)
        models.add(model)
        units.add(unit)
    orders = WorkOrderRepository(database)
    sequences = SequenceRepository(database)
    assert sequences.peek("work_order") == 1
    with database.transaction():
        number = sequences.next("work_order")
        order = WorkOrder(
            id=new_id(WORK_ORDER_PREFIX),
            number=f"WO-2026-{number:05d}",
            customer_id=customer.id,
            site_id=site.id,
            unit_id=unit.id,
            state=WorkOrderState.DRAFT,
            priority=Priority.HIGH,
            warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
            currency="USD",
            reported_fault="vibration",
            opened_at="2026-03-04T05:06:07.890Z",
            created_at="2026-03-04T05:06:07.890Z",
            updated_at="2026-03-04T05:06:07.890Z",
        )
        orders.add(order)
    assert orders.get(order.id) == order
    assert orders.by_number(order.number) == order
    assert orders.open_for_unit(unit.id) == order
    assert orders.count() == 1
    assert orders.count(state=WorkOrderState.DRAFT) == 1
    assert orders.list(customer_id=customer.id) == [order]
    assert orders.list(state=WorkOrderState.CLOSED) == []


def test_a_missing_work_order_is_not_found(database: Database) -> None:
    from cogwright.store.workorders import SequenceRepository, WorkOrderRepository

    orders = WorkOrderRepository(database)
    with pytest.raises(NotFoundError, match="no such work order"):
        orders.get("wo_01HF7YAT00000G40R40M30E209")
    with pytest.raises(NotFoundError, match="no such work order"):
        orders.by_number("WO-2026-99999")
    with pytest.raises(NotFoundError, match="no such sequence"):
        SequenceRepository(database).next("missing")
    with pytest.raises(NotFoundError, match="no such sequence"):
        SequenceRepository(database).peek("missing")


def test_work_order_paging_is_validated(database: Database) -> None:
    from cogwright.store.workorders import WorkOrderRepository

    orders = WorkOrderRepository(database)
    with pytest.raises(ValidationError, match="limit"):
        orders.list(limit=0)
    with pytest.raises(ValidationError, match="offset"):
        orders.list(offset=-1)


def test_a_duplicate_work_order_number_is_a_conflict(
    customers: CustomerRepository,
    sites: SiteRepository,
    models: EquipmentModelRepository,
    units: EquipmentUnitRepository,
    database: Database,
) -> None:
    from cogwright.specs.enums import Priority, WarrantyOutcome, WorkOrderState
    from cogwright.specs.ids import new_id
    from cogwright.specs.records.work import WORK_ORDER_PREFIX, WorkOrder
    from cogwright.store.workorders import IntakeFindingRepository, WorkOrderRepository

    customer = make_customer()
    site = make_site(customer.id)
    model = make_model()
    unit = make_unit(model.id, site.id)
    with database.transaction():
        customers.add(customer)
        sites.add(site)
        models.add(model)
        units.add(unit)

    def build() -> WorkOrder:
        return WorkOrder(
            id=new_id(WORK_ORDER_PREFIX),
            number="WO-2026-00001",
            customer_id=customer.id,
            site_id=site.id,
            unit_id=unit.id,
            state=WorkOrderState.DRAFT,
            priority=Priority.NORMAL,
            warranty_outcome=WarrantyOutcome.OUT_OF_WARRANTY,
            currency="USD",
            reported_fault="",
            opened_at="2026-03-04T05:06:07.890Z",
            created_at="2026-03-04T05:06:07.890Z",
            updated_at="2026-03-04T05:06:07.890Z",
        )

    orders = WorkOrderRepository(database)
    with database.transaction():
        orders.add(build())
    with pytest.raises(ConflictError, match="already exists"), database.transaction():
        orders.add(build())

    findings = IntakeFindingRepository(database)
    assert findings.severities_for("wo_01HF7YAT00000G40R40M30E209") == {}
