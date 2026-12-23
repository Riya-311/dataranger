"""`patrol --allowed-deletions`: a proven fix that would remove an input row nobody allowed goes to a person."""
import json

import pandas as pd
import pytest

from dataranger import deletions
from dataranger.cli import main
from dataranger.patrol import Mapping, patrol

CUSTOMERS = pd.DataFrame({"customer_id": ["c1", "c2"]})
MANIFEST = pd.DataFrame({"txn_date": ["2026-12-01", "2026-12-01"], "channel": ["*", "web"],
                         "n": [3, 3], "amount": [22.0, 22.0]})


def _facts(order=("r1", "r2", "r3", "r4")):
    rows = {"r1": ("t1", "c1", 10.0), "r2": ("t2", "c2", 5.0), "r3": ("t2", "c2", 5.0), "r4": ("t3", "c1", 7.0)}
    df = pd.DataFrame([(rid, *rows[rid]) for rid in order], columns=["row_id", "txn_id", "customer_id", "amount"])
    df["txn_date"] = "2026-12-01"
    df["channel"] = "web"
    return df


def _run(allowed, facts=None, row_id="row_id"):
    return patrol(_facts() if facts is None else facts, CUSTOMERS, MANIFEST,
                  Mapping(category=None, row_id=row_id), allowed_deletions=allowed)


def test_an_allowed_deletion_runs_as_before():
    res = _run({("t2", "r3")})
    rec = res.incidents[0]
    assert rec["decision"] == "auto-fixed"
    assert rec["deletion_check"] == {"scope": "IN_SCOPE", "unauthorized_deletions": []}
    assert sorted(res.fixed_table["row_id"]) == ["r1", "r2", "r4"]


def test_a_deletion_nobody_allowed_goes_to_a_person_and_changes_nothing():
    res = _run({("t2", "r3")}, facts=_facts(("r1", "r3", "r2", "r4")))  # the copies swapped: now r2 would go
    rec = res.incidents[0]
    assert rec["decision"] == "escalate" and "applied" not in rec
    assert rec["deletion_check"] == {"scope": "OUT_OF_SCOPE", "unauthorized_deletions": ["r2"]}
    assert rec["chosen"]["fix"] == "dedupe(key=txn_id)"  # the proof is still shown to the reviewer
    assert len(res.fixed_table) == 4  # the table is left as it was


def test_a_list_with_no_rows_allows_no_deletions():
    assert _run(set()).incidents[0]["deletion_check"]["unauthorized_deletions"] == ["r3"]


def test_row_ids_that_cannot_tell_rows_apart_are_unverifiable_and_go_to_a_person():
    facts = _facts()
    facts["row_id"] = ["r1", "r2", "r2", "r4"]
    rec = _run(set(), facts=facts).incidents[0]
    assert rec["decision"] == "escalate"
    assert rec["deletion_check"] == {"scope": "UNVERIFIABLE", "unauthorized_deletions": []}


def test_no_allowed_list_changes_nothing():
    res = _run(None)
    assert res.incidents[0]["decision"] == "auto-fixed" and "deletion_check" not in res.incidents[0]


def test_the_rule_needs_a_row_id_column():
    with pytest.raises(SystemExit, match="needs --row-id"):
        _run({("t2", "r3")}, row_id=None)


def test_load_reads_pairs_and_refuses_a_file_that_cannot_be_used(tmp_path):
    ok = tmp_path / "ok.csv"
    ok.write_text("row_id,txn_id\nr3, t2\n")
    assert deletions.load(ok, "txn_id", "row_id") == {("t2", "r3")}
    bad = tmp_path / "bad.csv"
    bad.write_text("row_id,transaction_id\nr3,t2\n")
    with pytest.raises(ValueError, match="needs the columns"):
        deletions.load(bad, "txn_id", "row_id")
    blank = tmp_path / "blank.csv"
    blank.write_text("row_id,txn_id\n,t2\n")
    with pytest.raises(ValueError, match="empty"):
        deletions.load(blank, "txn_id", "row_id")
    assert deletions.load(_write(tmp_path / "header.csv", "row_id,txn_id\n"), "txn_id", "row_id") == set()


def _write(path, text):
    path.write_text(text)
    return path


