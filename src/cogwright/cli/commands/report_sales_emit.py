"""How the sales reports print: margin by month, by account and by site.

The three emitters are here rather than beside the command because they share one shape - money
rendered, a count beside it, an empty message - and that shape is easier to keep the same when the
three sit together.
"""

from __future__ import annotations

import sys

from cogwright.cli.render import emit_json, emit_table
from cogwright.domain.report_types import CustomerMargin, MarginMonth, SiteMargin
from cogwright.specs.errors import NoResultError


def _emit_margin_months(rows: list[MarginMonth], *, as_json: bool) -> None:
    """One line per month of work: the jobs, the labour, the parts and the margin on them.

    Labour is printed beside the margin rather than inside it, because the shop has no
    technician cost rate and a labour margin would be a number nobody could stand behind.
    """
    if as_json:
        emit_json(
            [
                {
                    "month": row.month,
                    "jobs": row.jobs,
                    "labour": row.labour.render(),
                    "parts": row.parts.render(),
                    "parts_cost": row.parts_cost.render(),
                    "margin": row.margin.render(),
                    "worked": row.worked.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["MONTH", "JOBS", "LABOUR", "PARTS", "PARTS COST", "MARGIN"],
            [
                [
                    row.month,
                    str(row.jobs),
                    row.labour.render(),
                    row.parts.render(),
                    row.parts_cost.render(),
                    row.margin.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no work was taken in over that window")


def _emit_customer_margin(rows: list[CustomerMargin], as_json: bool, days: int) -> None:
    """One line per account: the jobs, the labour, the parts and what the work earned.

    The parts cost is printed beside the parts because a row showing 42.00 of parts and a
    margin of 17.00 does not say whether the shop fitted them or gave them away.
    """
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "name": row.customer_name,
                    "jobs": row.jobs,
                    "labour": row.labour.render(),
                    "parts": row.parts.render(),
                    "parts_cost": row.parts_cost.render(),
                    "margin": row.margin.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "NAME", "JOBS", "LABOUR", "PARTS", "PARTS COST", "MARGIN"],
            [
                [
                    row.customer_code,
                    row.customer_name,
                    str(row.jobs),
                    row.labour.render(),
                    row.parts.render(),
                    row.parts_cost.render(),
                    row.margin.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no job was opened in that window", days=days)


def _emit_site_margins(rows: list[SiteMargin], *, as_json: bool) -> None:
    """One line per site: the jobs, the labour, the parts and the margin on them."""
    if as_json:
        emit_json(
            [
                {
                    "customer": row.customer_code,
                    "site": row.site_code,
                    "name": row.site_name,
                    "jobs": row.jobs,
                    "labour": row.labour.render(),
                    "parts": row.parts.render(),
                    "parts_cost": row.parts_cost.render(),
                    "margin": row.margin.render(),
                }
                for row in rows
            ],
            sys.stdout,
        )
    elif rows:
        emit_table(
            ["CUSTOMER", "SITE", "NAME", "JOBS", "LABOUR", "PARTS", "MARGIN"],
            [
                [
                    row.customer_code,
                    row.site_code,
                    row.site_name,
                    str(row.jobs),
                    row.labour.render(),
                    row.parts.render(),
                    row.margin.render(),
                ]
                for row in rows
            ],
            sys.stdout,
        )
    if not rows:
        raise NoResultError("no work was taken in over that window")
