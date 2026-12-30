"""`cogwright site`: the places a customer's machines are installed."""

from __future__ import annotations

import sys

import click

from cogwright.cli.main_support import runtime_from
from cogwright.cli.render import emit_json, emit_table
from cogwright.specs.errors import NoResultError
from cogwright.specs.records import Site


@click.group("site")
def site_group() -> None:
    """Manage customer sites."""


@site_group.command("create")
@click.option(
    "--customer",
    "customer_reference",
    required=True,
    help="Customer code or id the site belongs to.",
)
@click.option("--code", required=True, help="Site code, unique within the customer.")
@click.option("--name", required=True, help="Site name.")
@click.option("--country", required=True, help="ISO 3166-1 alpha-2 country code.")
@click.option("--city", default="", help="City.")
@click.option("--region", default="", help="Region or state.")
@click.option("--postal-code", default="", help="Postal code.")
@click.option("--address-line1", default="", help="Street address.")
@click.option("--address-line2", default="", help="Second address line.")
@click.option("--timezone", default="UTC", show_default=True, help="IANA timezone of the site.")
@click.option("--json", "as_json", is_flag=True, help="Emit the created record as JSON.")
@click.pass_context
def create_command(
    ctx: click.Context,
    customer_reference: str,
    code: str,
    name: str,
    country: str,
    city: str,
    region: str,
    postal_code: str,
    address_line1: str,
    address_line2: str,
    timezone: str,
    as_json: bool,
) -> None:
    """Create a site under a customer."""
    with runtime_from(ctx) as runtime:
        customers = runtime.customers()
        customer = (
            customers.by_code(customer_reference)
            if not customer_reference.startswith("cus_")
            else customers.get(customer_reference)
        )
        site = runtime.sites().create(
            actor=runtime.settings.actor,
            customer_id=customer.id,
            code=code,
            name=name,
            country=country,
            city=city,
            region=region,
            postal_code=postal_code,
            address_line1=address_line1,
            address_line2=address_line2,
            timezone=timezone,
        )
    _emit_site(site, as_json)


@site_group.command("list")
@click.option("--customer", "customer_reference", required=True, help="Customer code or id.")
@click.option("--limit", default=100, show_default=True, help="Maximum rows to return.")
@click.option("--json", "as_json", is_flag=True, help="Emit the listing as JSON.")
@click.pass_context
def list_command(ctx: click.Context, customer_reference: str, limit: int, as_json: bool) -> None:
    """List the sites of one customer."""
    with runtime_from(ctx) as runtime:
        customers = runtime.customers()
        customer = (
            customers.by_code(customer_reference)
            if not customer_reference.startswith("cus_")
            else customers.get(customer_reference)
        )
        sites = runtime.sites().list_for_customer(customer.id, limit=limit)
    if as_json:
        emit_json([site.to_json() for site in sites], sys.stdout)
    elif sites:
        emit_table(
            ["CODE", "NAME", "CITY", "COUNTRY", "TIMEZONE"],
            [[s.code, s.name, s.city, s.country, s.timezone] for s in sites],
            sys.stdout,
        )
    if not sites:
        raise NoResultError("that customer has no sites yet")


@site_group.command("show")
@click.argument("site_id")
@click.option("--json", "as_json", is_flag=True, help="Emit the record as JSON.")
@click.pass_context
def show_command(ctx: click.Context, site_id: str, as_json: bool) -> None:
    """Show one site by id."""
    with runtime_from(ctx) as runtime:
        site = runtime.sites().get(site_id)
    _emit_site(site, as_json)


def _emit_site(site: Site, as_json: bool) -> None:
    if as_json:
        emit_json(site.to_json(), sys.stdout)
        return
    emit_table(
        ["FIELD", "VALUE"],
        [
            ["id", site.id],
            ["customer", site.customer_id],
            ["code", site.code],
            ["name", site.name],
            [
                "address",
                " ".join(part for part in (site.address_line1, site.address_line2) if part),
            ],
            ["city", site.city],
            ["region", site.region],
            ["postal code", site.postal_code],
            ["country", site.country],
            ["timezone", site.timezone],
        ],
        sys.stdout,
    )
