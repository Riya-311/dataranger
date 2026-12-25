# Daily patrol from a Kestra flow

[flow.yaml](flow.yaml) runs a daily DataRanger patrol as a Kestra flow. It has
two tasks:

- `clone-repo` clones the repository so the flow can run
  `examples/scheduled/make_demo_db.py` (the demo generator is not bundled in the
  `pip` package).
- `patrol` runs `dataranger==0.9.10` inside `python:3.12-slim`, builds the demo
  DuckDB database, and executes
  `dataranger patrol ... --json --fail-on-escalate`.

Exit code `2` means an incident needs a person. Because Kestra treats any
non-zero exit code as a failed task, the failed run is the escalation signal.
Clean runs (exit code `0`) succeed.

Each run writes its reports to `patrol-report/<run date>/` (`dashboard.html`,
`audit.jsonl`, `incidents.csv`, and `fixed_version.csv`).

## Run it on the demo data

1. Import `examples/kestra/flow.yaml` into Kestra (**Flows → Create**).
2. Click **Execute** to trigger a manual run.
3. The demo data has planted problems, so the `patrol` task finishes as
   **Failed** with exit code `2` and writes reports inside the task's working
   directory.

> **Note on report storage:** Reports stay in the task's working directory
> unless you configure Kestra `outputFiles` to retain them after a failed run.
> Also note that this flow's YAML structure and CLI command are tested offline
> via `tests/test_kestra_example.py`; it has not yet been executed on a live
> Kestra server.

## Point it at your own tables

1. Replace the `make_demo_db.py` line in `flow.yaml` with a step that fetches or
   builds a DuckDB snapshot of your real tables.
2. Update `--db`, `--table`, `--ref-table`, `--manifest-table`, and `--category`
   (or swap in your own column mapping flags) to match your schema.
3. Adjust the `cron` expression under `triggers` (default `17 6 * * *`, 06:17 UTC)
   to run after your nightly load.