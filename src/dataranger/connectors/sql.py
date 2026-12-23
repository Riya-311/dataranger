"""SQL shared by the connectors: safe identifiers, the three SELECTs, and tidying what comes back."""
from __future__ import annotations

import re
from datetime import date, timedelta

import pandas as pd

_SIMPLE = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*")
_QUOTED = re.compile(r'"[^"]+"')
_BACKTICKED = re.compile(r"`[^`\\]+`")  # BigQuery: `my-project`.`dataset`.`table`


def relation(name: str, what: str = "table", backticks: bool = False) -> str:
    """Check a possibly qualified table name (db.schema.table, parts may be "quoted") and return it unchanged.

    Names go straight into SQL, so anything that is not a plain or quoted identifier is refused. With
    `backticks` (BigQuery, MySQL), parts may be `quoted` with backticks instead.
    """
    parts = re.findall(r'"[^"]*"|`[^`]*`|[^.]+', name or "")
    quoted = (lambda p: _QUOTED.fullmatch(p) or _BACKTICKED.fullmatch(p)) if backticks else _QUOTED.fullmatch
    if not parts or ".".join(parts) != name or not all(_SIMPLE.fullmatch(p) or quoted(p) for p in parts):
        raise ValueError(f"{what} name {name!r} is not valid: use letters, digits and underscores, "
                         'optionally qualified as database.schema.table, with "quotes" around unusual parts')
    return name


def column(name: str, what: str = "column") -> str:
    if not name or not _SIMPLE.fullmatch(name):
        raise ValueError(f"{what} name {name!r} is not valid: use letters, digits and underscores")
    return name


def backticked(name: str) -> str:
    """A checked identifier or qualified table name written for MySQL and MariaDB: every part in `backticks`.

    MySQL reads "double quotes" as a string unless ANSI_QUOTES is on, so a "quoted" part becomes `quoted`,
    and plain parts are quoted too, so a column named like a reserved word (key, order) still works. A backtick
    inside a "quoted" part is doubled, which is how MySQL escapes it.
    """
    parts = re.findall(r'"[^"]*"|`[^`]*`|[^.]+', name)
    return ".".join("`" + (p[1:-1] if p[0] in "\"`" else p).replace("`", "``") + "`" for p in parts)


# Oracle's reserved words (V$RESERVED_WORDS, reserved = 'Y'): a column or table with one of these names,
# such as DATE or LEVEL, has to be written in "quotes".
_ORACLE_RESERVED = frozenset("""
ACCESS ADD ALL ALTER AND ANY AS ASC AUDIT BETWEEN BY CHAR CHECK CLUSTER COLUMN COMMENT COMPRESS CONNECT
CREATE CURRENT DATE DECIMAL DEFAULT DELETE DESC DISTINCT DROP ELSE EXCLUSIVE EXISTS FILE FLOAT FOR FROM
GRANT GROUP HAVING IDENTIFIED IMMEDIATE IN INCREMENT INDEX INITIAL INSERT INTEGER INTERSECT INTO IS LEVEL
LIKE LOCK LONG MAXEXTENTS MINUS MLSLABEL MODE MODIFY NOAUDIT NOCOMPRESS NOT NOWAIT NULL NUMBER OF OFFLINE
ON ONLINE OPTION OR ORDER PCTFREE PRIOR PUBLIC RAW RENAME RESOURCE REVOKE ROW ROWID ROWNUM ROWS SELECT
SESSION SET SHARE SIZE SMALLINT START SUCCESSFUL SYNONYM SYSDATE TABLE THEN TO TRIGGER UID UNION UNIQUE
UPDATE USER VALIDATE VALUES VARCHAR VARCHAR2 VIEW WHENEVER WHERE WITH
""".split())


def oracle_name(name: str) -> str:
    """A checked identifier or qualified table name written for Oracle.

    Plain parts stay unquoted, which Oracle reads without regard to case. A reserved word is quoted in upper
    case, the name Oracle stores for an unquoted identifier. A "quoted" part is left as given.
    """
    parts = re.findall(r'"[^"]*"|[^.]+', name)
    return ".".join(f'"{p.upper()}"' if p.upper() in _ORACLE_RESERVED else p for p in parts)


def cutoff(days: int | None, today: date | None = None) -> date | None:
    """First date to read when only the last `days` days are wanted (today counts as day one)."""
    if days is None:
        return None
    if days < 1:
        raise ValueError("days must be 1 or more")
    return (today or date.today()) - timedelta(days=days - 1)


