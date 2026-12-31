# Changelog

All notable changes to Cogwright are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.174.0] - 2026-12-31

### Added

- `billing supplement` issues an extra charge on a paid or part-paid job as a bill of its own, linked
  to the first one. It takes the amount, the corrected total, or extra hours at the rate of the day
  they were worked.
- `billing part --on` books a part at the price and cost of the day it was fitted when a voided bill
  is being corrected.
- `billing lines` shows the line ids that `billing unbook` and `billing unfit` ask for.

### Changed

- After a void the job can go back to work with `work-order move --to in_progress --reason`. Hours
  and parts are corrected at the prices of their own day, and the corrected bill stands on the day it
  is issued.
- The newest accepted quotation is the one that is billed. The one before it is marked replaced.
- A billed job no longer counts as open work in any report or export.
- The job margin includes discounts, warranty cover, supplements and credit notes, each on its own
  day.
- `report close` shows bills issued, bills voided and credit notes on separate lines.
- A refusal on the way to a corrected bill names the next command.

### Fixed

- Labour dated after today is refused.
- The age of open work is counted in the shop's own days in every report and export.
- The runbook test no longer leaves CSV files in the project folder.

## [0.173.0] - 2026-12-31

### Added

- `billing close-month 2026-03` closes a month to new postings. Later corrections stand on the day
  they are made.
- `billing pay` and `billing receipt` take `--on`, the day the money arrived, and `--reference`,
  which refuses the same receipt a second time.

### Changed

- A void, a credit note, a refund, a write-off and a recovery count on their own day in every report,
  statement and export, so a month that has ended keeps its figures. Migration 23 takes the missing
  days from the audit trail and names the records that have none.
- Tax on a credit or a void comes off in the month of the correction.
- A bill issued again for the same quotation keeps its first due date.
- Parts returned and hours removed keep the quantity, rate and cost they were booked at.
- Money dated after today is refused.

### Fixed

- Days and months follow the shop's time zone, also when the clocks change.
- Movements recorded at the same instant are listed in a fixed order: a payment stands before the
  refund that gives it back.
- The period close by site keeps two accounts apart when their sites share a code.
- Currencies without decimals, and those with three, are accepted and printed correctly.
- The runtime works on Windows: the time zone list is installed with the program.

## [0.172.0] - 2026-12-30

- `export site-work` writes the jobs and the money on each site, with how many are still open, so
  an address can be judged on its own.

- `export technician-months` writes the hours each technician booked in each month with what they were
  worth, so one person's month can be read on its own.

- `export condition-readings` and `export stock-counts` take `--since/--until` on the day the
  reading was taken or the shelf was counted.

- `report accounts --by-year` adds the monthly account growth up into calendar years, so a
  year that opened accounts and billed none reads at a glance.

## [0.171.0] - 2026-12-30

- `export quote-states` writes the quotations grouped by their state, so what was accepted and what
  was declined can be added up in a spreadsheet.

- `export write-off-reasons` writes the money given up grouped by the reason recorded against it, so the
  reason that keeps costing the shop is a row.

- `export refund-months` writes the refunds paid back each month with what they came to, so a month
  that gave money back is a row.

- `export credit-months` writes the credit notes raised each month with what they came to, so the
  goodwill in a month is a row.

- `export aging-sites` writes the debt at each address spread over the ageing buckets, so the site
  to call about is a row.

## [0.170.0] - 2026-12-30

- `export tool-usage` writes every instrument with how many readings were taken on it and when it
  was last used, so an idle instrument is a row.

- `export labour-days` writes the hours booked each day with what they were worth, so a busy week
  can be read day by day.

- `export invoice-months` writes the bills raised each month with the tax on them and what has been
  paid, so a month can be read on its own.

- `export quote-months` writes the quotations issued each month with their labour, parts and total,
  so what was quoted can be read against what was billed.

- `export all --to DIR` writes every entity into its own CSV under one directory, names the
  entities that had nothing in them, and refuses to replace a file already there without
  `--force`.

## [0.169.0] - 2026-12-30

- `export rework-sites` writes the releases per site and how many of those machines came
  back inside thirty days, so a site whose machines keep returning is a row.

- `export condition-kinds` writes each kind of measurement with how many readings were taken, on how
  many machines, and how far the worst one ran.

- `export repeat-fault-units` writes each machine with how many faults it has carried and how many of them
  came back inside ninety days, so the machine worth replacing is a row.

- `export site-money` writes the bills raised at each address with what has been paid and what is
  still owed, so a site can be read on its own in a spreadsheet.

- `export parts-usage` writes every part the jobs fitted with the quantity, what it cost and what
  it was charged out at, so the parts that carry the work are rows.

- `export condition-months` writes the condition readings month by month with the average, lowest and
  highest of each kind, so a trend can be charted from the file.

- `export service-due-units` writes every machine in service with the hours left before its next service,
  flagged when it is inside the last two hundred and fifty hours.

- `export repeat-fault-codes` writes each fault code with how often it came back on the same machine
  inside ninety days, so the code that keeps returning is a row in the file.

- `export labour-months` writes the hours booked and their value month by month, so the wage bill
  and the hours sold can be read side by side in a spreadsheet.

- `export rework-technicians` writes the releases per technician and how many of those machines came back
  inside thirty days, so a repair that did not hold is a row in the accountant's file.

## [0.168.0] - 2026-12-30

- `export quotes-open` writes the quotations still waiting on a decision to CSV, soonest expiry first.

- `export reorder-list` writes the parts at or below their reorder point to CSV, biggest shortfall
  first, with what the gap is worth at cost.

## [0.167.0] - 2026-12-30

- `export condition-models` writes how many units of each model the shop watches to CSV.

- `report condition --by-model` counts the condition exposure per machine model, so a model that keeps
  tripping reads across every site it stands on.

- `export labour-technicians` writes the hours and value per technician to CSV.

- `report warranty --by-year` adds what the shop absorbed under warranty up into calendar years, from
  the months behind it.

## [0.166.0] - 2026-12-30

- `export tax-sites` writes the tax charged at each address to CSV.

- `report tax --by-site` puts the tax charged and given back against the address, which is the shape a
  filing per jurisdiction wants.

- `export close-years` writes the bills and what they came to, year by year, to CSV.

- `report jobs --by-quarter` and `--by-year` add the work taken in and its margin up into calendar
  quarters and years, from the months behind them.

- `report parts --by-year` adds the parts fitted up into calendar years, from the months behind them.

## [0.165.0] - 2026-12-30

- `report close --by-year` adds one period's bills, cash, refunds, write-offs and recoveries up into a
  calendar year, from the months behind it.

- `report repeat-faults --by-model` ranks the machine models whose faults keep coming back, which is the
  view that decides what the shop buys next.

- `report turnaround --by-year` adds the wait from opening to release up into calendar years, weighted
  by the jobs in each year.

- `report collection --by-quarter` and `--by-year` add the wait to be paid up from the months behind
  them, with the average weighted by the bills each month holds and the worst day kept at the worst.

## [0.164.0] - 2026-12-30

- `export warranty-models` writes the covered work per machine model to CSV, beside the report it comes
  from.

## [0.163.0] - 2026-12-30

- `export maintenance-models` writes the units coming due per model to CSV, over the same 250-hour
  horizon the report defaults to.

- `report book --by-year` adds the money book up into calendar years, from the months behind it.

- `report warranty --by-model` puts the covered work against the machine model, which is the view that
  can start a conversation with the maker.

- `export wip-sites` writes the open jobs per site to CSV, beside the report it comes from.

- `report stock-counts --by-quarter` and `--by-year` add the counts and the differences they found up
  from the months behind them.

## [0.162.0] - 2026-12-30

- `report intake --by-year` adds the jobs taken in up into calendar years, from the months behind them.

- `export labour-rate-classes` writes the hours and value per rate class to CSV, beside the report it
  comes from.

- `report recoveries --by-year` adds the money that came back up into calendar years, from the months
  behind it.

## [0.161.0] - 2026-12-30

- `report write-offs --by-year` adds the money the shop gave up on up into calendar years, from the
  months behind it.

- `report cash --by-year` adds the money that moved up into calendar years, from the months behind it.

- `report rework --by-site` reads the same return rate against the address the machines stand at, so a
  site whose plant keeps coming back reads as a site problem.

- `report labour --by-rate-class` splits the booked hours by the rate they were charged at, so the mix
  of work the shop sells reads as a number.

## [0.160.0] - 2026-12-30

- `report refunds --by-year` adds the money given back up into calendar years, from the months behind
  it.

- `report tax --by-year` adds the tax up into calendar years from the months behind them, which is the
  shape a year-end filing wants.

## [0.159.0] - 2026-12-30

- `equipment warranty-ending --by-site` groups the machines coming out of cover per address, soonest
  first, with the serials behind each count.

- `report unbilled --by-technician` says whose hours are sitting unbilled, with the jobs they worked
  and the labour nobody has billed yet.

- `report maintenance --by-model` adds the units coming due up per model, with the soonest hours left,
  which is what a parts order is planned from.

- `export wip-technicians` writes the open jobs per technician to CSV, with the hours booked against
  them. The age of the oldest job is left out on purpose: an export has no clock, and the shop's day
  is the only day that report counts in.

- `report wip --by-technician` adds the open jobs up per person, with the hours each has booked
  against them and the age of the oldest, so a full plate reads as a number.

## [0.158.0] - 2026-12-30

- `export collection-months` writes the new month-by-month wait to be paid to CSV, with the columns
  declared once beside the query.

- `report collection --by-month` reads how long the shop waited to be paid, month by month, so a year
  that is getting slower shows as a run of months instead of one average.

## [0.157.0] - 2026-12-30

- `report credits --by-quarter` and `--by-year` add the money given back up from the months behind
  them, so a quarter that is getting worse reads on one line.
- `report quotes --by-quarter` and `--by-year` show the win rate over a longer stretch, recomputed from
  that stretch's own counts rather than averaged from the months.
- `tool due --by-kind` counts the instruments falling due per kind, with the soonest lapse and the
  serials behind the count, so a shortage of one gauge reads as a purchase rather than a phone call.

## [0.156.0] - 2026-12-30

- `report labour --by-year` and `report chases --by-year` put a whole year on one line, added up from
  the months behind them, so the year, the quarter and the month cannot disagree.

## [0.155.0] - 2026-12-30

- `report labour --by-technician-month` puts each name against each month it worked, so a quiet run
  shows as a run of empty months instead of hiding inside a shop total.
- `report overdue --by-step` puts the late money on the rungs of the notice ladder, hardest first,
  so the owner can see whether the book is a round of polite reminders or a pile of final notices.
- `tool history TW-001` prints every calibration recorded for one instrument, newest first, with the
  day each one lapses and who signed for it. The instrument only holds its latest date; the log is
  where the sequence survives.

## [0.154.0] - 2026-12-30

- The list of quotations about to lapse ends its window at the end of the last shop day, the same rule
  the acceptance path uses, so an offer good until today is still open this evening.
- `equipment register` lists the instruments on the books with their site, status and running hours,
  paged, and `equipment register --due-service` narrows it to the ones whose service is due.
- `forecast --by-site` breaks the coming weeks down by site, so the shop can see which one carries the
  work.

## [0.153.0] - 2026-12-30

- A quotation is good for its whole last day. The check compared instants, so an offer raised at five
  in the morning was refused at five that morning thirty days later, while the shop was still
  honouring it.
