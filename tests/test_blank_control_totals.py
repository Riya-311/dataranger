"""A control total that is blank or infinite proves nothing: the day goes to a person, and never as a match."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, timedelta

import pandas as pd
import pytest

from dataranger.cli import main
from dataranger.connectors import snowflake_apply
from dataranger.patrol import Mapping, patrol
from dataranger.repair.verify import hash_total, residual
from dataranger.report import render

NAN, INF = float("nan"), float("inf")
DAYS = [date(2026, 10, 1) + timedelta(days=i) for i in range(25)]
BAD = DAYS[20]
COLUMNS = ["txn_id", "customer_id", "txn_date", "channel", "amount"]
CARD, WEB = [10.0, 20.0, 30.0, 40.0], [5.0, 15.0]  # every true day: card 100.00, web 20.00, together 120.00


def _rows(d, card=CARD, web=WEB, fee=()):
    amounts = [("card", a) for a in card] + [("web", a) for a in web] + [("fee", a) for a in fee]
    first = DAYS.index(d) * 100 + 1
    return [[first + i, i + 1, d, channel, a] for i, (channel, a) in enumerate(amounts)]


def _run(tmp_path, bad=None, totals=None, args=(), totals_args=(), **every_day):
    """`dataranger totals` on the true table, `dataranger patrol` on the loaded one. `bad` is what the bad day
    holds instead, `totals` edits the control totals. Returns the exit code, the records and the bad day's
    written amounts."""
    source = [row for d in DAYS for row in _rows(d, **every_day)]
    loaded = [row for row in source if row[2] != BAD] + (_rows(BAD, **every_day) if bad is None else bad)
    paths = {name: str(tmp_path / f"{name}.csv") for name in ("source", "facts", "refs", "totals")}
    pd.DataFrame(source, columns=COLUMNS).to_csv(paths["source"], index=False)
    pd.DataFrame(loaded, columns=COLUMNS).to_csv(paths["facts"], index=False)
    pd.DataFrame({"customer_id": range(1, 20)}).to_csv(paths["refs"], index=False)
    assert main(["totals", "--facts-file", paths["source"], "--out", paths["totals"], *totals_args]) == 0
    if totals:
        man = pd.read_csv(paths["totals"]).astype({"n": object, "amount": object})
        totals(man)
        man.to_csv(paths["totals"], index=False)
    out = tmp_path / "out"
    code = main(["patrol", "--facts-file", paths["facts"], "--ref-file", paths["refs"], "--manifest-file",
                 paths["totals"], "--out", str(out), "--quiet", "--fail-on-escalate",
                 "--junit-out", str(tmp_path / "junit.xml"), *args])
    records = [json.loads(line) for line in (out / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    written = pd.read_csv(out / "fixed_version.csv")
    return code, records, written.loc[written["txn_date"] == BAD.isoformat(), "amount"].tolist()


def _set(column, value, *segments):
    """Overwrite one column of the bad day's control totals, for the given segments."""
    def edit(man):
        on = (man["txn_date"].astype(str) == BAD.isoformat()) & man["channel"].isin(segments)
        assert on.sum() == len(segments)
        man.loc[on, column] = value
    return edit


def _held(code, records):
    """The one incident, after checking that it went to a person without any proof."""
    assert code == 2 and [(r["partition"], r["decision"]) for r in records] == [(BAD.isoformat(), "escalate")]
    assert "applied" not in records[0] and records[0]["chosen"]["residual"] is None
    return records[0]


DOUBLED = _rows(BAD, card=[20.0, 40.0, 60.0, 80.0], web=[10.0, 30.0])  # 240.00 instead of 120.00


# --- What must go to a person ------------------------------------------------------------------------------------

def test_doubled_amounts_with_blank_control_amounts_go_to_a_person(tmp_path):
    code, records, written = _run(tmp_path, DOUBLED, _set("amount", None, "*", "card", "web"))
    r = _held(code, records)
    assert r["held_for"] == ("the control totals cannot prove this day: "
                             "the amount for the whole day is blank or not a number; "
                             "the amount for card is blank or not a number; "
                             "the amount for web is blank or not a number")
    assert sorted(written) == [10.0, 20.0, 30.0, 40.0, 60.0, 80.0]  # as loaded
    assert r["held_for"] in (tmp_path / "junit.xml").read_text(encoding="utf-8")


