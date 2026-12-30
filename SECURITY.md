# Security

## Reporting

Report a suspected vulnerability privately to the maintainer listed in `pyproject.toml`.
Do not open a public issue for a security problem.

## What Cogwright stores

Cogwright is a local, single-tenant tool. Its database holds customer names, site
addresses, equipment records, prices and invoices. It does not store payment card data,
and it does not call any network service.

## Controls

- The database file and any backup it writes are created with mode `0600`.
- Every mutation records a required, non-blank actor in an append-only audit trail.
- The actor is attribution, not authentication. Cogwright does not authenticate its
  operator; it records who the operator said they were. Deploy it where the operating
  system account is the boundary, or wrap it in an authenticating layer.
- Segregation of duties is enforced where the domain requires it: the technician who
  performs the final inspection cannot be the one who releases the unit.
- Secrets are read from the environment only and are never written to the database,
  the audit trail, or a log.
- SQL values are always bound parameters. Identifiers pass through a closed allowlist
  helper that raises a typed error for anything else.

## Supported versions

The latest minor release receives security fixes.

## Dependency audit scope

The dependency audit in CI covers the runtime set: the packages that are installed when
someone installs Cogwright. It is produced by `scripts/audit_runtime.py`, which exports the
lock file without the development group and audits that list with `pip-audit --strict`.

The development toolchain - the test runner, the linters, the type checker, the audit tool
itself and their transitive dependencies - is not audited, because it is not installed with
the package and never runs on a user's machine. An advisory there is recorded here rather
than silenced:

| Package | Advisory | Why it stays |
| --- | --- | --- |
| `filelock` | CVE-2026-144388 | Pulled in by the development toolchain (build backends and test tooling). No fixed release supports Python 3.10, and the package does not ship it: `uv export --no-dev` does not list it. |

If an advisory appears in the runtime set, the fix is a version bump, or a documented skip
with its reason written beside the line. `continue-on-error` is never used for the audit.