- `report credits --by-month` shows the quarter getting worse, grouped in the shop's calendar.
- `customer reminder --letter` prints the reminder as a letter to send, with the total at the end.
- `equipment service-soon --hours 200` lists the units whose next service falls inside a window of
  running hours, the most overdue first.

## [0.152.0] - 2026-12-30

- The forecast, reminder and credit-note shapes moved into their own modules, and the labour rate card
  into its own store module, so the files that grew with this month's features are back under the size
  the score watches. Every old name is re-exported, so no caller changed.

## [0.151.0] - 2026-12-30

- How late a bill is, is counted in the shop's calendar days rather than in periods of twenty-four
  hours, so the ageing buckets and the notice ladder turn at the shop's midnight.
- An instrument whose calibration lapses today stays on the due list all day; it used to drop off at
  the hour it lapsed, the one day somebody could still book the calibration.
- The last day of a warranty covers work done that day, not only up to the hour the term ran out.
- `equipment warranty-ending --days 90` lists the units whose warranty runs out inside the window,
  soonest first, with the site and the day it ends.

## [0.150.0] - 2026-12-30

- The overdue reads cut at the shop's midnight, so a bill due at nine at night is no longer chased at
  ten the same evening; the reminder, the overdue book and the command all follow the same rule now.
- `report credits --by-reason` and `--by-customer` add the credit notes up two ways: what the shop
  keeps giving money back for, and who it keeps giving it back to.

## [0.149.0] - 2026-12-30

- `export --to` and `customer statement --to` refuse a path that already has a file unless `--force`
  is given. Both wrote straight over whatever was there, so a re-run of a monthly export could
  replace the sheet it was meant to update, with no exit code to say so.
- The daily and weekly cash reports group by the shop's calendar day and week, so a payment taken
  after midnight in Cairo is counted on the day the shop took it rather than the UTC day before.
- The forecast read by account counts money that is still to come, not money that is already late.

## [0.148.0] - 2026-12-30

- Every timestamp is stored in UTC, and the reports read the day off it in the shop's own calendar.
  `COGWRIGHT_TZ` (or `--timezone`) says which: a payment taken at ten at night in Cairo used to
  belong to tomorrow, and the reports that cut on the UTC day counted it in the wrong month.
- The reminder asked the UTC day whether a bill was late, so a bill that fell due in the evening was
  chased a day early or a day late depending on which side of the shop's midnight the report ran.
- The forecast grouped a bill into the week that had just ended when it fell due on a Sunday night,
  and opened its window at the UTC midnight rather than the shop's.
- `billing invoices --overdue` and the customer statement both cut their days on the UTC calendar.
- `report credits` lists the credit notes the shop has issued, newest first, with the reason given.

## [0.147.0] - 2026-12-30

- A bill's terms can be re-made while it is open: `billing terms INV --days 45` moves the due date
  from the issue date, a void or settled bill refuses, and the change goes in the audit trail.
- The write-offs can be read by the reason the shop gave them up for: `report write-offs --by-reason`,
  biggest first, so the reason that keeps coming back is the first line.
- `catalogue raise-prices --percent 10 [--class bearing]` raises every active part price in one
  transaction; the cost is left alone and a run that finds nothing to raise refuses.
- The invoice write never carried the due date, so a terms change reported a new date and stored the
  old one. A terms move now has its own write, and the test reads the date back out of the database.

## [0.146.0] - 2026-12-30

- `report forecast` says what money is due to arrive over the next few weeks, counted in the week
  each bill falls due, and `--by-customer` reads the same money by the account that owes it.
- `customer reminder` prints the bills one account has let go past its due date, with the total;
  a bill still inside its terms never appears in it.
- A draft bill is no longer forecast as money to come. The forecast read every invoice that was not
  void, so a bill nobody had been given counted as incoming.

## [0.145.0] - 2026-12-30

- The store queries are nine modules where they were four. The tax statements, the per-account cash
  reads, the write-off and recovery statements, the stock position and the job margin each read a
  different question off the same tables, and each now has its own file and its own test.
- The domain reports are six modules where they were three: ageing, tax, labour, the shelf, the book
  and the period each answer one question, and the report object composes them.
- The export columns, the quotation repository and the two return-window quality reports have their
  own modules, so a CSV header and the statement behind it can be read side by side.

## [0.144.0] - 2026-12-29

- A credit note for nothing is refused by the preview as well as by the write. The positive
  amount rule sat on the write only, so the preview promised a credit note that changed
  nothing; it lives with the other credit rules now, where both paths read it.


- The billing service is an invoicing service. It carried eleven one-line forwards and a
  lookup mixin that repeated four more, so every invoice rule existed twice: the forwards and
  the mixin are gone and the billing commands call the invoicing answers directly.


- The scrapped-unit rule lives in one function now. Four paths each checked it, one of them
  did not, and the fix for that path would have been a fifth copy: the check moved down to
  `domain/unit_rules.py`, and a test walks every entry point through it.


- The payment preview and the payment share one set of checks, for the same reason: the
  recovery figure on a written-off bill was worked out twice.


- The invoice preview and the invoice write share one set of checks now. They were two copies
  of the same four refusals and the same choice of quotation, which is how a preview starts
  promising an invoice the write turns down.


- A scrapped unit refuses a meter reading. It already refused to be taken in, relocated or
  measured, and the meter was the one path that still let it look like a machine in service.
- The invoice module is four modules. Issuing a bill, taking the money, crediting it and paying it
  back were 436 lines in one class; each is now its own file with a test that walks the entry
  point, and the service composes them.
- The cash queries are three modules: the fixed statements, the tax statements and the per-site and
  per-customer reads that build their SQL from a span at call time.
- The money reports are two modules. Revenue answers what was earned over a window; the book
  answers what is owed today, how old the debt is and what came back.

## [0.143.0] - 2026-12-28

- The billing service is the invoicing service: fifteen forwarding methods and a lookup mixin
  are gone, and the invoice rules exist once.
- A credit note for nothing is refused by the preview too, not only by the write.

## [0.142.0] - 2026-12-28

- No module in `src` is over 500 lines. The report shapes are work, fleet, stock, close and
  chase modules over one base; the money export is columns, movements and boards; the cash
  book's refunds are a mixin and the cover report a command module of its own.
- The scrapped-unit rule is one function that every path asks, so a new path cannot miss it.

## [0.141.0] - 2026-12-28

- The invoice preview and the invoice write are one rule, and so are the payment preview and
  the payment: each pair was two copies of the same refusals and the same arithmetic, which is
  how a preview starts promising something the write turns down.

## [0.140.0] - 2026-12-28

- A scrapped unit refuses a meter reading. It already refused to be taken in, relocated or
  measured, and the meter was the one path that still let it look like a machine in service.

## [0.139.0] - 2026-12-28

- The money book is three modules instead of one: the write-off reports and the chase and
  credit reports are mixins of their own, and `reports_money.py` went from 754 lines to 415.
- The money shapes are three modules too: the write-off rows and the cash rows have their own
  types modules, and `report_money_types.py` went from 715 lines to 584.
- Every new module carries a test file of its own in the same commit.

## [0.138.0] - 2026-12-28

- The money reports are split by family: the chases, the write-offs, the overdue board, the
  ageing board and the period close each live in a module of their own, with a test file each.
- `report_money.py` went from 660 lines to 295, `report_recovery.py` from 753 to 227 and
  `report_book.py` from 654 to 388.

## [0.137.0] - 2026-12-28

- The value and operations report commands are split by family: the fleet, the sites, the
  accounts, the parts, the turnaround, the intake and the labour boards each live in a module
  of their own, and `report_value.py` went from 957 lines to 321.
- `report_operations.py` went from 874 lines to 291 and keeps wip and states.

## [0.136.0] - 2026-12-28

- The quality and receivables queries are modules of their own, so `store/reports.py` is 375
  lines of glue over eight query modules instead of a thousand-line drawer.
- Every capped board refuses a cap of nothing: `--top 0` used to print an empty page, which
  reads as "no rows" rather than "you asked for none".
- The per-account collection board works again. It selected a column invoices do not have, so
  the board failed for every shop, and nothing exercised it.
- The collection, cycle, money-cap and quality-guard paths have command-line tests now.

## [0.135.0] - 2026-12-28

- The report service is a composition now: the floor, the value, the quotes, the close and
  the one document are modules of their own, and `reports.py` is 102 lines of glue.

## [0.134.0] - 2026-12-28

- The close and the book are a module of their own on the domain side, so the report
  service is no longer one file carrying every family.

## [0.133.0] - 2026-12-28

- The reporting queries are four modules now: throughput, time, fleet and the remainder,
  each with the statements it uses, instead of one file carrying every question.

## [0.132.0] - 2026-12-28

- The unit fault board and the quarter parts board honour `--top`, which they ignored.
- A parts cap of nothing is refused instead of printing an empty board.
- Two warranty boards asked for at once are refused, and margin and revenue queries are a
  module of their own.

## [0.131.0] - 2026-12-28

- `report warranty --by-defect` says what keeps failing, with `--top` for the worst codes.
- `report collection` gains `--top` and `--min-invoices` on the per-account board, and
  refuses either without `--by-customer`.
- `report cycle --min-visits` leaves out states a job passed through once.
- The unbilled boards take `--top`, and the class cover board honours it.
- A reorder point cannot be read per class, and the class board no longer ignores the cap.
- The warranty queries and the quality rows are modules of their own.

## [0.130.0] - 2026-12-28

- `report cycle` says how long a job sits in each state, read from the audit trail, so the
  stage that spends the turnaround is named instead of averaged away.
- `report collection` measures how long the money takes: the first payment against the day
  the bill went out, with `--by-customer` for the account that pays slowest.
- A board capped at zero is refused on the cover and cycle boards, and so is a return
  window longer than ten years and two unbilled splits asked for at once.

## [0.129.0] - 2026-12-28

- `report unbilled --by-state` and `--by-site` say where the unbilled money is stuck and
  which address is holding it.
- `report cover --by-class` reads the cover per part class, which is what an order is
  placed against.
- `report repeat-faults --by-unit` ranks the machines a fault keeps coming back to, and
  `--min-findings` leaves out codes seen too few times to have a rate.
- `report rework --min-releases` leaves out technicians whose handful of jobs makes the
  rate say more about luck than about the work.
- A report window longer than ten years, or running backwards, is refused with the number
  in the error, and so is a cover threshold longer than any shelf lasts.
- The shelf queries and the quality reports (domain and CLI) are modules of their own.

## [0.128.0] - 2026-12-28

- The quality reports (rework, repeat faults, cover, unbilled) are a module of their own,
  mixed into the report service instead of sitting at the end of it.

- The shelf queries live in their own module now, so the reporting module is no longer the
  place every parts question has to be found in.
- `report cover --reorder` lists the parts at or below their reorder point, and the board
  carries the point itself beside the months.

## [0.127.0] - 2026-12-28

- `report unbilled` adds up the work done on jobs no invoice has been written for, labour
  and parts apart, so the money the floor is holding is a figure instead of a guess.

- The four turnaround views are named statements over one released-job subquery, so the
  window and the release date are read the same way by the account, site, technician and
  month boards.

## [0.126.0] - 2026-12-28

- The statement factory lives in one module now, so the report, cash and money query
  classes are built by the same code instead of three copies of it.

- `report cover` carries what the shelf on hand is worth at cost, so a part running out is
  read with the money tied up in it instead of as a bare count.

## [0.125.0] - 2026-12-28