@pytest.mark.parametrize("value", [None, "inf", "-inf", "n/a"])
@pytest.mark.parametrize("column", ["n", "amount"])
@pytest.mark.parametrize("segment, name", [("*", "the whole day"), ("web", "web")])
def test_one_total_that_says_nothing_is_enough(tmp_path, segment, name, column, value):
    r = _held(*_run(tmp_path, totals=_set(column, value, segment))[:2])
    what = {"n": "row count", "amount": "amount"}[column]
    state = "infinite" if value in ("inf", "-inf") else "blank or not a number"
    assert r["held_for"] == f"the control totals cannot prove this day: the {what} for {name} is {state}"


def test_a_blank_segment_amount_is_not_covered_by_a_right_whole_day(tmp_path):
    moved = _rows(BAD, card=[5.0, 20.0, 30.0, 40.0], web=[5.0, 20.0])  # 5.00 moved from card to web: still 120.00
    _held(*_run(tmp_path, moved, _set("amount", None, "card", "web"))[:2])


def test_a_column_without_any_amount_sends_every_day_to_a_person(tmp_path):
    code, records, _ = _run(tmp_path, totals=lambda man: man.__setitem__("amount", None))
    assert code == 2 and [r["partition"] for r in records] == [d.isoformat() for d in DAYS]
    assert {r["decision"] for r in records} == {"escalate"}


def test_a_repair_is_not_applied_on_row_counts_alone(tmp_path):
    rows = _rows(BAD)
    code, records, written = _run(tmp_path, rows + [rows[0]], _set("amount", None, "*", "card"))
    r = _held(code, records)
    assert "duplicate_keys" in r["detectors"] and len(written) == 7


def test_amounts_that_cancel_out_do_not_agree_with_a_blank_total(tmp_path):
    _held(*_run(tmp_path, _rows(BAD, fee=[50.0, -50.0]), fee=[NAN, NAN])[:2])


def test_an_infinite_amount_is_never_nothing(tmp_path):
    r = _held(*_run(tmp_path, fee=[NAN, NAN], totals=_set("amount", "inf", "fee"))[:2])
    assert r["held_for"].endswith("the amount for fee is infinite")


@pytest.mark.parametrize("column, late", [("n", False), ("amount", True)])
def test_only_a_known_row_count_can_make_a_day_late(tmp_path, column, late):
    """One of 18 rows is missing. With a row count the day is short and still open, as before, whatever its amount
    says; without one nothing shows that it is short."""
    card = [float(a) for a in range(21, 37)]
    code, records, _ = _run(tmp_path, _rows(BAD, card=card)[1:], _set(column, "inf", "*"),
                            args=["--lateness-days", "20"], card=card)
    if late:
        assert code == 0 and [r["decision"] for r in records] == ["still open"]
    else:
        _held(code, records)


@pytest.mark.parametrize("measure", ["hash_total", "min_amount", "max_amount", "distinct_customer_id"])
def test_an_infinite_optional_measure_is_no_match(measure):
    part = pd.DataFrame(_rows(BAD), columns=COLUMNS).assign(category="all")
    row = {"txn_date": BAD, "channel": "*", "n": 6, "amount": 120.0}
    assert residual(part, pd.DataFrame([row]), BAD) == 0.0
    assert residual(part, pd.DataFrame([row | {measure: INF}]), BAD) == INF


def test_infinite_amounts_that_cancel_are_no_match():
    part = pd.DataFrame(_rows(BAD, card=[INF, -INF], web=[]), columns=COLUMNS).assign(category="all")
    assert residual(part, pd.DataFrame([{"txn_date": BAD, "channel": "*", "n": 2, "amount": 0.0}]), BAD) == INF


def test_a_blank_total_per_channel_and_category_is_no_match():
    part = pd.DataFrame(_rows(BAD), columns=COLUMNS).assign(category="all")
    man = pd.DataFrame([[BAD, "*", 6, 120.0], [BAD, "card/all", 4, NAN]], columns=["txn_date", "channel", "n", "amount"])
    assert residual(part, man, BAD, "channel+category") == INF
    assert residual(part, man, BAD, "channel") == 0.0  # this granularity does not read the row


