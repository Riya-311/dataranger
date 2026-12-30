# Scheduled patrols and CI

## Where it runs

<p align="center">
  <img src="https://raw.githubusercontent.com/akshaysharma1088/dataranger/main/docs/assets/runs-where-your-data-lives.jpg" alt="DataRanger reads from Snowflake, dbt models, DuckDB and files, and runs from the command line, a GitHub Action or an AI agent" width="820">
</p>

DataRanger reads from Snowflake, dbt models, DuckDB and files, and runs from the command line, a GitHub Action or an AI agent. Whatever the source, a patrol is three `SELECT` statements: nothing is written back.

A scheduled patrol can run with `--quiet`: it prints nothing to stdout when no incident needs a person, and prints the usual summary when one escalates, so a nightly log stays empty unless the job needs a look. Notes and errors still go to stderr, the exit code does not change, and `--quiet` cannot be combined with `--json`. See the [exit codes and report files reference](reference.md) for how to handle exit codes and `--json` output in CI.

To run it on a schedule, see the [GitHub Actions example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/scheduled/README.md), the [Airflow DAG example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/airflow/README.md), the [Prefect flow example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/prefect/README.md), the [Dagster asset example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/dagster/README.md) , the [Kestra flow example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/kestra/README.md) and the [Argo CronWorkflow example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/argo/README.md).

## JUnit XML report

Most CI systems can show JUnit XML as test results. Pass `--junit-out` to write the patrol in that format, so incidents sit next to the rest of your checks:

```bash
dataranger patrol ... --junit-out report.xml
```

There is one test case per incident. An incident that needs a person is a failure, one that was fixed or checked and left alone passes, and one still waiting on late data is skipped. A clean patrol writes a valid report with a single passing case. Writing the report does not change the exit code, so add `--fail-on-escalate` as well when the job itself should fail. The path must not be one of the input files, a file in the report folder such as `audit.jsonl`, or the `--summary-md` file, so the report can never replace patrol output or earlier summary text.

## GitHub Action

Run a patrol in CI, after a load or on a schedule. The action writes the result to the job summary, uploads the report, and fails the job when an incident needs a person.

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

After `dbt build`, one line is enough when the mapping is in the model's `meta` block:

```yaml
- uses: akshaysharma1088/dataranger@v0.10.0
  with:
    dbt-model: fct_payments
```

