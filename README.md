# Cogwright

Cogwright is a command-line control system for a rotating-equipment service centre: the
shops that take in pumps, motors, gearboxes, fans and compressors, overhaul them, and
return them with a documented history.

It keeps one record per serialised machine from intake to invoice: the condition it
arrived in, the repair that was quoted, the labour and parts that were actually spent,
the measuring tools that were in calibration, the warranty that applies, and the
running-hour history that decides when the next service is due.

## What it is for

A service centre runs on documents that have to agree with each other. The intake report
lists the defects, the quotation prices them, the work order records the hours, the
invoice charges for what was done, and the warranty decides who pays. When those five
disagree, the shop either loses money or loses the customer. Cogwright keeps them in one
place, enforces the rules that connect them, and refuses to write a record that
contradicts another one.

Three rules shape the design:

- **Nothing is silently corrected.** Bad input fails with a stable error code and a
  documented exit status. A partial answer is reported as partial, never as success.
- **Money is exact.** Amounts are integer minor units; fractions of a minor unit are
  refused rather than rounded.
- **Every mutation is attributable.** Each write records the actor, the time, and what
  changed, in an append-only audit trail.

## Domain in one screen

| Concept | What it holds |
| --- | --- |
| Customer | Billing account, payment terms, tax status |
| Site | Where a machine is installed; belongs to one customer |
| Equipment model | Manufacturer, model code, nameplate ratings, service interval |
| Equipment unit | One serialised machine at one site, with running hours and warranty start |
| Work order | The repair job: intake, diagnosis, quotation, approval, work, release, invoice |
| Quotation | Priced revision of the proposed work, accepted or declined by the customer |
| Invoice | What the customer is charged, built from approved work and actuals |
| Part | Stocked catalogue item with cost, price and supersession chain |
| Measuring tool | Instrument used for inspection, valid only inside its calibration window |

## Install

Requires Python 3.10 or newer.

```bash
python -m pip install .
cogwright --help
```

For a development checkout:

```bash
uv sync --extra dev
uv run pytest
```

## A job from start to finish

```bash
# Who the machine belongs to, and where it is installed.
cogwright customer create --code ACME --name "Acme Water" --currency USD
cogwright site create --customer ACME --code MAIN --name "Main plant" --country EG

# The machine itself, and the job it came in for.
cogwright equipment model-register --manufacturer Grundfos --model-code NK-65 --service-interval 4000
cogwright equipment unit-register --model NK-65 --site <site-id> --serial SN-1 --commissioned 2023-01-01
cogwright work-order open --unit SN-1 --fault "seal leaking"

# What the technician found, measured and priced.
cogwright work-order finding WO-2026-00001 --code bearing_wear --severity major --description "rough"
cogwright work-order diagnose WO-2026-00001
cogwright condition record SN-1 --kind vibration_velocity --value 6.2 --on 2026-03-03
cogwright catalogue rate-set --class standard --currency USD --hourly 450.00
cogwright billing labour WO-2026-00001 --technician ahmed --class standard --hours 2.0 --on 2026-03-03
cogwright billing quote WO-2026-00001
```

Every step above refuses to run out of order: a job cannot be quoted before it is
diagnosed, and work cannot be booked before a diagnosis exists. The refusals carry the
state the job is actually in, so the operator knows what to do next rather than what went
wrong.

## Correcting a bill

For an unpaid bill, void it first. If only the invoice note was wrong, reissue the
same accepted quote with `billing invoice`. To change the work, give a reason for
returning the job to the shop. Copy the labour line ID from `billing lines` into
the next command in place of `<line-id>`.

```bash
cogwright billing void INV-2026-00002
cogwright work-order move WO-2026-00002 --to in_progress --reason "hours entered twice"
cogwright billing lines WO-2026-00002
cogwright billing unbook WO-2026-00002 <line-id> --reason "four hours should be three"
cogwright billing labour WO-2026-00002 --technician ahmed --class standard --hours 3 --on 2026-11-10
cogwright billing quote WO-2026-00002
cogwright billing accept WO-2026-00002
cogwright work-order move WO-2026-00002 --to inspection
cogwright work-order move WO-2026-00002 --to released
cogwright billing invoice WO-2026-00002
```

For parts, use `billing unfit WO-2026-00002 <line-id> --reason "wrong quantity"`
to put stock back. Use `billing part WO-2026-00002 --sku BRG --quantity 1 --on 2026-11-10`
to put a corrected line on the job. Omitting the part date uses today's price.
The original work day selects the rate or part price. The correction posts today.
The new quote keeps the original tax rate and discount unless you specify a different
discount. Accept the latest revision before billing.

For an extra charge on a paid or part-paid bill, choose **one** way to express it.
Use `--hours` with the class and original work day for missed hours, `--amount` for
an additional tax-inclusive amount, or `--total` for the corrected tax-inclusive
job total. The last option subtracts all live bills less their credits. Payments
and refunds move cash and do not change that calculation.

```bash
cogwright billing supplement INV-2026-00003 --hours 1 --class overtime --on 2026-11-12 --reason "missed hour"
```

To reduce a settled bill, refund the excess and credit it against the same bill.
If part of the bill remains unpaid, refund only the excess over the outstanding
balance, then credit the full reduction.

```bash
cogwright billing refund INV-2026-00001 --amount 55.00 --reason "one hour overcharged"
cogwright billing credit INV-2026-00001 --amount 55.00 --reason "one hour overcharged"
```

## Exit statuses

The status is part of the interface, and every failure is also a JSON document on stderr:

| Status | Meaning |
| --- | --- |
| `0` | The question was answered and the answer is positive |
| `1` | The question was answered and the answer is negative: an empty listing, or a rule that refused the change |
| `2` | The input or the environment was unusable, so no answer exists |

That is what makes `cogwright report overdue --json | jq` safe in a nightly script: a
non-zero status always comes with a machine-readable reason.

## When the money does not come

An invoice that nobody is going to pay is a decision, not a balance. Writing it off records
the decision with its reason, and the amount stops being counted as owed:

```bash
cogwright billing write-off INV-2026-00042 --reason "customer closed, unrecoverable"
cogwright billing write-off INV-2026-00043 --amount 40.00 --reason "goodwill on the carriage"
cogwright report write-offs
```

The first writes the whole balance off, the second only part of it, and the report answers what
was given up and what is still owed on the same bill. Every report that asks what a customer
owes reads the same balance, so the written-off money leaves `report aging`, `report overdue`
and the collections board at the same moment, without a second rule anywhere.

## Observability

`cogwright serve` answers `/health` for a container probe and `/metrics` for a Prometheus
scrape, and `cogwright doctor` answers the same health question from a terminal. An
unexpected crash exits `2` with a reference the operator can quote, is written to the local crash log (`report crashes`), and is sent to Sentry when `COGWRIGHT_SENTRY_DSN` is set;
a rule that refused a change is an answer, not a crash, and is never reported.
`docs/observability.md` names the consumer of each surface.

## Configuration

Settings come from the environment, never from a file inside the repository. See
`.env.example` for the full list: database path, log level, currency, and the actor name
recorded on audited writes.

## Commands

| Group | What it does |
| --- | --- |
| `customer` | Create, list, show, update and delete customer accounts, cap what an account may owe at once, and print a statement of everything that moved money |
| `site` | Register the places a customer's machines are installed |
| `equipment` | Register models and serialised units, record meter readings, move status, read a machine's history |
| `work-order` | Open a job, record intake findings, diagnose it, move it along its state graph, hold, resume, and read its recorded history |
| `catalogue` | Parts, stock movements, physical stock counts with their variance, supersession, parts priced under cost and the labour rate card |
| `purchase` | Suppliers, the parts ordered from them at the catalogue's cost, and the delivery that puts them on the shelf |
| `billing` | Book labour and parts, quote the work, accept or decline, invoice, take payment, book a receipt across the oldest invoices, credit an invoice with a reason, refund money back, take a part back off a job, and take wrongly booked hours off one |
| `collections` | The receivables board: which invoice is late, how late, and which notice it has earned, plus the record of the notices already sent |
| `condition` | Record vibration, temperature and runout readings, follow a trend, and see which units they flag or have gone quiet |
| `tool` | Register measuring instruments, record calibration, list the ones about to lapse and the instruments used on a job |
| `report` | Work in progress, turnaround, margin per job and per part, tax invoiced against tax credited back, unexpected failures recorded by the command line, stock, the differences physical counts found, warranty exposure, revenue, overdue invoices and their ageing, open quotations, the maintenance due list and condition exposure by customer |
| `export` | Write customers, sites, units, work orders, quotations, invoices, instruments or condition readings to CSV |
| `import` | Load customer, site, unit, work-order, parts price-list or condition-reading rows from CSV, all rows or none |
| `backup` | Write, verify and restore a verified copy of the database |
| `doctor` | Schema version, pending migrations, audit-chain verification and record counts |
| `serve` | Serve `/health` and `/metrics` for a container probe or a Prometheus scrape |

Run `cogwright <group> --help` for the flags, and `docs/commands.md` for the full
reference, which is generated from the command tree. See `docs/runbook.md` for the flow of
a job from intake to payment. The runbook and the walkthrough above are executed as tests,
so a documented command that stops working fails the build.

## Status

What works today, stated so the documentation never claims more than the code does:

- every command group in the table above, end to end, against a real database
- migrations 1 to 23, append-only, applied one transaction at a time
- a hash-chained audit trail on every mutation, verified by `cogwright doctor`
- a health and metrics surface (`cogwright serve`) that the container probe and the
  Prometheus scrape in `docker-compose.yml` read, and CI fails the build if either breaks
- CSV export for workshop records and reports, and an all-or-nothing import for customers, sites,
  units, jobs, the parts price list and condition readings
- verified backup, verify and restore, and a maintenance-due report
- automated tests, a 97% coverage floor, strict typing and a lint gate in CI

Importing quotations and invoices is still being built.

## Development

```bash
uv sync --extra dev
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest --cov --cov-fail-under=97
```

CI includes Linux, macOS and Windows jobs for Python 3.10, 3.11 and 3.12. The coverage
floor only ratchets up. Migration history is append-only. A fix to a shipped migration
goes in a new migration.

`docs/architecture.md` explains the layering and the rules the database enforces as
constraints, `docs/runbook.md` is the operator's path through a job, and
`docs/observability.md` says who reads each monitoring surface.

## Security

The database file is written `0600`, every statement is a literal with bound parameters,
and CI runs a static security scan (ruff's `S` rules) and a dependency audit on every push; either failing
fails the build. `SECURITY.md` says how to report a problem privately, and
`docs/observability.md` says what the running surface exposes and who reads it.

## Support

Cogwright is developed in the open on the repository's issue tracker. A bug report that
includes the command, the exit status and the JSON document from stderr can be reproduced
without asking for the database.

## Contributing

See `CONTRIBUTING.md`: one change per commit, a test that fails before the fix, the four
gates green, and the commit author matching the repository's configured identity.

## Licence

MIT. See `LICENSE`.
