# Oracle integration

```bash
pip install "dataranger[oracle]"
export DATARANGER_ORACLE_URL="oracle://ranger:password@localhost:1521/FREEPDB1"
dataranger patrol --oracle --table sales.transactions --ref-table sales.customers \
  --manifest-table sales.control_totals --days 7
```

The `dataranger[oracle]` extra installs [python-oracledb](https://python-oracledb.readthedocs.io/), used in its Thin mode, so no Oracle Client libraries are needed. Thin mode talks to Oracle Database 12.1 and later. DataRanger runs `SET TRANSACTION READ ONLY` and then three `SELECT` statements, so all three see the same snapshot. If a table was created, truncated or altered moments earlier, Oracle may answer `ORA-01466`; DataRanger then waits a few seconds and tries again in a new transaction. Only the mapped columns of the facts are selected. The connection names itself `dataranger` in the `MODULE` column of `V$SESSION`.

## Use a read-only user

Connect as a user that has `SELECT` on the three tables and nothing more. The read-only transaction refuses `INSERT`, `UPDATE` and `DELETE`, but Oracle does not apply it to `SYS`, and it is not a substitute for grants.

## The URL

The URL comes from an environment variable, never from a flag, so the password does not land in shell history or a job log. It is scrubbed from error messages.

- `DATARANGER_ORACLE_URL` is the default: `oracle://user:password@host:1521/service_name`.
- `--oracle PATROL_ORACLE` reads the variable named there instead.
- For a database reached by SID, leave out the path and add `?sid=NAME`.
- `?protocol=tcps` connects over TLS, and `?tcp_connect_timeout=10` limits the wait in seconds.

Percent-encode a user name or password that holds `@`, `:`, `/`, `?`, `#` or `%`, such as `p%40ss` for `p@ss`.

## Tables and columns

- A table may be qualified with its schema, such as `sales.transactions`.
- Names are matched without regard to case. A column named with a reserved word, such as `DATE` or `LEVEL`, is quoted for you.
- A name created in `"Mixed Case"` must be given in quotes for a table. Columns named that way are not supported: put a view over the table.
- Column names may hold letters, digits, `_` and `$`. A view is also the way to rename a column that holds `#`.
- The control totals table uses the same date and segment column names as the facts. `--date` and `--segment` apply to both.
- The control totals table needs one row per date and segment, plus a row with segment `*` for each date's whole-day total. Patrol stops and names the dates if the `*` rows are missing. Its columns are `n` (rows) and `amount` (sum).
- An Oracle `DATE` carries a time of day. Days are compared by calendar date.
- Trailing spaces of `CHAR` and `NCHAR` values are removed.

The metadata check that `--db` and `--snowflake` run is skipped on this path. dbt targets on Oracle are not supported: this source reads the tables directly.

## Tests

Most tests stub the driver. The tests that need a server run when `DATARANGER_ORACLE_TEST_URL` points at a database whose user may create tables. The `oracle` job in CI runs them against Oracle Database Free:

```bash
docker run -d --name dr-oracle -p 1521:1521 -e ORACLE_PASSWORD=ranger \
  -e APP_USER=ranger -e APP_USER_PASSWORD=ranger gvenzl/oracle-free:23-slim-faststart
export DATARANGER_ORACLE_TEST_URL="oracle://ranger:ranger@127.0.0.1:1521/FREEPDB1"
pytest -q tests/test_oracle_source.py
```
