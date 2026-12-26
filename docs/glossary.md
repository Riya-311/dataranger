# Glossary

The words DataRanger's docs and reports use, in plain language. Each entry says what the word means, shows it on the data that `dataranger demo` patrols, and links to the page that covers it in depth.

The demo patrols a table of card payments called `demo.payments_daily`. Each row is one payment, with the columns `txn_id`, `customer_id`, `txn_date`, `channel` (`card`, `ach`, `wire` or `p2p`), `category` and `amount`. Next to it are a customers table and the source's own daily counts and sums. The demo starts 60 days before the day you run it, so the dates in your report will differ from anything written here.

A term in *italics* with a link inside an entry has its own entry on this page.

### Calibration

Choosing how close a fix has to come to the source before DataRanger may apply it without a person, using decisions your team has already reviewed. You run `dataranger calibrate` with past `audit.jsonl` files and a `reviewed.csv` that marks each chosen fix right or wrong, and the highest share of wrong fixes you will accept (`--alpha`, 1% by default). It prints the threshold to use, or says there are not enough reviews yet. Until you calibrate, DataRanger uses a threshold calibrated on its own benchmark.

For example, after reviewing the demo report, you list each incident's date in `reviewed.csv` with `right` or `wrong`. You need at least about 300 reviewed incidents to certify a 1% limit, and about 60 for 5%, and those minimums hold only if every reviewed fix was right. With some wrong ones you need more: in the benchmark, a 5% limit took about 130.

