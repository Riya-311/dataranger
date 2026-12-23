"""The direct Oracle source: `patrol --oracle`.

As with `--postgres`, the URL comes from an environment variable, never from a flag, the transaction is
read-only, and the password is scrubbed from anything this code prints. Most tests stub the driver; the ones
that need a real server run only when DATARANGER_ORACLE_TEST_URL is set, as the `oracle` CI job does.
"""

from __future__ import annotations

import importlib.util
import os
import sys
import types
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from dataranger.connectors import oracle as ora
from dataranger.connectors import sql
from dataranger.patrol import Mapping

HAVE_DRIVER = bool(importlib.util.find_spec("oracledb"))
needs_driver = pytest.mark.skipif(not HAVE_DRIVER, reason='needs the driver: pip install "dataranger[oracle]"')
SERVER = os.environ.get("DATARANGER_ORACLE_TEST_URL")
needs_server = pytest.mark.skipif(not (HAVE_DRIVER and SERVER),
                                  reason="set DATARANGER_ORACLE_TEST_URL to a reachable database to run this")

MAPPING = Mapping(key="txn_id", reference="customer_id", ref_key="customer_id", date="txn_date",
                  segment="channel", amount="amount", category=None)
URL = "oracle://ranger:secret@db.internal:1521/SHOP"


class FakeCursor:
    """A cursor that answers like python-oracledb: upper-case names in `description`, rows as tuples."""

    def __init__(self, connection, frame, types_by_column=None, error=None):
        self.connection = connection
        self.frame = frame
        self.types = types_by_column or {}
        self.error = error
        self.arraysize = 100

    def execute(self, query):
        self.connection.queries.append(query)
        if self.error:
            raise self.error

    @property
    def description(self):
        return [(name, types.SimpleNamespace(name=self.types.get(name, "DB_TYPE_VARCHAR")))
                for name in self.frame.columns]

    def fetchall(self):
        return list(self.frame.itertuples(index=False, name=None))

    def close(self):
        pass


class FakeConnection:
    def __init__(self, frames, types_by_column=None, error=None):
        self.frames = list(frames)
        self.types = types_by_column
        self.error = error
        self.queries = []
        self.closed = False
        self.seen = 0

    def cursor(self):
        frame = self.frames[self.seen]
        self.seen += 1
        return FakeCursor(self, frame, self.types, self.error)

    def close(self):
        self.closed = True


def _frames():
    facts = pd.DataFrame(
        {
            "TXN_ID": [1, 2],
            "CUSTOMER_ID": [10, 11],
            "TXN_DATE": [datetime(2026, 12, 1), datetime(2026, 12, 2)],
            "CHANNEL": ["web", "app"],
            "AMOUNT": [5.0, 6.0],
        }
    )
    refs = pd.DataFrame({"CUSTOMER_ID": [10, 11]})
    manifest = pd.DataFrame({"TXN_DATE": [datetime(2026, 12, 1)], "CHANNEL": ["*"], "N": [2], "AMOUNT": [11.0]})
    return facts, refs, manifest


def _raising(message):
    def refused(params):
        raise RuntimeError(message)

    return refused


def test_the_url_comes_from_the_environment_and_days_reaches_the_query(monkeypatch):
    monkeypatch.setenv(ora.URL_ENV, URL)
    seen, opened = {}, []

    def opener(params):
        seen.update(params)
        conn = FakeConnection(_frames())
        opened.append(conn)
        return conn

    facts, refs, manifest = ora.from_oracle("transactions", "customers", "control_totals", MAPPING, days=7,
                                            opener=opener)
    assert seen["url"] == URL
    assert len(opened) == 1 and opened[0].closed
    since = sql.cutoff(7).isoformat()
    queries = opened[0].queries
    assert queries[0].endswith(f"from transactions where txn_date >= DATE '{since}'"), queries[0]
    assert queries[1] == "select distinct customer_id from customers"
    assert queries[2] == f"select * from control_totals where txn_date >= DATE '{since}'"
    # Oracle answers in upper case; the frames come back under the names the mapping uses.
    assert list(facts.columns) == ["txn_id", "customer_id", "txn_date", "channel", "amount"]
    assert list(refs.columns) == ["customer_id"]
    assert list(manifest.columns) == ["txn_date", "channel", "n", "amount"]


