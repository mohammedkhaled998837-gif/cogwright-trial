"""The one rule every path that acts on a unit has to ask about first.

A scrapped machine is gone. It cannot be taken in for work, moved to another site, measured,
or metered: four paths were checking that four times, in four places, and one of them (the
meter) was not checking at all until it was fixed. The check lives here now, so a new path
that reads a unit asks the same question as the old ones.
"""

from __future__ import annotations

from cogwright.specs.enums import UnitStatus
from cogwright.specs.errors import RuleViolationError


def refuse_a_scrapped_unit(*, status: str, action: str, **context: object) -> None:
    """Refuse `action` on a scrapped unit, naming what was refused and which unit it was."""
    if status == UnitStatus.SCRAPPED.value:
        raise RuleViolationError(f"a scrapped unit cannot be {action}", **context)
