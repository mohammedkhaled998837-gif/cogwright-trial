"""Error reporting: a crash reaches the operator, and the monitor when one is configured.

Two consumers, in this order. The local crash log is always written and always readable
(`report crashes`), so a shop that configures nothing still has a record of what failed.
The Sentry reporter is wired only when `COGWRIGHT_SENTRY_DSN` is set at run time, and
then the same crash goes to the monitor with the command and the actor attached.

Modelled refusals are not crashes: a rule that refused a change is an answer, and
reporting it as a failure would bury the real ones.
"""

from __future__ import annotations

from typing import Any, Protocol

import sentry_sdk

from cogwright.specs.errors import CogwrightError


class ErrorReporter(Protocol):
    """What the CLI needs from an error reporter, and nothing more."""

    def capture(self, error: BaseException, *, command: str, actor: str) -> None: ...

    def flush(self) -> None: ...


class SentryReporter:
    """A reporter backed by the Sentry SDK, already initialised."""

    def __init__(self, *, release: str, environment: str) -> None:
        self.release = release
        self.environment = environment

    def capture(self, error: BaseException, *, command: str, actor: str) -> None:
        sentry_sdk.capture_exception(
            error,
            tags={"command": command, "actor": actor or "unknown"},
            contexts={"cogwright": {"command": command, "actor": actor}},
        )

    def flush(self) -> None:
        sentry_sdk.flush()


def install_error_reporting(
    dsn: str,
    *,
    release: str,
    environment: str,
    transport: Any | None = None,
) -> ErrorReporter | None:
    """Wire the reporter when a DSN is configured, and nothing when it is not.

    `transport` exists so a test can prove an event actually leaves the process without
    sending one anywhere: the same code path, a transport that records instead of posts.
    """
    if not dsn.strip():
        return None
    sentry_sdk.init(
        dsn=dsn.strip(),
        release=release,
        environment=environment,
        traces_sample_rate=0.0,
        default_integrations=False,
        transport=transport,
    )
    return SentryReporter(release=release, environment=environment)


def is_crash(error: BaseException) -> bool:
    """Whether an error is a crash worth reporting rather than a modelled answer."""
    return not isinstance(error, CogwrightError)


__all__ = ["ErrorReporter", "SentryReporter", "install_error_reporting", "is_crash"]
