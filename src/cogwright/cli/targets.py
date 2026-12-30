"""Where a command may write: the check lives in the specs, and this keeps the old import.

Commands have imported `refuse_existing` from here since the first writing command, and the
rule it enforces has not changed. The function moved down a layer so the export bundle could
apply the same rule without the store reaching back up into the command line; the import path
here stays so a command does not have to care where the rule lives.
"""

from __future__ import annotations

from cogwright.specs.targets import refuse_existing

__all__ = ["refuse_existing"]
