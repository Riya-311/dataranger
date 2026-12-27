"""`dataranger totals`: control totals built from the raw or landing table (#62)."""
import json
from datetime import date, timedelta

import duckdb
import pandas as pd
import pytest

from dataranger.bench import generate, inject
from dataranger.cli import main
from dataranger.totals import control_totals


def _case(p_stale=0.15):
    return inject(generate(7, "small", start=date.today() - timedelta(days=60)), p_stale=p_stale)


def _write(df, path):
    con = duckdb.connect()
    con.register("df", df)
    con.execute(f"copy df to '{path}' (format {'parquet' if str(path).endswith('.parquet') else 'csv, header true'})")
    con.close()


def _manifest(df):
    out = df[["txn_date", "channel", "n", "amount"]].copy()
    out["txn_date"] = pd.to_datetime(out["txn_date"]).dt.date
    return out.sort_values(["txn_date", "channel"], ignore_index=True)


def test_totals_of_the_demo_source_let_patrol_reproduce_the_demo(tmp_path):
    # With exact source totals (p_stale=0) the demo's manifest is exactly what `totals` computes from the
    # source table, so patrol reaches the same decisions with either.
    case = _case(p_stale=0.0)
    _write(case.source["transactions"], tmp_path / "raw.parquet")
    _write(case.warehouse["transactions"], tmp_path / "facts.parquet")
    _write(case.warehouse["customers"], tmp_path / "customers.parquet")
    _write(case.manifest, tmp_path / "demo_totals.csv")

    assert main(["totals", "--facts-file", str(tmp_path / "raw.parquet"), "--out", str(tmp_path / "totals.csv")]) == 0
    built = pd.read_csv(tmp_path / "totals.csv")
    assert list(built.columns) == ["txn_date", "channel", "n", "amount"]
    pd.testing.assert_frame_equal(_manifest(built), _manifest(case.manifest), check_dtype=False)

    for name in ("demo_totals", "totals"):
        assert main(["patrol", "--facts-file", str(tmp_path / "facts.parquet"), "--ref-file", str(tmp_path / "customers.parquet"),
                     "--manifest-file", str(tmp_path / f"{name}.csv"), "--out", str(tmp_path / name)]) == 0
    demo = pd.read_csv(tmp_path / "demo_totals" / "incidents.csv")
    ours = pd.read_csv(tmp_path / "totals" / "incidents.csv")
    assert len(demo) > 0
    pd.testing.assert_frame_equal(ours, demo)


def test_totals_match_the_demo_manifest_on_every_day_it_is_not_stale(tmp_path):
    case = _case()
    _write(case.source["transactions"], tmp_path / "raw.parquet")
    assert main(["totals", "--facts-file", str(tmp_path / "raw.parquet"), "--out", str(tmp_path / "totals.parquet")]) == 0
    built = _manifest(duckdb.connect().execute(f"select * from read_parquet('{tmp_path / 'totals.parquet'}')").df())
    stale = {pd.Timestamp(d).date() for d in case.manifest.loc[case.manifest["stale_rows"] > 0, "txn_date"]}
    assert stale, "the default demo has stale days"
    demo = _manifest(case.manifest)
    keep = lambda df: df[~df["txn_date"].isin(stale)].reset_index(drop=True)  # noqa: E731
    pd.testing.assert_frame_equal(keep(built), keep(demo), check_dtype=False)


def _raw_db(path, rows):
    con = duckdb.connect(str(path))
    con.execute("create schema raw")
    con.execute('create table raw.payments (payment_id int, booked_at timestamp, "pay channel" varchar, value double)')
    con.executemany("insert into raw.payments values (?, ?, ?, ?)", rows)
    con.close()


