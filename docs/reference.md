# Exit codes and report files

Reference for the process exit codes returned by `dataranger` and the files written to the report folder (`dataranger-report/` by default for `patrol`, `dataranger-demo/` by default for `demo`, or the path passed to `--out`).

## Exit codes

| Code | Meaning | When it happens | Example command |
| --- | --- | --- | --- |
| `0` | Success | `patrol` finished with no escalated incidents, or without `--fail-on-escalate`. Also returned on success by `demo`, `totals`, `calibrate`, `bench`, `note`, `plan`, and `mcp`. | `dataranger demo` |
| `1` | Runtime or input error | Missing or unreadable input files, missing mapped columns, empty facts table, invalid `--labels` file in `calibrate`, `totals` trailer mismatch/error, or invalid `note` arguments. | `dataranger patrol --facts-file missing.csv --ref-file customers.csv --manifest-file control_totals.csv` |
| `2` | Escalation gate triggered | `patrol --fail-on-escalate` when one or more incidents have `decision == "escalate"` (report files are still written before exiting). | `dataranger patrol --facts-file payments.csv --ref-file customers.csv --manifest-file control_totals.csv --key payment_id --reference customer_id --date booking_date --segment channel --amount amount --fail-on-escalate` |
| `2` | CLI usage error | Invalid CLI flags or missing required arguments from `argparse` (no report or JSON summary is printed to `stdout`). | `dataranger patrol --unknown-flag` |

!!! note "Webhook notifications"
    If `--notify-webhook` (or `DATARANGER_WEBHOOK`) fails to post, `dataranger` prints a note to `stderr` and keeps the patrol's exit code (`0` or `2`).

### Handling exit codes in CI

```bash
set +e
summary=$(dataranger patrol --dbt-model fct_payments --days 7 --json --fail-on-escalate --out patrol-report)
rc=$?
set -e

case "$rc" in
  0) echo "Patrol clean or all incidents auto-fixed." ;;
  2)
    if [ -n "$summary" ]; then
      echo "Patrol found escalated incidents; inspect patrol-report/dashboard.html."
      echo "$summary"
    else
      echo "CLI usage error (for example, a mistyped flag)."
      exit "$rc"
    fi
    ;;
  *) echo "Patrol failed with runtime/input error ($rc)." ; exit "$rc" ;;
esac
```

## Report files

By default, `patrol` writes its outputs to `dataranger-report/` and `demo` writes to `dataranger-demo/` (override either with `--out DIR`). Input tables are never modified in place.