- `report cover` reads how many months each part's shelf lasts at the rate it is being
  fitted, and lists the ones below a threshold, so the order goes out before the shelf
  does.

- One money field less another is declared with the two fields it reads, so the tax board
  and the credit board cannot subtract in different currencies.

## [0.124.0] - 2026-12-28

- `report rework` also says how soon the unit came back: the average days from release to
  the next job on that unit, beside the rate, so a fast comeback is not read as a rare one.

- The report rows share one `margin_percent` and one share helper, so a margin or a share
  cannot round one way on the parts board and another on the intake board.

## [0.123.0] - 2026-12-28

- A job cannot record `no_fault_found` beside a fault it did find, or a fault beside a
  `no_fault_found` already on it. The contradiction used to be accepted, and it made the
  repeat-fault report count "nothing wrong" as a fault that came back.

## [0.122.0] - 2026-12-28

- `report repeat-faults` reads which fault codes came back on the same unit inside a
  window, worst rate first, so a repair that missed the cause names the code it missed.

## [0.121.0] - 2026-12-28

- The windowed reports build their date clause in one place instead of eight, so `--since`
  and `--until` mean the same thing in every one of them.

## [0.120.0] - 2026-12-28

- `report rework` reads releases per technician and how many of those units came back
  inside a window (`--within`, 30 days by default), which is the one figure that says a
  repair did not hold rather than that it was slow.

## [0.119.0] - 2026-12-28

- The money rows share one `net` now: what was given up less what came back is computed in
  one place instead of five copies that could drift apart.

## [0.118.0] - 2026-12-28

- The money and cash report statements are named once and run through the same factory as
  the rest, so the two files no longer carry the same shape thirty times over.

## [0.117.0] - 2026-12-28

- A database written by a newer release is refused with `storage_error` and both versions,
  before the first command writes to it, instead of being silently written back to an older
  schema.
- The command runtime builds its services once per command and hands the same instances out,
  so a command that asks twice no longer gets two service objects.

## [0.116.0] - 2026-12-28

- `report stock-counts --by-month` reads the shelf counts month by month, with the units
  short and over kept apart.

- `report fleet --by-status` counts the machines by where they are: in service, in the
  shop, stored or scrapped.

- `report chases --by-quarter` reads the chasing one calendar quarter at a time.

- `report turnaround --by-quarter` reads the turnaround one quarter at a time, with the
  average weighted by the jobs in it.

- `report warranty --by-quarter` reads the covered work one calendar quarter at a time.

- `report intake --by-quarter` reads the jobs taken in one calendar quarter at a time.

- `report parts --by-quarter` reads the parts one calendar quarter at a time.

- `report labour --by-quarter` reads the booked hours one calendar quarter at a time.

- `report book --by-quarter` reads the money book one calendar quarter at a time.

- `report close --by-quarter` reads the period close one calendar quarter at a time,
  added up from its months.

## [0.115.0] - 2026-12-28

- `report maintenance --by-site` and `report condition --by-site` take `--top N`, so the
  worst addresses cannot be buried by a long tail.

- `report quotes --by-site` reads the open quotations per address, with the value at
  stake and the soonest expiry.

- `report close --by-site` reads the period close per address: billed, taken, given
  back, let off, recovered and the net.

- `report intake --by-site` reads the jobs taken in per address, with the urgent share.

- Fixed: a board builds its rows beside its columns, so no report type carries a
  printer method only one board ever called.

- `report parts --by-site` reads the parts per address, with the margin they made.

- `report states --by-site` puts the floor's queue at an address, one column per state.

- `report fleet --by-site` reads the machines per address, with the jobs and the money
  on them.

- Fixed: every cash board (day, week, account, site) is printed from one spec, so the
  table and the JSON can no longer drift apart the way the account board's had.

- `report labour --by-site` reads the booked hours per address.
- The per-site boards share one emitter, `cli.boards.emit_board`, instead of carrying a
  copy of the JSON-or-table shape each.

## [0.114.0] - 2026-12-28

- `report jobs --by-site` reads the booked labour, parts and margin per address.

- `report book --by-site` reads the money book per address: owed today, given up and
  recovered in the window.

- `report aging --by-site` reads the ageing board per address, in the same buckets as
  the account view.

- `report refunds --by-site` reads the money given back per address.

- `report warranty --by-site` reads the covered work per address.

- `report recoveries --by-site` reads the money that came back per address.

- `report write-offs --by-site` reads the money given up on per address.

- `report chases --by-site` reads the chasing effort per address, so a stubborn debt
  reads as one site or as the whole account.

- `report cash --by-site` reads the money taken and given back per address.

- `report revenue --by-site` reads the invoiced, paid and owed figures per address.

## [0.113.0] - 2026-12-28

- `report turnaround --by-site` reads the delay per address, so a slow route reads
  differently from a slow workshop.

- `report wip --by-site` reads the open jobs per address, with the oldest job's age and
  how many are waiting on parts.

- `report overdue --by-site` reads the overdue book per address, so the chase is aimed
  at the site that owes rather than the account as a whole.

- `report parts --by-customer` reads the parts per account: how much of the shelf each
  one took, and the margin it took it at.

- `report customers` puts one account's work and money on one line: jobs, jobs still
  open, billed and owed.

- `report accounts` reads the accounts opened each month, and how many of them were
  billed in that same month.

- `report sites` reads the jobs and the money on each site the shop serves, with the
  jobs still open beside the ones billed.

- `report fleet` reads the machines on the shop's books per model, with how many still
  run, the jobs on them and what was billed against them.

- `report parts` reads the parts that left the shelf: units, charged, cost and margin,
  `--by-class` for the kind of part and `--by-month` for the month.

- `report turnaround --by-technician` names the people the delay belongs to, with the
  worst job beside the average.

## [0.112.0] - 2026-12-28

- `report jobs --by-month` reads the work taken in month by month: jobs, labour,
  parts, parts cost and the margin on them.

- `report labour` reads the hours booked per technician, and `--by-month` reads them
  month by month, with what each hour was worth at the rate on its line.

- `report quotes --by-month` reads the quotations the shop raised month by month:
  what it priced, what was accepted, what was declined and the win rate.

- `report intake` reads jobs taken in month by month, with the urgent ones counted
  apart and their share of the month printed beside the counts.
- Fixed: the urgent count in the intake reports matched a priority the shop never
  sets, so it always read zero. It now counts the high and emergency jobs.

- `report close --by-month` prints the period close one month at a time: bills, cash
  taken, refunds, write-offs, recoveries and the net the month left behind.

## [0.111.0] - 2026-12-28

- `report book --by-customer` and `report wip --by-customer` take `--top N`, so a shop
  can look at the few accounts that matter instead of scrolling the whole list.

### Added
- `report morning`: the five figures an operator needs before opening anything else - what is
  owed, what is overdue, the open jobs and the oldest of them, the parts below their reorder
  point and the quotations waiting - each read from the report that owns it.
- `report week`: the last few days in one screen - cash taken and given back, bills issued and
  the jobs taken in with how many were urgent - with `--days` for a longer window.
- `report margin --by-class --top` and `report stock --by-class --top`: the class tables can be
  capped to the classes that earn most or hold most of the shelf's cash.
- `report jobs --by-customer --top` and `report turnaround --by-customer --top`: the two
  per-account job views can be capped to the biggest earners or the slowest accounts.
- `export wip-customers` and `export quotes-customers`: the open jobs and the waiting
  quotations totalled per account as CSV, so a Monday plan can be built in a spreadsheet.
- `report cash --by-customer --by-week`: the cash split by account and by week, with the week
  named by its Monday, so a big payer inside one week is not averaged away by the month.
- `report close`: one period in one screen - bills issued, cash taken, refunds, tax charged and
  credited, write-offs and recoveries - over a closed window, so a month-end pack comes from
  one command and cannot disagree with the reports behind it.
- `report close --by-customer`: the same period per account - billed, written off and recovered -
  with an account that only owes money now still named, because a balance is a fact about today.

## [0.110.0] - 2026-12-28

### Added
- `report write-offs --top` and `report recoveries --top`: the per-account lists can be capped to
  the biggest give-ups or the biggest recoveries, so a long tail of token write-offs does not
  bury the accounts that matter.
- `report book --by-month`: the money book month by month - what was given up, what came back
  and what the month cost - with a month of recoveries and no decisions still printed.
- `export book-months` and `export refund-reasons`: the month-by-month book with its net, and
  what each reason for refunding has cost, as CSV.
- `report wip --by-customer`: the open jobs added up per account, the account waiting longest
  first, with how many of its jobs are held up on parts, so the work that is stacking up has a
  name on it.
- `customer list --with-balance` and `--min-owed`: the account list beside what each owes,
  biggest debt first, from the same balance the ageing report computes, with a floor for the
  accounts worth ringing.
- `report states --by-priority`: each state's count split by the priority the job was opened
  at, so a pile of jobs in progress reads as seven normal and three urgent.
- `report chases --top` and `report stock-counts --min-variance`: the chase list can be capped
  to the most-chased accounts, and the count list floored to the counts that found real
  shortages rather than one unit short.
- `export write-off-months` and `export recovery-months`: the decisions and the money that came
  back, totalled by month as CSV, so a board pack can be built from the two files.
- `report overdue --top` and `report tax --by-customer --top`: the two account lists can be
  capped to the biggest debts and the biggest net tax charges.
- `report refunds --by-customer --top`: the accounts the most money went back to, capped to the
  biggest, which is where a conversation about a repeat refund starts.

## [0.109.0] - 2026-12-28

### Added
- `export cash-weeks` and `export revenue-quarters`: the till week by week and the trading
  quarter by quarter as CSV, from the same rules the reports use, so a spreadsheet and a
  report cannot disagree about the same week or quarter.
- `report revenue --since`/`--until`: the per-account revenue view now takes a closed window as
  well as the days window, so a quarter can be read per account and two windows that meet at a
  midnight share no bill.
- `report quotes --by-customer` and `--top`: the open quotations added up per account, with the
  value waiting on each and the soonest expiry to mention on the call, so a shop chasing a
  decision rings accounts rather than reading a list of jobs.
- `report maintenance --by-site`: the units coming due for a service added up by the site they
  stand on, soonest first, because a fitter's day is planned by site and three pumps in one
  plant is one visit.
- `report condition --by-site`: the condition exposure counted per site rather than per
  customer, so a customer with three plants can see which one is at alarm.
- `billing invoices --sort` and `--min-amount`: the invoice list can be ordered by issue date,
  due date, total or what is still owed, and floored by total, so the biggest bills or the ones
  closest to their due date can be read without scrolling.
- `report refunds --by-reason --quarter`: what each reason for refunding cost in each quarter,
  newest quarter first, so a shop paying for the same mistake every month sees it in one row.
- `report stock --by-class --below-reorder`: only the classes with a part at or below its
  reorder point, which is the list a purchase order is written from.

## [0.108.0] - 2026-12-28

### Added
- `customer statement --until`: the other end of the window, exclusive of its own day, so a
  statement can cover one month and two statements that meet at a midnight share no movement.
  The table now prints the window it was drawn from under the totals.
- `report credit --by-band` and `--top`: the accounts with a limit added up by how much of it
  they have used - over the limit, at it, over half, under half, clear - or capped to the
  biggest open balances, which is a different question from who is closest to their limit.
- `report write-offs --quarter` and `report recoveries --quarter`: the month rows added up into
  calendar quarters, printed through one emitter so the two reports cannot drift into
  different column names, and a quarter reads like a month with a longer label.
