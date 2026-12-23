"""A control-totals file that lacks the whole-day `*` row for a date is refused by naming that date, instead of
failing deep inside the residual check."""
import pandas as pd
import pytest

from dataranger.cli import main
from dataranger.patrol import Mapping, patrol

CUSTOMERS = pd.DataFrame({"customer_id": ["c1", "c2"]})


def _facts():
    rows = [("r1", "t1", "c1", 10.0, "2026-12-01"), ("r2", "t2", "c2", 5.0, "2026-12-01"),
            ("r3", "t3", "c1", 7.0, "2026-12-02")]
    df = pd.DataFrame(rows, columns=["row_id", "txn_id", "customer_id", "amount", "txn_date"])
    df["channel"] = "web"
    return df


def _manifest(star_dates):
    rows = [("2026-12-01", "web", 2, 15.0), ("2026-12-02", "web", 1, 7.0)]
    rows += [(d, "*", 2 if d == "2026-12-01" else 1, 15.0 if d == "2026-12-01" else 7.0) for d in star_dates]
    return pd.DataFrame(rows, columns=["txn_date", "channel", "n", "amount"])


def test_a_date_without_its_total_row_is_named():
    with pytest.raises(SystemExit) as exc:
        patrol(_facts(), CUSTOMERS, _manifest(["2026-12-01"]), Mapping(category=None))
    assert "2026-12-02" in str(exc.value) and "'*'" in str(exc.value)
    assert "2026-12-01" not in str(exc.value)


def test_every_missing_date_is_named():
    with pytest.raises(SystemExit) as exc:
        patrol(_facts(), CUSTOMERS, _manifest([]), Mapping(category=None))
    assert "2026-12-01, 2026-12-02" in str(exc.value)


def test_a_complete_manifest_runs_as_before():
    res = patrol(_facts(), CUSTOMERS, _manifest(["2026-12-01", "2026-12-02"]), Mapping(category=None))
    assert res.incidents == []


def test_the_command_line_refuses_it_the_same_way(tmp_path):
    _facts().to_csv(tmp_path / "f.csv", index=False)
    CUSTOMERS.to_csv(tmp_path / "r.csv", index=False)
    _manifest([]).to_csv(tmp_path / "m.csv", index=False)
    with pytest.raises(SystemExit) as exc:
        main(["patrol", "--facts-file", str(tmp_path / "f.csv"), "--ref-file", str(tmp_path / "r.csv"),
              "--manifest-file", str(tmp_path / "m.csv"), "--out", str(tmp_path / "o")])
    assert exc.value.code not in (0, None)
