# Daily patrol as an Argo CronWorkflow

[cronworkflow.yaml](cronworkflow.yaml) runs a daily DataRanger patrol on Kubernetes with
[Argo Workflows](https://argoproj.github.io/workflows/), at 06:17 UTC. It is one `CronWorkflow` with one
template:

- The `dataranger-source` git artifact checks out this repository to `/src`, because the demo
  database helper [`examples/scheduled/make_demo_db.py`](../scheduled/make_demo_db.py) is not part of the pip
  package. Remove it when you patrol your own tables.
- The container installs `dataranger==0.9.10` in `python:3.12-slim`, builds the demo DuckDB database and runs
  `dataranger patrol ... --json --fail-on-escalate`.

Exit code 2 means an incident needs a person. The container step then fails, so the workflow ends in
`Failed`, and that failure is the escalation signal. Clean runs (exit code 0) succeed. The JSON summary is in the
step's logs, and the reports (`dashboard.html`, `audit.jsonl`, `incidents.csv`, `fixed_version.csv`) are written to
`patrol-report/<run date>/` inside the container.

## What was checked

- `tests/test_argo_example.py` parses `cronworkflow.yaml` and checks the patrol command against DataRanger's own
  argument parser, so a mistyped or removed option fails the test. It needs no cluster.
- Checked against the Argo Workflows 4.1 documentation for the `CronWorkflow` fields (`schedules`, `timezone`,
  `concurrencyPolicy`) and git input artifacts.
- **Not run on a live cluster.** The manifest has not been applied to a Kubernetes cluster.

## Run it on the demo data

You need a Kubernetes cluster with Argo Workflows installed; a local one such as
[kind](https://kind.sigs.k8s.io/) is enough. Follow Argo's
[quick start](https://argo-workflows.readthedocs.io/en/latest/quick-start/), then:

1. `kubectl apply -n argo -f examples/argo/cronworkflow.yaml`
2. Wait for 06:17 UTC, or submit a one-off run from the same spec with the Argo CLI.
3. `argo list -n argo` and `argo get -n argo @latest` show the run. The demo data has planted problems, so it
   ends in `Failed` with exit code 2. That is the escalation signal working.

## Point it at your own tables

1. Replace the `make_demo_db.py` line (and the git artifact) with a step that makes a consistent DuckDB snapshot of
   your tables available after your load finishes. Replace `--db`, `--table`, `--ref-table`, `--manifest-table`
   and `--category` with your own, or use `--snowflake` or `--dbt-model` as in the
   [scheduled example](../scheduled/README.md#point-it-at-real-tables).
2. Change `schedules` to a time after your nightly load.
3. Put credentials in a Kubernetes `Secret` and pass them as environment variables, never in the manifest.

Reports can contain sensitive data. A report written inside the container is lost when the pod ends, so add an
output artifact if you want to keep `dashboard.html` after a failed run.