- `report jobs --by-customer`: the booked labour, parts, parts cost and margin added up per
  account, the biggest earner first, so a manager can see which account the work pays for.
- `report tax --by-customer`: tax charged on each account's bills beside the tax credited off
  them, biggest net charge first, so the answer to a customer querying a charge is one row.
- `report stock-counts --by-class`: what the physical counts found, added up by part class -
  how many counts, how many found a difference, the net units, and the short and over columns
  beside it, so a class that lost four and gained three is not read as four missing.
- `report warranty --by-customer`: covered work per account, the account that claimed most
  first, so the equipment a service agreement is renegotiated on is named in one row.
- `export stock-counts` and `export warranty`: the physical counts with their variance, and the
  covered work by month and account, as CSV for the accountant who asks for either.
- `collections board --by-customer`: the receivables board added up per account - what is open,
  how late the oldest bill is and how many notices are waiting to go out - because the person
  making the calls rings accounts, not invoices.
- `report aging --min-total` and `--top`: the per-account ageing view takes a floor on what an
  account owes and a cap on how many accounts print, so the chase list is the accounts worth
  ringing rather than every account with a penny on it.

## [0.107.0] - 2026-12-28

### Added
- `report revenue --by-quarter` and `--by-year`: the month rows added up into calendar
  quarters or years, with the tax still broken out, so a shop can read the stretch it is
  judged on without adding the months up by hand. The two views cannot disagree, because a
  quarter is the months themselves summed in minor units.
- `report margin --by-class`: the same parts revenue, cost and margin added up by the class
  the shelf files each part under, with the margin as a share of what was charged, so a
  manager deciding what to stock can see which kind of part pays for the shelf.
- `report stock --by-class`: the shelf added up by part class - how many parts, how many
  units, what the class ties up at cost and how many of its parts are at or below their
  reorder point - so a purchase order can be decided from one table.
- `report turnaround --by-customer` and `--by-month`: the same opening-to-release days split
  by the account they belong to, slowest first, or by the month the job was released, so a
  delay has a name on it instead of being averaged into the whole workshop.
- `report cash --by-week`: the same receipts, refunds and net per week, with the week named by
  the Monday it starts on, so a busy week can be compared with the one before it and the
  weeks still add up to the month.
- `export stock` and `export stock-classes`: the shelf as CSV, one row per part with its cost,
  price, value at cost and whether it is at or below its reorder point, or one row per class
  with the units and value it holds, so a purchase order can be written from a spreadsheet.
- `report overdue --by-customer`: the overdue book per account - how many bills are late, what
  they come to and the oldest due date - because a shop rings accounts, not invoices. The
  `--min-amount` floor applies to the account total in that view.
- `report chases --by-customer`: the chasing effort per account - notices sent, how many bills
  they went out about and when the last one went - so a busy month of chasing can be told
  apart from one stubborn debt.
- `report refunds --quarter`: money given back added up into calendar quarters, from the same
  month rows the month report prints, with the `--min-amount` floor applying to the quarter.

## [0.106.0] - 2026-12-28

## [0.105.0] - 2026-12-28

## [0.104.0] - 2026-12-28

## [0.103.0] - 2026-12-28

## [0.102.0] - 2026-12-28

### Added
- `export job-margin`: every job with its labour, parts, parts cost and margin as CSV, so the
  margin can be read in the file the accountant keeps rather than only on screen.
- `export chases`: the month-by-month chasing figures as CSV, beside the other money trails the
  accountant keeps.
- `report refunds --by-month`: money given back each month, with the same floor as the other
  refund views, so one month can be compared with the next.
- `report chases`: how much chasing the shop did each month, with the notices sent, the bills they
  went out about and the money they were about. It is a fact about the shop's effort, not about
  the debt, and the two are read together.
- `export revenue`: the month-by-month trading figures as CSV, with the tax column beside the
  total so the figure before tax is in the file the accountant keeps.
- `report revenue --by-month`: a month of trading, with the tax taken out and void bills left out,
  because a void is a mistake corrected rather than a month of trading.
- `billing invoices --overdue`: only the bills past their due date with money still on them. A
  bill due today is not late, so the list starts the day after the due date.
- `customer statement --to FILE`: the statement as a CSV file, with the opening balance and the
  totals written beneath the movements, so a customer's bookkeeper gets a file rather than a
  screenshot. It is written beside its target and renamed into place, so a failure leaves no
  half-statement behind.
- `report recoveries --by-month`: money that came back, grouped by the month it arrived in, with
  the same floor as the per-account list.
- `report write-offs --by-month`: what the shop gave up on each month, counted by the month of the
  decision rather than the month the bill was issued in, which is the figure a manager is asked
  about.
- `report cash --by-day`: the till counted day by day, with what was taken, what was given back
  and the net. A payment keyed in on the evening belongs to that evening, not to the month the
  bill was issued in.

## [0.101.0] - 2026-12-28

### Added
- `billing void --dry-run`: what a void would clear and that the job goes back to released, with
  nothing written. The preview runs the same refusals the write runs, so a bill with money on it
  is turned down in the preview exactly as it would be on the write.
- `report stock-counts --variances-only`: only the counts that found a difference, which are the
  ones anybody acts on.

- The adjustment commands (void, credit, refund, write-off) moved to
  `cli/commands/billing_adjustments.py`: they all change a bill after it exists.
- The stock and margin reports moved to `domain/reports_stock.py`: a shelf value and a margin are
  money questions, not job questions.
- The document records (quotation, invoice, payment preview) moved to
  `specs/records/billing_documents.py`, leaving the lines they are built from in a file that fits
  on a screen: a line is arithmetic, a document is a state machine.

## [0.100.0] - 2026-12-28

### Added
- `billing invoices --unpaid`: only the bills with money still on them, which is the list a chase
  starts from.
- `report cash --by-customer --top N`: the biggest payers in the window, in the order that
  question is asked in rather than newest month first.
- `report book --by-customer --min-amount`: a floor on the per-account book, so the accounts worth
  a look are the whole list.

### Changed
- The money rows behind an invoice (payments, credit notes, refunds, write-offs, recoveries) moved
  to `store/invoicing_money.py`: a total is a summary, and the rows are the evidence.
- The movement queries moved to `store/reports_cash.py`, apart from the position queries that
  read the same tables with a different window.
- The money report shapes moved to `domain/report_money_types.py`, leaving the operational shapes
  in a file that fits on a screen.

## [0.99.0] - 2026-12-28

### Added
- `report refunds --by-customer`: which account keeps sending work back, beside the by-reason
  view that says why. Both take the same window and floor.
- `export aging --since/--until`: the ageing file cut to bills due inside a window, because ageing
  is a position rather than a movement and the date that matters is when the money falls due.

- The invoice lookups moved to `domain/billing_lookups.py`, so the billing service is about
  moving money and reading a bill back is its own small subject. The invoice list gained
  `--customer`, which is the question a customer ringing about their account actually asks.
- The write-off and recovery reports moved to `cli/commands/report_recovery.py`, with a floor on
  the per-account write-off view so the big give-ups can be read without the token ones.
- The billing previews moved to `cli/commands/billing_previews.py`: the printing of a dry run is
  one subject, and the commands file had grown past a screen of it.
- The movement reports (cash, tax, refunds) moved to `domain/reports_cash.py`, because a movement
  answers a different question from a position and the two were sharing a file.
- The money export entities moved to `store/export_money.py`, leaving `store/export.py` with the
  master data it was originally about.

## [0.98.0] - 2026-12-28

### Added
- `export aging`: the per-account ageing figures as CSV, one row per account with a column per
  bucket and the total, so the accountant's copy matches the report on screen.
- `collections board --due-only` and `--min-amount`: only the bills that have earned a notice
  nobody has sent, and only those worth a call. The list empties itself as notices are recorded.
- `report aging --by-customer`: the same ageing figures one line per account, oldest money first.
  The board says how much sits in each bucket; this says whose it is, which is the question the
  person making the phone calls actually has.

## [0.97.0] - 2026-12-28

### Added
- `report refunds --min-amount`: a floor on both the bill list and the by-reason totals, parsed by
  the shop's money parser, so a tail of small goodwill refunds stays out of the review.
- `billing invoice --dry-run`: what the bill would say, its due date and the room it would leave
  under the account's credit limit, with nothing written. The preview runs the same checks the
  write runs, so it cannot promise an invoice the write would refuse.
- `report tax --by-period` and `--quarter`: the same tax figures month by month, which is how tax
  is actually filed, with both sides anchored to the bill's issue date so a credit written later
  does not move a filed month. Also fixes a duplicated docstring on `tax_collected`.

## [0.96.0] - 2026-12-28

### Added
- `report margin --loss-making`: only the parts sold below what they cost, which is the line an
  owner wants before the next quote goes out.
- `export refunds`: the refunds with their reasons as CSV, on the same window as the other money
  exports, so the accountant's copy of the till carries the same reasons the report shows.
- `report refunds`: every refund with the bill it came off and the reason written on it, and
  `--by-reason` for what each reason has cost. A refund is the only movement that takes money
  back out of the till, and the reason is the part that says whether it will happen again.
- `export payments|credit-notes|write-offs|recoveries|invoices --since/--until`: one month of the
  money trail instead of the whole history. The window wraps the entity's own statement, and the
  dates are bound, never written into the SQL. An entity with no date of its own refuses the flag.
- `billing invoices --since/--until`: the invoice list over a window of issue dates, filtered in
  the query rather than by reading the newest hundred rows and hoping the month is in there.

## [0.95.0] - 2026-12-28

### Added
- `report quotes --min-amount`: only the open quotations worth a chase call, parsed by the shop's
  money parser so a bad figure is refused before any query runs.
- `report stock --below-reorder`: only the parts at or below their reorder point, with the shelf
  value still reported for the whole shelf because that figure is a fact about the shop.
- `report revenue --limit`: the biggest accounts only, taken from the same biggest-first order the
  report already prints, for the summary an owner actually reads.
- `report overdue --min-amount`: only the bills owing at least a given amount, so a long tail of
  small balances does not sit at the top of the chasing list.
- `report wip --min-days` and `--priority`: narrow the open-job list to the jobs that have been
  open long enough to matter, or to one priority, instead of reading every open job each morning.

## [0.94.0] - 2026-12-28

### Added
- `report credit --headroom-below`: only the accounts with less than a given amount of room left,
  which is the question asked every morning before the work is booked.
- `export credit`: the same limit-and-headroom figures as CSV, with an `over_limit` column worked
  out from the headroom beside it so the file cannot say "over" and "2.00 left" on one line.
- `report write-offs --min-amount` and `report recoveries --min-amount`: a floor on the amount a
  row must reach, so a long tail of token give-ups or small comebacks stays out of the list an
  accountant reads. The floor is parsed by the same money parser the amounts are entered with.
- `customer statement --as-of`: the account as it stood at the end of a past day. A payment
  recorded after that day had not happened yet, so it is left out of a statement being sent
  about a balance the customer is querying.
- `report credit`: each account's open balance beside the credit limit it was given, tightest
  headroom first, with the accounts already past their limit flagged. The limit is checked when
  an invoice is raised, so this is the only way to see who is close to it before the refusal.

## [0.93.0] - 2026-12-28

### Added
- `report cash` ends with the window's totals: months covered, money taken, money given back
  and the net. The footer and the table come from the same window, so they cannot disagree.

- `report cash --by-customer`: the same cash split by the account it came from, one line per
  account per month, so a single big payer can be seen inside the total.