def test_totals_from_duckdb_with_mapped_columns_into_a_new_schema(tmp_path, capsys):
    db = tmp_path / "warehouse.duckdb"
    _raw_db(db, [(1, "2026-11-01 08:00", "card", 10.0), (2, "2026-11-01 23:59", "card", 5.5),
                 (3, "2026-11-01 12:00", "wire", 100.0), (4, "2026-11-02 00:00", "card", 1.0),
                 (5, "2026-11-02 09:30", None, 2.0)])
    rc = main(["totals", "--db", str(db), "--table", "raw.payments", "--out-table", "ops.payments_totals",
               "--date", "booked_at", "--segment", "pay channel", "--amount", "value"])
    assert rc == 0
    assert "5 control-total rows for 2 day(s) written to ops.payments_totals" in capsys.readouterr().out
    con = duckdb.connect(str(db), read_only=True)
    assert [(c[0], c[1]) for c in con.execute("describe ops.payments_totals").fetchall()] == [
        ("booked_at", "DATE"), ("pay channel", "VARCHAR"), ("n", "BIGINT"), ("amount", "DOUBLE")]
    rows = [(str(r[0]), r[1], r[2], r[3]) for r in con.execute("select * from ops.payments_totals").fetchall()]
    con.close()
    # A timestamp counts toward its calendar day; a row with no segment counts toward the day's '*' only.
    assert rows == [("2026-11-01", "*", 3, 115.5), ("2026-11-01", "card", 2, 15.5), ("2026-11-01", "wire", 1, 100.0),
                    ("2026-11-02", "*", 2, 3.0), ("2026-11-02", "card", 1, 1.0)]
    # Running it again replaces the table rather than appending.
    assert main(["totals", "--db", str(db), "--table", "raw.payments", "--out-table", "ops.payments_totals",
                 "--date", "booked_at", "--segment", "pay channel", "--amount", "value"]) == 0
    assert duckdb.connect(str(db), read_only=True).execute("select count(*) from ops.payments_totals").fetchone()[0] == 5


@pytest.mark.parametrize("rows, message", [
    ([(1, None, "card", 1.0)], "1 row(s) have no booked_at"),
    ([(1, "2026-11-01", "*", 1.0)], "1 row(s) have pay channel '*'"),
])
def test_totals_refuses_rows_it_cannot_place(tmp_path, rows, message):
    db = tmp_path / "w.duckdb"
    _raw_db(db, rows)
    with pytest.raises(SystemExit) as e:
        main(["totals", "--db", str(db), "--table", "raw.payments", "--out", str(tmp_path / "t.csv"),
              "--date", "booked_at", "--segment", "pay channel", "--amount", "value"])
    assert message in str(e.value)
    assert not (tmp_path / "t.csv").exists()


@pytest.mark.parametrize("kind, amounts, total", [
    ("double", ["3e12", *["0.01"] * 35, "-120e9", "-80e9"], 2_800_000_000_000.35),
    ("double", ["1", "'inf'", "2"], float("inf")),
    ("decimal(18,2)", ["0.10", "0.20"], 0.3),
    ("integer", ["1", "2"], 3),
])
def test_amounts_are_added_without_losing_a_cent(kind, amounts, total):
    con = duckdb.connect()
    rows = ", ".join(f"(date '2026-10-01', 'sale', {a}::{kind})" for a in amounts)
    con.execute(f"create table t as select * from (values {rows}) as t(d, s, a)")
    assert control_totals(con, "t", "d", "s", "a")["amount"].tolist() == [total, total]


def test_totals_names_a_missing_column(tmp_path):
    db = tmp_path / "w.duckdb"
    _raw_db(db, [(1, "2026-11-01", "card", 1.0)])
    with pytest.raises(SystemExit) as e:
        main(["totals", "--db", str(db), "--table", "raw.payments", "--out", str(tmp_path / "t.csv")])
    assert "no column 'txn_date' (--date), 'channel' (--segment), 'amount' (--amount)" in str(e.value)


def test_totals_checks_the_output_type_before_reading(tmp_path):
    with pytest.raises(SystemExit) as e:
        main(["totals", "--facts-file", str(tmp_path / "missing.parquet"), "--out", str(tmp_path / "t.xlsx")])
    assert "unsupported output type" in str(e.value)


@pytest.mark.parametrize("argv, message", [
    (["--facts-file", "a.csv", "--db", "w.duckdb", "--table", "t", "--out", "t.csv"], "give --db with --table, or --facts-file"),
    (["--out", "t.csv"], "give --db with --table, or --facts-file"),
    (["--db", "w.duckdb", "--out", "t.csv"], "--db needs --table"),
    (["--facts-file", "a.csv", "--table", "t", "--out", "t.csv"], "--table needs --db"),
    (["--facts-file", "a.csv"], "give --out PATH or --out-table NAME"),
    (["--db", "w.duckdb", "--table", "t", "--out", "t.csv", "--out-table", "x"], "give --out PATH or --out-table NAME"),
    (["--facts-file", "a.csv", "--out-table", "x"], "--out-table writes to the --db database"),
])
def test_totals_argument_errors(argv, message, capsys):
    with pytest.raises(SystemExit) as e:
        main(["totals", *argv])
    assert e.value.code == 2
    assert message in capsys.readouterr().err