See [Getting started](getting-started.md#try-it), [Benchmarks](benchmarks.md).

### Candidate fix

One possible repair for an *[incident](#incident)*, taken from a fixed menu of templates: remove duplicates, reload from the source, rescale amounts, turn the sign of one group, quarantine rows, trim, remap, or leave the data as it is. DataRanger tries every candidate that could explain what went wrong on a copy of the day's rows, then measures how far each result is from the source's *[control totals](#control-totals)*. Your table is never changed in place.

For example, on a demo day where one channel's amounts were loaded 100 times too large, the candidate "divide that channel's amounts by 100" matches the source exactly, while the same fix on every channel would leave a 99% gap.

See [User guide: the patrol loop](guide.md#the-patrol-loop).

### Certified threshold

The largest gap between a fixed day and the source's *[control totals](#control-totals)* that still lets DataRanger apply the fix by itself. The number comes from *[calibration](#calibration)*, which is what "certified" refers to: at that threshold, the share of wrong fixes applied stays under the limit you chose. The patrol console shows it in the box at the top of the report, and every fix is compared against it. You can set it yourself with `patrol --threshold`.

For example, the demo report says "Certified threshold: a fix may differ from the source totals by at most 1.35%." A fix that leaves a day 0.12% away from the source may be applied; one that leaves it 3% away is sent to a person.

See [User guide: the patrol console](guide.md#the-patrol-console).

### Control totals

Numbers the source system publishes about each day of data, so a copy can be checked against them: how many rows there should be (`n`) and what the amounts should add up to (`amount`), for each value of the *[segment](#segment)* column and for the whole day. The whole-day row uses `*` as its segment. They can also include a hash total and other measures that catch errors the count and sum miss. `dataranger totals` can build them from the table your data is loaded from.

For example, on one demo day the control totals have one row each for `card`, `ach`, `wire` and `p2p`, plus a `*` row whose `n` and `amount` cover all four. If the warehouse has a few hundred `card` rows but the `card` row says a few more, the day is short.

See [Getting started](getting-started.md#try-it), [User guide: what reconciliation can and cannot prove](guide.md#what-reconciliation-can-and-cannot-prove).

### Escalate

To hand an *[incident](#incident)* to a person instead of fixing it automatically. DataRanger escalates when no fix comes close enough to the source, when the closest fix is a kind that always needs review, when two fixes match equally well but leave different data, or when one of your *[playbook](#playbook)* rules holds the fix back. The report lists escalations under what needs you, with the evidence, and `--fail-on-escalate` makes the patrol exit with code 2.

For example, in the demo, a day with payments that point to customers who are not in the customers table is escalated, because the only fix for it, setting those rows aside (quarantine), is one a person has to approve.

See [Troubleshooting](troubleshooting.md), [Exit codes and report files](reference.md#exit-codes).

### Incident

One day of the table, or the table as a whole, where at least one check found a problem. Each incident gets a decision: `auto-fixed`, `no action needed`, `escalate`, or `still open`. `incidents.csv` has one row per incident, and `audit.jsonl` keeps the evidence for each.

For example, in `incidents.csv` from the demo, a row with partition `2026-11-24` (your date will differ), problems `duplicate_keys; duplicate_rows; reconcile_gap`, decision `auto-fixed` and action `dedupe` is one incident: a day with repeated payments, fixed by removing the extra copies. A change to the table's columns shows up as an incident with partition `(whole table)`.

See [Exit codes and report files](reference.md#report-files).

### Lateness window

The number of days during which a day that is short of the source's *[control totals](#control-totals)* is treated as still filling in, rather than as broken. You set it with `--lateness-days`. It counts back from the most recent day in the data, not from today's date, because DataRanger has no load time to go by. A newer day that has control totals but no rows at all counts back from yesterday instead. A day inside the window is reported as `still open` and checked again on the next patrol. Too many rows is always reported at once, inside the window or not.

For example, with `--lateness-days 2`, if the latest `txn_date` in the demo table is a Friday, a Thursday that is missing a few `card` payments is still open, while a Monday that is short is reported as an incident.

See [User guide: late-arriving data](guide.md#late-arriving-data).

### Manifest

The table or file that holds the source's *[control totals](#control-totals)*. The word comes from the `patrol` options that point at it, `--manifest-table` and `--manifest-file`. In the dbt pages, "manifest" usually means dbt's own `target/manifest.json` instead, which is a different thing.

For example, `dataranger patrol --manifest-file control_totals.csv ...` reads the demo-style totals from `control_totals.csv`.

See [Getting started](getting-started.md#try-it), [dbt](dbt.md).

### Partition

One day of the table: all rows with the same date in the date column (`--date`). DataRanger checks, fixes and reports each day on its own. This is a different use of the word from a warehouse's physical partitions, though a table partitioned by date lines up with it.

For example, in the demo, every row with `txn_date` equal to one date is one partition. `fixed_version.csv` replaces only the partitions that were fixed.

See [User guide: the patrol console](guide.md#the-patrol-console).

### Playbook

A YAML or JSON file of your team's own rules for when a fix that DataRanger has proven must still go to a person, passed with `--playbook`. A rule can name dates such as the last days of the month, a kind of problem, a table, or a size of change. A playbook can only turn an automatic fix into an *[escalation](#escalate)*, never the other way round.

For example, a playbook with `never_autofix: month_end` and `last_days: 2` makes the demo send any fix on the last two days of the month to a person, and the report names the rule that held it.

See [User guide: your own rules for when to ask a person](guide.md#your-own-rules-for-when-to-ask-a-person).

### Reference table

The table that the main table's lookup column must match, passed with `--ref-table` or `--ref-file`. A row whose lookup value is missing from it is a broken reference.

For example, the demo's reference table is the customers table. A payment whose `customer_id` is not in it is a broken reference.

See [Getting started](getting-started.md#try-it).

### Runbook

A document your team already keeps that says how to fix a kind of data problem, in Word, PDF, Markdown or plain text. With `--runbooks` pointing at a folder of them, DataRanger shows up to three matching sections next to each *[escalated](#escalate)* incident. Runbooks change no decision. A *[playbook](#playbook)* is the separate file whose rules can.

For example, from a clone of the repository, `dataranger demo --runbooks examples/runbooks` shows the "Resolution" section of the sample `finance/payments-duplicates.md` next to an escalated demo day with repeated `txn_id` values, under "From your runbooks".

See [User guide: your runbooks, next to the incident](guide.md#your-runbooks-next-to-the-incident).

### Segment

The column that splits each day into groups with their own *[control totals](#control-totals)*, passed with `--segment`. Totals are checked per group as well as for the whole day, so a problem in one group is not hidden by the others.

For example, the demo's segment is `channel`, so each day is checked for `card`, `ach`, `wire` and `p2p` separately. The demo's customers table also has a column named `segment` (`retail`, `premier`, `small_business`), which has nothing to do with this option.

See [Getting started](getting-started.md#try-it).

### Trailer

The last line of a flat file, or a small file next to it, where the sender writes how many records the file holds and what they add up to. Because the sender wrote it, it is strong evidence for *[control totals](#control-totals)*, and `dataranger totals --from-trailer` can read it.

For example, the sample file `payments_20261101.csv` ends with `TRL,2,35.50`, which says the file holds 2 payments worth 35.50 in total. The demo table has no trailer, so this example comes from the [trailers example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/trailers/), which also has a fixed-width file.

See [User guide: control totals from a flat file's own trailer record](guide.md#control-totals-from-a-flat-files-own-trailer-record).