- `report cash --quarter`: the same money added up into calendar quarters. The quarters are
  three of the month rows summed, so the two views cannot disagree about one window.

### Changed
- The money reports moved out of `domain/reports.py` into `domain/reports_money.py`, over a
  small shared base (`domain/reports_base.py`): what the book holds, what was written off and
  what came back are one subject, and the operational reports are another. The `cash` and
  `book` commands got their own modules for the same reason, and the store's money queries moved
  to `store/reports_money.py` over the operational ones.

## [0.92.0] - 2026-12-28

### Added
- `customer statement` now totals what the shop gave up and what came back inside the statement's
  window, on a line of its own, and only when either happened. A customer querying a balance sees
  why it is not simply invoiced minus paid.
- `export cash`: the same month-by-month money figures as CSV, so the accountant's copy of the
  book shows what was given back beside what was taken.
- `report cash`: money actually taken in and given back, month by month, with the refunds shown
  beside the receipts instead of netted into them. The month is when the money moved, not when
  the bill was issued, so a January bill paid in March is March's cash.
- `billing receipt --dry-run`: which invoices a customer payment would settle, what each would
  take and what would be left owed, with nothing written. The preview and the real receipt share
  one planner, so a preview cannot promise a split the write would not make.
- `cogwright doctor` now adds up the money: each invoice's paid, credited and written-off totals
  are compared with the rows behind them, and any invoice whose total has drifted is named by
  number. A drifted total is the one kind of wrong answer that reads as right on every report, so
  the health check calls it out and the status becomes "needs attention".

## [0.91.0] - 2026-12-28

### Fixed
- `report aging --as-of` aged today's unpaid invoices against a past date instead of showing
  what was owed then: a payment, a credit, a refund or a write-off recorded since the day being
  reported was counted as though it had already happened. The past balance is now rebuilt from
  the movements dated up to that moment, with refunds added back because they return money the
  shop had taken.

### Added
- `billing pay --dry-run`: what a payment would leave, including how much of it would be a
  recovery on a written-off bill.
- `report book --as-of` reads the position as it stood on a past day.
- `export book`: one row per account with owed, written off, recovered and net.
- The bill-by-bill write-off report takes `--since`/`--until`, like the totals.
- The statement document counts write-offs and recoveries beside its lines.

## [0.90.0] - 2026-12-28

### Added
- `billing refund --dry-run`: what was paid, what would go back and the balance the invoice
  would carry afterwards, printed and paid nowhere. It calls `_refund_amount()`, the function
  the refund itself calls, so a refusal in the preview is a refusal in the refund.
- `RefundPreview` and `preview_refund()`, with forwarders on both services.

### Changed
- The refund's checks moved into `_refund_amount()`, so the rule that decides how much may be
  paid back is written once. All three money-reducing commands - credit, refund and write-off -
  now preview through the same function that applies them.

## [0.89.0] - 2026-12-28

### Added
- `billing credit --dry-run`: the balance a credit note would leave and the tax it would give
  back, printed and issued nowhere. It goes through `_credit_amount()`, the same function the
  credit itself calls, so a refusal in the preview is a refusal in the credit.
- `CreditPreview` and `preview_credit()`, with forwarders on both services.

### Changed
- The credit's checks moved into `_credit_amount()`, so the rule that decides how much may be
  credited is written once and read by both the preview and the write.

## [0.88.0] - 2026-12-28

### Added
- `billing write-off --dry-run`: the balance the write-off would leave, printed and recorded
  nowhere. The preview takes the same checks through the same function, so a refusal in the
  preview is a refusal in the write - it is not a second rule that can drift from the first.
- `WriteOffPreview`, `preview_write_off()` and the two service forwarders.

### Changed
- The write-off's checks and its arithmetic moved into `_write_off_amount()`, which both the
  preview and the write call. The rule that decides how much is given up is written once.

## [0.87.0] - 2026-12-28

### Added
- `report book --by-customer`: the money book account by account - owed today, written off and
  recovered over a window, and the net - in one line per account. An account that owes nothing
  and had nothing written off in the window gets no line rather than a line of zeroes.
- `BookRow`, `ReportService.book_by_customer()`, and the same `--days`, `--since` and `--until`
  window as the summary.

## [0.86.0] - 2026-12-28

### Fixed
- A customer statement counted the money recovered after a write-off twice: once as the payment
  that carried it and once as the recovery. The payment is now shown under the name that
  explains why it arrived late, and only once.
- The write-off line on a statement is the amount the invoice carries today, not the original
  decision: money that came back has already reduced it, so the charge, the net write-off and
  the recovery now add up to the balance the shop is actually owed.

## [0.85.0] - 2026-12-28

### Fixed
- The export carried only what was charged. An accountant's copy of the book showed an invoice
  total with no sign of the credit note, the write-off or the recovery that made the balance
  smaller, so the sheet and the shop disagreed about the money.

### Added
- `export payments`, `export credit-notes`, `export write-offs` and `export recoveries`: one row
  per movement, with its date, its amount and its actor. The invoices sheet gains `credited`,
  `written_off` and `outstanding` beside `total`, so the balance and its reasons travel
  together.
- The runbook shows how to export the money trail.

## [0.84.0] - 2026-12-28

### Added
- `report book`: the money book in one screen - what is owed now, what was written off and what
  came back over a window, with the net given up. The position and the movements are printed
  apart, because owed is where the book stands today while the other two are what happened over
  a period.
- `BookSummary` and `ReportService.book()`, with `--days`, `--since` and `--until`.
- `report write-offs --by-age` takes the same `--since`/`--until` window as the net report, so a
  quarter's write-offs can be bucketed by age.

## [0.83.0] - 2026-12-28

### Fixed
- `report aging --as-of` reported a past day's balance beside today's write-offs and today's
  recoveries. A decision taken after the day being reported had not been taken yet, and money
  that arrived later had not arrived. The board now filters both, so a past day reads as that
  day did.

### Changed
- `report all` in text totals every money section, the recovery totals and the net write-off
  figure included, not only the overdue and written-off ones.

## [0.82.0] - 2026-12-28

### Added
- `--since` and `--until` on `report write-offs --net` and on `report recoveries`, so a quarter
  is two dates rather than a number of days counted back from today. The end is exclusive, so
  two quarters that meet at midnight share no movement and nothing is counted twice.
- `ReportService._window()`: both dates must look like dates, and a window that ends before it
  starts is refused before any query runs.

## [0.81.0] - 2026-12-28

### Added
- `report write-offs --net --days N`: what each account was let off beside what it paid back,
  and the difference, over one window. The two sides are counted on different days - the
  decision and the arrival - so they are summed separately in the query and printed separately,
  because a net figure alone hides whether the money came back or never moved.
- `WriteOffNetRow` (with a `net` property), `ReportService.write_off_net()`, and a
  `write_off_net` section in the report document. An account that only paid back inside the
  window still appears, with nothing written off in it.

## [0.80.0] - 2026-12-28

### Added
- `report recoveries --by-age` groups what came back by how late the bill was when the money
  arrived, the same buckets the ageing board uses, so the recovered column and this report can
  be read against each other.

### Changed
- The release bundle is written under the home directory rather than the shared temporary
  volume, which has been returning read and write errors on this machine.

## [0.79.0] - 2026-12-28

### Added
- The ageing board has a third money column: what came back. Each bucket now shows what is
  owed, what the shop gave up on, and what was recovered anyway, bucketed by how late the bill
  was when the money arrived. A shop reads the three together to judge whether chasing a debt
  pays.
- `RecoveryBucket` and `ReportService.recovered_by_age()`.

## [0.78.0] - 2026-12-28

### Added
- `report recoveries`: money that came back after the shop had given up on it, grouped by
  account, with `--days` counted from the day the money arrived. It sits beside
  `report write-offs --by-customer` for the same period, so a shop can see what share of what
  it wrote off was recovered.
- Migration 22 `invoice_recoveries`: a recovery is a row of its own, pointing at the payment
  that carried it, because "did chasing this debt pay" is a question a payment row cannot
  answer. `invoice.recoveries` records it in the same transaction as the payment and the
  reduced write-off.
- `RecoveryTotal`, `ReportService.recovery_totals()` and a `recovery_totals` section in the
  report document.

### Changed
- Pinned migration numbers moved with migration 22: the applied-version list and the schema
  version assertions in the three test modules went from 21 to 22.

## [0.77.0] - 2026-12-28

### Fixed
- A bill carrying a write-off could still be voided. Voiding removes the charge while the
  write-off rows stay, so the invoice and the decision disagreed about what the shop gave up
  on. It is refused now, with the amount named.
- Crediting what is left of a written-off bill is refused by the same rule: nothing is left to
  credit once the balance has been given up on.

### Changed
- The runbook explains the ageing board's two money columns, and the two write-off reports,
  with the window counted from the day the shop decided.

## [0.76.0] - 2026-12-28

### Added
- `report all` in text now says what its money sections come to, not only how many rows they
  hold: overdue money, the written-off bills and the per-account write-off totals each print
  their sum. A count of written-off bills tells a manager nothing; the money is the point.

### Fixed
- Writing off a bill that had already been written off raised "a write-off must be a positive
  amount", which reads like a mistake in the input. It now says the invoice has already been
  written off, with the amount.
- A window of zero days was silently accepted and meant "since this instant". It is refused
  with a validation error, because a window of no days is not what anybody means.

## [0.75.0] - 2026-12-28

### Changed
- `report aging` is now the ageing board: each bucket shows what is still owed and, beside it,
  how many bills the shop gave up on and how much money that was. A manager reading only the
  owed column would think the ninety-day bucket was all collectable, when part of it had
  already been written off.
- A bucket that holds only written-off money is printed rather than dropped, so `report aging`
  answers on a book whose only movement was a write-off; `report overdue` still answers
  "nothing is overdue", because nothing is owed.

### Added
- `AgingBoardRow` and `ReportService.aging_board()`: the two figures stay in separate columns
  and are never added into one number.

## [0.74.0] - 2026-12-28

### Added
- `report write-offs --by-age` buckets the money the shop gave up on by how late the bill was
  when it gave up, on the same buckets the ageing report uses. The ageing report can only say
  what is still owed; this says how much of the money that aged past ninety days was written
  off instead.
- `WrittenOffBucket`, `ReportService.written_off_by_age()`, and the decision date on each
  written-off bill so the bucket can be taken from it.

## [0.73.0] - 2026-12-28

### Added
- `report write-offs --by-customer` groups the write-offs by account, with `--days` to put a
  window on the decision rather than on the invoice: a bill issued last year and given up on
  this month belongs in this month's figure, because that is when the shop decided.
- `WrittenOffTotal`, `ReportService.written_off_totals()` and a `written_off_totals` section in
  the report document, so a dashboard can show what each account has cost without reading the
  bill-by-bill list.

### Changed
- The write-off command keeps one implementation for both shapes: the branch is taken once, and
  each side prints its own table, so neither can print the other's columns.

## [0.72.0] - 2026-12-28

### Fixed
- A payment on a bill the shop had written off was refused as an overpayment. Money that
  arrives after the write-off is a recovery: it comes off the written-off amount, so the
  invoice never carries a paid total larger than what was left to pay, and the audit entry
  records how much came back. A payment beyond both the balance and the write-off is still
  refused.

### Added
- The runbook has a section on money that is not coming: how to write off a balance whole or in
  part, how to read it back, what it does to the statement and the ageing report, and what
  happens when the customer pays after all. Every command in it runs in the documentation test.