def test_totals_will_not_replace_a_table_that_is_not_control_totals(tmp_path):
    db = tmp_path / "w.duckdb"
    _raw_db(db, [(1, "2026-11-01", "card", 1.0)])
    con = duckdb.connect(str(db))
    con.execute("create table raw.ledger as select * from raw.payments")
    con.close()
    with pytest.raises(SystemExit) as e:
        main(["totals", "--db", str(db), "--table", "raw.payments", "--out-table", "raw.ledger",
              "--date", "booked_at", "--segment", "pay channel", "--amount", "value"])
    assert "raw.ledger already exists and isn't a control-totals table" in str(e.value)
    assert duckdb.connect(str(db), read_only=True).execute("select count(*) from raw.ledger").fetchone()[0] == 1


def test_totals_will_not_overwrite_its_source_file(tmp_path, capsys):
    raw = tmp_path / "raw.csv"
    raw.write_text("txn_date,channel,amount\n2026-11-01,card,1\n")
    with pytest.raises(SystemExit):
        main(["totals", "--facts-file", str(raw), "--out", str(raw)])
    assert "--out is the --facts-file" in capsys.readouterr().err
    assert raw.read_text().startswith("txn_date,channel,amount")


@pytest.mark.parametrize("out_table", ["raw.payments", "RAW.Payments", "w.raw.payments"])
def test_totals_will_not_replace_its_source_table_even_with_matching_columns(tmp_path, out_table):
    db = tmp_path / "w.duckdb"
    con = duckdb.connect(str(db))
    con.execute("create schema raw")
    con.execute("create table raw.payments (txn_date date, channel varchar, n bigint, amount double)")
    con.execute("insert into raw.payments values ('2026-11-01', 'card', 7, 1.0), ('2026-11-01', 'wire', 9, 2.0)")
    con.close()
    with pytest.raises(SystemExit) as e:
        main(["totals", "--db", str(db), "--table", "raw.payments", "--out-table", out_table])
    assert "is the --table the totals are read from" in str(e.value)
    con = duckdb.connect(str(db), read_only=True)
    assert con.execute("select * from raw.payments order by channel").fetchall() == [
        (date(2026, 11, 1), "card", 7, 1.0), (date(2026, 11, 1), "wire", 9, 2.0)]
    con.close()


def test_totals_rerun_replaces_an_existing_output_file(tmp_path):
    raw = tmp_path / "raw.csv"
    out = tmp_path / "totals.csv"
    raw.write_text("txn_date,channel,amount\n2026-11-01,card,1\n2026-11-02,card,2\n")
    out.write_text("stale\n")
    assert main(["totals", "--facts-file", str(raw), "--out", str(out)]) == 0
    assert out.read_text().splitlines() == ["txn_date,channel,n,amount", "2026-11-01,*,1,1.0", "2026-11-01,card,1,1.0",
                                            "2026-11-02,*,1,2.0", "2026-11-02,card,1,2.0"]


def _payments(tmp_path):
    """A day with a payment loaded twice (wrong copy first) and a second row in the same channel that is
    off by the same amount in the other direction, so the day's count and sum still match the source."""
    src = pd.DataFrame({
        "payment_id": [f"P{i}" for i in range(6)],
        "customer_id": ["C1"] * 6,
        "booking_date": ["2026-11-12"] * 6,
        "channel": ["web"] * 6,
        "amount": [62.31, 28.20, 10.0, 20.0, 30.0, 40.0],
    })
    loaded = src.copy()
    loaded.loc[1, "amount"] -= 50                       # P1 is short by 50
    wrong_copy = src.iloc[[0]].assign(amount=112.31)    # P0 arrives twice, the first copy 50 too high
    loaded = pd.concat([wrong_copy, loaded], ignore_index=True)
    src.to_csv(tmp_path / "source.csv", index=False)
    loaded.to_csv(tmp_path / "loaded.csv", index=False)
    pd.DataFrame({"customer_id": ["C1"]}).to_csv(tmp_path / "customers.csv", index=False)
    return src, loaded


def _patrol(tmp_path, totals_file, out):
    main(["patrol", "--facts-file", str(tmp_path / "loaded.csv"), "--ref-file", str(tmp_path / "customers.csv"),
          "--manifest-file", str(totals_file), "--key", "payment_id", "--reference", "customer_id",
          "--date", "booking_date", "--segment", "channel", "--amount", "amount", "--out", str(out)])
    return pd.read_csv(out / "incidents.csv")


