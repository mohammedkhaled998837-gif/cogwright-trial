# Command reference

Generated from the command tree by `scripts/commands_doc.py`; do not edit by hand. Every
line here is a command the parser accepts, and `tests/test_cli_surface.py` fails if this
file and the parser ever disagree.

| Command | What it does |
| --- | --- |
| `cogwright backup create` | Write a verified copy of the database. |
| `cogwright backup restore` | Replace the database with a verified backup. |
| `cogwright backup verify` | Check a backup file without writing anything. |
| `cogwright billing accept` | Accept the open quotation and approve the work. |
| `cogwright billing close-month` | Close YYYY-MM to new postings. Later corrections keep their own dates. |
| `cogwright billing credit` | Credit part or all of an invoice, with the reason written down. |
| `cogwright billing decline` | Decline the open quotation and cancel the job. |
| `cogwright billing invoice` | Bill the accepted quotation for a released job; `--dry-run` previews it. |
| `cogwright billing invoices` | List invoices, newest first; `--since/--until` window it by issue date, `--customer` narrows it to one account, `--unpaid` to the bills still owed, `--overdue` to the late ones, `--sort` orders it and `--min-amount` floors it. |
| `cogwright billing labour` | Book hours against a job at the rate card. |
| `cogwright billing lines` | Show the labour and parts booked to a job. |
| `cogwright billing part` | Fit a part to a job, taking it off the shelf. |
| `cogwright billing pay` | Record a payment against an invoice. Use `--on YYYY-MM-DD` for the actual day and `--reference` to prevent a duplicate payment or receipt. |
| `cogwright billing quotations` | Show every revision of a job's quotation. |
| `cogwright billing quote` | Price the booked work and issue it as a new revision. |
| `cogwright billing terms` | Re-make a bill's terms while it is open: `--days` sets how long from issue it is due, and a settled or void bill refuses. |
| `cogwright billing receipt` | Book one payment against the oldest invoices the account owes. The same `--on` and `--reference` options apply as for `pay`. Use `--dry-run` to see the split first. |
| `cogwright billing refund` | Pay money back against an invoice the customer already settled. |
| `cogwright billing supplement` | Issue a supplementary bill for an extra charge on a paid or part-paid job. |
| `cogwright billing unbook` | Take wrongly booked hours off a job. |
| `cogwright billing unfit` | Take a part back off a job and put it on the shelf. |
| `cogwright billing void` | Void an unpaid invoice; `--dry-run` previews what it clears. |
| `cogwright billing write-off` | Give up on money the shop has stopped expecting, whole or in part. |
| `cogwright catalogue count` | Set the shelf to a physical count, recording the difference and why. |
| `cogwright catalogue raise-prices` | Raise every active part price by a whole percent in one transaction; `--class` limits it to one family, and a run that finds nothing to raise refuses rather than reporting zero parts changed. |
| `cogwright catalogue part-add` | Add a part to the catalogue. |
| `cogwright catalogue part-list` | List catalogue parts. |
| `cogwright catalogue part-show` | Show one part by sku. |
| `cogwright catalogue part-update` | Change a part's price, description or availability. |
| `cogwright catalogue rate-list` | Show the whole rate card. |
| `cogwright catalogue rate-set` | Set the hourly rate for a labour class, in one currency. |
| `cogwright catalogue stock` | Move stock by a signed quantity. |
| `cogwright catalogue supersede` | Point an old part at its replacement and deactivate it. |
| `cogwright collections board` | List open invoices oldest first, with the notice each one has earned; `--due-only` keeps the ones a notice is waiting on, `--by-customer` adds the board up per account. |
| `cogwright collections chase` | Record the collections notice an invoice has earned. |
| `cogwright collections history` | Show the notices already sent about one invoice. |
| `cogwright condition history` | Show the readings recorded for a unit, newest first. |
| `cogwright condition record` | Record one condition reading against a unit. |
| `cogwright condition stale` | Monitored units whose newest reading is older than --days. |
| `cogwright condition status` | Units whose latest readings reach alert or alarm. |
| `cogwright condition trend` | How one measurement has moved on a unit, oldest reading first. |
| `cogwright customer create` | Create a customer account. |
| `cogwright customer credit-limit` | Set or remove the credit limit on an account. |
| `cogwright customer delete` | Delete an account that has no sites. |
| `cogwright customer list` | List customer accounts, ordered by code; `--with-balance` adds what each owes, `--min-owed` floors it. |
| `cogwright customer show` | Show one account by code or id. |
| `cogwright customer reminder` | The bills one account has let go past its due date, with what is still owed and the total; `--json` for the machine form, `--letter` for a letter to send. |
| `cogwright customer statement` | Show everything that moved money on one account, with a running balance; `--since`/`--until` window it, `--as-of` reads it as it stood on a past day, `--to` writes it to CSV. |
| `cogwright customer update` | Change the mutable fields of an account. |
| `cogwright doctor` | Check the database, the schema, the audit chain and the money totals. |
| `cogwright equipment history` | Every job opened on one machine, newest first. |
| `cogwright equipment model-list` | List registered models, ordered by model code. |
| `cogwright equipment model-register` | Register a manufacturer's model and its service interval. |
| `cogwright equipment service-due` | Show when the next service falls due for a unit. |
| `cogwright equipment unit-meter` | Record a running-hour meter reading. |
| `cogwright equipment service-soon` | Units whose next service falls inside the next so many running hours, the most overdue first; `--hours` sets the window. |
| `cogwright equipment warranty-ending` | Units whose warranty runs out inside the window, soonest first; `--days` sets the window in the shop's calendar, `--by-site` groups them per address. |
| `cogwright equipment unit-list` | The unit register: every machine with its tag, its site, its status and its meter; `--site` narrows it to one address. |
| `cogwright equipment unit-register` | Register one serialised unit at a site. |
| `cogwright equipment unit-show` | Show one unit by serial number. |
| `cogwright equipment unit-status` | Move a unit to another status. |
| `cogwright export book` | Write the entity to a CSV file or to standard output. |
| `cogwright export book-months` | Write the entity to a CSV file or to standard output. |
| `cogwright export condition-readings` | Write the condition readings to CSV; takes `--since/--until` on the day of the reading. |
| `cogwright export credit-notes` | Write the entity to a CSV file or to standard output. |
| `cogwright export refunds` | Write the refunds, with their reasons, to CSV. |
| `cogwright export all` | Write every entity into its own CSV under one directory. |
| `cogwright export aging` | Write the per-account ageing figures to CSV. |
| `cogwright export revenue` | Write the month-by-month revenue figures to CSV. |
| `cogwright export revenue-quarters` | Write the quarter-by-quarter revenue figures to CSV. |
| `cogwright export chases` | Write the month-by-month chasing figures to CSV. |
| `cogwright export collection-months` | Write the month-by-month wait to be paid to CSV. |
| `cogwright export wip-technicians` | Write the open jobs per technician to CSV. |
| `cogwright export labour-rate-classes` | Write the hours and value per rate class to CSV. |
| `cogwright export wip-sites` | Write the open jobs per site to CSV. |
| `cogwright export maintenance-models` | Write the units coming due per model to CSV. |
| `cogwright export warranty-models` | Write the covered work per machine model to CSV. |
| `cogwright export close-years` | Write the bills and what they came to, year by year, to CSV. |
| `cogwright export tax-sites` | Write the tax charged per site to CSV. |
| `cogwright export labour-technicians` | Write the hours and value per technician to CSV. |
| `cogwright export condition-models` | Write the monitored units per machine model to CSV. |
| `cogwright export reorder-list` | Write the parts at or below their reorder point to CSV. |
| `cogwright export rework-sites` | Write the releases and the returns per site to CSV. |
| `cogwright export rework-technicians` | Write the releases and the returns per technician to CSV. |
| `cogwright export labour-months` | Write the hours booked and what they were worth, month by month, to CSV. |
| `cogwright export repeat-fault-codes` | Write the fault codes and how often they came back to CSV. |
| `cogwright export service-due-units` | Write every machine with the hours left before its next service to CSV. |
| `cogwright export condition-months` | Write the condition readings month by month to CSV. |
| `cogwright export parts-usage` | Write the parts the jobs used, what they cost and what they earned, to CSV. |
| `cogwright export site-money` | Write the bills and what is still owed at each address to CSV. |
| `cogwright export repeat-fault-units` | Write the machines and how many of their faults came back to CSV. |
| `cogwright export condition-kinds` | Write what the shop measures and how far the readings run, to CSV. |
| `cogwright export quote-months` | Write the quotations issued each month to CSV. |
| `cogwright export invoice-months` | Write the bills raised each month to CSV. |
| `cogwright export labour-days` | Write the hours booked each day to CSV. |
| `cogwright export tool-usage` | Write every instrument with the readings taken on it to CSV. |
| `cogwright export aging-sites` | Write the debt spread over the ageing buckets at each address to CSV. |
| `cogwright export credit-months` | Write the credit notes raised each month to CSV. |
| `cogwright export refund-months` | Write the money paid back each month to CSV. |
| `cogwright export write-off-reasons` | Write the money given up, grouped by why, to CSV. |
| `cogwright export quote-states` | Write the quotations grouped by what became of them to CSV. |
| `cogwright export technician-months` | Write the hours each technician booked, month by month, to CSV. |
| `cogwright export site-work` | Write the jobs and the money on each site to CSV. |
| `cogwright export quotes-open` | Write the quotations still waiting on a decision to CSV. |
| `cogwright export job-margin` | Write every job's labour, parts and margin to CSV. |
| `cogwright export customers` | Write the entity to a CSV file or to standard output. |
| `cogwright export invoices` | Write the entity to a CSV file or to standard output. |
| `cogwright export payments` | Write the entity to a CSV file or to standard output; money exports take `--since/--until`. |
| `cogwright export quotations` | Write the entity to a CSV file or to standard output. |
| `cogwright export quotes-customers` | Write the entity to a CSV file or to standard output. |
| `cogwright export recoveries` | Write the entity to a CSV file or to standard output. |
| `cogwright export recovery-months` | Write the entity to a CSV file or to standard output. |
| `cogwright export refund-reasons` | Write the entity to a CSV file or to standard output. |
| `cogwright export cash` | Write the month-by-month cash figures to CSV. |
| `cogwright export cash-weeks` | Write the week-by-week cash figures to CSV. |
| `cogwright export credit` | Write the accounts' credit limits and headroom to CSV. |
| `cogwright export sites` | Write the entity to a CSV file or to standard output. |
| `cogwright export stock` | Write the entity to a CSV file or to standard output. |
| `cogwright export stock-classes` | Write the entity to a CSV file or to standard output. |
| `cogwright export stock-counts` | Write the physical counts to CSV; takes `--since/--until` on the day of the count. |
| `cogwright export tools` | Write the entity to a CSV file or to standard output. |
| `cogwright export warranty` | Write the entity to a CSV file or to standard output. |
| `cogwright export units` | Write the entity to a CSV file or to standard output. |
| `cogwright export wip-customers` | Write the entity to a CSV file or to standard output. |
| `cogwright export work-orders` | Write the entity to a CSV file or to standard output. |
| `cogwright export write-off-months` | Write the entity to a CSV file or to standard output. |
| `cogwright export write-offs` | Write the entity to a CSV file or to standard output. |
| `cogwright import condition-readings` | Import condition readings. |
| `cogwright import customers` | Import a customer list. |
| `cogwright import parts` | Import a parts price list. |
| `cogwright import sites` | Import a site list. |
| `cogwright import units` | Import a unit register. |
| `cogwright import work-orders` | Open a batch of jobs. |
| `cogwright purchase cancel` | Cancel an order that has not arrived. |
| `cogwright purchase order` | Place an order for parts at the catalogue's cost. |
| `cogwright purchase orders` | List orders, newest first. |
| `cogwright purchase receive` | Take delivery of an order, putting every line on the shelf. |
| `cogwright purchase supplier-add` | Register a supplier the shop buys from. |
| `cogwright purchase suppliers` | List the suppliers the shop buys from. |
| `cogwright report aging` | Money owed and money given up on, bucketed by how far past its due date it is; `--as-of` reads a past day, `--by-customer` names the accounts, `--min-total`/`--top` cut that list., `--by-site` reads it per address, `--by-step` puts it on the notice ladder's rungs. |
| `cogwright report all` | Every report in one document. |
| `cogwright report book` | The money book in one screen: owed now, given up and recovered in a window; `--by-customer` names the accounts (capped with `--top N`), `--by-month` reads it month by month., `--by-site` names the address., `--by-quarter`/`--by-year` add the months up. |
| `cogwright report close` | One period in one screen: bills issued, cash taken, refunds, tax, write-offs and recoveries; `--by-customer` reads it per account, `--by-month` reads it one closed month at a time., `--by-site` reads it per address., `--by-quarter`/`--by-year` add the months up. |
| `cogwright report condition` | Condition exposure by customer: units at risk, and units gone quiet; `--by-site` counts it per site, `--by-model` per machine model.; `--top` keeps the worst rows. |
| `cogwright report crashes` | Unexpected failures recorded by the command line, newest first. |
| `cogwright report jobs` | Booked labour and parts per job, and the margin on that work; `--by-customer` adds the jobs up per account and `--top` caps that view., `--by-month` reads the margin month by month, `--by-quarter`/`--by-year` add the months up., `--by-site` reads it per address. |
| `cogwright report morning` | The five figures an operator needs before opening anything else. |
| `cogwright report maintenance` | Units whose next service falls due within a number of running hours; `--within` sets the horizon, `--by-site` adds the units up per site, `--by-model` per model.; `--top` keeps the worst sites. |
| `cogwright report customers` | One line per account: jobs, jobs still open, billed and owed; `--open-only`, `--owing-only` and `--top` narrow it. |
| `cogwright report accounts` | Accounts opened each month and how many were billed in that same month; `--by-year` adds the months up into years, and `--top` keeps the most recent. |
| `cogwright report sites` | The jobs and the money on each site the shop serves, biggest earner first; `--open-only` and `--top` narrow it. |
| `cogwright report fleet` | The machines on the shop's books per model, with the jobs and what was billed against them; `--in-service-only` and `--top` narrow it., `--by-site` reads it per address., `--by-status` counts them by where they are. |
| `cogwright report parts` | Parts fitted: units, charged, cost and margin; `--by-class` reads it per part class, `--by-month` per month, `--by-customer` per account, `--top` keeps the biggest., `--by-site` per address., `--by-quarter`/`--by-year` add the months up. |
| `cogwright report margin` | Parts revenue, cost and margin plus labour; `--loss-making` shows only what lost money, `--by-class` adds the parts up by class, `--top` caps the class table. |
| `cogwright report overdue` | Invoices past their due date with money still owed; `--min-amount` sets a floor, `--by-customer` adds them up per account and `--top` keeps the biggest, `--by-site` reads it per address. |
| `cogwright report quotes` | Quotations still waiting on a decision, soonest expiry first; `--days` limits it to what lapses soon, `--by-customer` adds them up per account, `--top` keeps the biggest, `--by-month` reads the months of pricing with the win rate, `--by-quarter`/`--by-year` add the months up., `--by-site` per address. |
| `cogwright report recoveries` | Money that came back after the shop had given up on it, by account, by age or by month; `--quarter`/`--by-year` add the months up, `--top` keeps the biggest accounts., `--by-site` names the address. |
| `cogwright report chases` | Notices sent each month, with the bills and the money behind them; `--by-customer` splits the effort per account and `--top` keeps the most-chased.; `--by-site` reads it per address., `--by-quarter` adds the months up, `--by-year` adds them up to a year. |
| `cogwright report refunds` | Money given back to customers, with the reason; `--by-reason`/`--by-customer`/`--by-month` group it, `--quarter`/`--by-year` add the months up (or, with `--by-reason`, read each reason per quarter), `--min-amount` sets a floor and `--top` keeps the biggest accounts., `--by-site` names the address. |
| `cogwright report cash` | Money taken in and given back, month by month; `--quarter`/`--by-year` add the months up, `--by-customer` splits them by account, `--top` keeps the biggest payers, `--by-day` counts the till day by day, `--by-week` counts it week by week (with `--by-customer`, per account per week).; `--by-site` reads it per address. |
| `cogwright report credits` | The credit notes the shop has issued, newest first, each with its bill, its account and the reason given; `--since`/`--until` bound the window, `--by-reason` adds them up by the reason given, `--by-customer` by the account that got the money back, `--by-month` by the month it went back in, `--by-quarter`/`--by-year` add the months up. |
| `cogwright report credit` | Each account's open balance against its credit limit, tightest first; `--headroom-below` watches a threshold, `--by-band` adds the accounts up by how much of the limit they have used, `--top` keeps the biggest balances. |
| `cogwright report revenue` | Invoiced, paid and owed per customer; `--limit` caps it to the biggest, `--since`/`--until` window it, `--by-site` for the address, `--by-month` reads it per month, `--by-quarter`/`--by-year` add the months up. |
| `cogwright report labour` | Hours booked per technician and what they were worth; `--days`/`--since` bound the window, `--by-month` reads the months, `--top` keeps the busiest., `--by-site` per address, `--by-rate-class` splits the hours by the rate they were charged at., `--by-quarter` adds the months up. |
| `cogwright report forecast` | Money due to arrive week by week over the next few weeks, counted by the week each bill falls due; `--weeks` widens the window, `--by-customer` reads the same money by the account that owes it, `--by-site` by the address the work was done at. |
| `cogwright report intake` | Jobs taken in each month with the urgent ones counted apart; `--days` or `--since`/`--until` bound the window., `--by-site` puts the intake at an address., `--by-quarter`/`--by-year` add the months up. |
| `cogwright report states` | How many jobs sit in each state; `--by-priority` splits each count by priority., `--by-site` puts the queue at an address. |
| `cogwright report stock` | Shelf value and what is at or below its reorder point; `--below-reorder` shows only those (or, with `--by-class`, only the classes that have one), `--by-class` adds the shelf up by class, `--top` caps the class table. |
| `cogwright report stock-counts` | Physical counts and the differences they found, worst first; `--variances-only` keeps the ones that found a difference, `--min-variance` floors it, `--by-class` adds them up by class., `--by-month` reads the months, `--by-quarter`/`--by-year` add them up. |
| `cogwright report tax` | Tax invoiced, credited back and net; `--by-period`/`--quarter`/`--by-year` break it out by period, `--by-customer` by account, `--by-site` by address, and `--top` keeps the biggest. |
| `cogwright report turnaround` | Average and worst days from opening to release; `--by-customer` and `--by-month` split it by account or by month of release, `--top` caps the account view., `--by-technician` splits it by the people who worked the job, `--by-site` by the address., `--by-quarter`/`--by-year` add the months up. |
| `cogwright report rework` | Releases per technician and how many of those units came back within `--within` days of release (30 by default); `--days` sets the window counted, `--top` caps the list; the average days to the return are shown beside the rate, and `--min-releases` leaves out technicians with too few releases, and `--by-site` reads the same rate per address. |
| `cogwright report cycle` | How long a job sits in each state before it moves on, the state that holds work longest first; `--min-visits` leaves out states seen too few times, `--top` caps the list. |
| `cogwright report collection` | How long the shop waits to be paid, from the day each bill went out: the invoices counted, the average and the worst wait; `--by-customer` puts each account on its own line, with `--min-invoices` and `--top` to keep the ones worth calling, `--by-month` reads the wait month by month, and `--by-quarter`/`--by-year` add the months up with the average weighted by the bills behind it. |
| `cogwright report repeat-faults` | Which fault codes were found again on the same unit within `--within` days (90 by default), worst rate first; `--days` sets how far back findings are read, `--by-model` ranks the machine models instead of the units, `--reorder` lists the parts at or below their reorder point instead, `--by-class` reads the cover per class, and `--top` caps the list. |
| `cogwright report cover` | Which parts will run out first: months of cover at the rate each part is being fitted over `--days` (90 by default), listing only those below `--below` months (2 by default), with what the shelf on hand is worth at cost; `--top` caps the list. |
| `cogwright report unbilled` | The work already done on jobs no invoice has been written for: how many jobs, and what the labour and the parts come to; `--by-state` splits it by what the work is waiting for and `--by-site` by the address holding it, `--by-technician` by whose hours they are. |
| `cogwright report warranty` | What warranty and goodwill work cost the shop, by month or `--by-customer`., `--by-site` names the address, `--by-model` names the machine model., `--by-quarter`/`--by-year` add the months up. |
| `cogwright report wip` | Every open job, oldest first, with its ageing bucket; `--min-days`/`--priority` filter it, `--by-customer` adds it up per account, `--by-site` per address, `--by-technician` names the person carrying it, `--top N` keeps the worst. |
| `cogwright report week` | What happened in the last few days: the till, the bills and the jobs taken in. |
| `cogwright report write-offs` | Money the shop has given up on collecting, bill by bill, account by account, by age or by month; `--quarter`/`--by-year` add the months up, `--top` keeps the biggest accounts., `--by-site` names the address. |
| `cogwright serve` | Serve /health and /metrics until interrupted. |
| `cogwright site create` | Create a site under a customer. |
| `cogwright site list` | List the sites of one customer. |
| `cogwright site show` | Show one site by id. |
| `cogwright tool calibrate` | Record a calibration. |
| `cogwright tool history` | Every calibration recorded for one instrument, newest first, with the day it lapses and who signed for it. |
| `cogwright tool due` | Instruments whose calibration lapses inside the window; `--by-kind` counts them per kind with the serials behind the count. |
| `cogwright tool list` | List the instrument register. |
| `cogwright tool register` | Register an instrument. |
| `cogwright tool retire` | Retire an instrument from service. |
| `cogwright tool uses` | Show which instruments were used on a job, and whether they were in calibration. |
| `cogwright work-order diagnose` | Close the diagnosis stage of a job. |
| `cogwright work-order finding` | Record one intake finding against a job. |
| `cogwright work-order findings` | List the findings recorded on a job. |
| `cogwright work-order history` | What happened to one job, newest first, from the audit trail. |
| `cogwright work-order hold` | Park a job, remembering where it will resume. |
| `cogwright work-order list` | List jobs, newest first. |
| `cogwright work-order move` | Move a job to another state. |
| `cogwright work-order open` | Take a unit into the shop and open a job for it. |
| `cogwright work-order readings` | The condition readings taken under one job. |
| `cogwright work-order resume` | Resume a job that was on hold. |
| `cogwright work-order show` | Show one job by its number. |
| `cogwright work-order tool` | Record an instrument used on a job. |

Writing a file: `export --to` and `customer statement --to` refuse a path that already has a file unless `--force` is given, so a command cannot silently replace a file you keep there.