- Four more guards in `tests/domain/test_write_off.py`: the recovery, its audit entry, the
  refusal beyond both balances, and a partial write-off that leaves the rest payable.

## [0.71.0] - 2026-12-28

### Added
- A fresh-install gate. `scripts/fresh_install.py` builds a virtual environment from nothing,
  installs the package with its development extra, and runs the whole suite against that
  install. Every other gate runs in a development environment that has been growing since the
  first commit, which can hide a module the wheel does not carry or an import that only
  resolves because a tool pulled it in. The gate is the sixth in `scripts/release.py` and a job
  of its own in CI, and it is the only one that needs the network.
- `tests/test_dependency_ranges.py`: every requirement in `pyproject.toml`, runtime and
  optional, must name both a floor and a ceiling, and the runtime set must be exactly the four
  packages the code imports.
- `tests/test_fresh_install.py`, five guards: the steps run in order, the development extra is
  installed, and a failing environment, install or suite is a problem.

### Changed
- `tests/test_release.py` names six gates instead of five, and the gate map in
  `tests/test_gate_consistency.py` carries the install gate on both sides.

## [0.70.0] - 2026-12-28

### Fixed
- The customer statement ignored write-offs. A bill the shop had given up on still appeared in
  the statement with the full amount owed, so the document handed to the customer asked for
  money nobody was collecting. The statement now carries the write-off as its own movement and
  the closing balance drops by it.

### Added
- Migration 21 `invoice_write_offs`: a write-off is a row with its amount, its reason, its actor
  and its moment, the way a payment and a refund already are. The invoice keeps its total for
  the balance view, which is the same split the payments table uses.

### Changed
- Pinned migration numbers moved with migration 21: the applied-version list and the schema
  version assertions in `tests/store/test_migrations.py`, `tests/domain/test_backup.py` and
  `tests/cli/test_cli.py` went from 20 to 21. Reason: migration 21 exists.

## [0.69.0] - 2026-12-28

### Added
- `report write-offs`: the money the shop has decided not to collect, bill by bill, with the
  amount given up kept apart from what is still owed on the same bill. It reads the same
  balance as every other money report, so it cannot disagree with them.
- `ReportService.written_offs()` and `WrittenOffRow`, and the report document carries a
  `written_off_invoices` section beside `overdue_invoices`.
- The README says how a bad debt is written off, whole or in part, and where to read it back.

### Fixed
- The invoice text output showed the total, the payment and what is left, but never the credit
  note or the write-off, so a balance that was smaller than the total had no visible reason.
  Both lines are printed now.

### Changed
- The command-line tests build their workshop through `tests/cli/support.py` instead of three
  private copies of the same sixty lines. Three modules changed; every test still runs the
  real parser.

## [0.68.0] - 2026-12-28

### Added
- A gate ledger. Running the gates writes `.git/cogwright-gates.json` with the tree
  fingerprint, the timestamp and the gate names it proved, and the tag phase refuses when the
  tree moved, the record is older than thirty minutes, or the recorded gate list is not the
  current one. `--reuse-gates` tags with a recorded run only when all three still hold, so a
  tag can never be taken on the strength of a run against a different commit.
- Six tests for it: the ledger is bound to the tree, a moved tree is refused, an old ledger is
  refused, a different gate list is refused, `--reuse-gates` without a ledger is refused, and
  `--reuse-gates` on the same tree tags.

### Notes
- No gate was weakened or dropped to save time: the same five gates run, on the same numbers.
- The bundle is still written after the tag, and a bundle that cannot be written does not undo
  the tag.

## [0.67.0] - 2026-12-28

### Changed
- Every command module now defines its commands at module level and attaches them in
  `register`, instead of defining them inside the group factory. Fifteen modules changed; the
  command surface did not: 112 commands, the same names, the same options, and
  `docs/commands.md` still matches the parser.
- No function in `src/` is longer than 80 lines any more (was 16, all of them a `register`
  factory holding a whole command family). The longest was `billing_invoices.register` at 206.
- `store/equipment.py` split into `store/equipment.py` (models) and `store/equipment_units.py`
  (serialised units, 147 lines). The unit repository is re-exported from its old home, so no
  caller changed.
- p90 file size 252 -> 249 lines (136 source files, 13 over 250). No threshold moved.

### Notes
- Nothing in the money rules changed: the full suite (1017 tests) passes, including the report
  agreement, the write-off tests and the money interaction tests.

## [0.66.0] - 2026-12-28

### Added
- Writing off money. A bad debt used to sit in the receivables for ever: the customer was
  never going to pay, nobody was going to chase it, and every report went on counting it as
  owed. `billing write-off <invoice> --reason ... [--amount ...]` records the decision, whole
  or in part, with the reason, and the amount comes off what is owed in `invoice_balances`
  beside payments and credit notes. No report learns a second rule: they all read the same
  balance, so a written-off balance drops out of `report aging`, `report overdue` and the
  collections board by construction.
- Migration 20 `invoice_write_off`: `invoices.written_off_minor` and the balance view rebuilt
  to subtract it. The migration-16 view text is frozen as `BALANCES_SCHEMA_V1`; the live
  definition is `BALANCES_SCHEMA`, so the rule still lives in one place.
- `scripts/release.py` writes `/tmp/<repo>.bundle` after the tag, which is the file the
  release measurement reads.

### Changed
- The release command surface is 112 commands: `billing write-off` is the new one, and
  `docs/commands.md` is regenerated from the parser.
- Pinned migration numbers moved with the new migration, as they must: the applied-version
  list in `tests/store/test_migrations.py` and `tests/domain/test_backup.py` went from 19 to
  20, and the schema-version assertion in `tests/cli/test_cli.py` with them. Reason: migration
  20 exists, and a test that pins the old count would hide the next one.

## [0.65.0] - 2026-12-28

### Fixed
- The dependency audit was red on every push and nobody could clear it: it ran over the whole
  development environment, where the build and test toolchain carries `filelock`
  (CVE-2026-144388), which has no fixed release for Python 3.10 and is never installed with the
  package. A gate that is always red is a gate that gets ignored.
- `scripts/audit_runtime.py` now audits the runtime set only: `uv export --no-dev
  --no-emit-project` writes the packages that ship, and `pip-audit --strict` runs over that
  file. Seven runtime requirements, no development toolchain.
- The development-toolchain advisory is recorded in `SECURITY.md` with its package, its
  advisory and the reason it never reaches a user, and `CONTRIBUTING.md` says what the audit
  covers. `continue-on-error` is not used for it.

### Added
- `tests/test_audit_runtime.py`, six guards: the export keeps the development group out, the
  audit runs against the exported file, an advisory in the runtime set is refused, and an
  empty runtime set is refused rather than passed.

## [0.64.0] - 2026-12-28

### Fixed
- The release script ran the suite without the coverage floor, so a tree that would fail CI
  on coverage could still be tagged. The tests gate now runs
  `pytest -q --cov --cov-fail-under=97`, the same number the workflow enforces.
- The release workflow's full gate now runs the security scan too, so the two sides enforce
  the same local gates.

### Added
- `tests/test_gate_consistency.py` maps the gates. A local gate (tests at the coverage floor,
  lint, format, types, the security scan) must appear in `scripts/release.py` and in the
  workflows with the same numbers; a CI-only gate (`pip-audit`, `uv build` with the wheel
  smoke test, `docker build` with the image smoke test) must not appear in the release script;
  and `continue-on-error` may sit only on the duplication report, the one gate red by a
  recorded decision.
- `CONTRIBUTING.md` now states the two kinds of gate and which side owns each.

## [0.63.0] - 2026-12-28

### Changed
- Split the three ways a bill stops standing (void, credit, refund) out of
  `domain/invoicing.py` into `domain/invoicing_credits.py`, as free functions that take the
  service first. `InvoicingService` keeps thin forwarders with the original signatures, so no
  caller and no CLI path changed. The invoice module is now about issuing a bill and taking the
  money, at 234 lines against 402.
- p90 file size 252 -> 249 lines (134 source files, 13 over 250). No threshold moved.
- No behaviour change: the full suite (992 tests) passes unchanged, including the report
  agreement and every money interaction test.

## [0.62.0] - 2026-12-27

### Changed

- `cli/commands/data.py` was 254 lines and is now three: a twelve-line module that names
  the two groups for the entry point, the export commands (80) and the import commands
  (191) with the reader that answers a bad file. p90 of `src`: 252 lines, 14 files above
  the 250-line threshold where at most 11 may be.

## [0.61.0] - 2026-12-27

### Changed

- `cli/main.py` was 269 lines and is now two: the entry point and the exit-code contract
  (179), and `cli/telemetry.py` (109) which owns the counter, the crash record and the
  monitor. The settings an invocation resolves are remembered there now, through one
  `remember` call, instead of a module global in the entry point. p90 of `src`: 254 lines,
  15 files above the 250-line threshold where at most 11 may be.

## [0.60.0] - 2026-12-27

### Changed

- `cli/commands/equipment.py` was 280 lines and is now three: the group with the model
  commands (94), the printers the commands share (80) and the unit commands (133). Same 111
  commands. p90 of `src`: 259 lines, 16 files above the 250-line threshold where at most 11
  may be.

## [0.59.0] - 2026-12-27

### Changed

- `cli/commands/catalogue.py` was 310 lines and is now three: the group (20), the parts
  (204) and the stock with the rate card (144). Same 111 commands. p90 of `src`: 280 lines,
  17 files above the 250-line threshold where at most 11 may be.

## [0.58.0] - 2026-12-27

### Changed

- `cli/commands/report_money.py` was 343 lines and is now three: the money reports (154),
  the machine and condition reports (107) and the sales reports (112). Same 111 commands.
  p90 of `src`: 282 lines, 18 files above the 250-line threshold where at most 11 may be.

## [0.57.0] - 2026-12-27

### Changed

- `cli/commands/billing.py` was 346 lines and is now three: the group (25), booking work
  onto a job (172) and pricing it with the customer's answer (183). Same 111 commands, same
  names. p90 of `src` is 293 lines now, down from 296, with 19 files above the 250-line
  threshold where at most 11 may be.

## [0.56.0] - 2026-12-27

### Changed

- `cli/commands/report.py` was 350 lines and is now four modules: the group with the tax
  and crash reports (84), the floor reports (104), the value reports (119) and the stock and
  warranty reports (85). Nothing was renamed and no command moved: the reference still lists
  the same 111 commands, and the surface tests say so. The measurement that prompted it:
  p90 of `src` file sizes was 310 lines against a 250-line threshold, with 21 files above it
  where at most 11 may be.

## [0.55.0] - 2026-12-27

### Added

- `report revenue --as-of YYYY-MM-DD`, so a quarter that ended in March is asked about
  rather than waited for. The window ends on the date; paid and owed are still the bills'
  current figures, which the help says out loud.

## [0.54.0] - 2026-12-27

### Added

- `report overdue --as-of YYYY-MM-DD`: a bill that is not late today may have been late last
  month, and the report can now be asked that question. Same date reader as the ageing
  report and the collections board.

## [0.53.0] - 2026-12-27

### Added

- `report aging --as-of YYYY-MM-DD`, so the ageing report can be asked about a past day the
  way the collections board already could. The date is read by one function,
  `as_of_moment` in `specs/calendar.py`, which the board and the report both call - two
  reports cannot disagree about what "as of the 4th" means.

## [0.52.0] - 2026-12-27