def test_totals_key_adds_a_hash_total_to_the_whole_day_rows_only(tmp_path):
    _payments(tmp_path)
    assert main(["totals", "--facts-file", str(tmp_path / "source.csv"), "--out", str(tmp_path / "t.csv"),
                 "--date", "booking_date", "--segment", "channel", "--amount", "amount", "--key", "payment_id"]) == 0
    built = pd.read_csv(tmp_path / "t.csv")
    assert list(built.columns) == ["booking_date", "channel", "n", "amount", "hash_total"]
    assert built.loc[built["channel"] == "*", "hash_total"].notna().all()
    assert built.loc[built["channel"] != "*", "hash_total"].isna().all()


def test_totals_without_key_is_unchanged(tmp_path):
    _payments(tmp_path)
    main(["totals", "--facts-file", str(tmp_path / "source.csv"), "--out", str(tmp_path / "t.csv"),
          "--date", "booking_date", "--segment", "channel", "--amount", "amount"])
    assert list(pd.read_csv(tmp_path / "t.csv").columns) == ["booking_date", "channel", "n", "amount"]


def test_totals_key_must_be_a_column(tmp_path):
    _payments(tmp_path)
    with pytest.raises(SystemExit, match="no_such_key"):
        main(["totals", "--facts-file", str(tmp_path / "source.csv"), "--out", str(tmp_path / "t.csv"),
              "--date", "booking_date", "--segment", "channel", "--amount", "amount", "--key", "no_such_key"])


def test_errors_that_cancel_in_the_sums_are_caught_by_the_hash_total(tmp_path):
    # Without a hash total the wrong keep lines up with the source's count and sum and is applied
    # (the limit this test documents); with one, the day goes to a person.
    _payments(tmp_path)
    args = ["--facts-file", str(tmp_path / "source.csv"), "--date", "booking_date", "--segment", "channel",
            "--amount", "amount"]
    main(["totals", *args, "--out", str(tmp_path / "plain.csv")])
    main(["totals", *args, "--key", "payment_id", "--out", str(tmp_path / "hashed.csv")])
    plain = _patrol(tmp_path, tmp_path / "plain.csv", tmp_path / "rep_plain")
    hashed = _patrol(tmp_path, tmp_path / "hashed.csv", tmp_path / "rep_hashed")
    assert list(plain["decision"]) == ["auto-fixed"]
    assert list(hashed["decision"]) == ["escalate"]


# More control measures on the whole-day rows: --extras and --distinct (#104)

def _six_payments(tmp_path):
    src = pd.DataFrame({
        "payment_id": [f"P{i}" for i in range(6)],
        "customer_id": ["C1", "C2", "C3", "C4", "C5", "C6"],
        "booking_date": ["2026-11-12"] * 6,
        "channel": ["web"] * 6,
        "amount": [62.31, 28.20, 10.0, 20.0, 30.0, 40.0],
    })
    src.to_csv(tmp_path / "source.csv", index=False)
    pd.DataFrame({"customer_id": src["customer_id"]}).to_csv(tmp_path / "customers.csv", index=False)
    return src


_BASE = ["--date", "booking_date", "--segment", "channel", "--amount", "amount"]


def _totals(tmp_path, name, *flags):
    assert main(["totals", "--facts-file", str(tmp_path / "source.csv"), *_BASE, *flags, "--out", str(tmp_path / name)]) == 0
    return pd.read_csv(tmp_path / name)


def _patrol_loaded(tmp_path, loaded, totals_name):
    loaded.to_csv(tmp_path / "loaded.csv", index=False)
    out = tmp_path / ("rep_" + totals_name.removesuffix(".csv"))
    main(["patrol", "--facts-file", str(tmp_path / "loaded.csv"), "--ref-file", str(tmp_path / "customers.csv"),
          "--manifest-file", str(tmp_path / totals_name), "--key", "payment_id", "--reference", "customer_id",
          "--date", "booking_date", "--segment", "channel", "--amount", "amount", "--out", str(out)])
    return pd.read_csv(out / "incidents.csv")


def test_totals_extras_and_distinct_write_the_measures_on_the_whole_day_row(tmp_path):
    from dataranger.repair.verify import hash_total
    src = _six_payments(tmp_path)
    built = _totals(tmp_path, "t.csv", "--key", "payment_id", "--extras", "hash_total,min_max", "--distinct", "customer_id")
    assert list(built.columns) == ["booking_date", "channel", "n", "amount", "hash_total", "min_amount", "max_amount",
                                   "distinct_customer_id"]
    day, segment = built[built["channel"] == "*"].iloc[0], built[built["channel"] == "web"].iloc[0]
    assert day["hash_total"] == hash_total(src, "payment_id", "amount")
    assert (day["min_amount"], day["max_amount"], day["distinct_customer_id"]) == (10.0, 62.31, 6)
    assert segment[["hash_total", "min_amount", "max_amount", "distinct_customer_id"]].isna().all()