@pytest.mark.parametrize("lateness, decision", [(0, "escalate"), (3, "still open")])
def test_an_infinite_row_count_of_a_day_that_never_loaded_does_not_stop_the_patrol(lateness, decision):
    facts = pd.DataFrame([row for d in DAYS[:-1] for row in _rows(d)], columns=COLUMNS)
    man = pd.DataFrame([[d, "*", INF if d == DAYS[-1] else 6, 120.0] for d in DAYS],
                       columns=["txn_date", "channel", "n", "amount"])
    res = patrol(facts, pd.DataFrame({"customer_id": range(1, 20)}), man, Mapping(category=None),
                 lateness_days=lateness, today=DAYS[-1] + timedelta(days=1))
    assert [(r["partition"], r["decision"]) for r in res.incidents] == [(DAYS[-1].isoformat(), decision)]
    assert res.incidents[0]["context"]["source_rows"] is None


SALE_AND_REFUND = {"card": [50.0, -50.0, NAN, NAN], "web": []}  # they add up to 0.00


@pytest.mark.parametrize("blank", [(), ("card",), ("*",), ("*", "card")])
def test_lost_amounts_that_add_up_to_nothing_go_to_a_person(tmp_path, blank):
    code, records, _ = _run(tmp_path, _rows(BAD, card=[NAN] * 4, web=[]), _set("amount", None, *blank) if blank else None,
                            totals_args=("--extras", "min_max"), **SALE_AND_REFUND)
    assert code == 2 and [(r["partition"], r["decision"]) for r in records] == [(BAD.isoformat(), "escalate")]
    assert "applied" not in records[0]
    if "*" in blank:
        assert "the amount for the whole day is blank" in records[0]["held_for"]
    else:
        assert records[0]["chosen"]["residual"] == 1.0


def test_a_sale_and_refund_that_add_up_to_nothing_stay_quiet_when_loaded(tmp_path):
    assert _run(tmp_path, totals_args=("--extras", "min_max"), **SALE_AND_REFUND)[:2] == (0, [])


# --- What must stay as it was ------------------------------------------------------------------------------------

def test_a_clean_table_with_full_totals_raises_nothing(tmp_path):
    assert _run(tmp_path)[:2] == (0, [])


def test_doubled_amounts_with_full_totals_keep_their_gap(tmp_path):
    code, records, _ = _run(tmp_path, DOUBLED)
    assert code == 2 and records[0]["chosen"]["residual"] == 1.0 and "held_for" not in records[0]  # 120 of 120


@pytest.mark.parametrize("total", [120.0, 0.5, 0.001, 0.0])
@pytest.mark.parametrize("published", [("min_amount",), ("max_amount",), ("min_amount", "max_amount")])
def test_a_day_that_lost_all_its_amounts_has_a_full_gap(total, published):
    """A published smallest or largest amount shows that there were amounts, whatever they add up to."""
    part = pd.DataFrame(_rows(BAD), columns=COLUMNS).assign(category="all", amount=NAN)
    row = {"txn_date": BAD, "channel": "*", "n": 6, "amount": total, "min_amount": NAN, "max_amount": NAN}
    row.update(dict.fromkeys(published, 40.0))
    assert residual(part, pd.DataFrame([row]), BAD) == 1.0


@pytest.mark.parametrize("total, gap", [(120.0, 1.0), (0.5, 0.5), (0.0, 0.0)])
def test_without_a_smallest_or_largest_amount_the_sum_decides(total, gap):
    part = pd.DataFrame(_rows(BAD), columns=COLUMNS).assign(category="all", amount=NAN)
    row = {"txn_date": BAD, "channel": "*", "n": 6, "amount": total, "min_amount": NAN, "max_amount": NAN}
    assert residual(part, pd.DataFrame([row]), BAD) == gap


@pytest.mark.parametrize("extras", [(), ("--extras", "min_max", "--key", "txn_id", "--distinct", "customer_id")])
def test_a_segment_that_never_has_amounts_stays_quiet(tmp_path, extras):
    """`totals` itself writes a blank amount for it, because SQL adds up no amounts to NULL."""
    assert _run(tmp_path, fee=[NAN, NAN], totals_args=extras)[:2] == (0, [])
    man = pd.read_csv(tmp_path / "totals.csv")
    assert man.loc[man["channel"] == "fee", "amount"].isna().all()