### Added

- The same guard with a shop in the database: a customer, a site, a model, a unit and a job
  are seeded once, then every command runs against it. The empty-database pass exercises the
  refusals; this one exercises the success paths, and it found no command that crashes.

## [0.51.0] - 2026-12-27

### Fixed

- An import file that could not be read crashed the command. A spreadsheet saved in
  latin-1 answered `internal_error` with a reference number, and a row with one stray comma
  did the same - both are ordinary operator mistakes that deserve a sentence. One reader now
  serves all six imports: a file that is not UTF-8, a file that is not a readable CSV, a
  file with no header, and a row with more values than the header each answer a usage error
  naming the file and, where it can, the row.

## [0.50.0] - 2026-12-27

### Added

- `tests/test_every_command_answers.py`: every command, run once with the least argument
  list the parser will accept - built from the parser itself, so a new command is covered
  the moment it is registered - against a fresh database. Each has to answer with a
  documented status and a machine-readable reason, and an `internal_error` fails the test.
  Commands that ask for confirmation get `--yes`, and `serve` is left to its own test,
  which starts it, reads `/health` and stops it with SIGTERM.

  The guard found no broken command in this repository: 110 commands, 110 answers. It was
  proved to catch one by making `CustomerService.list` raise, which produced the
  `internal_error` the test refuses.

## [0.49.0] - 2026-12-27

### Changed

- "Payment plus credit closes the bill" was written at the three places that decide an
  invoice's state - paying, crediting and refunding - and a rule in three places is three
  chances to disagree. It is `Invoice.settled_by` now, and a test pins the three cases.

## [0.48.0] - 2026-12-27

### Fixed

- `report tax` counted a credit note by the date the note was written and the invoice it
  came off by the date the invoice was issued. A bill from last quarter credited today
  therefore counted its credit and not its charge, and the net came out at -2.53 for a shop
  that had charged nothing in the period. Both sides are anchored to the invoice's issue
  date now, so the report answers one question: the tax on the bills of this period, less
  what was credited off those bills.

## [0.47.0] - 2026-12-27

### Changed

- `serve` stops on SIGTERM instead of dying on it. A container stops a service with
  SIGTERM, and an unhandled signal is exit 143 with the socket closed by the kernel and a
  log that says nothing about why; the handler unwinds the loop, stops the server, writes
  `stopped`, and exits `0`. A test starts the process, waits for `/health`, sends SIGTERM
  and asserts the clean stop.

## [0.46.0] - 2026-12-27

### Changed

