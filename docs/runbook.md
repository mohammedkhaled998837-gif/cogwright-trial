# Runbook

## First run

```bash
export COGWRIGHT_DB=/var/lib/cogwright/cogwright.db
export COGWRIGHT_ACTOR=your.name
cogwright doctor
```

A database written by a **newer** release is refused outright: `cogwright` exits `2` with
`storage_error` and the two versions in its context before it runs the first command. The
migration list only moves forward, so this build cannot see the columns the newer one added
and would drop what they held on the next write. Open the file with the release that wrote it,
or restore the backup taken before that upgrade.

`doctor` creates the database if it is missing, applies any pending migration and
reports the schema version, the audit chain and the record counts. It exits `1` when
something needs attention and `0` when the database is healthy.

## Daily

```bash
cogwright report wip          # what is on the floor, oldest first
cogwright report overdue      # invoices past their due date
cogwright report stock        # shelf value and what is below its reorder point
```

## The job flow

The flow below assumes the shop is set up: a customer, one of its sites, an equipment
model, one serialised unit at that site, a labour rate and at least one catalogue part.
Register those once, then the commands below work exactly as written.

```bash
cogwright work-order open --unit SN-1001 --fault "noisy bearing"
cogwright work-order finding WO-2026-00001 --code bearing_wear --severity major \
    --description "drive end bearing rough"
cogwright work-order diagnose WO-2026-00001
cogwright billing labour WO-2026-00001 --technician ahmed --class standard --hours 1.5 --on 2026-03-03
cogwright billing part WO-2026-00001 --sku BRG-6205 --quantity 2
cogwright billing quote WO-2026-00001
cogwright billing accept WO-2026-00001
cogwright work-order move WO-2026-00001 --to in_progress
cogwright work-order move WO-2026-00001 --to inspection
cogwright work-order move WO-2026-00001 --to released
cogwright billing invoice WO-2026-00001
cogwright billing pay INV-2026-00001 --amount 100.00
```

## Exit statuses

| Status | Meaning |
| --- | --- |
| 0 | the question was answered and the answer is positive |
| 1 | the question was answered, but the answer is negative: an empty listing, a rule that forbids the change, an unhealthy database |
| 2 | the input or the environment was unusable, so no answer exists |

Every failure also writes one JSON document to stderr with a stable `error` code, so a
script can branch on the code instead of parsing prose.

## Backup and restore

Stop writing, then copy the database file with SQLite's own backup rather than `cp`:

```bash
sqlite3 "$COGWRIGHT_DB" ".backup '/backup/cogwright-$(date +%F).db'"
```

Cogwright can do the same thing and verify the result:

```bash
cogwright backup create --to /backup/cogwright.db
cogwright backup verify /backup/cogwright.db
cogwright backup restore --from /backup/cogwright.db --force
```

`backup create` takes a consistent snapshot with SQLite's own copy API, writes it
`0600`, then reopens it and checks page integrity, the schema version and the audit
chain. `restore` verifies the source before replacing anything, and refuses to replace
an existing database without `--force`.

## One machine's file

```bash
cogwright equipment history SN-1001
```

Every job ever opened on that machine, newest first, with the hours it has run and the
kinds of condition reading on record. It is the answer to "what has this pump been
through", which is what a customer asks.

## What the shop is owed

```bash
cogwright report aging
```

Unpaid invoices bucketed by how far past their due date they are: current, 1-30, 31-60,
61-90 and 90+, with the number of invoices and the money in each bucket.

Beside the money owed, each bucket shows what the shop gave up on in that same band: how many
bills were written off and how much they came to. The two columns are never added together -
one is money still expected, the other is money the shop decided not to expect - but they are
read together, because a ninety-day column that looks collectable and a write-off column that
says otherwise is the whole story of a bad book.

## Exporting the book for an accountant

```bash
cogwright export invoices --to invoices.csv --force
cogwright export payments --to payments.csv --force
cogwright export book --to book.csv --force
```

A path that already has a file is refused unless `--force` is given, so a re-run of the monthly
export cannot quietly replace last month's sheet.

The invoices sheet carries what was charged, paid, credited, written off and still owed, so a
spreadsheet never shows a total without the reasons the balance differs from it. The other four
are the movements behind those figures, one row per event with its date and its actor.

## The money book in one screen

```bash
cogwright report book
cogwright report book --since 2026-01-01 --until 2026-04-01
cogwright report book --by-customer
```

What is owed now, what was written off and what came back, with the net given up, in one
summary or one line per account. The position
and the movements are printed apart on purpose: owed is where the book stands today, written
off and recovered are what happened over the window, and adding them into one number would be a
figure nobody can act on.

## Money that is not coming