def test_a_named_variable_is_read_instead_of_the_default(monkeypatch):
    monkeypatch.delenv(ora.URL_ENV, raising=False)
    monkeypatch.setenv("PATROL_ORACLE", URL)
    seen = {}

    def opener(params):
        seen.update(params)
        return FakeConnection(_frames())

    ora.from_oracle("transactions", "customers", "control_totals", MAPPING, url_env="PATROL_ORACLE", opener=opener)
    assert seen["url"] == URL


def test_a_missing_url_names_the_variable(monkeypatch):
    monkeypatch.delenv(ora.URL_ENV, raising=False)
    with pytest.raises(ValueError, match=ora.URL_ENV):
        ora.from_oracle("transactions", "customers", "control_totals", MAPPING)


def test_reserved_words_are_quoted_and_other_names_are_left_alone():
    mapping = Mapping(key="id", reference="customer_id", ref_key="id", date="date", segment="level",
                      amount="amount", category=None)
    facts_q, refs_q, totals_q = sql.build_queries('shop.order', 'shop."Customers"', "ops.totals", mapping,
                                                  days=3, today=date(2026, 12, 19), dialect="oracle")
    assert facts_q == ('select id, customer_id, "DATE", "LEVEL", amount from shop."ORDER" '
                       "where \"DATE\" >= DATE '2026-12-17'")
    assert refs_q == 'select distinct id from shop."Customers"'
    assert totals_q == "select * from ops.totals where \"DATE\" >= DATE '2026-12-17'"


@pytest.mark.parametrize("name", ["shop.txns; drop table t", "shop..txns", "`txns`", "a'b"])
def test_an_unsafe_table_name_is_refused(name):
    with pytest.raises(ValueError, match="fact table name"):
        sql.build_queries(name, "r", "m", MAPPING, dialect="oracle")


def test_char_padding_is_removed_and_varchar_is_left_as_stored():
    frame = pd.DataFrame({"CHANNEL": ["web       ", None], "NOTE": ["kept  ", None]})
    conn = FakeConnection([frame], {"CHANNEL": "DB_TYPE_CHAR"})
    got, = ora.run_queries(["select 1"], {"url": URL}, opener=lambda params: conn)
    assert got["CHANNEL"].tolist()[0] == "web"
    assert got["NOTE"].tolist()[0] == "kept  "
    assert got["CHANNEL"].isna().tolist() == [False, True]


def test_the_url_becomes_driver_arguments():
    args = ora.params_from_url("oracle://ran%40ger:p%40ss@db.internal:1522/shop.example"
                               "?tcp_connect_timeout=5&protocol=tcps")
    assert args == {"host": "db.internal", "port": 1522, "user": "ran@ger", "password": "p@ss",
                    "service_name": "shop.example", "tcp_connect_timeout": 5, "protocol": "tcps"}


def test_a_sid_replaces_the_service_name():
    assert ora.params_from_url("oracle://ranger:secret@db.internal?sid=ORCL")["sid"] == "ORCL"


@pytest.mark.parametrize("url, message", [
    ("postgresql://ranger:secret@db.internal/shop", "must start with oracle://"),
    ("db.internal:1521/shop", "must start with oracle://"),
    ("oracle:///shop", "names no host"),
    ("oracle://ranger:secret@db.internal", "service name"),
    ("oracle://ranger:secret@db.internal/shop?sid=ORCL", "service name"),
    ("oracle://ranger:secret@db.internal/shop?sslmode=require", "'sslmode'"),
    ("oracle://ranger:secret@db.internal/shop?tcp_connect_timeout=soon", "whole number"),
])
def test_a_url_it_cannot_use_says_why_without_quoting_the_password(url, message):
    with pytest.raises(ValueError, match=message) as err:
        ora.params_from_url(url)
    assert "secret" not in str(err.value)


def test_the_transaction_is_read_only_before_anything_else(monkeypatch):
    got, statements = {}, []

    class Cursor:
        execute = staticmethod(statements.append)

        def close(self):
            pass

    connection = types.SimpleNamespace(cursor=Cursor, close=lambda: None)
    fake = types.SimpleNamespace(connect=lambda **kwargs: got.update(kwargs) or connection)
    monkeypatch.setitem(sys.modules, "oracledb", fake)
    assert ora.connect({"url": URL}) is connection
    assert statements == ["set transaction read only"]
    assert connection.module == "dataranger"
    assert (got["host"], got["user"], got["password"], got["service_name"]) == ("db.internal", "ranger", "secret",
                                                                               "SHOP")


