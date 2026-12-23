"""A day that is short in the table and in its control totals must not pass as fine."""

from __future__ import annotations

import pandas as pd

from dataranger.patrol import Mapping, patrol

MAPPING = Mapping(key="txn_id", reference="customer_id", ref_key="customer_id", date="txn_date",
                  segment="channel", amount="amount", category=None)


def _run(last_day_rows: int, totals_rows: int):
    def day(d, n):
        return [(f"t{d}-{i}", 1, f"2026-11-{d:02d}", "web", round(10 + i * 0.01 + d * 0.0001, 4)) for i in range(n)]

    columns = ["txn_id", "customer_id", "txn_date", "channel", "amount"]
    facts = pd.DataFrame([r for d in range(1, 29) for r in day(d, last_day_rows if d == 28 else 100)], columns=columns)
    source = pd.DataFrame([r for d in range(1, 29) for r in day(d, totals_rows if d == 28 else 100)], columns=columns)
    totals = source.groupby("txn_date").agg(n=("amount", "size"), amount=("amount", "sum")).reset_index()
    manifest = pd.concat([totals.assign(channel=s) for s in ("*", "web")])
    result = patrol(facts, pd.DataFrame({"customer_id": [1]}), manifest, MAPPING)
    return [r for r in result.incidents if r["partition"] == "2026-11-28"]


def test_a_day_short_in_both_the_table_and_the_totals_goes_to_a_person():
    (record,) = _run(last_day_rows=40, totals_rows=40)
    assert "volume_drop" in record["detectors"]
    assert record["decision"] == "escalate"
    assert "applied" not in record
    assert record["held_for"]


def test_a_full_day_that_matches_its_totals_is_not_an_incident():
    assert _run(last_day_rows=100, totals_rows=100) == []
