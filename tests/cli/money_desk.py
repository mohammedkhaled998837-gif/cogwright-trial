"""Drive the public commands against a private shop with dated transactions."""

from __future__ import annotations

import csv
import io
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from cogwright.cli.main import invoke
from cogwright.specs.clock import SystemClock


class Desk:
    def __init__(
        self, folder: Path, patch: pytest.MonkeyPatch, output: pytest.CaptureFixture[str]
    ) -> None:
        self.patch = patch
        self.output = output
        self.folder = folder
        self.sites: dict[str, str] = {}
        self.serial = 0
        self.at("2026-03-01T10:00")
        patch.setattr(SystemClock, "now", lambda _clock: self.instant)
        patch.setenv("COGWRIGHT_ACTOR", "cashier")
        patch.setenv("COGWRIGHT_DB", str(folder / "shop.db"))
        patch.setenv("COGWRIGHT_TZ", "UTC")
        patch.setenv("COGWRIGHT_TAX_RATE_BP", "0")
        patch.setenv("COGWRIGHT_CURRENCY", "USD")

    def at(self, timestamp: str) -> None:
        self.instant = datetime.fromisoformat(timestamp).replace(tzinfo=timezone.utc)

    def run(self, command: str, *args: str, status: int = 0) -> Any:
        code = invoke([*command.split(), *args, "--json"])
        result = self.output.readouterr()
        assert code == status, (command, result)
        return json.loads(result.err if code else result.out)

    def text(self, command: str) -> str:
        code = invoke(command.split())
        result = self.output.readouterr()
        assert code == 0, (command, result)
        return result.out

    def export(self, command: str) -> list[dict[str, str]]:
        code = invoke(["export", *command.split()])
        result = self.output.readouterr()
        assert code == 0, (command, result)
        return list(csv.DictReader(io.StringIO(result.out)))

    def job(self, rate: int, account: str = "ACME", warranty: int = 0) -> str:
        if account not in self.sites:
            currency = os.environ["COGWRIGHT_CURRENCY"]
            self.run(f"customer create --code {account} --name {account} --currency {currency}")
            site = self.run(
                f"site create --customer {account} --code MAIN --name Plant --country EG"
            )
            self.sites[account] = site["id"]
            self.run(
                f"equipment model-register --manufacturer Pump --model-code M-{account} "
                "--service-interval 4000"
            )
        self.serial += 1
        self.run(
            f"equipment unit-register --model M-{account} --site {self.sites[account]} "
            f"--serial SN-{self.serial} --commissioned 2023-01-01 --warranty-months {warranty}"
        )
        self.run(f"catalogue rate-set --class standard --hourly {rate}")
        number = str(self.run(f"work-order open --unit SN-{self.serial} --fault noisy")["number"])
        self.run(
            f"work-order finding {number} --code bearing_wear --severity major --description rough"
        )
        self.run(f"work-order diagnose {number}")
        return number

    def bill(self, rate: int, account: str = "ACME", hours: int = 1) -> tuple[str, str]:
        order = self.job(rate, account)
        self.run(
            f"billing labour {order} --technician tech --class standard "
            f"--hours {hours} --on {self.instant.date()}"
        )
        self.run(f"billing quote {order}")
        self.run(f"billing accept {order}")
        for state in ("in_progress", "inspection", "released"):
            self.run(f"work-order move {order} --to {state}")
        return order, str(self.run(f"billing invoice {order}")["number"])

    def statement(self, suffix: str = "") -> Any:
        return self.run(f"customer statement ACME {suffix}")

    def close(self, span: str) -> dict[str, str]:
        rows = self.run(f"report close --by-{span}")
        return {row["month" if span == "month" else "period"]: row["invoiced"] for row in rows}
