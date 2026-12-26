# User guide

## The patrol loop

1. **Detect.** Rules and statistics find nulls, duplicates, schema drift, late partitions, broken references, unit errors, turned signs and silent shifts. No LLM.
2. **Diagnose.** The alerts that fired on a day point to its possible causes. No LLM.
3. **Propose fix.** Every fix that could explain those alerts, from a fixed menu of templates (dedupe, backfill, quarantine, turn a sign, patch). No LLM in a patrol; the benchmark also tries a language model as the proposer and measures how it does.
4. **Verify.** [pipeverify](https://github.com/akshaysharma1088/pipeverify) checks the fix against source data, on a copy.
5. **Gate.** Proven and low risk: applied as a new version, never an overwrite. Anything else: escalated.
6. **Report.** Every detection, fix and decision lands on a live dashboard and an audit log.

## The patrol console

Every patrol writes one self-contained page that answers a data team's morning question: what broke, what DataRanger fixed, and what needs a person.

![DataRanger patrol console](https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/patrol-console.png)

- **The trail** across the top shows every daily partition on the patrol. Yellow diamonds need you, solid green markers were fixed and proven against the source, hollow ones were checked and left alone.
- **The queue** lists incidents by what they need from you.
- **The evidence view** shows what fired, the partition next to its source totals, and every fix DataRanger tested on a copy, with its gap to the source against the certified threshold. Above, two copies of re-sent rows disagree: keeping the first copy would leave a 0.12% gap, so DataRanger kept the latest copy, which matches exactly.
- **Decisions** (approve, reject, roll back, reopen) are recorded in the audit log and feed the next calibration.

## What reconciliation can and cannot prove

Checking that a partition's row count and amount match the source's control totals (`n` and `amount`) proves the partition has the right number of rows and the right total value. It does not prove each row is right: two rows can swap values and the count and sum stay exactly the same. For example, if a partition's amounts for two transactions are swapped between rows, `n` and `amount` are unchanged, so an ordinary patrol reports it as clean.

To catch that kind of error, publish extra control measures alongside `n` and `amount` on the control-totals table's whole-day (`*`) row:

- `hash_total`: the sum of a stable hash of each row's key and amount. When a day's row count and amount match the control totals exactly, its hash total must match exactly too, so a value swapped between two rows fails the day whatever its size. When rows are missing or extra, an exact match is impossible and the hash total is compared as a fraction, like `n` and `amount`.
- `distinct_<column>`: a distinct count of one of your columns, named as you name it, for example `distinct_customer_id`.
- `min_amount` / `max_amount`: the smallest and largest amount for the day.

DataRanger reads whichever of these columns are present on the manifest, from files, DuckDB and warehouse sources alike, and folds them into the same gap-to-source check automatically; a manifest with none of them behaves exactly as before.

`dataranger totals` can write them for you, so there is nothing to publish by hand: `--key payment_id` adds `hash_total`, `--extras min_max` adds `min_amount` and `max_amount`, and `--distinct customer_id` adds `distinct_customer_id` (repeat `--distinct` for more columns). `--extras hash_total,min_max` is the same as `--key` plus `--extras min_max`. Without these flags the output is as before.

One limit remains: a swap on a day whose control totals are also short of late rows cannot be seen with one hash total per day, because the count and amount do not match there and the hash total is only compared as a fraction. A second, finer control-totals cut (per channel *and* category, for example) catches a swap between two rows in different categories of the same channel; DataRanger's benchmark can publish this with `category_totals=True`.

## Late-arriving data

A fresh partition can look broken simply because its records haven't all landed yet. Give DataRanger a grace period:

```bash
dataranger patrol --facts-file payments.csv --ref-file customers.csv \
    --manifest-file control_totals.csv --lateness-days 2
```

A partition that is *short* of its control totals and is no more than `--lateness-days` days older than the most recent day in the data is reported as **still open** — neither auto-fixed nor escalated — instead of as an incident. (DataRanger has no load timestamp to measure from, so the window counts back from the most recent day it sees, not from wall-clock time.) A newer day that has control totals but no rows at all is reported too, once it is over by the date of the machine that runs the patrol; its window counts back from yesterday. With `--lateness-days 2`, yesterday and the day before are still open, and an older one goes to a person as a missing day. The next patrol checks it again: once the data fills in, the "still open" entry disappears on its own; if it's still short once it falls outside the window, it's reported as an ordinary incident. A *surplus* of rows is always reported immediately, inside the window or not, since extra rows are not what late arrivals look like. For a dbt model, set `lateness_days` in the `meta.dataranger` block instead of passing the flag every time.

A day that is far below its usual volume also goes to a person when no reload from the source brings the rows back, even if the table agrees with its control totals. Totals built from the same incomplete extract are short too, so the match proves nothing. A real quiet day, such as a holiday, will also be sent for review.

## Control totals from a flat file's own trailer record

When the source is a flat file, its own trailer line (or a sidecar `.ctl` file) is often stronger evidence than a totals table computed downstream, because the sender wrote it:

```bash
dataranger totals --from-trailer payments_20261101.csv --trailer-date 2026-11-01 \
    --trailer-record-type-field 0 --trailer-record-type-value TRL \
    --trailer-count-field 1 --trailer-amount-field 2 --out control_totals.csv
```

`--trailer-count-field`/`--trailer-amount-field` are 0-based field positions; give `start:end` (for example `3:9`) instead of a plain index to read fixed-width files by character slice rather than by delimiter. Add `--trailer-record-type-field`/`--trailer-record-type-value` when the trailer line is marked (for example a leading `TRL`); without them, the file's (or sidecar's) last non-blank line is read as the trailer. Add `--compare-to computed_totals.csv` to also check the trailer's own numbers against totals computed from the landed rows — a disagreement there is reported as an error and nothing is written, independently of anything `patrol` checks against the warehouse. For one file per day, give `--from-trailer` a glob and `--trailer-date-pattern` (for example `"payments_{date:%Y%m%d}.csv"`) to read each business date from the file name: one control-total row per file, and a duplicate date, a name that doesn't fit, or an unreadable trailer stops the run with the file named and nothing written. See [examples/trailers](https://github.com/akshaysharma1088/dataranger/blob/main/examples/trailers/) for a worked fixed-width and delimited example.

## Flagging undocumented tables and columns

`patrol` also checks how much of the source is actually documented — column and table descriptions and owners — alongside the data itself:

```bash
dataranger patrol --dbt-model fct_payments            # reads descriptions from the dbt manifest
dataranger patrol --db warehouse.duckdb --table payments --ref-table customers \
    --manifest-table control_totals --date booking_date --segment channel --amount amount
    # reads `comment on table`/`comment on column` from DuckDB, or INFORMATION_SCHEMA comments on Snowflake
```

The summary prints a coverage line ("definitions: 14 of 19 columns") and the dashboard shows the same figure alongside any table missing a description or an owner; `metadata.csv` in the report folder has one row per table. Pass `--skip-metadata-check` to turn this off.

## Your runbooks, next to the incident

Many teams keep their fix procedures in Word and PDF documents. When DataRanger hands an incident to a person, it can show the part of those documents that covers it:

```bash
dataranger patrol --db warehouse.duckdb --table gold.payments --ref-table gold.customers \
  --manifest-table gold.control_totals --runbooks ./sops
```

`--runbooks` reads the `.docx`, `.pdf`, `.md` and `.txt` files in the folder, splits them into sections, and adds up to three matching sections to every incident that needs a person. The report shows them under "From your runbooks", as written, with the file, heading and page. `incidents.csv` gets a `runbook` column naming the best match, the Markdown summary and `--json` list the matches, and the MCP patrol tools take a `runbooks_dir` and return the sections so an assistant can quote them.

- **It changes no decision.** The search runs after the patrol has decided. A runbook can suggest a fix; only the source totals can approve one.
- **It runs on your machine.** Plain keyword search (BM25) over your documents, with a small list of the words runbooks tend to use for each problem. No model, no network call.
- **A document that cannot be read is skipped** with a one-line note. An unrelated folder shows nothing.
- Word, Markdown and text files need nothing extra. PDFs need `pip install "dataranger[runbooks]"`.

A sample folder is in [`examples/runbooks`](https://github.com/akshaysharma1088/dataranger/blob/main/examples/runbooks); from a clone of this repository, `dataranger demo --runbooks examples/runbooks` shows it on the demo data. On it, the right document comes back first for 19 of 20 labelled incidents and within the top three for all 20 (`tests/test_runbooks.py`). We wrote both the samples and the labels, so treat that as a check that the search works, not as a benchmark; real runbooks are messier. Matching is by words, so a document that describes a problem in terms nobody would guess can be missed. Turning runbooks into reviewed rules, and letting them restrict what may be fixed automatically, are tracked in #122.

### Your own rules for when to ask a person

A runbook often says when not to act: nobody touches the table during month-end close, or anything large goes to finance. Put those rules in a playbook and DataRanger holds to them:

```yaml
# playbook.yml
restrictions:
  - never_autofix: month_end        # also quarter_end, always, or a list of dates
    last_days: 2                    # the last two days of the month
    table: payments                 # optional
    reason: month-end close, the finance controller signs off
  - never_autofix: always
    when: scale_shift               # only when this problem fired
  - escalate_if_rows_changed_over: 100
  - escalate_if_amount_changed_over: 1000000
```

```bash
dataranger patrol ... --playbook playbook.yml
```

A restriction can only turn an automatic fix into an escalation, never the reverse, so the worst a wrong rule can do is ask a person. A fix held this way stays out of `fixed_version.csv`; the report says the fix was proven and names the rule that held it, and `audit.jsonl`, `--json`, the Markdown summary and the MCP tools (`playbook`) carry the same. A playbook with a mistake stops the patrol before it reads any data, naming the entry at fault. `.json` playbooks need nothing extra; `.yml` needs `pip install "dataranger[runbooks]"`. A sample is in [`examples/runbooks/playbook.yml`](https://github.com/akshaysharma1088/dataranger/blob/main/examples/runbooks/playbook.yml). Mapping a problem to a preferred fix is not built yet (#124).

## Refunds that arrive with the wrong sign

A payment feed often keeps refunds as negative amounts. If one day's refunds arrive as positive amounts, the row count still matches and the day is too high by twice the refunds. When a segment (`--segment`) or category (`--category`) has the opposite sign from the one it has on its other days, the patrol reports `sign_shift`, names the group and tries `flip_sign(channel=refund)`.

- **The history is only a hint.** The group needs at least five other days, and at least 80% of its other days must have the usual sign. A group that is always positive, or that often changes sign, is never named. A real change of sign that matches its totals is listed as checked and left alone.
- **The control totals are the proof, and close is not enough.** `flip_sign` runs on its own only when every count matches exactly and every amount matches to the cent, whatever `--threshold` says. That includes groups with a slash in their name, such as `EU/refund`; a total that fits no group counts as a mismatch. A stale or rounded total, or a second problem without a fix, sends the day to a person with the group named.
- **Two explanations go to a person.** When turning `refund` and turning `chargeback` both match the totals, the report shows both and neither is applied.

If refunds cannot be told apart by the segment or the category column, the patrol still sees that the day does not match but cannot name them. Point `--category` at the column that holds the event type.

## Escalating an ambiguous tie

Sometimes two different repairs both reconcile perfectly against the source's control totals but leave the table in different states — for example, deduplicating a true duplicate key by keeping the first copy versus the latest, when the two copies agree on amount (so either choice passes every reconciliation check) but disagree on some other column. DataRanger can't tell which is right from the totals alone, so by default it escalates rather than silently picking one; the patrol console shows the competing fixes side by side. Pass `--allow-ambiguous-autofix` to restore the old behavior of picking the smallest change outright.

## Tracing which input rows a fix kept or removed

When a fix removes rows, you may need to know which of your input rows went. Give `patrol` a column that identifies each row, such as a row number or a load ID:

```bash
dataranger patrol --facts-file payments.csv --ref-file customers.csv --manifest-file control_totals.csv \
  --row-id row_id --out report/
```

`fixed_version.csv` then keeps that column at the end, and each auto-fixed incident in `audit.jsonl` gets a `row_trace` that lists, for every transaction that lost a row, the row IDs it kept and the row IDs it removed:

```json
{"rows_dropped": 1, "transactions": [{"txn_id": "t1002", "kept": ["r02"], "dropped": ["r03"]}]}
```

The ID column is carried along after DataRanger has decided, so it never changes a decision or any other column of the output. It works with `--facts-file` and `--db` sources, and the IDs do not have to be unique, though they are only useful for tracing if they are. A fix that reloads a partition from the source reports `replaced_from_source`, because those rows come from the source and have no input row ID.

## Holding fixes that would remove rows nobody allowed

Totals can reconcile while the wrong copy of a duplicate survives. Row tracing shows which rows a fix removed. `--allowed-deletions` goes one step further and checks them before the fix runs. Give `patrol` a CSV of the input rows you have agreed may be removed, with the same column names as `--row-id` and `--key`:

```csv
row_id,transaction_id
r03,t1002
r07,t1005
r11,t1008
```

```bash
dataranger patrol --facts-file payments.csv --ref-file customers.csv --manifest-file control_totals.csv \
  --key transaction_id --row-id row_id --allowed-deletions allowed.csv --out report/
```

A proven fix that would remove only listed rows runs as it does today. A fix that would remove any other row goes to a person instead, and `audit.jsonl` records `deletion_check` with the row IDs it would have removed without permission. If the row IDs cannot show which rows would go (a blank or repeated ID, or a fix that reloads rows from the source), the result is `UNVERIFIABLE` and a person decides as well. Each line allows removing exactly that row of that transaction, and a file with only a header allows no deletions. If the list is missing, empty, malformed or names a row that is not in the facts table, patrol says so and every fix that would remove rows is held as `UNVERIFIABLE`, so a bad list never lets a deletion through. The rule can only turn an automatic fix into an escalation. It never approves anything, and nothing changes when the option is not given.

Example from the synthetic payments table in [#260](https://github.com/akshaysharma1088/dataranger/issues/260): two copies of one payment (`r02` and `r03`) give the same totals whichever one is kept, and the list allows removing only `r03`. With the original input order the dedupe keeps `r02` and runs. With the two copies swapped it would remove `r02`, so that day is held for a person and the table is left unchanged. Row tracing records what was removed. An independent checker can then compare the exported log with the same list, for example [ReceiptOS Checker](https://github.com/pipavlo82/receiptos-checker).

## How DataRanger compares

DataRanger does not replace your tests or monitoring. It picks up where they stop: at the fix.

| | Tests (dbt tests, Great Expectations, Soda) | Observability platforms (for example Monte Carlo) | AI coding agents | DataRanger |
|---|---|---|---|---|
| Finds problems | Rules you write | Learned patterns and anomalies | When asked | Rules and statistics, against the source's control totals |
| Fixes data | No | No, it alerts and helps find the cause | Yes, without independent proof | Yes, only fixes proven against the source |
| Says how often a fix is wrong | No | No | No | Yes: a wrong-fix rate you choose, with a statistical guarantee |
| When unsure | Fails the run | Sends an alert | Often guesses | Escalates to a person, with the evidence |
| Where it runs | Your pipeline | Vendor service | Your editor or CI | Your machine or CI, open source |

Keep your tests: they catch problems DataRanger is not designed for, such as a new column breaking a
contract. Use DataRanger for the night-shift part, where something has to decide whether a fix is
safe to apply without waking anyone up.

## Recording resolution notes (`dataranger note`)

When an incident is escalated for human review, record what you checked before resolving it:
```bash
dataranger note --report dataranger-report --partition 2026-11-25 \
    --checked "compared with the upstream export, three rows were never sent" \
    --decision released
```
Each call appends one JSON line to `resolutions.jsonl` inside the report folder (`partition`, `decision`, one of `released`, `kept`, or `fixed-by-hand`, `checked`, and a UTC `timestamp`), leaving `audit.jsonl`, `incidents.csv`, and `fixed_version.csv` untouched. Unknown partitions or partitions whose decision was not `escalate` exit with an error.