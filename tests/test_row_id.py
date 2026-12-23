"""`patrol --row-id`: an input row ID is carried into the fixed table and the audit log, and it never
changes what DataRanger decides."""
import json

import pandas as pd
import pytest

from dataranger.cli import main
from dataranger.patrol import Mapping, patrol, write_outputs

CUSTOMERS = pd.DataFrame({"customer_id": ["c1", "c2"]})


def _facts(order):
    rows = {
        "r1": ("t1", "c1", 10.0), "r2": ("t2", "c2", 5.0), "r3": ("t2", "c2", 5.0), "r4": ("t3", "c1", 7.0),
    }
    data = [(rid, *rows[rid]) for rid in order]
    df = pd.DataFrame(data, columns=["row_id", "txn_id", "customer_id", "amount"])
    df["txn_date"] = "2026-12-01"
    df["channel"] = "web"
    return df


MANIFEST = pd.DataFrame({"txn_date": ["2026-12-01", "2026-12-01"], "channel": ["*", "web"],
                         "n": [3, 3], "amount": [22.0, 22.0]})


def _run(order, row_id="row_id", **kw):
    return patrol(_facts(order), CUSTOMERS, MANIFEST, Mapping(category=None, row_id=row_id), **kw)


def test_the_trace_names_the_kept_and_the_dropped_row_for_each_transaction():
    res = _run(["r1", "r2", "r3", "r4"])
    rec = res.incidents[0]
    assert rec["decision"] == "auto-fixed"
    assert rec["row_trace"] == {"rows_dropped": 1, "transactions": [
        {"txn_id": "t2", "kept": ["r2"], "dropped": ["r3"]}]}
    assert list(res.fixed_table.columns)[-1] == "row_id"
    assert sorted(res.fixed_table["row_id"]) == ["r1", "r2", "r4"]


def test_swapping_the_copies_swaps_the_trace_and_nothing_else():
    a, b = _run(["r1", "r2", "r3", "r4"]), _run(["r1", "r3", "r2", "r4"])
    assert b.incidents[0]["row_trace"]["transactions"][0] == {"txn_id": "t2", "kept": ["r3"], "dropped": ["r2"]}
    cols = ["txn_id", "customer_id", "txn_date", "channel", "amount"]
    pd.testing.assert_frame_equal(a.fixed_table[cols], b.fixed_table[cols])
    assert a.incidents[0]["decision"] == b.incidents[0]["decision"]


def test_row_id_changes_no_decision_and_no_other_column():
    plain = patrol(_facts(["r1", "r2", "r3", "r4"]), CUSTOMERS, MANIFEST, Mapping(category=None))
    traced = _run(["r1", "r2", "r3", "r4"])
    assert [r["decision"] for r in plain.incidents] == [r["decision"] for r in traced.incidents]
    assert [r["chosen"]["fix"] for r in plain.incidents] == [r["chosen"]["fix"] for r in traced.incidents]
    pd.testing.assert_frame_equal(plain.fixed_table, traced.fixed_table.drop(columns=["row_id"]))
    assert "row_trace" not in plain.incidents[0]


def test_a_row_id_column_that_is_missing_is_refused_by_name():
    with pytest.raises(SystemExit, match="--row-id"):
        _run(["r1", "r2", "r3", "r4"], row_id="load_id")


def test_a_row_id_that_is_also_a_mapped_column_is_refused():
    with pytest.raises(SystemExit, match="mapped column"):
        _run(["r1", "r2", "r3", "r4"], row_id="txn_id")


def test_audit_log_carries_the_trace(tmp_path):
    res = _run(["r1", "r2", "r3", "r4"])
    write_outputs(res, tmp_path)
    line = json.loads((tmp_path / "audit.jsonl").read_text().splitlines()[0])
    assert line["row_trace"]["transactions"][0]["dropped"] == ["r3"]
    assert "row_id" in (tmp_path / "fixed_version.csv").read_text().splitlines()[0]


def test_the_cli_refuses_row_id_for_a_source_that_cannot_carry_it(capsys):
    with pytest.raises(SystemExit):
        main(["patrol", "--sqlite", "x.db", "--table", "t", "--ref-table", "r", "--manifest-table", "m",
              "--row-id", "row_id"])
    assert "--row-id works with" in capsys.readouterr().err


def test_the_cli_writes_the_traced_outputs(tmp_path):
    _facts(["r1", "r2", "r3", "r4"]).to_csv(tmp_path / "facts.csv", index=False)
    CUSTOMERS.to_csv(tmp_path / "refs.csv", index=False)
    MANIFEST.to_csv(tmp_path / "man.csv", index=False)
    out = tmp_path / "out"
    code = main(["patrol", "--facts-file", str(tmp_path / "facts.csv"), "--ref-file", str(tmp_path / "refs.csv"),
                 "--manifest-file", str(tmp_path / "man.csv"), "--row-id", "row_id",
                 "--skip-metadata-check", "--out", str(out)])
    assert code == 0
    audit = json.loads((out / "audit.jsonl").read_text().splitlines()[0])
    assert audit["row_trace"]["transactions"][0]["kept"] == ["r2"]
    assert pd.read_csv(out / "fixed_version.csv")["row_id"].tolist() == ["r1", "r2", "r4"]
