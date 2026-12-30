"""The runtime the commands share: one open database, one clock, the services.

Building a runtime applies any pending migration, so the first command against a
fresh file leaves a usable database behind instead of a half-built one.
"""

from __future__ import annotations

from cogwright.config import Settings
from cogwright.domain.backup import BackupService
from cogwright.domain.billing import BillingService
from cogwright.domain.catalogue import CatalogueService
from cogwright.domain.collections import CollectionsService
from cogwright.domain.condition import ConditionService
from cogwright.domain.crashes import Crash, CrashLog
from cogwright.domain.customers import CustomerService
from cogwright.domain.equipment import EquipmentService
from cogwright.domain.imports import (
    CustomerImportService,
    PartImportService,
    ReadingImportService,
    SiteImportService,
    UnitImportService,
    WorkOrderImportService,
)
from cogwright.domain.purchasing import PurchasingService
from cogwright.domain.receipts import ReceiptService
from cogwright.domain.reports import ReportService
from cogwright.domain.sites import SiteService
from cogwright.domain.statements import StatementService
from cogwright.domain.tooling import ToolService
from cogwright.domain.workorders import WorkOrderService
from cogwright.specs.clock import SystemClock
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database, DatabaseConfig
from cogwright.store.migrations import apply


class Runtime:
    """Everything a command needs, opened once and closed once."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.clock = SystemClock(settings.timezone)
        self.database = Database(DatabaseConfig(path=settings.db_path))
        self.database.open()
        apply(self.database, self.clock)
        self.audit = AuditTrail(self.database, self.clock)
        self._customers = CustomerService(self.database, self.clock, self.audit)
        self._sites = SiteService(self.database, self.clock, self.audit)
        self._equipment = EquipmentService(self.database, self.clock, self.audit)
        self._work_orders = WorkOrderService(self.database, self.clock, self.audit)
        self._catalogue = CatalogueService(self.database, self.clock, self.audit)
        self._data_io = PartImportService(self.database, self.clock, self.audit)
        self._customer_import = CustomerImportService(self.database, self.clock, self.audit)
        self._site_import = SiteImportService(self.database, self.clock, self.audit)
        self._unit_import = UnitImportService(self.database, self.clock, self.audit)
        self._work_order_import = WorkOrderImportService(self.database, self.clock, self.audit)
        self._reading_import = ReadingImportService(self.database, self.clock, self.audit)
        self._backups = BackupService(self.database, self.clock, self.audit)
        self._conditions = ConditionService(self.database, self.clock, self.audit)
        self._tools = ToolService(self.database, self.clock, self.audit)
        self._purchasing = PurchasingService(self.database, self.clock, self.audit)
        self._statements = StatementService(self.database, self.clock, self.audit)
        self._receipts = ReceiptService(self.database, self.clock, self.audit)
        self._collections = CollectionsService(self.database, self.clock, self.audit)

    def close(self) -> None:
        self.database.close()

    def __enter__(self) -> Runtime:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def customers(self) -> CustomerService:
        return self._customers

    def sites(self) -> SiteService:
        return self._sites

    def equipment(self) -> EquipmentService:
        return self._equipment

    def work_orders(self) -> WorkOrderService:
        return self._work_orders

    def catalogue(self) -> CatalogueService:
        return self._catalogue

    def data_io(self) -> PartImportService:
        return self._data_io

    def customer_import(self) -> CustomerImportService:
        return self._customer_import

    def site_import(self) -> SiteImportService:
        return self._site_import

    def unit_import(self) -> UnitImportService:
        return self._unit_import

    def work_order_import(self) -> WorkOrderImportService:
        return self._work_order_import

    def reading_import(self) -> ReadingImportService:
        return self._reading_import

    def backups(self) -> BackupService:
        return self._backups

    def conditions(self) -> ConditionService:
        return self._conditions

    def tools(self) -> ToolService:
        return self._tools

    def purchasing(self) -> PurchasingService:
        return self._purchasing

    def statements(self) -> StatementService:
        return self._statements

    def receipts(self) -> ReceiptService:
        return self._receipts

    def collections(self) -> CollectionsService:
        return self._collections

    def crashes(self, *, days: int = 30) -> list[Crash]:
        """Recent crashes, read through a log built on this runtime's database."""
        return CrashLog(self.database, self.clock, self.audit).recent(days=days)

    def reports(self) -> ReportService:
        """The report service, priced in the shop's own currency."""
        return ReportService(self.database, self.clock, self.settings.currency)

    def billing(self) -> BillingService:
        """The billing service, carrying the shop's tax rate and quote validity."""
        return BillingService(
            self.database,
            self.clock,
            self.audit,
            tax_rate_basis_points=self.settings.tax_rate_basis_points,
            quote_valid_days=self.settings.quote_valid_days,
        )
