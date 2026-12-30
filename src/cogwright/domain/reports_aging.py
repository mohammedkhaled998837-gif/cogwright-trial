"""The ageing reports: how old each balance is, by account and by site.

Ageing is the one read here that takes no window: it asks what is outstanding today and how long
each part of it has stood, so it is grouped by bucket rather than by month.
"""

from __future__ import annotations

from datetime import datetime

from cogwright.domain.report_money_types import CustomerAgingRow, SiteAgingRow
from cogwright.domain.report_types import days_past, receivable_bucket
from cogwright.domain.reports_base import ReportBase
from cogwright.specs.clock import to_iso


class AgingReports(ReportBase):
    """What each account and each site still owes, by how old the debt is."""

    def aging_by_customer(self, *, as_of: datetime | None = None) -> list[CustomerAgingRow]:
        """Each account's debt spread over the ageing buckets, oldest money first.

        The shop-wide board says how much sits in each bucket; this says whose it is, which is
        the question the person making the phone calls actually has.
        """
        moment = self.clock.now() if as_of is None else as_of
        rows = (
            self._queries.unpaid_invoices()
            if as_of is None
            else self._queries.unpaid_invoices_as_of(moment=to_iso(moment))
        )
        spread: dict[str, dict[str, int]] = {}
        names: dict[str, str] = {}
        for row in rows:
            owed = int(row["due_minor"] if as_of is None else row["outstanding_minor"])
            if owed <= 0:
                continue
            due = row["due_at"]
            bucket = receivable_bucket(
                days_past(None if due is None else str(due), moment, self.clock.zone)
            )
            code = str(row["customer_code"])
            names.setdefault(code, str(row["customer_name"]))
            spread.setdefault(code, {}).setdefault(bucket, 0)
            spread[code][bucket] += owed
        built = [
            CustomerAgingRow(
                customer_code=code,
                customer_name=names[code],
                current=self._money(buckets.get("current", 0)),
                b1_30=self._money(buckets.get("1-30", 0)),
                b31_60=self._money(buckets.get("31-60", 0)),
                b61_90=self._money(buckets.get("61-90", 0)),
                b90_plus=self._money(buckets.get("90+", 0)),
            )
            for code, buckets in spread.items()
        ]
        return sorted(built, key=lambda row: (-row.total.minor, row.customer_code))

    def aging_by_site(self, *, as_of: datetime | None = None) -> list[SiteAgingRow]:
        """Each site's debt spread over the ageing buckets, the biggest debt first.

        The account board says who owes; this says which address, which is what decides where
        a call is worth making. The buckets are the same ones, so the sites add up to the
        account figures for the same day.
        """
        moment = self.clock.now() if as_of is None else as_of
        rows = (
            self._queries.unpaid_invoices_by_site()
            if as_of is None
            else self._queries.unpaid_invoices_by_site_as_of(moment=to_iso(moment))
        )
        spread: dict[tuple[str, str], dict[str, int]] = {}
        names: dict[tuple[str, str], str] = {}
        counted: dict[tuple[str, str], int] = {}
        for row in rows:
            owed = int(row["due_minor"] or 0)
            if owed <= 0:
                continue
            due = row["due_at"]
            bucket = receivable_bucket(
                days_past(None if due is None else str(due), moment, self.clock.zone)
            )
            key = (str(row["customer_code"]), str(row["site_code"]))
            names.setdefault(key, str(row["site_name"]))
            spread.setdefault(key, {}).setdefault(bucket, 0)
            spread[key][bucket] += owed
            counted[key] = counted.get(key, 0) + 1
        built = [
            SiteAgingRow(
                customer_code=code,
                site_code=site,
                site_name=names[(code, site)],
                invoices=counted[(code, site)],
                current=self._money(buckets.get("current", 0)),
                b1_30=self._money(buckets.get("1-30", 0)),
                b31_60=self._money(buckets.get("31-60", 0)),
                b61_90=self._money(buckets.get("61-90", 0)),
                b90_plus=self._money(buckets.get("90+", 0)),
            )
            for (code, site), buckets in spread.items()
        ]
        return sorted(built, key=lambda row: (-row.total.minor, row.customer_code, row.site_code))
