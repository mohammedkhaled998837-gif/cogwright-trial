# Architecture

Cogwright is a Python command-line application over a single SQLite database. It has
no server, no network call and no background process. That shape is deliberate: a
service centre of five to fifty people needs one file it can back up, hand to its
accountant, and run on a laptop in the workshop.

## Layers

The dependency arrow points one way. A layer may use the layer above it in this list,
never the other way round.

| Layer | Package | Owns |
| --- | --- | --- |
| Declarations | `cogwright.specs` | Value types (money, hours, identifiers, calendar), the closed vocabularies, the error taxonomy, the record types |
| Persistence | `cogwright.store` | The connection, the schema, migrations, repositories, the audit trail, reporting queries |
| Rules | `cogwright.domain` | State machines, pricing, warranty, billing, catalogue and reporting rules |
| Shell | `cogwright.cli` | Argument parsing, one call into a service, formatting |

Rules that keep the layers honest:

- A renderer formats; it never derives. Every number on screen came from the domain.
- A repository runs SQL; it never decides whether a write is allowed.
- A service owns one transaction, applies the rules, writes through repositories and
  records the audit entry. It never prints and never parses.
- Configuration is injected from the CLI. Nothing below `cogwright.cli` reads the
  environment.

## Data model

```
suppliers ──< purchase_orders ──< purchase_order_lines >── parts

customers ──< sites ──< equipment_units >── equipment_models
                 │
                 └──< work_orders ──< intake_findings
                            │
                            ├──< work_order_labour   (hours at a captured rate)
                            ├──< work_order_parts >── parts
                            ├──< quotations          (priced revisions)
                            ├──< invoices            (billed from an accepted quotation)
                            │        ├──< invoice_payments (one row per payment received)
                            │        ├──< credit_notes     (one row per credit note, with its reason)
                            │        ├──< invoice_refunds  (one row per refund paid back)
                            │        └──< invoice_chases   (one row per collections notice)
                            │
customers.credit_limit_minor ───┘   the most the account may owe across its open invoices

equipment_units ──< condition_readings   (a measured value, the instrument that took it,
                                          and the job it was taken under)
```

`invoice_balances` is a view, not a table: it holds `total - paid - credited` once, so
the credit limit, the collections board and every report subtract the same three numbers.

Two invariants live in the schema as well as in the rules, because a constraint that
only exists in Python is a constraint that a script can break:

- every money column is an integer count of minor units, never a float;
- a quotation's arithmetic is checked by `CHECK` clauses, so a total that does not
  add up cannot be stored even by hand.

## Condition monitoring

A unit's warranty is computed in one place, on the record itself
(`EquipmentUnit.in_warranty_on`), so the work-order rule and the condition report can
never disagree about whether a machine is still covered.

A reading is a measurement taken at a moment, stored as an integer count of
thousandths so that 4.8 mm/s and 4.80 mm/s are the same number and no float rounding
creeps into a judgement. Each kind of measurement carries the thresholds its judgement
uses, published in one table in `domain/condition.py`:

| Kind | Unit | Alert | Alarm |
| --- | --- | --- | --- |
| vibration velocity | mm/s | 4.5 | 7.1 |
| bearing temperature | °C | 80 | 95 |
| shaft runout | µm | 50 | 100 |
| winding resistance | mΩ | — | — |

A reading of a kind with no thresholds is recorded and left unjudged, because a number
that looks alarming without a published limit is worse than no number at all. A unit's
condition is the worst level among the latest reading of each kind, so a bearing that
cooled down does not hide a vibration that got worse. When a reading names the
instrument that took it, the instrument must be inside its calibration window at the
moment of the reading; the reading is refused otherwise, and the refusal carries the
calibration expiry in its context. A reading may name the job it was taken under, and
that job must be for the same unit: evidence filed against the wrong machine is worse
than no evidence.

## Transactions

One transaction boundary per operation, opened with `BEGIN IMMEDIATE` so a
check-then-write rule cannot be beaten by a second process between the check and the
write. A nested call joins the outer transaction rather than opening a second one,
which is what lets a service call two repositories and commit once.

A refused operation rolls back completely. That is why an expired quotation is not
marked expired by a refused acceptance: the refusal leaves nothing behind, and the
next revision retires it.

## Audit trail

Every mutation appends a row holding the time, the actor, the action, the entity and a
JSON payload of what changed. Each row also stores the SHA-256 of its own canonical
content chained to the hash of the row before it, so an edit, a deletion or a
reordering leaves a break that `cogwright doctor` reports with the id of the first
entry that no longer matches.

The actor is attribution, not authentication. See `SECURITY.md`.

## Money

Amounts are `Money`, an integer count of minor units plus an ISO 4217 code. Two
operations need a rounding decision and both state it: `scaled` rounds half up at the
minor unit, and `allocate` splits a total by largest remainder so no minor unit is lost
or invented. Adding two currencies is an error, not a conversion: Cogwright holds no
exchange rates and will not invent one.

## Reporting

Reports are set-based SQL that returns aggregates, shaped into typed rows by
`domain.reports`. Nothing loads a table into Python to add it up, which is what keeps
a report usable on a database with years of history.

One honest limitation: labour is reported at what it was charged, because Cogwright
does not hold a technician cost rate. Parts margin is a true margin; labour is revenue.
