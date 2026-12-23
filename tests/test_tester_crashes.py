"""Failures an outside tester met on their own files: --key with whole-number or empty amounts, and a
file with too few dates to have history for every weekday."""

from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from dataranger.cli import main
from dataranger.repair.verify import hash_total

DAYS = [date(2026, 10, 1) + timedelta(days=i) for i in range(40)]


def _files(tmp_path, dates, offset=0.5, blank=0):
    """Clean facts and their control totals; then empty the first `blank` amounts of one day."""
    facts = pd.DataFrame([{"txn_id": i * 100 + j, "customer_id": 1, "txn_date": d, "channel": "web",
                           "amount": 10 + j + offset if offset else 10 + j}
                          for i, d in enumerate(dates) for j in range(16)])
    paths = [str(tmp_path / name) for name in ("facts.csv", "refs.csv", "totals.csv")]
    facts.to_csv(paths[0], index=False)
    pd.DataFrame({"customer_id": [1]}).to_csv(paths[1], index=False)
    assert main(["totals", "--facts-file", paths[0], "--out", paths[2], "--key", "txn_id"]) == 0
    if blank:
        day = facts.index[facts["txn_date"] == dates[len(dates) // 2]][:blank]
        facts.loc[day, "amount"] = float("nan")
        facts.to_csv(paths[0], index=False)
    return paths


def _patrol(tmp_path, paths):
    out = tmp_path / "out"
    assert main(["patrol", "--facts-file", paths[0], "--ref-file", paths[1], "--manifest-file", paths[2],
                 "--key", "txn_id", "--out", str(out), "--quiet"]) == 0
    return [json.loads(line) for line in (out / "audit.jsonl").read_text().splitlines()]


def test_whole_number_and_decimal_columns_hash_the_same_amount_alike():
    whole = pd.DataFrame({"txn_id": [1, 2], "amount": [10, 20]})
    assert hash_total(whole) == hash_total(whole.astype({"amount": float}))


@pytest.mark.parametrize("offset", [0, 0.5], ids=["whole numbers", "decimals"])
def test_clean_data_with_a_key_raises_nothing(tmp_path, offset):
    assert _patrol(tmp_path, _files(tmp_path, DAYS, offset=offset)) == []


@pytest.mark.parametrize("blank", [3, 16], ids=["some amounts", "the whole day"])
def test_empty_amounts_go_to_a_person_instead_of_stopping_the_patrol(tmp_path, blank):
    records = _patrol(tmp_path, _files(tmp_path, DAYS, blank=blank))
    # A wholly empty day also raises a table-wide alert, which has no date.
    assert [r["partition"] for r in records if not r["table_level"]] == [DAYS[20].isoformat()]
    assert all(r["decision"] == "escalate" for r in records)


def test_a_weekday_with_no_history_does_not_stop_the_patrol(tmp_path):
    _patrol(tmp_path, _files(tmp_path, [date(2026, 10, 1), date(2026, 10, 6)]))