def build_queries(table: str, ref_table: str, manifest_table: str, mapping, days: int | None = None,
                  today: date | None = None, dialect: str | None = None) -> tuple[str, str, str]:
    """The three read-only queries of a patrol. Only the mapped columns of the facts are selected, to keep
    transfers small; the control totals are read whole, so optional measures such as hash_total are not dropped.

    dialect "bigquery" accepts `backtick` quoted table names and writes the date cutoff as a plain '...' string
    literal (BigQuery has no :: cast). BigQuery coerces that literal to the date column's own type, so the cutoff
    works for DATE, DATETIME and TIMESTAMP columns (a TIMESTAMP is compared at 00:00 UTC). The column itself is
    not wrapped in a function, so a table partitioned on it is still pruned to the --days window.

    dialect "mysql" (MySQL and MariaDB) writes every table and column name in `backticks` and the cutoff as a
    standard DATE '...' literal, which both servers compare with DATE and DATETIME columns. Here too the column is
    not wrapped in a function, so an index or a partition on it can still be used.

    dialect "oracle" quotes reserved words (see `oracle_name`) and writes the cutoff as a DATE '...' literal,
    with the column left unwrapped so an index or a partition on it can still be used.

    dialect "sqlite" writes the cutoff as a plain '...' string literal, which SQLite compares with its TEXT dates;
    SQLite has no `::` cast and does not accept the DATE '...' literal form.
    """
    bigquery, mysql = dialect == "bigquery", dialect == "mysql"
    sqlite, oracle = dialect == "sqlite", dialect == "oracle"
    since = cutoff(days, today)
    literal = ""
    if since:
        literal = (f"'{since.isoformat()}'" if bigquery or sqlite else f"DATE '{since.isoformat()}'" if mysql or oracle
                   else f"'{since.isoformat()}'::date")
    name = backticked if mysql else oracle_name if oracle else (lambda n: n)
    where = f" where {name(column(mapping.date, 'date column'))} >= {literal}" if since else ""
    fact_cols = [mapping.key, mapping.reference, mapping.date, mapping.segment, mapping.amount]
    if mapping.category:
        fact_cols.append(mapping.category)
    fact_cols = list(dict.fromkeys(column(c) for c in fact_cols))
    column(mapping.segment, "segment column")
    facts, refs, totals = (name(relation(table_name, what, backticks=bigquery or mysql)) for table_name, what in
                           ((table, "fact table"), (ref_table, "reference table"),
                            (manifest_table, "control totals table")))
    return (
        f"select {', '.join(name(c) for c in fact_cols)} from {facts}{where}",
        f"select distinct {name(column(mapping.ref_key, 'reference key'))} from {refs}",
        f"select * from {totals}{where}",  # every column: the table is small, and optional measures ride along
    )


def is_measure(name: str) -> bool:
    """An optional control measure (issue #87), by its lower-case column name."""
    return name in ("hash_total", "min_amount", "max_amount") or name.startswith("distinct_")


def _match_case(df: pd.DataFrame, wanted: list[str]) -> pd.DataFrame:
    """Warehouses such as Snowflake return TXN_ID for txn_id. Rename columns to the names the user gave."""
    lower = {str(c).lower(): c for c in df.columns}
    return df.rename(columns={lower[w.lower()]: w for w in wanted if w.lower() in lower and lower[w.lower()] != w})


def normalize(facts: pd.DataFrame, refs: pd.DataFrame, manifest: pd.DataFrame, mapping):
    """Give the frames the column names and numeric types a patrol expects, whatever the warehouse returned."""
    fact_cols = [mapping.key, mapping.reference, mapping.date, mapping.segment, mapping.amount]
    if mapping.category:
        fact_cols.append(mapping.category)
    facts = _match_case(facts, fact_cols)
    refs = _match_case(refs, [mapping.ref_key])
    manifest = _match_case(manifest, [mapping.date, mapping.segment, "n", "amount"])
    manifest = manifest.rename(columns={c: str(c).lower() for c in manifest.columns if is_measure(str(c).lower())})
    if mapping.amount in facts:  # NUMBER columns can arrive as Decimal objects
        facts[mapping.amount] = pd.to_numeric(facts[mapping.amount], errors="coerce").astype(float)
    for col in manifest.columns:
        if col in ("n", "amount") or is_measure(str(col)):
            manifest[col] = pd.to_numeric(manifest[col], errors="coerce").astype(float)
    return facts, refs, manifest


def filter_days(facts: pd.DataFrame, manifest: pd.DataFrame, mapping, days: int | None, today: date | None = None):
    """The same last-N-days window for sources that are read whole (DuckDB files, CSV, Parquet)."""
    since = cutoff(days, today)
    if since is None or mapping.date not in facts or mapping.date not in manifest:
        return facts, manifest
    keep = lambda df: df[pd.to_datetime(df[mapping.date]).dt.date >= since].reset_index(drop=True)
    return keep(facts), keep(manifest)