def test_a_repair_next_to_a_segment_without_amounts_still_runs(tmp_path):
    rows = _rows(BAD, fee=[NAN, NAN])
    code, records, written = _run(tmp_path, rows + [rows[0]], fee=[NAN, NAN])
    assert code == 0 and records[0]["decision"] == "auto-fixed" and len(written) == 8


def test_a_blank_row_for_a_segment_without_rows_stays_quiet(tmp_path):
    def edit(man):  # a calendar joined to the totals has a row for a segment that had nothing that day
        man.loc[len(man)] = [BAD.isoformat(), "fee", None, None]
    assert _run(tmp_path, totals=edit)[:2] == (0, [])


def test_a_blank_optional_measure_is_not_checked(tmp_path):
    extras = ("--key", "txn_id", "--extras", "min_max", "--distinct", "customer_id")

    def edit(man):
        for column in ("hash_total", "min_amount", "max_amount", "distinct_customer_id"):
            _set(column, None, "*")(man)
    assert _run(tmp_path, totals=edit, totals_args=extras)[:2] == (0, [])


# --- What a person reads -----------------------------------------------------------------------------------------

@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_the_dashboard_says_which_total_is_blank():
    """Two copies of one key disagree, so two repairs differ. Neither could be checked, so they are no tie."""
    rows = [row for d in DAYS for row in _rows(d)]
    facts = pd.DataFrame(rows + [[*_rows(BAD)[0][:4], 11.0]], columns=COLUMNS)
    man = pd.DataFrame([[d, ch, n, a] for d in DAYS for ch, n, a in (("*", 6, 120.0), ("card", 4, 100.0), ("web", 2, 20.0))],
                       columns=["txn_date", "channel", "n", "amount"])
    man.loc[(man["txn_date"] == BAD) & (man["channel"] == "card"), "amount"] = NAN
    res = patrol(facts, pd.DataFrame({"customer_id": range(1, 20)}), man, Mapping(category=None),
                 today=DAYS[-1] + timedelta(days=1))
    page = render(res.incidents, "t", "2026-10-26")
    data = page.split('id="data">')[1].split("</script>")[0]
    script = page.split("<script>")[-1].split("</script>")[0]
    code = ("const document={getElementById:()=>({textContent:" + json.dumps(data) + "})};"
            + script[script.index("const D"):script.index("const inc")]
            + "const lam=0.0135;" + script[script.index("function why"):script.index("function detail")]
            + "console.log(JSON.stringify(D.incidents.map(r=>why({...r,k:KIND[r.decision]}))))")
    said = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
    assert said == ["The control totals cannot prove this day: the amount for card is blank or not a number. "
                    "No fix can be checked, so a person decides."]
    assert "ambiguous_tie" not in res.incidents[0]["chosen"]


def test_a_clone_is_not_verified_against_a_blank_amount():
    import duckdb

    con = duckdb.connect()
    rows = pd.DataFrame(_rows(BAD), columns=COLUMNS)  # noqa: F841
    con.execute("create schema GOLD; create table GOLD.CLONE as select * replace (txn_date::date as txn_date) from rows")
    con.execute(f"create table GOLD.TOTALS as select date '{BAD}' as txn_date, '*' as channel, 6 as n, null::double as amount")

    class Connection:
        def cursor(self):
            return con.cursor()

        def close(self):
            pass

    out = snowflake_apply.verify_clone("GOLD.CLONE", "GOLD.TOTALS", Mapping(category=None), [BAD], lam=0.0135,
                                       drop_on_fail=False, opener=lambda connection, params: Connection())
    assert not out["passed"] and out["days"][0]["gap"] is None
    assert out["days"][0]["reason"] == ("the control totals cannot prove this day: "
                                        "the amount for the whole day is blank or not a number")


def test_the_hash_total_still_decides_a_day_with_full_totals():
    part = pd.DataFrame(_rows(BAD), columns=COLUMNS).assign(category="all")
    row = {"txn_date": BAD, "channel": "*", "n": 6, "amount": 120.0, "hash_total": hash_total(part)}
    swapped = part.assign(amount=[20.0, 10.0, 30.0, 40.0, 5.0, 15.0])
    assert residual(part, pd.DataFrame([row]), BAD) == 0.0
    assert residual(swapped, pd.DataFrame([row]), BAD) == 1.0
