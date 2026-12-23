"""Read a patrol's own three tables straight from Oracle Database. Read-only: SELECT statements, nothing else.

Needs the Oracle driver: pip install "dataranger[oracle]" (python-oracledb in its Thin mode, so no Oracle
Client libraries are needed; Thin mode talks to Oracle Database 12.1 and later). The session runs
SET TRANSACTION READ ONLY before any query, so the three SELECTs see one consistent snapshot and a write in
that transaction is refused. Oracle ignores that protection for SYS: connect as a user with SELECT grants only.
"""
from __future__ import annotations

import os
import time
from urllib.parse import unquote, urlsplit

import pandas as pd

from . import sql
# The #220 scrub, shared with the Postgres source: a URL's password before the `@` and in a `password`
# query parameter, in its percent-encoded and decoded forms, longest first.
from .postgres import _secrets_of

INSTALL = 'An Oracle source needs the Oracle driver: pip install "dataranger[oracle]"'

# The URL of `patrol --oracle`. An environment variable, never a flag value, so a password cannot land in
# shell history or a job log.
URL_ENV = "DATARANGER_ORACLE_URL"

EXAMPLE = "oracle://user:password@host:1521/service_name"

# URL query parameters, passed to the driver under the same name. `password` is read too, and scrubbed like
# the one before the `@`; anything else is refused, so a typo is not silently ignored.
QUERY_ARGS = ("protocol", "sid", "tcp_connect_timeout")

# ORA-01466: a read-only transaction cannot read a table whose definition changed (CREATE, TRUNCATE, ALTER) at
# or just after the transaction's start, and Oracle times this only to within a few seconds. A patrol that runs
# right after a load can meet it, so it starts a new transaction after a pause.
ATTEMPTS = 3
RETRY_SECONDS = 5


def url_from_env(name: str | None = None) -> str:
    """The connection URL for an Oracle source, from the environment variable `name` (default URL_ENV)."""
    var = name or URL_ENV
    url = (os.environ.get(var) or "").strip()
    if not url:
        raise ValueError(f"no Oracle URL in {var}: set it to a URL such as {EXAMPLE}")
    return url


def params_from_url(url: str) -> dict:
    """python-oracledb connection arguments for a URL such as oracle://user:password@host:1521/service_name.

    The path is the service name. A database reached by SID instead takes `?sid=NAME` and no path. The user,
    password and names are percent-decoded. Error messages never quote the URL.
    """
    scheme, sep, _ = (url or "").strip().partition("://")
    if not sep or scheme.lower() != "oracle":
        raise ValueError(f"the Oracle URL must start with oracle://, such as {EXAMPLE}")
    parts = urlsplit(url.strip())
    args: dict = {}
    if parts.hostname:
        args["host"] = parts.hostname
    if parts.port is not None:  # urlsplit raises ValueError for a port that is not a number
        args["port"] = parts.port
    if parts.username:
        args["user"] = unquote(parts.username)
    if parts.password is not None:
        args["password"] = unquote(parts.password)
    service = unquote(parts.path.lstrip("/"))
    if service:
        args["service_name"] = service
    # Split the query by hand, as the Postgres scrub does: `%XX` is decoded and `+` stays `+`.
    for pair in filter(None, parts.query.split("&")):
        key, _, value = pair.partition("=")
        key, value = unquote(key), unquote(value)
        if key.lower() == "password":
            args["password"] = value
        elif key == "tcp_connect_timeout":
            if not value.isdigit():
                raise ValueError("the tcp_connect_timeout parameter of the Oracle URL takes a whole number of seconds")
            args[key] = int(value)
        elif key in QUERY_ARGS:
            args[key] = value
        else:
            raise ValueError(f"the Oracle URL has a parameter DataRanger does not use: {key!r} "
                             f"(it takes {', '.join(QUERY_ARGS)}, password)")
    if "host" not in args:
        raise ValueError(f"the Oracle URL names no host, such as {EXAMPLE}")
    if ("service_name" in args) == ("sid" in args):
        raise ValueError("the Oracle URL needs one of a service name (the path) or ?sid=NAME")
    return args


