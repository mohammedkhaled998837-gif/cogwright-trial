"""The collections ladder: how late an invoice has to be before it is chased.

A shop does not make one angry phone call. It sends a reminder, then a second
notice, then a final notice, then hands the debt to whoever collects it. The ladder
is written down as data so the board, the chase command and the audit entry all read
the same numbers instead of each carrying its own copy of them.
"""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.specs.errors import ValidationError


@dataclass(frozen=True)
class ChaseStep:
    """One rung of the ladder: the step number, its code, and the age it applies at."""

    step: int
    code: str
    after_days: int

    def __post_init__(self) -> None:
        if self.step < 1:
            raise ValidationError("a chase step is numbered from one", step=self.step)
        if not self.code.strip():
            raise ValidationError("a chase step needs a code")
        if self.after_days < 1:
            raise ValidationError(
                "a chase step starts at least a day past the due date",
                after_days=self.after_days,
            )


#: The ladder, in the order the notices go out.
LADDER: tuple[ChaseStep, ...] = (
    ChaseStep(step=1, code="reminder", after_days=7),
    ChaseStep(step=2, code="second_notice", after_days=21),
    ChaseStep(step=3, code="final_notice", after_days=45),
    ChaseStep(step=4, code="escalation", after_days=75),
)


def step_for(days_overdue: int) -> ChaseStep | None:
    """The hardest notice an invoice this late has earned, or None if it is not late.

    The hardest one, not the next one: an invoice that is already seventy days late
    gets the escalation, not a friendly reminder about a balance nobody has mentioned
    since March.
    """
    earned: ChaseStep | None = None
    for step in LADDER:
        if days_overdue >= step.after_days:
            earned = step
    return earned


def step_by_number(number: int) -> ChaseStep:
    """Look a rung up by its number, refusing a number the ladder does not have."""
    for step in LADDER:
        if step.step == number:
            return step
    raise ValidationError("no such collection step", step=number)