def test_totals_extras_can_be_chosen_one_at_a_time(tmp_path):
    _six_payments(tmp_path)
    assert list(_totals(tmp_path, "a.csv", "--extras", "min_max").columns) == \
        ["booking_date", "channel", "n", "amount", "min_amount", "max_amount"]
    assert list(_totals(tmp_path, "b.csv", "--distinct", "customer_id", "--distinct", "channel").columns) == \
        ["booking_date", "channel", "n", "amount", "distinct_customer_id", "distinct_channel"]
    assert list(_totals(tmp_path, "c.csv", "--key", "payment_id").columns) == \
        ["booking_date", "channel", "n", "amount", "hash_total"]
    assert list(_totals(tmp_path, "d.csv").columns) == ["booking_date", "channel", "n", "amount"]


def test_totals_extras_group_per_day(tmp_path):
    src = _six_payments(tmp_path)
    second = src.assign(booking_date="2026-11-13", amount=src["amount"] + 1, customer_id="C9")
    pd.concat([src, second]).to_csv(tmp_path / "source.csv", index=False)
    built = _totals(tmp_path, "t.csv", "--extras", "min_max", "--distinct", "customer_id")
    days = built[built["channel"] == "*"].set_index("booking_date")
    assert days.loc["2026-11-12", ["min_amount", "max_amount", "distinct_customer_id"]].tolist() == [10.0, 62.31, 6]
    assert days.loc["2026-11-13", ["min_amount", "max_amount", "distinct_customer_id"]].tolist() == [11.0, 63.31, 1]


def test_totals_extras_errors_are_one_line_messages(tmp_path, capsys):
    _six_payments(tmp_path)
    args = ["totals", "--facts-file", str(tmp_path / "source.csv"), *_BASE, "--out", str(tmp_path / "t.csv")]
    with pytest.raises(SystemExit) as e:
        main([*args, "--extras", "hash_total"])
    assert e.value.code == 2
    with pytest.raises(SystemExit) as e:
        main([*args, "--extras", "median"])
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "--extras hash_total needs --key" in err
    assert "--extras median: expected hash_total or min_max" in err
    with pytest.raises(SystemExit, match="no_such_column"):
        main([*args, "--distinct", "no_such_column"])
    assert not (tmp_path / "t.csv").exists()


def test_totals_extras_are_not_for_trailer_totals(tmp_path, capsys):
    f = tmp_path / "payments.ctl"
    f.write_text("2,35.50\n")
    with pytest.raises(SystemExit) as e:
        main(["totals", "--from-trailer", str(f), "--trailer-date", "2026-11-01", "--extras", "min_max",
              "--out", str(tmp_path / "t.csv")])
    assert e.value.code == 2
    assert "not --from-trailer" in capsys.readouterr().err


def test_a_swap_of_two_amounts_is_reported_with_the_extras_and_missed_without(tmp_path):
    src = _six_payments(tmp_path)
    loaded = src.copy()
    loaded.loc[[2, 3], "amount"] = [20.0, 10.0]      # two amounts swapped: the count and the sum do not move
    _totals(tmp_path, "plain.csv")
    _totals(tmp_path, "rich.csv", "--key", "payment_id", "--extras", "hash_total,min_max", "--distinct", "customer_id")
    assert _patrol_loaded(tmp_path, loaded, "plain.csv").empty
    rich = _patrol_loaded(tmp_path, loaded, "rich.csv")
    assert list(rich["partition"]) == ["2026-11-12"] and list(rich["decision"]) == ["escalate"]


def test_min_max_alone_reports_amounts_that_cancel_in_the_sum(tmp_path):
    src = _six_payments(tmp_path)
    loaded = src.copy()
    loaded.loc[[0, 1], "amount"] = [12.31, 78.20]    # -50 and +50: same count, same sum, a new maximum
    _totals(tmp_path, "plain.csv")
    _totals(tmp_path, "minmax.csv", "--extras", "min_max")
    assert _patrol_loaded(tmp_path, loaded, "plain.csv").empty
    assert list(_patrol_loaded(tmp_path, loaded, "minmax.csv")["decision"]) == ["escalate"]