def _scrub(text: str, params: dict) -> str:
    """Remove the URL's password from a driver message: a driver may echo what it was given."""
    for secret in _secrets_of(str(params.get("url") or "")):
        text = text.replace(secret, "***")
    return text


def connect(params: dict):
    """Open a read-only transaction with python-oracledb. `params` is `{"url": ...}`, from the environment."""
    try:
        import oracledb as driver
    except ImportError:
        raise SystemExit(INSTALL) from None
    conn = driver.connect(**params_from_url(params["url"]))
    try:
        conn.module = "dataranger"  # shown in V$SESSION, so the connection is easy to spot
        cur = conn.cursor()
        try:
            cur.execute("set transaction read only")  # must be the transaction's first statement
        finally:
            cur.close()
    except Exception:
        conn.close()
        raise
    return conn


def _keep_integers(frame: pd.DataFrame, rows: list) -> None:
    """Keep whole numbers exact in a column that also holds NULLs.

    pandas would make such a column float64, which rounds an ID above 2**53, so that an unknown
    customer could read as a known one. Int64 holds the NULLs; a value too big for it stays a Python int.
    """
    for i, column in enumerate(frame.columns):
        values = [row[i] for row in rows]
        present = [v for v in values if v is not None]
        if not present or len(present) == len(values) or any(type(v) is not int for v in present):
            continue
        fits = -(2**63) <= min(present) and max(present) < 2**63
        frame[column] = pd.Series(values, index=frame.index, dtype="Int64" if fits else object)


def _frame(conn, query: str) -> pd.DataFrame:
    cur = conn.cursor()
    try:
        cur.arraysize = 5000  # the default of 100 costs one round trip per hundred rows
        cur.execute(query)
        columns = [d[0] for d in cur.description]
        rows = list(cur.fetchall())
        frame = pd.DataFrame(rows, columns=columns)
        _keep_integers(frame, rows)
        # CHAR and NCHAR values come back padded with spaces to the column's width. A CHAR(10) segment
        # would then match none of the control totals a VARCHAR2 column holds.
        for d in cur.description:
            if getattr(d[1], "name", "") in ("DB_TYPE_CHAR", "DB_TYPE_NCHAR"):
                frame[d[0]] = frame[d[0]].map(lambda v: v.rstrip(" ") if isinstance(v, str) else v)
        return frame
    finally:
        cur.close()


def _first_line(e: Exception) -> str:
    return (str(e).strip().splitlines() or [type(e).__name__])[0]


def _connect_error(e: Exception) -> str:
    """python-oracledb puts the cause, such as "Connection refused", on the line after its own message."""
    lines = [line.strip() for line in str(e).splitlines() if line.strip() and not line.startswith("Help:")]
    return " ".join(lines[:2]) or type(e).__name__


def run_queries(queries, params: dict, opener=None) -> tuple:
    """Open a session, run the read-only queries and close it. Server errors come back as one readable line."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            conn = (opener or connect)(params)
        except SystemExit:
            raise
        except Exception as e:
            raise ValueError(_scrub(f"could not connect to Oracle: {_connect_error(e)}", params)) from None
        try:
            return tuple(_frame(conn, q) for q in queries)
        except Exception as e:
            if "ORA-01466" not in str(e) or attempt == ATTEMPTS:
                raise ValueError(_scrub(f"Oracle query failed: {_first_line(e)}", params)) from None
        finally:
            conn.close()
        time.sleep(RETRY_SECONDS)


def from_oracle(table: str, ref_table: str, manifest_table: str, mapping, days: int | None = None,
                url: str | None = None, url_env: str | None = None, opener=None):
    """Read facts, reference keys and control totals straight from Oracle, as `from_postgres` does.

    The URL comes from `url`, or from the environment variable `url_env` (default URL_ENV). `days` is pushed
    into the facts and manifest SELECTs by `sql.build_queries`, so nothing is read whole and filtered afterwards.
    """
    queries = sql.build_queries(table, ref_table, manifest_table, mapping, days, dialect="oracle")
    params = {"url": url or url_from_env(url_env)}
    return sql.normalize(*run_queries(queries, params, opener), mapping)
