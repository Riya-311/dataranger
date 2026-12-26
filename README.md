<p align="center">
  <img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/banner.svg?v=4" alt="DataRanger patrols your data, fixes what it can prove, and calls you for the rest." width="820">
</p>

<!-- mcp-name: io.github.akshaysharma1088/dataranger -->

<p align="center">
  <a href="https://pypi.org/project/dataranger/"><img src="https://img.shields.io/pypi/v/dataranger?label=pypi&color=5fb98a" alt="PyPI"></a>
  <a href="https://pepy.tech/projects/dataranger"><img src="https://static.pepy.tech/personalized-badge/dataranger?period=total&units=INTERNATIONAL_SYSTEM&left_color=BLACK&right_color=GREEN&left_text=downloads" alt="PyPI Downloads"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-e8b53a" alt="License"></a>
  <a href="https://github.com/akshaysharma1088/dataranger/actions/workflows/ci.yml"><img src="https://github.com/akshaysharma1088/dataranger/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://www.bestpractices.dev/projects/16714"><img src="https://www.bestpractices.dev/projects/16714/badge" alt="OpenSSF Best Practices"></a>
  <a href="https://doi.org/10.5281/zenodo.23787418"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.23787418.svg" alt="DOI"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-5fb98a" alt="Python 3.10+">
  <a href="https://m8ven.ai/mcp/akshaysharma1088-dataranger-173v2d?s=readme"><img src="https://m8ven.ai/badge/mcp/akshaysharma1088-dataranger-173v2d?v=d052eb71331cfc977f48f7f620ded&variant=verified" alt="M8ven verified"></a>
  <a href="https://hol.org/guard/extensions/mcp.dataranger"><img src="https://img.shields.io/badge/HOL_Guard%20|%20DataRanger-2E5AAC?logo=shield&logoColor=white" alt="Reviewed by HOL Guard"></a>
</p>

<p align="center">
  <a href="https://akshaysharma1088.github.io/dataranger/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-docs-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-docs.svg?v=4" alt="Documentation" height="38"></picture></a>
  <a href="https://akshaysharma1088.github.io/dataranger/getting-started/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-quickstart-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-quickstart.svg?v=4" alt="Quickstart" height="38"></picture></a>
  <a href="https://akshaysharma1088.github.io/dataranger/playground/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-playground-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-playground.svg?v=4" alt="Playground" height="38"></picture></a>
  <a href="https://akshaysharma1088.github.io/dataranger/existing-monitoring/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-monitoring-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-monitoring.svg?v=4" alt="With existing monitoring" height="38"></picture></a>
  <a href="#questions-ask-ranger-zero"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-ranger-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/btn-ranger.svg?v=4" alt="Ask Ranger Zero" height="38"></picture></a>
</p>

<p align="center">
  <sub>English · <a href="docs/i18n/README.es.md">Español</a></sub>
</p>

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/stats-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/stats.svg?v=4" width="100%" alt="Share of incidents that ended with a wrong fix applied: rules engine 31.1 percent, agent checked by monitors 23.8 percent, DataRanger 0.56 percent, on synthetic data"></picture>
</p>

<p align="center"><sub>Synthetic benchmark, not a production result. The agent here is template-based, not a language model. DataRanger's 0.56% is calibrated for a 1% target. <a href="docs/benchmarks.md">Method and limits</a>.</sub></p>

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/how-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/how.svg?v=4" width="100%" alt="How a patrol works: detect, verify, decide"></picture>
</p>

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/features-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/features.svg?v=4" alt="Detection without an LLM. Fixes verified against the source. A new version, never an overwrite. Escalation with evidence. Every decision logged. Runs on your machine." width="900"></picture>
</p>

## See it in a minute

<p align="center">
  <img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/terminal.svg?v=4" alt="Terminal: pip install dataranger, then dataranger demo, which reports 37 incidents: 16 fixed, 5 checked and left alone, 16 for you." width="100%">
</p>

To copy: `pip install dataranger && dataranger demo`

The demo patrols a sample payments table with planted problems and writes a report you open in a browser. It runs locally in a few seconds, with no account or API key. Add `--open` to have it open the dashboard for you when it finishes.

<p align="center">
  <picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/works-dark.svg?v=6"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/works.svg?v=6" width="100%" alt="Works with Snowflake, Postgres, MySQL and MariaDB, SQLite, dbt, DuckDB, CSV and Parquet files, GitHub Actions and MCP"></picture>
</p>

![Installing DataRanger, running the demo, and opening a fixed incident in the report](https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/demo.gif?v=4)