- The release guard asks git's diff instead of reading `git status`: `update-index
  --refresh`, then `diff --quiet` and `diff --cached --quiet`, both of which exit non-zero
  when there is anything to answer for, plus an explicit check for untracked files. Parsing
  a status paragraph is how a tag lands on a tree with uncommitted work. Three tests: a
  file edited back to its old size and timestamp, staged work, and an untracked file - each
  one refuses the tag.

## [0.45.0] - 2026-12-27

### Fixed

- `export` wrote its CSV straight into the target file, so a failure halfway left a file
  with a header and some rows that looks exactly like a complete export. It writes beside
  the target and swaps it in with a rename now, and a failure removes the partial file and
  reports `could not write the export`. A test makes the swap fail and asserts nothing is
  left behind.

## [0.44.0] - 2026-12-27

### Fixed

- `backup restore` wrote the backup over the live database in place, so a write that failed
  halfway left a truncated database and no way back - the one operation whose whole purpose
  is to make a failure recoverable. It writes beside the database, flushes and syncs, and
  swaps it in with a rename; a failure removes the half-written copy and leaves the live
  database exactly as it was. A test makes the swap fail and asserts the customer is still
  there and nothing is left behind.

## [0.43.0] - 2026-12-27

### Added

- The exit-status contract, read from a real process: an empty listing and an overdue
  report with nothing in it answer `1`, a missing record, a rejected field and a missing
  work order answer `2`, and `--version` answers `0`, each with the machine-readable
  document on stderr. The status is the interface, and until now it was only tested through
  the function.

## [0.42.0] - 2026-12-27

### Added

- `python -m cogwright`. The package had no `__main__.py`, so the module form of the
  console script did not exist at all: the interpreter answered `No module named
  cogwright.__main__` with status 1, which is neither the documented status of the command
  nor a status anyone can act on. It now hands the command's own status back, and a test
  runs a failing command through both `python -m cogwright` and `python -m
  cogwright.cli.main` and asserts the documented `2`.

### Verified

- The installed script (`cogwright` on PATH) returns `2` for the same failing command, and
  the container's `ENTRYPOINT` is that script, so the image keeps the status. The
  `HEALTHCHECK` is a `urllib` probe that exits `1` on a non-200 answer; it does not read a
  command's status and does not swallow one.

## [0.41.0] - 2026-12-27

### Added

- A receipt spread across two bills where the older one carries a credit note: the older
  bill takes only what it still needs, the newer one takes the rest, and the note is not
  paid twice. The allocation already used the net balance - the test is what holds it.

## [0.40.0] - 2026-12-27

### Added

- The console script declaration is pinned: `cogwright` on PATH has to be
  `cogwright.cli.main:main`, the same function the tests run. Checked by hand against the
  installed script as well - `cogwright --db <file> doctor` counts itself under `doctor`,
  which is the defect 0.38.0 fixed, seen from the outside.
- Double billing is refused: a second `billing invoice` on the same job answers "an invoice
  follows the release of the unit". Verified rather than assumed; the check is in the suite
  already and this records that it was read.

## [0.39.0] - 2026-12-27

### Added

- `tests/test_console_entry.py`: a real process per command group (`python -m
  cogwright.cli.main <group> --help`) and one real run that writes a counter and reads the
  label back out of the database. Every other test calls `invoke()` with an argument list,
  and twice that difference hid a defect the whole suite was blind to - a command counted
  as `none`, and before that a counter written to the wrong file. Any difference between
  the function and the entry point is a defect, and this is what would show it.

## [0.38.0] - 2026-12-27

### Fixed

- Every command run from the console entry point was counted under the metric label
  `none`. `main()` passes no arguments to `invoke`, and the label was read from the argument
  list alone, so the name of the command lived in `sys.argv` where nothing looked. The label
  falls back to `sys.argv` now, and a test runs `main()` with a real argument list and
  asserts the counter says `doctor`. This is the second time the same gap - tests that pass
  their arguments while the real entry point does not - hid a defect in this file.

## [0.37.0] - 2026-12-27

### Fixed

- A bill that had been credited could still be voided. The void excluded the invoice from
  "tax invoiced" while its credit note stayed in "tax given back", so `report tax` netted
  out to a negative figure on a bill nobody was ever charged for. Voiding an invoice with
  credit notes is now refused - credit the rest instead, which is the document the customer
  already holds - and the tax report ignores notes on void invoices, so a database written
  before this rule still reads correctly.

### Added

- The refund/credit interaction, in both orders: refund then credit (the bill settles and
  the note carries its share of tax), credit then refund (the money went back, so the bill
  is owed again), and a refund with no note (the transfer is not a tax event, so the tax
  stays where it was). All three agreed with the reports before the void fix; the tests are
  what keeps them agreeing.

## [0.36.0] - 2026-12-27

### Changed

- "How many days late is this invoice" was written twice - once in the ageing report, once
  in the collections board - and two copies of a money rule drift. It is one function now,
  `days_past` in `domain/report_types.py`, beside the bucket it feeds.

### Added

- A test that puts the ageing report and the collections board on the same bill at 0, 1,
  10, 30, 31, 45, 61, 90, 91 and 200 days past due and makes them agree on the bucket, the
  count and the money. They agreed before the change as well; the point is that they cannot
  stop agreeing without a failure.

## [0.35.0] - 2026-12-27

### Changed

- Audit of the day's four money fixes for tests that had pinned the wrong number - a test
  that asserts a wrong figure is worse than no test, because it defends the defect. Read
  every expectation in `test_credit_notes`, `test_reports`, `test_statements`,
  `test_collections` and `test_billing_cli` that names a figure, against the rule each one
  is supposed to hold. Result: none of them pinned a wrong number. The credit-note tax
  tests asserted figures that divide evenly, the overdue test had no figure to be wrong,
  and the rounding tests were on the corrected side already. The new tests written with
  each fix are the ones that carry the old and new numbers.

## [0.34.0] - 2026-12-27

### Changed

- `report labour` says what it counts: hours recorded in the window at the rate captured on
  each line, whether or not the bill has gone out. It is not billed revenue, and the help
  and the docstring said "charged value", which reads as money that has been invoiced. The
  choice is pinned by a test: hours worked are reported before the bill exists.

## [0.33.0] - 2026-12-27

### Fixed

- Two reports computed the same money rule two different ways. `report jobs` truncated
  hours times rate, `report labour` rounded it through a float, and the domain rounds half
  up at the minor unit - so one labour line could be 50 minor units in one report and 51 in
  the other. The arithmetic is written once, as `LABOUR_AMOUNT` in the report queries, in
  integer form that matches `LabourLine.amount`, and a test books 0.50 hours at 1.01 to
  pin the half-up rounding in both reports.

## [0.32.0] - 2026-12-27

### Added

- An agreement test across the money reports: one bill through a payment, a credit and a
  void, with the statement, the receivables buckets, the revenue report and the tax report
  all asked what is owed. They agree - the view holds - and the file is in the guard
  register, so the agreement cannot quietly stop being true.

## [0.31.0] - 2026-12-27

### Changed

- `report jobs` said "revenue and margin per job", but the money it shows is what was
  booked to the job - hours at the rate card, parts at their selling price - not what was
  invoiced. An unbilled job therefore looked like revenue. The help and the docstring say
  what the columns are now, and point at `report revenue` for the billed figure.

## [0.30.0] - 2026-12-27

### Changed

- `report revenue` says what its columns mean. The window selects bills by issue date;
  `paid` is everything paid against those bills whenever it was paid, and `outstanding` is
  what is still owed on them now. The old one-line help let an operator read `paid` as
  "money received in the window", which it is not, and a money report nobody can read
  correctly is a report that gets misquoted.

## [0.29.0] - 2026-12-27

### Fixed

- The tax on a credit note was rounded from that note's own amount, so a bill credited in
  pieces gave back a few minor units less tax than it charged - 1591 against 1592 on a bill
  credited in ten parts - and no report explained the residue. Each note now carries the
  difference between the tax on everything credited so far and the tax on everything before
  it, so the last note absorbs the rounding and the pieces add up to the bill exactly.

## [0.28.0] - 2026-12-27

### Changed

- The duplication report stays red, and the reasons are recorded here with numbers rather
  than hidden behind a moved threshold. On `src`: 691 blocks compared, 382 exact pairs, 6
  near-duplicates, 89 command-shape pairs. Of the 382 exact pairs, 355 are one-line
  service accessors on `Runtime` and similar getters whose bodies become identical once
  every name is erased - a property of the measurement, not copied logic - and 27 are
  command wrappers that differ only in the service they call. The 6 near-duplicates are
  the `Money` and `Hours` operator pairs, three row mappers, and two ageing-bucket
  functions that bucket different things (days open against days overdue) with different
  bounds. None of them is a module to merge or a name to shorten.

### Fixed

- One real duplicate, found while reading that list: `cli/main.py` kept its own copy of
  the settings lookup that `cli/main_support.py` already provides, and nothing called it.
  It is gone; the one that remains is the one the commands use.

## [0.27.0] - 2026-12-27

### Added

- A statement guard: a voided invoice leaves no debt and no invoice line on the customer
  statement. Audited rather than assumed - the statement already skipped void invoices, and
  the test now holds it there.

## [0.26.0] - 2026-12-27

### Fixed

- `report overdue` answered `total - paid` from the invoice row, so a job credited down
  still appeared as money the customer owed in full. It reads `invoice_balances` now - the
  one place the balance rule lives - excludes void, credited, draft and paid invoices
  explicitly, and only lists rows with something still owed. The test that pins it: an
  invoice of 125.38 with 25.38 paid and 40.00 credited reports 60.00 owed, where it used to
  report 100.00.

## [0.25.0] - 2026-12-27

### Added

- `tests/guards.json`, the guard register: the named guards each guard file must keep, and
  the floor on the number of test functions. `scripts/guards.py` reads it,
  `tests/test_suite_shape.py` enforces it on every run, and `scripts/release.py` refuses to
  tag when a guard file is gone, a named guard is gone, or the suite is smaller than the
  floor. A release can no longer carry fewer tests than the one before it, which is the one
  thing a green test run could not previously see.

## [0.24.0] - 2026-12-27

### Fixed

- Incident, recorded as the release rules require: 0.23.0 replaced
  `tests/test_docs_examples.py` instead of extending it, so the runbook guards and the
  README command-table check disappeared while every gate stayed green - a deleted test is
  invisible to a test run. They are restored, the walkthrough checks are added alongside
  them, and `tests/test_suite_shape.py` now fails if either guard file loses a named guard.
  The tag was not moved.

## [0.23.0] - 2026-12-27

### Fixed

- The labour rate card held one rate per class, so a shop billing in two currencies could
  not price both: setting the standard rate in dollars refused every job priced in pounds,
  and the README walkthrough - an EGP customer and a USD rate - failed at `billing labour`.
  The card is now keyed by class and currency (migration 19 rebuilds `labour_rates`), each
  job is charged at the rate set in its own currency, and a missing rate says which class
  and which currency are missing instead of blaming a mismatch. `catalogue rate-set` takes
  `--currency`, and `catalogue rate-list` filters by it.
- The README walkthrough is executed by `tests/test_docs_examples.py`, line for line,
  through the same entry point an operator uses. It was the only documented flow nothing
  ran, which is how it stayed wrong.

## [0.22.0] - 2026-12-27

### Added

- `docs/commands.md`, generated from the command tree by `scripts/commands_doc.py` (with a
  `--check` mode), and `tests/test_cli_surface.py`, which holds the two together: every
  documented command resolves in the parser, every command the parser accepts is
  documented, every documented command answers `--help` through the real entry point, and
  every `cogwright ...` the changelog tells an operator to type is a command that exists.
  A documented command missing from the parser - the gap this closes - fails three of
  those tests.

  The reference covers all 111 commands.

## [0.21.0] - 2026-12-27

### Added

- `scripts/release.py`, the only route to a tag. It refuses a dirty tree, a version the
  package or the newest changelog entry does not declare, a tag that already exists, and
  any red gate - the full test suite, lint, format, types and the security rules. It runs
  the gates itself, so a tag cannot be made on a tree nobody checked, and `--dry-run`
  checks everything and tags nothing. Eight tests cover each refusal and the clean path.

### Changed

- The security rules moved into ruff's `S` set in `pyproject.toml`, so lint has one
  configuration and the repository one dependency list. `scripts/` keeps the three rules
  that only make sense for an operator tool, with the reason recorded beside them.

## [0.20.0] - 2026-12-27

### Changed

- The static security scan is ruff's `S` rule set, configured in `pyproject.toml` beside
  the rest of the lint rules, instead of a second scanner run from CI. Same rules, one
  configuration, one dependency list, and the CI step stays blocking. Tests keep the four
  rules that only make sense there (`S101` asserts, `S108` temporary paths, `S310` a server
  they just started, `S603` running the CLI), scoped to `tests/` with the reason recorded.
- `Tooling.is_calibrated_on` no longer asserts that a due date exists; a record with a
  calibration date and no due date now answers "not calibrated", which is what the
  docstring always said it should.

## [0.19.0] - 2026-12-27

### Added

- A duplication report in CI (`scripts/duplication.py`) that prints every figure it
  computes - blocks compared, filtered, exact pairs, near-duplicates and command-shape
  pairs - and names the two functions behind each one. The step is informational: it is
  marked `continue-on-error`, so the build does not stay red on a number everyone already
  knows is red, and the thresholds in the script are the project's own and are not moved
  to make the build green. Tests, lint, types and the security scan stay blocking.

  Current figures on `src`: 691 blocks compared, 93 filtered, **382 exact pairs**, 6
  near-duplicates, 89 command-shape pairs. The exact pairs are the thin command wrappers
  that share a body by design; the number is red on purpose and stays visible.

## [0.18.0] - 2026-12-27

### Fixed

- The command counter and the crash record were written to the database the environment
  named, not the one the command used, so `cogwright --db /srv/cogwright.db doctor` counted
  itself in `./cogwright.db` and `/metrics` served from the operator's file never carried
  the run. Both now use the settings the invocation resolved, and `--version` and `--help`
  still create no database just to count themselves.
- A metric label took the first two arguments that were not flags, so an option's value
  became part of it: `--db /srv/cogwright.db customer list` was labelled with a filesystem
  path. The label is now resolved against the command tree, and an option's value is
  never read as a command.

### Added

- Project packaging with a single version source, console entry point and pinned
  development toolchain.
- Continuous integration: lint, format check, strict type check, test matrix across
  Python 3.10 to 3.12 and three operating systems, and a dependency audit.

## [0.17.0] - 2026-12-27

### Fixed

- Two dead ends in the money flow. Work booked after the customer accepted the price could
  never be billed, because a revision was only allowed while the job was diagnosed or
  quoted, even though the refusal said to issue one: a revision may now be issued until the
  job is billed. And voiding an invoice left the job stuck in invoiced for ever, unable to
  be re-invoiced and unable to close against a void balance: the job now goes back to
  released, and the close rule reads the newest invoice that is not void.

## [0.16.0] - 2026-12-27

### Fixed

- `work-order move` could claim `quoted`, `approved` and `invoiced` by hand, with no
  quotation, no acceptance and no invoice behind them: a job could be approved without the
  customer agreeing, and a closed job could be closed against nothing. Those three states
  are now reached only by `billing quote`, `billing accept` and `billing invoice`, and the
  close rule refuses a job that has no invoice at all instead of returning quietly.

## [0.15.0] - 2026-12-27

### Fixed

- A credit note now gives back its share of the tax. It reversed the gross and left the
  tax untouched, so `report tax` claimed tax that had already been credited. The share is
  stored on the note, backfilled for the notes already in the file, and netted in the new
  `report tax`.

## [0.14.0] - 2026-12-27

### Fixed

- Every money reader forgot credit notes. A bill credited in full still counted against
  the customer's credit limit, still sat on the collections board and still showed in the
  receivables report, because the subtraction was written in five queries and each one
  said `total - paid`. The arithmetic now lives in one view, `invoice_balances`, and the
  credit limit, the receipt allocation, the collections board, the ageing report and the
  revenue report all read it.

### Added

- Interaction tests that build an invoice with a credit note, a payment, a refund and a
  void, then ask every surface for the same number.

## [0.13.0] - 2026-12-27

### Added

- Error reporting that is wired, not configured: `COGWRIGHT_SENTRY_DSN` is read when a
  command runs, the crash handler sends the event with the command and the actor, and the
  local crash log stays the default for a shop that sets nothing. `sentry-sdk` is a normal
  dependency and the path is tested with a transport that records instead of posting.

## [0.12.0] - 2026-12-27

### Added

- Crashes are stored, not only logged: an unexpected failure writes a row under the
  reference it prints, and `report crashes` lists them with the command, the message and
  the actor. The writer is the command line's last-resort handler; the reader is the
  operator the next morning.

## [0.11.0] - 2026-12-27

### Added

- Receiving an order now carries the cost the supplier charged into the catalogue, with
  the change recorded against the part. A price rise that never reaches the catalogue is
  a margin that disappears quietly.

## [0.10.0] - 2026-12-27

### Added

- Purchasing: suppliers, orders placed on them at the catalogue's cost, and the delivery
  that puts the parts on the shelf. A delivery is received once, and a cancelled order
  moves no stock.

## [0.9.0] - 2026-12-27

### Added

- Stock counts are records, not only audit lines: each one is stored with the shelf it
  started from, what was counted, the difference and the reason, and
  `report stock-counts` lists them worst difference first.

## [0.8.0] - 2026-12-27

### Added

- Stock counts: the shelf set to what a physical count found, with the difference and the
  reason recorded against the part, so a stock figure can be trusted or explained.

## [0.7.0] - 2026-12-27

### Added

- Un-booking hours: the correction a shop makes most often, recorded with the technician,
  the hours, the money and the reason, and refused once the customer has accepted the
  price.

## [0.6.1] - 2026-12-27

### Fixed

- The package reported `0.1.0` through five releases, so `--version`, `doctor` and the
  built distribution all quoted a version that did not exist. The version now follows
  the changelog, and a test fails when they drift apart.

## [0.6.0] - 2026-12-27

### Added

- Collections: a receivables board that names the invoice, its age and the notice it has
  earned, and a chase log the database refuses to write twice for the same rung.
- Receipts: one payment spread over the oldest invoices an account owes, in one
  transaction, refused when it is larger than the debt.
- Credit notes with a reason, and refunds for the money a credit note owes back on a
  settled invoice. A payment after a credit now reaches `paid`, which it could not before.
- Statements of account: every invoice, payment, credit, refund and notice in order with
  a running balance and an opening balance for a period.
- A credit limit per account, checked before every invoice, and a job that cannot be
  closed while its invoice still owes money.
- Un-fitting: a part taken back off a job onto the shelf with a reason, refused once the
  customer has accepted the price.

### Removed

- The optional Sentry reporter. Without a DSN it wired nothing and with one it needed an
  extra nobody installs. An unexpected failure now exits `2` with a reference the
  operator can quote and the traceback in the log.

## [0.5.0] - 2026-12-27

### Added

- A health and metrics surface (`cogwright serve`) with the container probe and the
  Prometheus scrape in `docker-compose.yml` as its consumers, and a CI job that fails the
  build when either endpoint stops answering.
- Optional error reporting through a Sentry DSN, with the command and the actor attached
  to a crash and modelled refusals left out.

## [0.4.0] - 2026-12-27

### Added

- Condition monitoring: vibration, temperature, runout and winding-resistance readings
  judged against published thresholds, a trend per measurement, the units that have gone
  quiet, and exposure per customer.
- CSV import for customers, sites, units, jobs and condition readings, each all or none.
- Quotation export, the margin of each job, the ageing of the money owed, and parts
  priced under their own cost.

## [0.3.0] - 2026-12-27

### Added

- The instrument register with calibration windows, and a release gate that refuses a job
  measured with a lapsed instrument.
- Verified backup, verify and restore, and CSV export for the core entities.
- The maintenance-due report, from meter readings and the model's service interval.

## [0.2.0] - 2026-12-27

### Added

- The parts catalogue, the labour rate card, quotations, invoices and payments.
- Reports for work in progress, turnaround, margin, stock, warranty exposure and revenue,
  exposed on the command line.

## [0.1.0] - 2026-12-27

### Added

- Initial repository scaffolding.
