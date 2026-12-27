"""A day within the threshold is left alone, and the summaries say how many rows and how much money are still open."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from dataranger.cli import main, print_summary
from dataranger.patrol import Mapping, patrol
from dataranger.summary import markdown

DAYS = [date(2026, 10, 1) + timedelta(days=i) for i in range(8)]
A, B, C = DAYS[3], DAYS[4], DAYS[5]
UNKNOWN = ("The difference in amount is unknown for 1 day left alone: "
           "the control total is blank, or the table may hold more than one currency.")


def _table():
    """Every true day: 750 card rows and 250 web rows of 100.00, one per customer. 1,000 rows and 100,000.00."""
    return pd.DataFrame([[i * 10_000 + c, c, d, "card" if c <= 750 else "web", 100.0]
                         for i, d in enumerate(DAYS) for c in range(1, 1001)],
                        columns=["txn_id", "customer_id", "txn_date", "channel", "amount"])


def _lose(t, d, card=0, web=0):
    day = t[t["txn_date"] == d]
    return t.drop([*day[day["channel"] == "card"].index[:card], *day[day["channel"] == "web"].index[:web]])


def _add(t, d, web):
    """More web rows, each with a new key and a customer who has no other row that day."""
    first = DAYS.index(d) * 10_000 + 1001
    new = [[first + i, 1001 + i, d, "web", 100.0] for i in range(web)]
    return pd.concat([t, pd.DataFrame(new, columns=t.columns)], ignore_index=True)


def _set_amount(t, d, value, column="amount"):
    """One card row of the day gets another amount."""
    t = t.copy()
    t.loc[t.index[t["txn_date"] == d][-300], column] = value  # customer 701, whom `_lose` leaves in
    return t


@pytest.fixture
def run(tmp_path, capsys):
    """`dataranger totals` on the true table, then `dataranger patrol` on the loaded one."""
    def go(loaded, *args, source=None, totals=None):
        paths = {n: str(tmp_path / f"{n}.csv") for n in ("source", "facts", "refs", "totals")}
        (_table() if source is None else source).to_csv(paths["source"], index=False)
        loaded.to_csv(paths["facts"], index=False)
        pd.DataFrame({"customer_id": range(1, 1100)}).to_csv(paths["refs"], index=False)
        assert main(["totals", "--facts-file", paths["source"], "--out", paths["totals"]]) == 0
        if totals:
            man = pd.read_csv(paths["totals"])
            totals(man)
            man.to_csv(paths["totals"], index=False)
        capsys.readouterr()
        code = main(["patrol", "--facts-file", paths["facts"], "--ref-file", paths["refs"], "--manifest-file",
                     paths["totals"], "--out", str(tmp_path / "out"), "--fail-on-escalate", *args])
        return code, capsys.readouterr().out
    return go


def _decisions(tmp_path):
    audit = (tmp_path / "out" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["partition"]: r["decision"] for r in map(json.loads, audit)}


def _lines(out):
    """What the terminal prints below the counts."""
    return [line for line in out.splitlines()[1:] if "left alone" in line]


def test_ten_missing_rows_are_named_in_every_summary(run, tmp_path):
    md = tmp_path / "summary.md"
    line = "1 day left alone is 10 rows and 1,000.00 short of the source."
    code, out = run(_lose(_table(), A, card=8, web=2), "--summary-md", str(md))
    assert code == 0 and _decisions(tmp_path) == {A.isoformat(): "no action needed"}
    assert out.startswith("1 incidents: 0 fixed, 1 checked and left alone, 0 for you. Report:")
    assert _lines(out) == [line]
    text = md.read_text(encoding="utf-8")
    assert f"\n\n{line}\n\n" in text and "Nothing needs a person." in text
    code, out = run(_lose(_table(), A, card=8, web=2), "--json")
    assert code == 0
    assert json.loads(out)["left_alone_gaps"] == [{"partition": A.isoformat(), "rows": -10, "amount": -1000.0}]


def test_short_and_over_are_never_netted(run):
    loaded = _add(_lose(_table(), A, card=8, web=2), B, web=3)
    assert _lines(run(loaded)[1]) == ["1 day left alone is 10 rows and 1,000.00 short of the source.",
                                      "1 day left alone is 3 rows and 300.00 over the source."]
    assert json.loads(run(loaded, "--json")[1])["left_alone_gaps"] == [
        {"partition": A.isoformat(), "rows": -10, "amount": -1000.0},
        {"partition": B.isoformat(), "rows": 3, "amount": 300.0}]


def test_days_in_the_same_direction_are_added_up(run):
    loaded = _lose(_lose(_table(), A, card=8, web=2), C, card=5)
    assert _lines(run(loaded)[1]) == ["2 days left alone are 15 rows and 1,500.00 short of the source."]


def test_one_day_can_be_short_in_rows_and_over_in_amount(run):
    loaded = _set_amount(_lose(_table(), A, card=2), A, 500.0)  # two rows less (-200) and one 400 too high
    assert _lines(run(loaded)[1]) == ["1 day left alone is 2 rows short of the source.",
                                      "1 day left alone is 200.00 over the source."]


def test_a_missing_row_without_money_names_no_amount(run):
    source = _set_amount(_table(), A, 0.0)
    loaded = source.drop(source.index[(source["txn_date"] == A) & (source["amount"] == 0)])
    assert _lines(run(loaded, source=source)[1]) == ["1 day left alone is 1 row short of the source."]


def test_nothing_is_said_when_every_day_matches(run):
    code, out = run(_table())
    assert code == 0 and out.startswith("0 incidents:") and _lines(out) == []
    assert "left_alone_gaps" not in json.loads(run(_table(), "--json")[1])


def test_rows_that_only_changed_segment_leave_the_whole_day_equal(run, tmp_path):
    loaded = _table()
    loaded.loc[loaded.index[loaded["txn_date"] == A][:3], "channel"] = "web"
    code, out = run(loaded)
    assert code == 0 and _decisions(tmp_path) == {A.isoformat(): "no action needed"} and _lines(out) == []
    assert "left_alone_gaps" not in json.loads(run(loaded, "--json")[1])


def test_ten_rows_lost_from_one_small_segment_still_go_to_a_person(run, tmp_path):
    code, out = run(_lose(_table(), A, web=10))  # 10 of 250 web rows: 4%
    assert code == 2 and _decisions(tmp_path) == {A.isoformat(): "escalate"} and _lines(out) == []


def test_a_repaired_day_is_not_counted_as_left_alone(run, tmp_path):
    short = _lose(_table(), A, card=5)
    again = short[(short["txn_date"] == A) & (short["channel"] == "card")].iloc[:20]
    code, out = run(pd.concat([short, again], ignore_index=True))
    assert code == 0 and _decisions(tmp_path) == {A.isoformat(): "auto-fixed"} and _lines(out) == []


def test_a_blank_total_still_goes_to_a_person_and_names_no_gap(run, tmp_path):
    def blank(man):
        man.loc[(man["txn_date"].astype(str) == A.isoformat()) & (man["channel"] == "*"), "amount"] = None
    code, out = run(_lose(_table(), A, card=8, web=2), totals=blank)
    assert code == 2 and _decisions(tmp_path) == {A.isoformat(): "escalate"} and _lines(out) == []


def test_a_blank_amount_is_unknown_and_not_nothing(capsys, tmp_path):
    t = _table().assign(amount=float("nan"))  # a source that publishes no amounts, and rows that hold none
    man = pd.DataFrame([[d, s, n, float("nan")] for d in DAYS for s, n in (("*", 1000), ("card", 750), ("web", 250))],
                       columns=["txn_date", "channel", "n", "amount"])
    res = patrol(_lose(t, A, card=8, web=2), pd.DataFrame({"customer_id": range(1, 1100)}), man, Mapping(category=None))
    assert [r["decision"] for r in res.incidents] == ["no action needed"]
    assert f"1 day left alone is 10 rows short of the source. {UNKNOWN}" in markdown(res, "payments")
    print_summary(res, tmp_path, json_output=True)
    assert json.loads(capsys.readouterr().out)["left_alone_gaps"] == [
        {"partition": A.isoformat(), "rows": -10, "amount": None}]


@pytest.mark.parametrize("name", ["currency", "Order_Currency", "ccy", "currency_code"])
def test_amounts_in_several_currencies_are_not_added_up(run, name):
    source = _table()
    source[name] = source["channel"].map({"card": "EUR", "web": "USD"})
    loaded = _lose(source, A, card=8, web=2)
    assert _lines(run(loaded, source=source)[1]) == ["1 day left alone is 10 rows short of the source.", UNKNOWN]
    assert json.loads(run(loaded, "--json", source=source)[1])["left_alone_gaps"] == [
        {"partition": A.isoformat(), "rows": -10, "amount": None}]


def test_a_gap_in_mixed_money_alone_is_still_mentioned(run):
    source = _table()
    source["currency"] = source["channel"].map({"card": "EUR", "web": "USD"})
    assert _lines(run(_set_amount(source, A, 300.0), source=source)[1]) == [UNKNOWN]


@pytest.mark.parametrize("nested", [lambda code: {"code": code}, lambda code: [code]], ids=["object", "list"])
def test_a_nested_currency_in_jsonl_leaves_the_amount_unknown(tmp_path, capsys, nested):
    source = _table()
    source["txn_date"] = source["txn_date"].astype(str)
    source["currency"] = source["channel"].map({"card": "EUR", "web": "USD"}).map(nested)
    short = source.drop([*source.index[(source["txn_date"] == str(A)) & (source["channel"] == "card")][:8],
                         *source.index[(source["txn_date"] == str(A)) & (source["channel"] == "web")][:2]])
    totals, refs = str(tmp_path / "totals.csv"), str(tmp_path / "refs.csv")
    pd.DataFrame({"customer_id": range(1, 1100)}).to_csv(refs, index=False)
    for name, table in (("source", source), ("short", short)):
        table.to_json(tmp_path / f"{name}.jsonl", orient="records", lines=True)
    assert main(["totals", "--facts-file", str(tmp_path / "source.jsonl"), "--out", totals]) == 0

    def patrol_json(name):
        capsys.readouterr()
        out = tmp_path / f"report-{name}"
        assert main(["patrol", "--facts-file", str(tmp_path / f"{name}.jsonl"), "--ref-file", refs, "--manifest-file",
                     totals, "--out", str(out), "--fail-on-escalate", "--json"]) == 0
        assert (out / "dashboard.html").is_file()
        return json.loads(capsys.readouterr().out)

    clean = patrol_json("source")
    assert clean["incidents"] == 0 and "left_alone_gaps" not in clean
    assert patrol_json("short")["left_alone_gaps"] == [{"partition": A.isoformat(), "rows": -10, "amount": None}]


@pytest.mark.parametrize("name, value", [("currency", "EUR"), ("amount_in_currency", None)])
def test_one_currency_or_an_amount_column_keeps_the_figure(run, name, value):
    source = _table()
    source[name] = value or source["customer_id"] * 1.5  # numbers are amounts, not the name of a currency
    assert _lines(run(_lose(source, A, card=8, web=2), source=source)[1]) == [
        "1 day left alone is 10 rows and 1,000.00 short of the source."]


def test_quiet_and_the_report_files_stay_as_they_were(run, tmp_path):
    assert run(_lose(_table(), A, card=8, web=2), "--quiet") == (0, "")
    incidents = pd.read_csv(tmp_path / "out" / "incidents.csv")
    assert list(incidents.columns) == ["partition", "problems", "decision", "action", "tier", "residual"]
    assert "left_alone_gaps" not in (tmp_path / "out" / "audit.jsonl").read_text(encoding="utf-8")