For each incident the report shows every fix DataRanger tested on a copy and how far each one left the data from the source's control totals. Above, dividing one channel's amounts by 100 matches the source exactly, so that fix was applied; the same fix on every channel would have left a 99% gap. To run it on your own tables, see [Try it](#try-it).

If DataRanger is useful to you, a ⭐ on the repo helps other people find it.

---

## The patrol loop

A park ranger walks the trails, fixes what is safe to fix on the spot, radios in anything dangerous,
and files a report. DataRanger does the same for your tables.

Most data-quality tools stop at an alert. Letting an AI agent fix data is the obvious next step, and a risky one: a wrong fix can pass every monitor you have. So every patrol follows the same six steps.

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

## Try it

[![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/akshaysharma1088/dataranger/blob/main/examples/try_dataranger.ipynb)

Run the [demo notebook](examples/try_dataranger.ipynb) in your browser to see the
summary, audit rows and interactive dashboard without installing anything locally.

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c01.svg?v=4" alt="Terminal, bash: pip install dataranger">

<details><summary>Copy as text</summary>

```bash
pip install dataranger
dataranger demo                 # patrol a sample table with planted problems; opens as dataranger-demo/dashboard.html
```

</details>

On Windows, if `dataranger` is "not recognized" after installing, run it as `python -m dataranger` instead.

**Windows (PowerShell):** If you use a virtual environment, activate it with `.\.venv\Scripts\Activate.ps1` (run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` first if script execution is blocked for the session). In multi-line commands below, replace `\` line continuations with a backtick (`` ` ``), quote any paths that contain spaces (for example `"C:\my data\payments.csv"`), and set environment variables with `$env:VAR = "value"` (for example `$env:DATARANGER_WEBHOOK = "https://..."`).

On your own DuckDB tables (a fact table partitioned by date, a reference table, and the source's control totals):

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c02.svg?v=4" alt="Terminal, bash: dataranger patrol --db warehouse.duckdb --table payments --ref-table c">

<details><summary>Copy as text</summary>

```bash
dataranger patrol --db warehouse.duckdb --table payments --ref-table customers \
    --manifest-table control_totals --key payment_id --reference customer_id \
    --date booking_date --segment channel --amount amount
```

</details>

Or point it straight at exported files, no database needed. The reader follows the extension: `.csv`, `.tsv`, `.parquet`/`.pq` or `.jsonl`/`.ndjson`. CSV, TSV and JSON Lines exports can also use gzip (`.csv.gz`, `.tsv.gz`, `.jsonl.gz`, `.ndjson.gz`) or Zstandard (`.csv.zst`, `.tsv.zst`, `.jsonl.zst`, `.ndjson.zst`). A spreadsheet can be read directly too: `pip install "dataranger[excel]"` and pass the `.xlsx`, with `--sheet NAME` when the data is not on the first worksheet (the old binary `.xls` is not supported, so save it as `.xlsx`):

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c03.svg?v=4" alt="Terminal, bash: dataranger patrol --facts-file payments.csv --ref-file customers.csv \">

<details><summary>Copy as text</summary>

```bash
dataranger patrol --facts-file payments.csv --ref-file customers.csv \
    --manifest-file control_totals.csv --key payment_id --reference customer_id \
    --date booking_date --segment channel --amount amount
```

</details>

Use one source at a time. With files, `--table` is optional and only sets the report title (it defaults to the facts file name). Add `--days 45` to any source to patrol only the most recent days.

DataRanger expects the date column to be called `txn_date` and the segment column `channel`. If yours have other names, say so: for columns called `date` and `segment`, add `--date date --segment segment`.

The control-totals table has one row per date and segment, plus a row with segment `*` for the whole day, with columns `n` (rows) and `amount` (sum). Its date and segment columns carry the same names as in your facts, so `--date` and `--segment` apply to both. DataRanger never modifies your tables: fixed partitions go to `fixed_version.csv`, every decision and its evidence to `audit.jsonl`, a one-row-per-incident summary for spreadsheets to `incidents.csv`, and the morning report to `dashboard.html`.

If you don't keep a control-totals table yet, build it from the raw or landing table the facts are loaded from, with the same column flags:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c04.svg?v=4" alt="Terminal, bash: dataranger totals --db warehouse.duckdb --table raw.payments --out-tab">

<details><summary>Copy as text</summary>

```bash
dataranger totals --db warehouse.duckdb --table raw.payments --out-table ops.payments_totals \
    --date booking_date --segment channel --amount amount
dataranger totals --facts-file raw_payments.parquet --out control_totals.csv \
    --date booking_date --segment channel --amount amount
```

</details>

`totals` counts each day's rows (a timestamp counts toward its calendar day) and sums the amount, per segment and for the whole day. It stops if a row has no date, or has the segment value `*`. Rows with no segment count only toward the day's `*` row. Running it again replaces the output. `--out-table` is the only way DataRanger writes to your database: it writes only the table you name, replaces an existing table only if that table already has the control-totals columns, and never replaces the `--table` it reads from. The totals are only as independent as the table they come from, so build them upstream of the load you want to check.

Add `--key payment_id` (your primary key column) to also publish a hash total for each day. Counts and sums alone cannot tell two errors that cancel each other inside a day from a correct day: a duplicate that keeps the wrong amount, plus another row that is short by the same amount, still add up to the source's total. The hash total changes when any one row's key or amount differs, so a fix that only lines up the sums is sent to a person instead of being applied. Patrol uses it automatically when it is in the control totals.

For scheduled jobs, add `--json` to either `patrol` command to print one JSON object with
`incidents`, `auto_fixed`, `no_action`, `escalate`, and the `report` path. Add
`--fail-on-escalate` to return exit code 2 when any incident needs review, or 0 otherwise.
The flags work independently: `--fail-on-escalate` also works with the normal text summary.

To hear about escalations without opening the report, add `--notify-webhook URL` (or set
`DATARANGER_WEBHOOK`) with a Slack or Microsoft Teams incoming webhook. When at least one
incident needs a person, the patrol posts `{"text": ...}` with the table, the counts and the
partitions to look at (the same text as `--summary-md`). A Teams webhook made with the
Workflows app (a `logic.azure.com` or `powerplatform.com` URL) gets the same text in an
Adaptive Card instead, which is the shape it expects. A Discord webhook (`discord.com`) gets
`{"content": ...}`, cut at a line break to Discord's 2,000 character limit with a closing line
that says how many partitions were left out. `--notify-always` also posts when
nothing needs a person. A failed post prints a note and leaves the exit code alone, and the
webhook URL is never printed.

To run a daily patrol and download the morning report, copy the
[GitHub Actions example](examples/scheduled/). It runs on demo data without credentials
and includes instructions for your own tables.

The default threshold was calibrated on the DQ-Repair benchmark for a 1% target. Once people have reviewed some of DataRanger's decisions, calibrate on your own data:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c05.svg?v=4" alt="Terminal, bash: dataranger calibrate --audit report/audit.jsonl --labels reviewed.csv ">

<details><summary>Copy as text</summary>

```bash
dataranger calibrate --audit report/audit.jsonl --labels reviewed.csv --alpha 0.01
```

</details>

`reviewed.csv` has columns `partition` and `verdict` (right or wrong). About 300 reviewed incidents certify a 1% target and about 60 certify 5%.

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

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c06.svg?v=4" alt="Terminal, bash: dataranger patrol --facts-file payments.csv --ref-file customers.csv \">

<details><summary>Copy as text</summary>

```bash
dataranger patrol --facts-file payments.csv --ref-file customers.csv \
    --manifest-file control_totals.csv --lateness-days 2
```

</details>

A partition that is *short* of its control totals and is no more than `--lateness-days` days older than the most recent day in the data is reported as **still open** — neither auto-fixed nor escalated — instead of as an incident. (DataRanger has no load timestamp to measure from, so the window counts back from the most recent day it sees, not from wall-clock time.) A newer day that has control totals but no rows at all is reported too, once it is over by the date of the machine that runs the patrol; its window counts back from yesterday. With `--lateness-days 2`, yesterday and the day before are still open, and an older one goes to a person as a missing day. The next patrol checks it again: once the data fills in, the "still open" entry disappears on its own; if it's still short once it falls outside the window, it's reported as an ordinary incident. A *surplus* of rows is always reported immediately, inside the window or not, since extra rows are not what late arrivals look like. For a dbt model, set `lateness_days` in the `meta.dataranger` block instead of passing the flag every time.

## Control totals from a flat file's own trailer record

When the source is a flat file, its own trailer line (or a sidecar `.ctl` file) is often stronger evidence than a totals table computed downstream, because the sender wrote it:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c07.svg?v=4" alt="Terminal, bash: dataranger totals --from-trailer payments_20261101.csv --trailer-date ">

<details><summary>Copy as text</summary>

```bash
dataranger totals --from-trailer payments_20261101.csv --trailer-date 2026-11-01 \
    --trailer-record-type-field 0 --trailer-record-type-value TRL \
    --trailer-count-field 1 --trailer-amount-field 2 --out control_totals.csv
```

</details>

`--trailer-count-field`/`--trailer-amount-field` are 0-based field positions; give `start:end` (for example `3:9`) instead of a plain index to read fixed-width files by character slice rather than by delimiter. Add `--trailer-record-type-field`/`--trailer-record-type-value` when the trailer line is marked (for example a leading `TRL`); without them, the file's (or sidecar's) last non-blank line is read as the trailer. Add `--compare-to computed_totals.csv` to also check the trailer's own numbers against totals computed from the landed rows — a disagreement there is reported as an error and nothing is written, independently of anything `patrol` checks against the warehouse. See [examples/trailers](examples/trailers/) for a worked fixed-width and delimited example.

## Flagging undocumented tables and columns

`patrol` also checks how much of the source is actually documented — column and table descriptions and owners — alongside the data itself:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c08.svg?v=4" alt="Terminal, bash: dataranger patrol --dbt-model fct_payments            # reads descript">

<details><summary>Copy as text</summary>

```bash
dataranger patrol --dbt-model fct_payments            # reads descriptions from the dbt manifest
dataranger patrol --db warehouse.duckdb --table payments --ref-table customers \
    --manifest-table control_totals --date booking_date --segment channel --amount amount
    # reads `comment on table`/`comment on column` from DuckDB, or INFORMATION_SCHEMA comments on Snowflake
```

</details>

The summary prints a coverage line ("definitions: 14 of 19 columns") and the dashboard shows the same figure alongside any table missing a description or an owner; `metadata.csv` in the report folder has one row per table. Pass `--skip-metadata-check` to turn this off.

## Your runbooks, next to the incident

Many teams keep their fix procedures in Word and PDF documents. When DataRanger hands an incident to a person, it can show the part of those documents that covers it:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c09.svg?v=4" alt="Terminal, bash: dataranger patrol --db warehouse.duckdb --table gold.payments --ref-ta">

<details><summary>Copy as text</summary>

```bash
dataranger patrol --db warehouse.duckdb --table gold.payments --ref-table gold.customers \
  --manifest-table gold.control_totals --runbooks ./sops
```

</details>

`--runbooks` reads the `.docx`, `.pdf`, `.md` and `.txt` files in the folder, splits them into sections, and adds up to three matching sections to every incident that needs a person. The report shows them under "From your runbooks", as written, with the file, heading and page. `incidents.csv` gets a `runbook` column naming the best match, the Markdown summary and `--json` list the matches, and the MCP patrol tools take a `runbooks_dir` and return the sections so an assistant can quote them.

- **It changes no decision.** The search runs after the patrol has decided. A runbook can suggest a fix; only the source totals can approve one.
- **It runs on your machine.** Plain keyword search (BM25) over your documents, with a small list of the words runbooks tend to use for each problem. No model, no network call.
- **A document that cannot be read is skipped** with a one-line note. An unrelated folder shows nothing.
- Word, Markdown and text files need nothing extra. PDFs need `pip install "dataranger[runbooks]"`.

A sample folder is in [`examples/runbooks`](examples/runbooks); from a clone of this repository, `dataranger demo --runbooks examples/runbooks` shows it on the demo data. On it, the right document comes back first for 19 of 20 labelled incidents and within the top three for all 20 (`tests/test_runbooks.py`). We wrote both the samples and the labels, so treat that as a check that the search works, not as a benchmark; real runbooks are messier. Matching is by words, so a document that describes a problem in terms nobody would guess can be missed. Turning runbooks into reviewed rules, and letting them restrict what may be fixed automatically, are tracked in #122.

### Your own rules for when to ask a person

A runbook often says when not to act: nobody touches the table during month-end close, or anything large goes to finance. Put those rules in a playbook and DataRanger holds to them:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c10.svg?v=4" alt="Terminal, yaml: # playbook.yml">

<details><summary>Copy as text</summary>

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

</details>

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c11.svg?v=4" alt="Terminal, bash: dataranger patrol ... --playbook playbook.yml">

<details><summary>Copy as text</summary>

```bash
dataranger patrol ... --playbook playbook.yml
```

</details>

A restriction can only turn an automatic fix into an escalation, never the reverse, so the worst a wrong rule can do is ask a person. A fix held this way stays out of `fixed_version.csv`; the report says the fix was proven and names the rule that held it, and `audit.jsonl`, `--json`, the Markdown summary and the MCP tools (`playbook`) carry the same. A playbook with a mistake stops the patrol before it reads any data, naming the entry at fault. `.json` playbooks need nothing extra; `.yml` needs `pip install "dataranger[runbooks]"`. A sample is in [`examples/runbooks/playbook.yml`](examples/runbooks/playbook.yml). Mapping a problem to a preferred fix is not built yet (#124).

## Escalating an ambiguous tie

Sometimes two different repairs both reconcile perfectly against the source's control totals but leave the table in different states — for example, deduplicating a true duplicate key by keeping the first copy versus the latest, when the two copies agree on amount (so either choice passes every reconciliation check) but disagree on some other column. DataRanger can't tell which is right from the totals alone, so by default it escalates rather than silently picking one; the patrol console shows the competing fixes side by side. Pass `--allow-ambiguous-autofix` to restore the old behavior of picking the smallest change outright.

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

## Integrations

<p align="center">
  <img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/runs-where-your-data-lives.jpg?v=4" alt="DataRanger reads from Snowflake, dbt models, DuckDB and files, and runs from the command line, a GitHub Action or an AI agent" width="820">
</p>

DataRanger reads from Snowflake, Postgres, MySQL and MariaDB, Oracle, SQLite, dbt models, DuckDB and files, and runs from the command line, a GitHub Action or an AI agent. Whatever the source, a patrol is three `SELECT` statements: nothing is written back.

To run it on a schedule, see the [GitHub Actions example](examples/scheduled/README.md), the [Airflow DAG example](examples/airflow/README.md) and the [Kestra flow example](examples/kestra/README.md).

<details>
<summary><b>Snowflake</b> &nbsp;·&nbsp; read-only, three SELECT statements</summary>

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c12.svg?v=5" alt="Terminal, bash: pip install 'dataranger[snowflake]'">

<details><summary>Copy as text</summary>

```bash
pip install "dataranger[snowflake]"
dataranger patrol --snowflake --table ANALYTICS.GOLD.PAYMENTS --ref-table ANALYTICS.GOLD.CUSTOMERS \
    --manifest-table ANALYTICS.OPS.CONTROL_TOTALS --key payment_id --reference customer_id \
    --date booking_date --segment channel --amount amount --days 45
```

</details>

DataRanger runs three `SELECT` statements and nothing else, so a read-only role is enough and the warehouse is never modified. It selects only the mapped columns, and `--days` limits both the facts and the control totals, so a patrol costs a few seconds of a small warehouse. Use at least 30 days so the checks have a baseline. Queries carry the query tag `dataranger`, so they are easy to find in query history.

Credentials are read from where you already keep them; DataRanger stores nothing:

- `--snowflake` uses `SNOWFLAKE_ACCOUNT` and `SNOWFLAKE_USER`, with `SNOWFLAKE_PASSWORD`, `SNOWFLAKE_PRIVATE_KEY_PATH` (and `SNOWFLAKE_PRIVATE_KEY_PASSPHRASE`) or `SNOWFLAKE_AUTHENTICATOR`, plus `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE` and `SNOWFLAKE_SCHEMA`. With multi-factor login, set `SNOWFLAKE_AUTHENTICATOR=username_password_mfa` and put the current code from your authenticator app in `SNOWFLAKE_PASSCODE`. For scheduled jobs, use a key pair.
- `--snowflake prod` uses the connection named `prod` in `~/.snowflake/connections.toml`, the file the Snowflake CLI uses.

Column names are matched without regard to case, so `--key payment_id` finds `PAYMENT_ID`. To try it on a trial account with demo data, follow [examples/snowflake](examples/snowflake/).

</details>

<details>
<summary><b>Postgres</b> &nbsp;·&nbsp; read-only, same patrol</summary>

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c13.svg?v=5" alt="Terminal, bash: pip install 'dataranger[postgres]'">

<details><summary>Copy as text</summary>

```bash
pip install "dataranger[postgres]"
export DATARANGER_POSTGRES_URL="postgresql://ranger:password@localhost:5432/shop"
dataranger patrol --postgres --table transactions --ref-table customers \
    --manifest-table control_totals --key txn_id --reference customer_id \
    --date txn_date --segment channel --amount amount --days 45
```

</details>

The DSN comes from an environment variable, never from a flag, so a password does not land in shell history or a job log. `DATARANGER_POSTGRES_URL` is the default; `--postgres PATROL_DSN` reads the variable named there instead, which is how two environments can coexist. An unset variable is one line naming it, not a traceback.

The session is opened with `default_transaction_read_only=on`, so a write is refused by the server even for a superuser. DataRanger runs three `SELECT` statements and nothing else, selects only the mapped columns, and pushes `--days` into the facts and control-totals queries, so a partitioned table is read only for the window. Table names may be qualified, such as `public.transactions`.

One difference from the other sources: Postgres has no comment-based metadata reader here, so the metadata check that `--db` and `--snowflake` run is skipped on this path.

</details>

<details>
<summary><b>MySQL and MariaDB</b> &nbsp;·&nbsp; read-only, same patrol</summary>

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c21.svg?v=4" alt="Terminal, bash: pip install 'dataranger[mysql]'">

<details><summary>Copy as text</summary>

```bash
pip install "dataranger[mysql]"
export DATARANGER_MYSQL_URL="mysql://ranger:password@localhost:3306/shop"
dataranger patrol --mysql --table transactions --ref-table customers \
    --manifest-table control_totals --key txn_id --reference customer_id \
    --date txn_date --segment channel --amount amount --days 45
```

</details>

<details>
<summary><b>Oracle</b> &nbsp;·&nbsp; read-only, same patrol</summary>

```bash
pip install "dataranger[oracle]"
export DATARANGER_ORACLE_URL="oracle://ranger:password@localhost:1521/FREEPDB1"
dataranger patrol --oracle --table sales.transactions --ref-table sales.customers \
  --manifest-table sales.control_totals --days 7
```

python-oracledb runs in Thin mode, so no Oracle Client is needed. The URL comes from an environment variable, never from a flag, and the password is scrubbed from errors. The three `SELECT` statements run in a read-only transaction; connect as a user with `SELECT` grants only. See [docs/oracle.md](docs/oracle.md).

</details>

One source covers both servers: PyMySQL talks to MySQL and MariaDB alike, and the URL may start with `mysql://` or `mariadb://`. As with Postgres, the URL comes from an environment variable, never from a flag; `--mysql PATROL_MYSQL` reads the variable named there instead of `DATARANGER_MYSQL_URL`, and the password is scrubbed from errors.

The session runs `SET SESSION TRANSACTION READ ONLY` before the first query, so a write is refused by the server even for `root`. DataRanger runs three `SELECT` statements and nothing else, writes every name in backticks, and pushes `--days` into the facts and control-totals queries. As on the Postgres path, the metadata check is skipped. See [docs/mysql.md](docs/mysql.md).

</details>

<details>
<summary><b>SQLite</b> &nbsp;·&nbsp; read-only, same patrol</summary>

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c22.svg?v=4" alt="Terminal, bash: dataranger patrol --sqlite shop.db --table transactions --ref-table customers \">

<details><summary>Copy as text</summary>

```bash
dataranger patrol --sqlite shop.db --table transactions --ref-table customers \
    --manifest-table control_totals --key txn_id --reference customer_id \
    --date txn_date --segment channel --amount amount --days 45
```

</details>

`sqlite3` ships with Python, so there is nothing to install. The file is opened read-only through a `file:...?mode=ro` URI, so a patrol cannot write to it and leaves it byte-identical, and a path with a space or a `#` works. `--days` is pushed into the facts and control-totals queries with SQLite's own cut-off literal. As on the Postgres and MySQL paths, the metadata check is skipped. See [docs/sqlite.md](docs/sqlite.md).

</details>

<details>
<summary><b>dbt</b> &nbsp;·&nbsp; patrol the table behind a model</summary>

To read BigQuery tables without a dbt project, see [direct BigQuery patrols](docs/bigquery.md).

Patrol the table behind a dbt model. DataRanger reads dbt's `target/manifest.json` to find the table and `profiles.yml` to connect (DuckDB, Snowflake and Postgres targets, and BigQuery as experimental), then queries the warehouse itself; it does not run dbt.

Keep the column mapping with the model:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c14.svg?v=4" alt="Terminal, yaml: models:">

<details><summary>Copy as text</summary>

```yaml
models:
  - name: fct_payments
    meta:
      dataranger:
        ref_model: dim_customers
        manifest_model: control_totals
        key: payment_id
        date: paid_on
        segment: channel
        amount: amount
```

</details>

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c15.svg?v=5" alt="Terminal, bash: pip install 'dataranger[dbt]'        # add the snowflake, postgres or ">

<details><summary>Copy as text</summary>

```bash
pip install "dataranger[dbt]"        # add the snowflake, postgres or bigquery extra for those targets
dbt build
dataranger patrol --dbt-model fct_payments --days 45
```

</details>

When `meta` doesn't set `key`, a `unique` test on one column of the model gives it. When it doesn't set `reference`, a `relationships` test gives the reference column, `ref_model` and `ref_key`. If a model has two such tests, DataRanger doesn't guess: it keeps the default and says which setting to add.

Flags such as `--key` or `--dbt-ref-model` override the `meta` block (and the tests), and `--dbt-target prod` picks another target. There is a complete project you can run without a warehouse in [examples/dbt](examples/dbt/).

The BigQuery target is experimental: so far it has only run against a stand-in client. BigQuery bills by bytes scanned, so use `--days` to keep the scan small; without it a patrol reads the whole table. If the profile sets `maximum_bytes_billed`, every query carries that cap and BigQuery refuses a query that would scan more.

</details>

<details>
<summary><b>GitHub Action</b> &nbsp;·&nbsp; patrol on a schedule or in a pull request</summary>

Run a patrol in CI, after a load or on a schedule. The action writes the result to the job summary, uploads the report, and fails the job when an incident needs a person.

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c16.svg?v=11" alt="Terminal, yaml: - uses: akshaysharma1088/dataranger@v0.10.0">

<details><summary>Copy as text</summary>

```yaml
- uses: akshaysharma1088/dataranger@v0.10.0
  with:
    snowflake: "true"
    table: ANALYTICS.GOLD.PAYMENTS
    ref-table: ANALYTICS.GOLD.CUSTOMERS
    manifest-table: ANALYTICS.OPS.CONTROL_TOTALS
    key: payment_id
    date: booking_date
    days: "45"
  env:
    SNOWFLAKE_ACCOUNT: ${{ secrets.SNOWFLAKE_ACCOUNT }}
    SNOWFLAKE_USER: ${{ secrets.SNOWFLAKE_USER }}
    SNOWFLAKE_PASSWORD: ${{ secrets.SNOWFLAKE_PASSWORD }}
    SNOWFLAKE_ROLE: READER
    SNOWFLAKE_WAREHOUSE: XS
```

</details>

After `dbt build`, one line is enough when the mapping is in the model's `meta` block:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c17.svg?v=11" alt="Terminal, yaml: - uses: akshaysharma1088/dataranger@v0.10.0">

<details><summary>Copy as text</summary>

```yaml
- uses: akshaysharma1088/dataranger@v0.10.0
  with:
    dbt-model: fct_payments
```

</details>

The same inputs work for DuckDB (`db`, `table`, `ref-table`, `manifest-table`) and files (`facts-file`, `ref-file`, `manifest-file`). Set `fail-on-escalate: "false"` to report without failing. The outputs `incidents`, `auto-fixed`, `no-action`, `escalate` and `report` are available to later steps. All inputs are listed in [action.yml](action.yml).

</details>

<details>
<summary><b>AI agents (MCP)</b> &nbsp;·&nbsp; read-only tools for your coding agent</summary>

Agents now change pipelines and query data on their own. DataRanger can run as an [MCP](https://modelcontextprotocol.io) server, so an agent can check a table before it trusts it, and hand anything it cannot prove to a person.

With [uv](https://docs.astral.sh/uv/) there is nothing to install first. Claude Code:

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c18.svg?v=4" alt="Terminal, bash: claude mcp add dataranger -- uvx dataranger mcp">

<details><summary>Copy as text</summary>

```bash
claude mcp add dataranger -- uvx dataranger mcp
```

</details>

Claude Desktop, Cursor or VS Code (add to the client's MCP config):

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c19.svg?v=4" alt="Terminal, json: {">

<details><summary>Copy as text</summary>

```json
{
  "mcpServers": {
    "dataranger": { "command": "uvx", "args": ["dataranger", "mcp"] }
  }
}
```

</details>

Or `pip install dataranger` and use `dataranger mcp` as the command. DataRanger is listed in the [MCP Registry](https://registry.modelcontextprotocol.io) as `io.github.akshaysharma1088/dataranger`.

[![akshaysharma1088/dataranger MCP server](https://glama.ai/mcp/servers/akshaysharma1088/dataranger/badges/score.svg)](https://glama.ai/mcp/servers/akshaysharma1088/dataranger)

The server exposes six tools:

| Tool | What it does |
|---|---|
| `patrol_duckdb` | Patrol a fact table in a DuckDB file, with your column names |
| `patrol_files` | Patrol exported CSV, TSV, Parquet or JSON Lines files |
| `patrol_snowflake` | Patrol a Snowflake table, reading only the last N days |
| `patrol_dbt` | Patrol the table behind a dbt model, using the mapping in its `meta` block |
| `get_incident` | Return the full evidence for one incident from a previous patrol |
| `run_demo` | Patrol generated data with planted problems, to see the output |

Each patrol returns the counts (auto-fixed, no action needed, escalate), the incidents that need a person, and the paths to the dashboard, audit log and proposed fixed version.

The tools are read-only towards your data. Inputs are opened read-only, nothing is written back, and fixes exist only in the proposed fixed version for review. An agent can learn what is wrong and what DataRanger could prove; it cannot change your warehouse through this server.

Try asking your agent: *"Use DataRanger to run the demo and tell me which partitions need a person, and why."*

### Docker

Prebuilt images, one per release, on the [GitHub Container Registry](https://github.com/akshaysharma1088/dataranger/pkgs/container/dataranger):

<img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/code/c20.svg?v=4" alt="Terminal, bash: docker run --rm -i ghcr.io/akshaysharma1088/dataranger:latest">

<details><summary>Copy as text</summary>

```bash
docker run --rm -i ghcr.io/akshaysharma1088/dataranger:latest
```

</details>

Runs DataRanger as the same MCP server over stdio, for hosts that run tools in a container rather
than a local Python environment. Pin a version instead of `latest` with
`ghcr.io/akshaysharma1088/dataranger:v0.10.0`, and so on for any tagged release.

</details>

## What data leaves your machine

None of your data, in normal use.

- **Patrols** run three read-only `SELECT` statements against your warehouse (or read your files),
  do all the work locally, and write the report to a folder you choose. Input tables are never
  modified; fixes are written to a new version.
- **The MCP server** runs on your machine over stdio and exposes read-only tools. Warehouse
  credentials stay in your environment and are never tool arguments.
- **Runbooks** (`--runbooks`) are read from the folder you name and searched on your machine. Their text is copied into the report files and nowhere else.
- **No telemetry.** DataRanger does not report usage anywhere.
- **The dashboard** is a single HTML file. When you open it, your browser fetches two web fonts from
  Google Fonts; no data is sent with that request.
- **Language models are optional** and used only by the benchmark scripts, never by a patrol. They
  call the endpoint you configure, such as a local Ollama server, and receive incident summaries
  (row counts, totals, medians and alert names per day and segment), never raw rows.
- **The real-data benchmarks** download public research datasets the first time you run them.

## Benchmark results

On DQ-Repair (250 synthetic instances, 6,600 incidents, 100 calibration and test splits), silent harm is the share of incidents that end with a wrong fix applied:

| Policy | Auto-applied | Silent harm | Real errors fixed |
|---|---|---|---|
| Rules: default fix for every alert | 66.6% | 31.1% | 49.3% |
| Agent checked by the monitors | 58.2% | 23.8% | 49.7% |
| Verified, calibrated for alpha = 1% | 58.6% | 0.56% | 56.4% |
| Verified, calibrated for alpha = 5% | 79.3% | 3.91% | 61.1% |

These are benchmark numbers on synthetic data, not results from a production system. The full write-up, with language models as proposers, TPC-DS, drift, cost, the Hospital, Flights and Beers datasets, the limits of the guarantee and how to reproduce every table, is in [docs/benchmarks.md](https://github.com/akshaysharma1088/dataranger/blob/main/docs/benchmarks.md).

<details>
<summary><b>Cost and scale</b> &nbsp;·&nbsp; how patrol time grows with table size</summary>

Measured locally on synthetic DuckDB payments tables (30 daily partitions, 5 segments), running each configuration 3 times in isolated child subprocesses and reporting medians. See [benchmarks/scale/](benchmarks/scale/README.md) to reproduce.

- **Environment:** DataRanger `0.9.2` · DuckDB `2.0.0` · Python `3.12.14` · Windows 11 · Intel Core i5-12450H (12 logical CPUs) · 16 GB RAM (15.71 GB usable, 13.5 GB process RSS/commit guard).

> **Note:** These measurements come from a single Windows 11 machine (Intel Core i5-12450H, 16 GB RAM) and should be read as a scaling shape rather than a hard guarantee across different hardware or OS environments.

### Table size scaling (3 broken days across 30 days)

| Target rows | Actual rows | Status | Median wall time | Median peak RSS | Auto-fixed |
|---|---|---|---|---|---|
| 1M | 1,001,667 | OK | 15.61 s | 485.8 MB | 3 / 3 |
| 5M | 5,008,334 | OK | 79.17 s | 1,799.0 MB | 3 / 3 |
| 10M | 10,016,667 | OK | 160.20 s | 3,430.9 MB | 3 / 3 |
| 50M | 50,083,334 | OK | 1,593.74 s (~26.6 min) | 10,448.9 MB (~10.20 GB) | 3 / 3 |
| 100M | 100,166,667 | stopped by memory guard (> 13.5 GB) | 18.93 s (aborted) | 9.7 GB resident / 13.9 GB commit | — |

On 16 GB RAM, **50M rows** was the largest table size that completed; **100M rows** was stopped by the benchmark's 13.5 GB memory guard (9.7 GB resident / 13.9 GB commit, rather than an OS OOM kill) during the full-table load, so 250M rows was not attempted.

### Broken-day scaling and `--days` pruning (10M rows across 30 days)

| Configuration | Rows kept | Median wall time | Load | Filter | Patrol | Write | Median peak RSS | Incidents (auto-fixed) |
|---|---|---|---|---|---|---|---|---|
| 0 broken (full 30d) | 10,000,000 | 52.94 s | 1.34 s | 0.00 s | 35.18 s | 16.49 s | 3,245.1 MB | 0 (0) |
| 1 broken (full 30d) | 10,000,000 | 61.44 s | 1.36 s | 0.00 s | 43.61 s | 16.48 s | 3,423.6 MB | 1 (1) |
| 3 broken (full 30d) | 10,016,667 | 78.46 s | 1.35 s | 0.00 s | 60.10 s | 16.49 s | 3,431.9 MB | 3 (3) |
| 7 broken (full 30d) | 10,050,001 | 110.04 s | 1.33 s | 0.00 s | 92.39 s | 16.34 s | 3,450.8 MB | 7 (7) |
| 15 broken (full 30d) | 10,116,669 | 178.78 s | 1.33 s | 0.00 s | 161.12 s | 16.56 s | 3,472.2 MB | 15 (15) |
| 3 broken (`--days 7`) | 2,333,331 | 22.36 s | 1.33 s | 1.63 s | 15.67 s | 3.71 s | 2,099.1 MB | 1 (1) |

### Practical `--days` guidance

Pass `--days N` (for example `--days 7` or `--days 30`) on routine patrols to bound the date window DataRanger checks, proposes fixes for, and writes to `fixed_version.csv`. On 10M rows, `--days 7` cut total wall time by **3.5x** (`78.46 s` -> `22.36 s`) and reduced output write time from `16.49 s` to `3.71 s`. Keep `--days` large enough to cover your baseline window (at least 7–14 days for weekday volume and mix detectors) plus any `--lateness-days` grace period.

### What is and is not pushed down today

- **Pushed down for SQL/dbt connectors (`build_queries` in `src/dataranger/connectors/sql.py`):** Column projection, `WHERE <date> >= '<since>'::date` (`--days`), and `SELECT DISTINCT <ref_key>` are pushed to the database when patrolling via `--dbt-model` or warehouse SQL connectors.
- **Not pushed down for `patrol --db` / file patrols (`from_duckdb` and `from_files` in `src/dataranger/patrol.py:251-284`):** Both run `SELECT *` into pandas DataFrames in memory first, and `cli.py:412` applies `--days` afterward via `sql.filter_days` (`src/dataranger/connectors/sql.py:100-106`). That is why `Load` stayed ~1.33 s and peak RSS stayed ~2.1 GB even with `--days 7`.
- **In-memory patrol stages (`src/dataranger/bench/detect.py`, `src/dataranger/repair/agent.py`, `src/dataranger/patrol.py`):** `detect()` runs DuckDB SQL aggregations on an in-memory connection over the already-loaded DataFrame, while `Monitors`, per-partition reconciliation, candidate fix simulation, invariant checks, `fixed = t.copy()`, and `fixed_version.csv` export all run in pandas/Python memory.

</details>

## Questions? Ask Ranger Zero

The [documentation site](https://akshaysharma1088.github.io/dataranger/) has a helper in the corner of every page. Ask how to
install DataRanger, what a patrol does with your tables, or how it fits Snowflake, dbt, GitHub Actions and MCP, and he shows
the passage that answers it with a link to the page.

He is not a language model. He searches the docs in your browser, so there is no server and no key, and nothing you type is
sent anywhere. When the docs do not cover a question he says so and points you to the FAQ and GitHub.

![Ranger Zero answering a question on the documentation site](https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/ask-ranger-zero.gif?v=4)

## Contributing

Contributions are welcome. Issues labelled [good first issue](https://github.com/akshaysharma1088/dataranger/labels/good%20first%20issue) are small and come with clear steps; see [CONTRIBUTING.md](CONTRIBUTING.md) to get started. New here? The list of open starter tasks is in [Start here](https://github.com/akshaysharma1088/dataranger/issues/175).

Thank you to everyone who has contributed code and docs so far: [@shivakumar777-web](https://github.com/shivakumar777-web), [@YJuDeAd](https://github.com/YJuDeAd), [@Beehtrix](https://github.com/Beehtrix), [@amirplop](https://github.com/amirplop), [@KingEmma7](https://github.com/KingEmma7), [@Alberto7131](https://github.com/Alberto7131) and [@exitliqllm](https://github.com/exitliqllm). The [changelog](https://github.com/akshaysharma1088/dataranger/blob/main/CHANGELOG.md) credits each change.

## Citing

See `CITATION.cff`. Archived on Zenodo: [10.5281/zenodo.23787418](https://doi.org/10.5281/zenodo.23787418).

## License

MIT

<p align="center">
  <a href="https://pypi.org/project/dataranger/"><picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/cta-dark.svg?v=4"><img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/readme/cta.svg?v=4" alt="Fix what you can prove. Ask a person for the rest. pip install dataranger" width="900"></picture></a>
</p>
