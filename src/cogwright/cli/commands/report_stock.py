"""`cogwright report`: physical counts and warranty exposure."""

from __future__ import annotations

import sys

import click

from cogwright.cli.boards import Board, emit_board
from cogwright.cli.commands.report_cover import cover_command
from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import (
    ClassVariance,
    CustomerWarranty,
    DefectWarranty,
    ModelWarranty,
    SiteWarranty,
    WarrantyPeriod,
)
from cogwright.specs.errors import NoResultError, UsageError


def register(group: click.Group) -> None:
    """Attach these reports to the report group."""

    @group.command("stock-counts")
    @click.option("--days", default=90, show_default=True, help="How far back to look.")
    @click.option(
        "--variances-only",
        "variances_only",
        is_flag=True,
        help="Only the counts that found a difference.",
    )
    @click.option(
        "--by-class",
        "by_class",
        is_flag=True,
        help="Add the differences up by part class instead of one line per count.",
    )
    @click.option(
        "--by-month",
        "by_month",
        is_flag=True,
        help="One line per month of counts, with the differences they found.",
    )
    @click.option(
        "--by-quarter",
        "by_quarter",
        is_flag=True,
        help="One line per calendar quarter, added up from its months.",
    )
    @click.option(
        "--by-year",
        "by_year",
        is_flag=True,
        help="One line per calendar year, added up from its months.",
    )
    @click.option(
        "--min-variance",
        "min_variance",
        default=None,
        type=int,
        help="Only counts that found at least this many units missing.",
    )
    @click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
    @click.pass_context
    def stock_counts_command(
        ctx: click.Context,
        days: int,
        variances_only: bool,
        by_class: bool,
        by_month: bool,
        by_quarter: bool,
        by_year: bool,
        min_variance: int | None,
        as_json: bool,
    ) -> None:
        """Physical counts and the differences they found, worst first."""
        with runtime_from(ctx) as runtime:
            service = runtime.reports()
            if by_year:
                emit_board(
                    COUNT_MONTH_BOARD, service.stock_counts_by_year(days=days), as_json=as_json
                )
                return
            if by_quarter:
                emit_board(
                    COUNT_MONTH_BOARD, service.stock_counts_by_quarter(days=days), as_json=as_json
                )
                return
            if by_month:
                emit_board(
                    COUNT_MONTH_BOARD, service.stock_counts_by_month(days=days), as_json=as_json
                )
                return
            if by_class:
                _emit_class_variances(service.stock_count_variances(days=days), as_json)
                return
            rows = service.stock_counts(days=days)
            if variances_only:
                rows = [row for row in rows if row.variance != 0]
            if min_variance is not None:
                rows = [row for row in rows if row.variance <= -abs(min_variance)]
        if not rows:
            if min_variance is not None:
                message = "no count found that much missing"
            elif variances_only:
                message = "no count found a difference"
            else:
                message = "no stock counts in that window"
            raise NoResultError(message)
        if as_json:
            emit_json(
                [
                    {
                        "sku": row.sku,
                        "shelf_before": row.shelf_before,
                        "counted": row.counted,
                        "variance": row.variance,
                        "reason": row.reason,
                        "actor": row.actor,
                        "counted_at": row.counted_at,
                    }
                    for row in rows
                ],
                sys.stdout,
            )
            return
        if not rows:
            raise NoResultError(
                "no count found a difference"
                if variances_only
                else "no stock counts in that window"
            )
        emit_table(
            ["WHEN", "SKU", "NAME", "SHELF", "COUNTED", "VARIANCE", "REASON", "BY"],
            [
                [
                    row.counted_at[:10],
                    row.sku,
                    row.name,
                    str(row.shelf_before),
                    str(row.counted),
                    f"{row.variance:+d}",
                    row.reason,
                    row.actor,
                ]
                for row in rows
            ],
            sys.stdout,
        )

    @group.command("warranty")
    @click.option("--days", default=365, show_default=True, help="Window to report over.")
    @click.option(
        "--by-customer",
        "by_customer",
        is_flag=True,
        help="One line per account instead of one line per month.",
    )
    @click.option(
        "--by-site",
        "by_site",
        is_flag=True,
        help="One line per site instead of one line per month.",
    )
    @click.option(
        "--by-quarter",
        "by_quarter",
        is_flag=True,
        help="One line per calendar quarter, added up from its months.",
    )
    @click.option(
        "--by-year",
        "by_year",
        is_flag=True,
        help="One line per calendar year, added up from its months.",
    )
    @click.option(
        "--by-model",
        "by_model",
        is_flag=True,
        help="One line per machine model, with what the shop absorbed for it.",
    )
    @click.option(
        "--by-defect",
        "by_defect",
        is_flag=True,
        help="One line per fault code, with what the shop absorbed for it.",
    )
    @click.option(
        "--top",
        type=int,
        default=None,
        help="Show only the worst few fault codes.",
    )
    @click.option("--json", "as_json", is_flag=True, help="Emit the report as JSON.")
    @click.pass_context
    def warranty_command(
        ctx: click.Context,
        days: int,
        by_customer: bool,
        by_site: bool,
        by_quarter: bool,
        by_year: bool,
        by_defect: bool,
        by_model: bool,
        top: int | None,
        as_json: bool,
    ) -> None:
        """What warranty and goodwill work cost the shop, by month, account or site."""
        if sum((by_customer, by_site, by_defect, by_quarter, by_model)) > 1:
            raise UsageError(
                "pick one board: --by-customer, --by-site, --by-defect, --by-model or --by-quarter"
            )
        with runtime_from(ctx) as runtime:
            service = runtime.reports()
            if by_year:
                _emit_warranty_periods(service.warranty_by_year(days=days), as_json)
                return
            if by_quarter:
                _emit_warranty_periods(service.warranty_by_quarter(days=days), as_json)
                return
            if by_model:
                _emit_warranty_models(service.warranty_by_model(days=days), as_json)
                return
            if by_site:
                _emit_warranty_sites(service.warranty_by_site(days=days), as_json)
                return
            if by_customer:
                _emit_warranty_customers(service.warranty_by_customer(days=days), as_json)
                return
            if by_defect:
                defects: list[DefectWarranty] = service.warranty_by_defect(days=days)
                if top is not None:
                    if top < 1:
                        raise UsageError("--top must be at least 1", top=top)
                    defects = defects[:top]
                if not defects:
                    raise NoResultError("no covered work in that window", days=days)
                emit_board(WARRANTY_DEFECT_BOARD, defects, as_json=as_json)
                return
            rows = service.warranty_exposure(days=days)
        if as_json:
            emit_json(
                [
                    {
                        "month": row.month,
                        "quotations": row.quotations,
                        "covered": row.covered.render(),
                    }
                    for row in rows
                ],
                sys.stdout,
            )
        elif rows:
            emit_table(
                ["MONTH", "QUOTATIONS", "COVERED"],
                [[row.month, str(row.quotations), row.covered.render()] for row in rows],
                sys.stdout,
            )
        if not rows:
            raise NoResultError("no covered work in that window", days=days)

    group.add_command(cover_command)