def test_distinct_alone_reports_a_customer_id_that_was_overwritten(tmp_path):
    src = _six_payments(tmp_path)
    loaded = src.copy()
    loaded.loc[1, "customer_id"] = "C1"              # same count, same sum, one customer fewer
    _totals(tmp_path, "plain.csv")
    _totals(tmp_path, "distinct.csv", "--distinct", "customer_id")
    assert _patrol_loaded(tmp_path, loaded, "plain.csv").empty
    assert list(_patrol_loaded(tmp_path, loaded, "distinct.csv")["decision"]) == ["escalate"]


# JSON Lines output (#210)

def _read_any(path):
    con = duckdb.connect()
    try:
        reader = "read_ndjson_auto" if path.suffix in (".jsonl", ".ndjson") else "read_csv_auto"
        return con.execute(f"select * from {reader}(?)", [str(path)]).df()
    finally:
        con.close()


@pytest.mark.parametrize("ext", [".jsonl", ".ndjson"])
def test_totals_writes_json_lines_with_the_same_columns_as_csv(tmp_path, ext):
    _six_payments(tmp_path)
    flags = ["--key", "payment_id", "--extras", "hash_total,min_max", "--distinct", "customer_id"]
    csv = _totals(tmp_path, "t.csv", *flags)
    assert main(["totals", "--facts-file", str(tmp_path / "source.csv"), *_BASE, *flags,
                 "--out", str(tmp_path / f"t{ext}")]) == 0
    lines = (tmp_path / f"t{ext}").read_text().splitlines()
    assert len(lines) == len(csv)
    first = json.loads(lines[0])
    assert list(first) == list(csv.columns)
    assert first["booking_date"] == "2026-11-12"
    back = _read_any(tmp_path / f"t{ext}")
    assert list(back.columns) == list(csv.columns)
    assert str(back["booking_date"].dtype).startswith("datetime64")   # read back as a date, not text
    pd.testing.assert_frame_equal(back.drop(columns="booking_date"), _read_any(tmp_path / "t.csv").drop(columns="booking_date"),
                                  check_dtype=False)


def test_read_totals_file_reads_json_lines_dates_as_dates(tmp_path):
    from dataranger.totals import read_totals_file
    raw = tmp_path / "raw.csv"
    raw.write_text("txn_date,channel,amount\n2026-11-01,card,1\n2026-11-02,cash,2\n")
    assert main(["totals", "--facts-file", str(raw), "--out", str(tmp_path / "t.csv")]) == 0
    assert main(["totals", "--facts-file", str(raw), "--out", str(tmp_path / "t.jsonl")]) == 0
    from_json = read_totals_file(str(tmp_path / "t.jsonl"))
    assert from_json["txn_date"].tolist()[0] == date(2026, 11, 1)
    pd.testing.assert_frame_equal(from_json, read_totals_file(str(tmp_path / "t.csv")))


@pytest.mark.parametrize("flags", [[], ["--key", "payment_id", "--extras", "hash_total,min_max",
                                        "--distinct", "customer_id"]])
def test_patrol_gives_the_same_result_with_json_lines_totals(tmp_path, flags):
    src = _six_payments(tmp_path)
    loaded = src.copy()
    loaded.loc[[2, 3], "amount"] = [20.0, 10.0]      # caught only with the extras
    loaded.loc[5, "amount"] = 45.0                    # caught by the sum
    _totals(tmp_path, "t.csv", *flags)
    assert main(["totals", "--facts-file", str(tmp_path / "source.csv"), *_BASE, *flags,
                 "--out", str(tmp_path / "t.ndjson")]) == 0
    assert main(["totals", "--facts-file", str(tmp_path / "source.csv"), *_BASE, *flags,
                 "--out", str(tmp_path / "t.jsonl")]) == 0
    from_csv = _patrol_loaded(tmp_path, loaded, "t.csv")
    assert not from_csv.empty
    for name in ("t.jsonl", "t.ndjson"):
        pd.testing.assert_frame_equal(_patrol_loaded(tmp_path, loaded, name), from_csv)


def test_an_unsupported_output_type_lists_json_lines(tmp_path):
    with pytest.raises(SystemExit) as e:
        main(["totals", "--facts-file", str(tmp_path / "missing.parquet"), "--out", str(tmp_path / "t.json")])
    assert "expected .csv, .tsv, .parquet, .pq, .jsonl or .ndjson" in str(e.value)