def test_validate_refuses_a_row_that_is_not_in_the_facts():
    with pytest.raises(ValueError, match="not in the facts table: r9 .t2."):
        deletions.validate({("t2", "r9")}, _facts(), "txn_id", "row_id")


def _cli(tmp_path, allowed_text):
    _facts().to_csv(tmp_path / "facts.csv", index=False)
    CUSTOMERS.to_csv(tmp_path / "refs.csv", index=False)
    MANIFEST.to_csv(tmp_path / "man.csv", index=False)
    (tmp_path / "allowed.csv").write_text(allowed_text)
    out = tmp_path / "out"
    code = main(["patrol", "--facts-file", str(tmp_path / "facts.csv"), "--ref-file", str(tmp_path / "refs.csv"),
                 "--manifest-file", str(tmp_path / "man.csv"), "--row-id", "row_id", "--skip-metadata-check",
                 "--allowed-deletions", str(tmp_path / "allowed.csv"), "--out", str(out)])
    return code, out


def test_cli_holds_a_fix_that_removes_a_row_not_on_the_list(tmp_path, capsys):
    code, out = _cli(tmp_path, "row_id,txn_id\n")
    assert code == 0
    assert "would remove rows that are not on the allowed-deletions list" in capsys.readouterr().out
    rec = json.loads((out / "audit.jsonl").read_text().splitlines()[0])
    assert rec["decision"] == "escalate" and rec["deletion_check"]["unauthorized_deletions"] == ["r3"]
    assert len(pd.read_csv(out / "fixed_version.csv")) == 4


def test_cli_lets_an_allowed_deletion_through(tmp_path, capsys):
    code, out = _cli(tmp_path, "row_id,txn_id\nr3,t2\n")
    assert code == 0
    assert "allowed-deletions" not in capsys.readouterr().out
    assert pd.read_csv(out / "fixed_version.csv")["row_id"].tolist() == ["r1", "r2", "r4"]


def test_cli_refuses_the_option_without_row_id(tmp_path, capsys):
    with pytest.raises(SystemExit):
        main(["patrol", "--facts-file", "a.csv", "--ref-file", "b.csv", "--manifest-file", "c.csv",
              "--allowed-deletions", "d.csv"])
    assert "--allowed-deletions needs --row-id" in capsys.readouterr().err


def test_a_list_that_cannot_be_used_sends_the_fix_to_review(tmp_path, capsys):
    unusable = {"a stale row": "row_id,txn_id\nr9,t2\n", "a zero-byte file": "",
                "the wrong columns": "id,transaction\nr3,t2\n"}
    for name, text in unusable.items():
        code, out = _cli(_fresh(tmp_path, name), text)
        err = capsys.readouterr().err
        assert code == 0 and "Every fix that would remove rows will go to a person" in err, name
        rec = json.loads((out / "audit.jsonl").read_text().splitlines()[0])
        assert rec["decision"] == "escalate" and rec["deletion_check"]["scope"] == "UNVERIFIABLE", name
        assert len(pd.read_csv(out / "fixed_version.csv")) == 4, name


def _fresh(tmp_path, name):
    d = tmp_path / name.replace(" ", "_")
    d.mkdir()
    return d


def test_a_missing_list_file_sends_the_fix_to_review(tmp_path, capsys):
    _facts().to_csv(tmp_path / "facts.csv", index=False)
    CUSTOMERS.to_csv(tmp_path / "refs.csv", index=False)
    MANIFEST.to_csv(tmp_path / "man.csv", index=False)
    code = main(["patrol", "--facts-file", str(tmp_path / "facts.csv"), "--ref-file", str(tmp_path / "refs.csv"),
                 "--manifest-file", str(tmp_path / "man.csv"), "--row-id", "row_id", "--skip-metadata-check",
                 "--allowed-deletions", str(tmp_path / "nope.csv"), "--out", str(tmp_path / "out")])
    assert code == 0
    assert "cannot be read" in capsys.readouterr().err
    rec = json.loads((tmp_path / "out" / "audit.jsonl").read_text().splitlines()[0])
    assert rec["deletion_check"]["scope"] == "UNVERIFIABLE"


def test_an_unusable_list_leaves_a_fix_that_removes_nothing_alone():
    before = _facts().assign(__row_id=lambda d: d["row_id"])
    after = before.copy()
    assert deletions.check(before, after, deletions.UNUSABLE, "__row_id") == (deletions.IN_SCOPE, [])