WARRANTY_PERIOD_BOARD = Board(
    build=lambda row: {
        "period": row.period,
        "quotations": row.quotations,
        "covered": row.covered.render(),
    },
    columns=(("QUARTER", "period"), ("QUOTATIONS", "quotations"), ("COVERED", "covered")),
    empty="no covered work in that window",
)


COUNT_MONTH_BOARD = Board(
    build=lambda row: {
        "month": row.month,
        "counts": row.counts,
        "variances": row.variances,
        "short_units": row.short_units,
        "over_units": row.over_units,
    },
    columns=(
        ("MONTH", "month"),
        ("COUNTS", "counts"),
        ("VARIANCES", "variances"),
        ("SHORT", "short_units"),
        ("OVER", "over_units"),
    ),
    empty="no stock counts in that window",
)


def _emit_class_variances(rows: list[ClassVariance], as_json: bool) -> None:
    """One line per part class: how many counts, how many found a difference, and the units.

    The short and over columns are printed beside the net because four missing and three
    extra reads as one lost, which is a different problem from four that went missing.
    """
    if as_json:
        emit_json(
            [
                {
                    "class": row.part_class,
                    "counts": row.counts,
                    "variances": row.variances,
                    "units_lost": row.units_lost,
                    "short": row.short,
                    "over": row.over,
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CLASS", "COUNTS", "WITH A DIFFERENCE", "NET UNITS", "SHORT", "OVER"],
            [
                [
                    row.part_class,
                    str(row.counts),
                    str(row.variances),
                    f"{row.units_lost:+d}",
                    str(row.short),
                    str(row.over),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no stock counts in that window")


def _emit_warranty_customers(rows: list[CustomerWarranty], as_json: bool) -> None:
    """One line per account: how many quotations absorbed something, and how much.

    The account that keeps claiming is the one a service agreement is renegotiated on, so the
    rows come with the money first and the count beside it.
    """
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "quotations": row.quotations,
                    "covered": row.covered.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "QUOTES", "COVERED"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.quotations),
                    row.covered.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no covered work in that window")


def _emit_warranty_models(rows: list[ModelWarranty], as_json: bool) -> None:
    """One line per model: the maker, the model code, and what the covered work cost."""
    if as_json:
        emit_json(
            [
                {
                    "manufacturer": row.manufacturer,
                    "model": row.model_code,
                    "quotations": row.quotations,
                    "covered": row.covered.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MAKER", "MODEL", "QUOTATIONS", "COVERED"],
            [
                [
                    row.manufacturer,
                    row.model_code,
                    str(row.quotations),
                    row.covered.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no work was covered in that window")


def _emit_warranty_sites(rows: list[SiteWarranty], as_json: bool) -> None:
    """One line per site: the account, the address, and what the covered work cost."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "quotations": row.quotations,
                    "covered": row.covered.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "QUOTATIONS", "COVERED"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.quotations),
                    row.covered.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no covered work in that window")


def _emit_warranty_periods(rows: list[WarrantyPeriod], as_json: bool) -> None:
    """One line per quarter: how many quotations carried covered work, and what it cost."""
    emit_board(
        WARRANTY_PERIOD_BOARD,
        rows,
        as_json=as_json,
    )


#: The longest cover a shop can be asked about, in months: ten years of shelf.


WARRANTY_DEFECT_BOARD = Board(
    build=lambda row: {
        "defect": row.defect_code,
        "quotations": row.quotations,
        "covered": row.covered.render(),
    },
    columns=(("DEFECT", "defect"), ("QUOTATIONS", "quotations"), ("COVERED", "covered")),
    empty="no covered work in that window",
)
