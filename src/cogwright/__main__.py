"""`python -m cogwright`, the module form of the console script.

The exit status is the interface, so the module has to hand it back the way the console
script does: a process that answers `0` for a command that failed is worse than no process
at all, because every script and CI job around it reads that number. `main` raises the
status itself, which is why this file does not wrap it.
"""

from __future__ import annotations

from cogwright.cli.main import main

if __name__ == "__main__":  # pragma: no cover - the module form, run as a process
    main()
