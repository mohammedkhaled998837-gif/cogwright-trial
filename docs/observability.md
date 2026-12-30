# Observability

Three surfaces, and each one names who reads it. A probe nobody runs is worse than no
probe: it looks like coverage while telling you nothing.

## `cogwright serve` — the container probe

`cogwright serve --host 0.0.0.0 --port 8080` answers two paths:

| Path | Answers | Read by |
| --- | --- | --- |
| `/health`, `/healthz`, `/readyz` | `200` with the doctor's facts when the database is usable, `503` when it is not | the `HEALTHCHECK` in the `Dockerfile` and the `healthcheck:` in `docker-compose.yml` |
| `/metrics` | the Prometheus registry as text | the `prometheus` service in `docker-compose.yml` (`--profile observability`) |

The health answer is the same inspection `cogwright doctor` prints, so a green probe and
a healthy doctor cannot disagree. It returns `503` for a database that is missing,
locked or has a broken audit chain, because a container that cannot answer a question
should not be kept in the load balancer.

```bash
cogwright serve --port 8080 &
curl -fsS localhost:8080/health | jq .
curl -fsS localhost:8080/metrics | grep cogwright_
```

CI runs exactly that: `.github/workflows/ci.yml` starts the server, fails the build when
`/health` does not answer `"ok": true`, when `/metrics` lacks the command counter, or when
an unknown path is not a `404`.

## Metrics

Two series, both keyed by the command the operator ran:

| Series | Type | Labels |
| --- | --- | --- |
| `cogwright_commands_total` | counter | `command` (for example `report.jobs`), `status` (the exit status) |
| `cogwright_command_seconds` | histogram | `command` |

The label is the group and subcommand, never an argument: a serial number in a label is
an unbounded cardinality bug.

## Error tracking

An unexpected failure exits `2` with a JSON document on stderr carrying an
`internal_error` code and a `reference`, the traceback goes to the log under that
reference, and the crash is written to the `crashes` table where `report crashes` reads
it the next morning.

Set `COGWRIGHT_SENTRY_DSN` and the same crash also goes to Sentry with the command and
the actor attached. The DSN is read when the command runs, so an unset variable means no
reporting at all rather than a reporter that never fires; `sentry-sdk` is a normal
dependency, not an extra. Modelled refusals (a rule that said no) are never reported: they
are answers, and reporting them would bury the crashes.
an unexpected crash is reported with the command and the actor attached. A rule that
refused a change is **not** reported: that is an answer, not a crash.

With no DSN nothing is imported and nothing is sent. With a DSN and no SDK the CLI logs
one warning and carries on, because losing the crash report must never cost the shop its
data entry.

## When something is wrong at 3am

1. `curl -fsS localhost:8080/health | jq .` — is the database usable at all?
2. `cogwright doctor --json` — which check failed, and since when.
3. `cogwright work-order history <number>` — what changed on the job being argued about.
4. The crash report, if a DSN is configured: it carries the command and the actor.