def test_without_a_driver_it_says_what_to_install(monkeypatch):
    monkeypatch.setitem(sys.modules, "oracledb", None)
    with pytest.raises(SystemExit, match=r'pip install "dataranger\[oracle\]"'):
        ora.run_queries(["select 1"], {"url": URL})


def test_a_query_error_is_one_line_and_closes_the_connection():
    conn = FakeConnection(_frames(), error=RuntimeError("ORA-00942: table or view does not exist\nHelp: more"))
    with pytest.raises(ValueError, match=r"^Oracle query failed: ORA-00942: table or view does not exist$"):
        ora.run_queries(["select 1"], {"url": URL}, opener=lambda params: conn)
    assert conn.closed


@pytest.mark.parametrize("failures, succeeds", [(1, True), (ora.ATTEMPTS, False)])
def test_a_table_changed_just_before_is_read_again_in_a_new_transaction(monkeypatch, failures, succeeds):
    pauses, opened = [], []
    monkeypatch.setattr(ora.time, "sleep", pauses.append)

    def opener(params):
        error = RuntimeError("ORA-01466: unable to read data") if len(opened) < failures else None
        opened.append(FakeConnection(_frames(), error=error))
        return opened[-1]

    if succeeds:
        assert len(ora.run_queries(["select 1"], {"url": URL}, opener=opener)) == 1
    else:
        with pytest.raises(ValueError, match="ORA-01466"):
            ora.run_queries(["select 1"], {"url": URL}, opener=opener)
    assert all(conn.closed for conn in opened)
    assert pauses == [ora.RETRY_SECONDS] * (len(opened) - 1)


def test_a_connection_error_keeps_the_cause_on_one_line():
    error = "DPY-6005: cannot connect to database.\n[Errno 111] Connection refused\nHelp: https://example.org"
    with pytest.raises(ValueError) as err:
        ora.run_queries(["select 1"], {"url": URL}, opener=_raising(error))
    assert str(err.value) == ("could not connect to Oracle: DPY-6005: cannot connect to database. "
                              "[Errno 111] Connection refused")


def test_the_password_never_appears_in_an_error():
    url = "oracle://ranger:p%40ssw0rd@db.internal/shop"
    with pytest.raises(ValueError) as err:
        ora.run_queries(["select 1"], {"url": url}, opener=_raising("bad password p@ssw0rd (url p%40ssw0rd)"))
    text = str(err.value)
    assert "p@ssw0rd" not in text and "p%40ssw0rd" not in text and "***" in text


def test_the_cli_names_the_missing_variable(monkeypatch, tmp_path):
    monkeypatch.delenv(ora.URL_ENV, raising=False)
    from dataranger.cli import main

    with pytest.raises(SystemExit, match=ora.URL_ENV):
        main(["patrol", "--oracle", "--table", "t", "--ref-table", "r", "--manifest-table", "m",
              "--out", str(tmp_path / "out")])


def test_the_cli_refuses_two_sources(tmp_path, capsys):
    from dataranger.cli import main

    with pytest.raises(SystemExit) as err:
        main(["patrol", "--oracle", "--postgres", "--table", "t", "--ref-table", "r", "--manifest-table", "m",
              "--out", str(tmp_path / "out")])
    assert err.value.code == 2
    assert "use one source" in capsys.readouterr().err


def test_the_cli_wants_all_three_tables(tmp_path, capsys):
    from dataranger.cli import main

    with pytest.raises(SystemExit) as err:
        main(["patrol", "--oracle", "--table", "t", "--out", str(tmp_path / "out")])
    assert err.value.code == 2
    assert "missing --ref-table, --manifest-table for the --oracle source" in capsys.readouterr().err


# --- against a real server -------------------------------------------------------------------------------------


def _sql_type(name, series):
    if name == "amount" and series.dtype.kind == "f":
        return "number(18,2)"
    if series.dtype.kind in "iu":
        return "number(19)"
    if series.dtype.kind == "f":
        return "binary_double"
    present = series.dropna()
    if series.dtype.kind == "M" or (len(present) and isinstance(present.iloc[0], date)):
        return "date"
    return "varchar2(64)"