| File | When written | Contents |
| --- | --- | --- |
| `dashboard.html` | Always (`patrol`, `demo`) | Self-contained HTML morning report showing detected incidents, candidate repairs, verification against control totals, and escalations. |
| `audit.jsonl` | Always (`patrol`, `demo`) | One JSON line per incident with evidence, candidate fixes, and the chosen decision. Used by `dataranger calibrate --audit` and MCP inspection tools. |
| `incidents.csv` | Always (`patrol`, `demo`) | One row per incident for spreadsheets and scripts. Columns: `partition`, `problems`, `decision`, `action`, `tier`, `residual`, plus `runbook` when `--runbooks` is passed and `details` when a day has [empty amounts](#days-with-empty-amounts). Whole-table incidents use `(whole table)` as `partition`. |
| `fixed_version.csv` | When a verified fix is produced | A copy of the table with verified repairs applied, for review or downstream loading. |
| `metadata.csv` | When metadata checks run | Column-level metadata/definition coverage and check results. |
| `resolutions.jsonl` | Appended by `dataranger note` | One JSON line per recorded human resolution (`partition`, `decision`, `checked`, `timestamp`). |

### Markdown job summary (`--summary-md`)

Pass `--summary-md FILE` to `dataranger patrol` to append a concise Markdown summary (for example, `$GITHUB_STEP_SUMMARY` in GitHub Actions) alongside the report folder.

### Days left alone that differ from the source

A day within the [certified threshold](glossary.md#certified-threshold) is left alone even when it does not match the source exactly. The terminal summary and the Markdown summary then say how much is open, for example:

```text
1 day left alone is 10 rows and 1,000.00 short of the source.
```

- Days that are short and days that are over are never set off against each other: each direction has its own line. A day with fewer rows but a higher amount appears in both.
- `--json` lists each such day under `left_alone_gaps`, with `partition`, `rows` and `amount` as loaded minus source, so a negative number is short. The key is absent when every day left alone matches.
- The amount is unknown (`null`) when the day's control total is blank, or when the table may hold more than one currency. A currency is recognised by a text column named like `currency`, `order_currency` or `ccy`; nested values in it, such as `{"code": "EUR"}` in JSONL, are not compared, so the amount is unknown. Warehouse sources read only the mapped columns, so there it must be the segment or category.
- The figures compare whole-day totals. Rows that only moved from one segment to another do not show.

This changes no decision and no exit code, and `--quiet` still prints nothing when no incident needs a person.

### Days with empty amounts

When a day does not match its control totals and some of its rows have no amount, the report says so next to `reconcile_gap`, for example:

```text
4 of 16 rows have no amount
```

- The dashboard, the Markdown summary and the JUnit report of a day that needs a person show it beside the problem. `incidents.csv` gets a last column, `details`, only when at least one day has such rows.
- In `audit.jsonl`, the `reconcile_gap` entry under `context.alerts` carries the count as `rows_without_amount`. The key is absent when every row has an amount.
- A zero is an amount. An amount column that holds text, such as `n/a` or a single space, is still refused before the patrol starts.
- The count is a fact about the loaded rows. It does not say whether the source has empty amounts too.

Rows with no amount that share a customer, day, segment and category look alike, but `duplicate_rows` counts them only when the day has more rows than its control totals, in total or in a segment. The alert also stays when an automatic repair fits the day best, or when the day has no usable row count. Rows sent again under the same key are reported as `duplicate_keys` either way.

This changes no decision: the same fixes are tried and compared as before.

### JUnit XML report (`--junit-out`)

Pass `--junit-out FILE` to `dataranger patrol` to write a JUnit XML report to that file, for CI systems that show test results. The file holds one test case per incident: a failure when an incident needs a person, a pass when it was fixed or checked and left alone, and a skipped case when it is still waiting on late data. A clean patrol writes one passing case. The option does not change the exit code.

## Control totals from SQLite

Build control totals directly from a SQLite table (read-only) without exporting it first:

```bash
dataranger totals --sqlite shop.db --table raw_transactions --out control_totals.csv
```

Supports `--date`, `--segment`, `--amount`, `--key`, `--extras`, `--distinct`, and `--days`. Use `--out PATH`; `--out-table` is only for `--db` (DuckDB). See [SQLite integration](sqlite.md).

## Control totals from MySQL or MariaDB

Build control totals directly from a MySQL or MariaDB table (read-only) using `DATARANGER_MYSQL_URL` or `--mysql ENV_VAR`:

```bash
dataranger totals --mysql --table raw_transactions --out control_totals.csv
```

Supports `--date`, `--segment`, `--amount`, `--key`, `--extras`, `--distinct`, and `--days`. Use `--out PATH`; `--out-table` is only for `--db` (DuckDB). See [MySQL and MariaDB integration](mysql.md).

## Control totals from Oracle

Use the URL in `DATARANGER_ORACLE_URL` or name another environment variable with `--oracle ENV_VAR`.

```bash
dataranger totals --oracle --table sales.raw_transactions --out control_totals.csv
```

The command reads the table in a read-only transaction and writes a local file. Use `--days` to limit the rows fetched, `--date`, `--segment` and `--amount` to map columns, and `--key`, `--extras` and `--distinct` for additional measures. See [Oracle integration](oracle.md#build-control-totals).