The same inputs work for DuckDB (`db`, `table`, `ref-table`, `manifest-table`) and files (`facts-file`, `ref-file`, `manifest-file`). Set `fail-on-escalate: "false"` to report without failing. The outputs `incidents`, `auto-fixed`, `no-action`, `escalate` and `report` are available to later steps. All inputs are listed in [action.yml](https://github.com/akshaysharma1088/dataranger/blob/main/action.yml).

## Airflow

Use the [daily patrol DAG example](https://github.com/akshaysharma1088/dataranger/tree/main/examples/airflow). Begin with a read-only connection and review generated reports before considering changes to production workflows.

## Prefect

Use the [daily patrol flow example](https://github.com/akshaysharma1088/dataranger/tree/main/examples/prefect). Begin with a read-only connection and review generated reports before considering changes to production workflows.

## Dagster

Use the [daily patrol asset example](https://github.com/akshaysharma1088/dataranger/tree/main/examples/dagster). Begin with a read-only connection and review generated reports before considering changes to production workflows.

## Kestra

See the [Kestra flow example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/kestra/README.md) and its [flow.yaml](https://github.com/akshaysharma1088/dataranger/blob/main/examples/kestra/flow.yaml) for a daily scheduled patrol running `dataranger==0.10.0` in Docker with `--json --fail-on-escalate`. Exit code `2` fails the Kestra run when human review is needed.

## Argo Workflows

See the [Argo CronWorkflow example](https://github.com/akshaysharma1088/dataranger/blob/main/examples/argo/README.md) and its [cronworkflow.yaml](https://github.com/akshaysharma1088/dataranger/blob/main/examples/argo/cronworkflow.yaml) for a daily scheduled patrol running `dataranger==0.9.10` on Kubernetes with `--json --fail-on-escalate`. Exit code `2` fails the workflow run when human review is needed.

## Webhook notifications

Pass `--notify-webhook URL` (or set `DATARANGER_WEBHOOK`) to post the patrol summary to chat whenever an incident needs a person. Add `--notify-always` to also post when nothing needs a person.

Supported incoming webhooks:

- **Slack** and classic **Microsoft Teams** connectors (`{"text": ...}`)
- **Mattermost** and **Rocket.Chat** (`{"text": ...}`, see setup below)
- **Microsoft Teams Workflows** (`.logic.azure.com`, `.powerplatform.com`; sent as an Adaptive Card)
- **Discord** (`discord.com`, `discordapp.com`; sent as `{"content": ...}`, cut at 2,000 characters)
- **Google Chat** (`chat.googleapis.com`; sent as `{"text": ...}` with plain-line formatting instead of Markdown tables, cut at 4,096 characters)
- **Telegram** (Bot API `sendMessage`, up to 4,096 characters, see setup below)
- **PagerDuty** (`events.pagerduty.com`, `events.eu.pagerduty.com`; sent as an Events API v2 trigger or resolve event, see below)

### Mattermost and Rocket.Chat

- **Mattermost:** In the product menu, go to **Integrations > Incoming Webhooks**, add a webhook, name it and choose the channel. Select **Add** and copy the URL (`/hooks/<key>`). [Mattermost splits long messages](https://docs.mattermost.com/developers/integrate/webhooks/incoming) into consecutive posts (16,383 characters per post since server 5.0), so DataRanger sends the whole summary.
- **Rocket.Chat:** Go to [Manage > Workspace > Integrations > New > Incoming](https://docs.rocket.chat/docs/integrations). Enable the integration, set **Post to Channel** and **Post as** (a channel member with permission to impersonate other users), then save and copy the **Webhook URL** (`/hooks/<id>/<token>`). DataRanger cuts at a line break and notes what was left out to fit the default of 5,000 characters (some emoji count as two). If your workspace sets a lower [message limit](https://docs.rocket.chat/docs/message), it may still reject the summary.

Store the URL as `DATARANGER_WEBHOOK` in your scheduler's secrets. Neither service needs a particular hostname. Both get the same `{"text": ...}` body as Slack. On hosts without a special payload format, the Rocket.Chat limit applies to any path ending in `/hooks/<id>/<token>`, including behind a site prefix.

### Telegram

Create a bot with @BotFather. Start a conversation with the bot or add it to a group where it can post.
Set `DATARANGER_TELEGRAM_CHAT_ID` to the destination chat ID (keep the minus sign for groups) or a channel
username such as `@patrol_alerts`. Store the full `https://api.telegram.org/bot<token>/sendMessage` URL
as the secret `DATARANGER_WEBHOOK` in your scheduler. It contains the bot token, so keep it out of command
history and logs.

For example, with both variables set, run your usual patrol with `--notify-always` to check delivery even
on a clean day. Remove that flag to send only when someone needs to review an incident. The bot sends
[plain text](https://core.telegram.org/bots/api#sendmessage) and cuts long summaries at whole lines to fit
4,096 characters. A missing chat ID skips delivery and prints a note without changing the patrol exit code.

### PagerDuty

To page the on-call person instead of posting to chat:

1. In PagerDuty, open the service that should receive the page, add an **Events API v2** integration and copy its **Integration Key** (the routing key).
2. Put the key in the environment as `DATARANGER_PAGERDUTY_ROUTING_KEY`, from your scheduler's or CI's secret store, and point the webhook at PagerDuty's Events API:

```bash
export DATARANGER_PAGERDUTY_ROUTING_KEY=...   # from a secret store, not the command line
dataranger patrol ... --notify-webhook https://events.pagerduty.com/v2/enqueue
```

For an account in PagerDuty's EU region use `https://events.eu.pagerduty.com/v2/enqueue`.

The page is a `trigger` event. Its summary names the table, counts the incidents and lists the partitions that need a person, cut at a partition to fit PagerDuty's 1,024-character limit with a count of what was left out. The full patrol summary is in the event's details. The source is the table name and the severity is `error`. Every event for a table carries the same `dedup_key`, `dataranger:<table>`, so a patrol that runs on a schedule updates the one open alert for that table instead of paging again on every run; once the alert is resolved, the next patrol that finds a problem opens a new one. With `--notify-always`, a patrol where nothing needs a person sends a `resolve` event with the same `dedup_key`, which closes that table's open alert, so it no longer has to be closed by hand once the data is fine again. A resolve when no alert is open does nothing, so DataRanger keeps nothing between runs, and a clean patrol of one table never closes another table's alert. Without `--notify-always`, a clean patrol sends nothing and the alert stays open until someone resolves it.

If `DATARANGER_PAGERDUTY_ROUTING_KEY` is not set, nothing is sent and the patrol prints a note to stderr; the exit code does not change. DataRanger never prints the routing key.