```bash
cogwright billing write-off INV-2026-00001 --amount 5.00 --reason "goodwill on the carriage"
cogwright report write-offs
```

With `--amount` the shop gives up on part of the balance; without it, on all of it. Either way
the reason is required, because the reason is what the decision turns on when somebody asks
next year. The
report lists every bill the shop has written off, with the amount given up kept apart from what
is still owed on it.

A write-off is not a deletion: the invoice stays, the audit trail records who did it and why,
and the customer's statement shows it as its own movement. Every report that asks what a
customer owes reads the same balance, so the money leaves `report aging`, `report overdue` and
the collections board at the same moment.

Two reports answer the next question, how much and to whom:

```bash
cogwright report write-offs --by-customer --days 90
cogwright report write-offs --by-age
```

Both take `--since` and `--until` when the window is a quarter rather than a number of days
counted back from today. The first groups the decisions by account, counted from the day the
shop decided rather than the day the bill was issued. The second buckets the money by how late
the bill was when it was given up, on the same buckets `report aging` uses, so the ninety-day
column of the ageing board and the ninety-day write-off figure can be read side by side.

A bill that carries a write-off cannot be voided and cannot be credited further: the decision
closed it, and reversing a decision is a different act from correcting a mistake.

One report puts the two sides together, per account and over one window:

```bash
cogwright report write-offs --net --days 90
```

A quarter is two dates, and the end is exclusive, so two quarters that meet at midnight share
no movement:

```bash
cogwright report write-offs --net --since 2026-01-01 --until 2026-04-01
cogwright report recoveries --since 2026-01-01 --until 2026-04-01
```

It prints what each account was let off, what it paid back, and the difference. The two figures
are never merged into one: a net figure on its own hides whether the money came back or never
moved, and those are different facts about a customer.

A report answers whether chasing was worth it:

```bash
cogwright report recoveries --days 90
```

Money that arrived after a write-off is recorded twice: as the payment it was, and as a
recovery against the decision. The report groups the recoveries by account over the window, so
the figure sits beside `report write-offs --by-customer` for the same period and the shop can
see what share of what it gave up on came back.

If the customer pays after all, book the payment as usual:

```bash
cogwright billing pay INV-2026-00001 --amount 5.00
```

The money that arrives beyond the balance is a recovery: it comes off the write-off, so the
invoice never carries a paid total larger than what was left to pay.

## Who did what to a job

`cogwright work-order history <number>` prints every mutation on the job, newest first,
read from the hash-chained audit trail: when it happened, who did it, what the action was
and the facts recorded with it. The same trail `cogwright doctor` verifies.

## Did the job make anything

```bash
cogwright report jobs --days 90
cogwright report jobs --days 90 --json
```

Labour charged plus parts charged, less what the parts cost, for every job opened in the
window. A job with nothing booked against it shows zeros rather than disappearing, because
a job that has earned nothing is worth seeing.

## Money waiting on a customer

```bash
cogwright report quotes
cogwright report quotes --days 7
```

Every quotation still waiting on a decision, soonest expiry first, with the value at
stake. `--days` narrows it to the ones that lapse inside the window; without it the
whole open book is listed, because a quotation created today with thirty days of
validity is still money waiting.

## Calibration about to lapse

```bash
cogwright tool due --within-days 30
```

Instruments whose calibration lapses inside the window, soonest first. An instrument
that has already lapsed is not on the list: it belongs to the job gate that refuses it,
not to the list that stops it happening.

## A unit that is running rough

```bash
cogwright condition record SN-1001 --kind vibration_velocity --value 6.2 --on 2026-03-03
cogwright condition history SN-1001 --kind vibration_velocity
cogwright condition trend SN-1001 --kind vibration_velocity
cogwright condition status --json
cogwright condition stale --days 30
cogwright report condition --days 30
```

`record` prints the level the reading was judged at, `trend` puts one kind of reading
in order and prints the change from the first to the last so a drift is visible before
it crosses a limit. `status` lists only the units whose
latest readings reach alert or alarm, worst first, and `stale` lists the units whose
newest reading is older than the window you give it, so a machine nobody has measured
recently does not pass for a healthy one; it exits 1 with `no_result` when
nothing is flagged, so a nightly check can branch on the exit status. A reading taken
with an instrument outside its calibration window is refused rather than stored, and so
is one dated before the instrument's last calibration. A reading may name the job it was
taken under with `--work-order`, and `cogwright work-order readings <number>` lists the
readings taken under one job.

## When something looks wrong

1. `cogwright doctor --json` — schema version, pending migrations, audit chain, counts.
2. If the audit chain reports a break, treat the database as compromised: take a copy
   before touching anything and compare the reported entry id against the trail.
3. If a rule refuses an operation, the JSON error carries the facts that caused the
   refusal in its `context` object.