def _value(v):
    if pd.isna(v):
        return None
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    return v.item() if hasattr(v, "item") else v


def _load(url, tables):
    """Create and fill tables with a writable connection (the source's own transaction is read-only)."""
    import oracledb

    conn = oracledb.connect(**ora.params_from_url(url))
    try:
        cur = conn.cursor()
        for name, frame in tables.items():
            try:
                cur.execute(f"drop table {name} purge")
            except oracledb.DatabaseError:
                pass  # not there yet
            cur.execute(f"create table {name} ({', '.join(f'{c} {_sql_type(c, frame[c])}' for c in frame.columns)})")
            marks = ", ".join(f":{i + 1}" for i in range(len(frame.columns)))
            rows = [tuple(_value(v) for v in row) for row in frame.itertuples(index=False, name=None)]
            cur.executemany(f"insert into {name} values ({marks})", rows)
        conn.commit()
    finally:
        conn.close()


@needs_server
def test_a_write_is_refused_on_this_path():
    _load(SERVER, {"dr_write_probe": pd.DataFrame({"i": [1]})})
    with pytest.raises(ValueError, match="ORA-01456"):
        ora.run_queries(["insert into dr_write_probe values (2)"], {"url": SERVER})
    facts, = ora.run_queries(["select count(*) as n from dr_write_probe"], {"url": SERVER})
    assert int(facts["N"][0]) == 1


@needs_server
def test_a_patrol_from_oracle_matches_the_same_data_from_duckdb(tmp_path):
    """The same planted problems give the same report as --db."""
    duckdb = pytest.importorskip("duckdb")
    from dataranger.bench import generate, inject
    from dataranger.patrol import from_duckdb, patrol

    case = inject(generate(7, "small", start=date.today() - timedelta(days=39), n_days=40))
    tables = {"dr_facts": case.warehouse["transactions"], "dr_customers": case.warehouse["customers"],
              "dr_totals": case.manifest}
    _load(SERVER, tables)
    db = tmp_path / "same.duckdb"
    con = duckdb.connect(str(db))
    for name, frame in tables.items():
        con.register("frame", frame)
        con.execute(f"create table {name} as select * from frame")
        con.unregister("frame")
    con.close()

    mapping = Mapping(category="category")
    for days in (None, 10):
        got = ora.from_oracle("dr_facts", "dr_customers", "dr_totals", mapping, days=days, url=SERVER)
        want = from_duckdb(str(db), "dr_facts", "dr_customers", "dr_totals", days, mapping.date)
        want_facts, want_totals = sql.filter_days(want[0], want[2], mapping, days)
        assert len(got[0]) == len(want_facts) and len(got[2]) == len(want_totals)
        a, b = patrol(*got, mapping), patrol(want_facts, want[1], want_totals, mapping)
        assert a.incidents, "the planted problems were not found"
        seen = lambda result: sorted((str(r.get("partition")), tuple(r.get("detectors") or []), r["decision"])
                                     for r in result.incidents)
        assert seen(a) == seen(b)


@needs_server
def test_the_cli_patrols_a_real_server(monkeypatch, tmp_path):
    from dataranger.cli import main

    facts, refs, manifest = (f.rename(columns=str.lower) for f in _frames())
    _load(SERVER, {"dr_cli_facts": facts, "dr_cli_customers": refs, "dr_cli_totals": manifest})
    monkeypatch.setenv(ora.URL_ENV, SERVER)
    out = tmp_path / "report"
    assert main(["patrol", "--oracle", "--table", "dr_cli_facts", "--ref-table", "dr_cli_customers",
                 "--manifest-table", "dr_cli_totals", "--out", str(out), "--quiet"]) == 0
    assert (out / "dashboard.html").exists() and (out / "audit.jsonl").exists()


@pytest.mark.parametrize("unknown", [9007199254740993, 2**70 + 1])
def test_a_large_id_next_to_a_null_is_not_rounded(unknown):
    frame = pd.DataFrame({"customer_id": pd.Series([unknown, None], dtype=object)})
    read = ora._frame(FakeConnection([frame]), "select customer_id from facts")
    assert read["customer_id"][0] == unknown
    assert read["customer_id"].isna().tolist() == [False, True]
    assert not read["customer_id"].isin([unknown - 1]).any()
