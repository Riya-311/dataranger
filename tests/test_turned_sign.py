"""Refunds that arrive without their minus sign: name the group, and correct it only when the totals prove it."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date, timedelta

import duckdb
import pandas as pd
import pytest

from dataranger.bench import generate, inject
from dataranger.bench.detect import Finding, detect
from dataranger.bench.inject import SIGN_MIX
from dataranger.cli import main
from dataranger.connectors import snowflake_apply
from dataranger.patrol import DEFAULT_LAMBDA, Mapping, patrol
from dataranger.repair.agent import propose, run
from dataranger.repair.gate import decide
from dataranger.repair.verify import hash_total, matches_to_the_cent
from dataranger.report import render

DAYS = [date(2026, 10, 1) + timedelta(days=i) for i in range(25)]
BAD = DAYS[20]
COLUMNS = ["txn_id", "customer_id", "txn_date", "channel", "category", "amount"]
SALES = [("sale", 400.0), ("sale", 300.0), ("sale", 200.0), ("sale", 100.0)]
REFUNDS = [("refund", -30.0), ("refund", -20.0)]  # every true day: sales 1,000.00, refunds -50.00


def _table(groups, column="channel", bad=None):
    """One row per (group, amount) and day. `bad`, if given, is what the bad day holds instead."""
    rows = []
    for i, d in enumerate(DAYS):
        for j, (group, amount) in enumerate(bad if bad is not None and d == BAD else groups):
            channel, category = (group, "all") if column == "channel" else ("web", group)
            rows.append([i * 100 + j + 1, j + 1, d, channel, category, amount])
    return pd.DataFrame(rows, columns=COLUMNS)


def _turn(groups, *names):
    return [(g, -a if g in names else a) for g, a in groups]


def _run(tmp_path, source, loaded, *, whole_day=False, totals=None, args=(), totals_args=()):
    """`dataranger totals` on the source, `dataranger patrol` on the loaded table. Returns the exit code, the
    record of the bad day (None without an incident) and the bad day's written amounts."""
    paths = {name: str(tmp_path / f"{name}.csv") for name in ("source", "facts", "refs", "totals")}
    source.to_csv(paths["source"], index=False)
    loaded.to_csv(paths["facts"], index=False)
    pd.DataFrame({"customer_id": range(1, 40)}).to_csv(paths["refs"], index=False)
    assert main(["totals", "--facts-file", paths["source"], "--out", paths["totals"], *totals_args]) == 0
    man = pd.read_csv(paths["totals"])
    if whole_day:
        man = man[man["channel"] == "*"]
    if totals:
        man = totals(man)
    man.to_csv(paths["totals"], index=False)
    out = tmp_path / "out"
    code = main(["patrol", "--facts-file", paths["facts"], "--ref-file", paths["refs"], "--manifest-file",
                 paths["totals"], "--category", "category", "--out", str(out), "--quiet", "--fail-on-escalate", *args])
    records = [json.loads(line) for line in (out / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {r["partition"] for r in records} <= {BAD.isoformat()}
    written = pd.read_csv(out / "fixed_version.csv", dtype={"amount": str})
    amounts = written.loc[written["txn_date"] == BAD.isoformat()].sort_values("txn_id")["amount"].tolist()
    return code, (records[0] if records else None), amounts


def _amounts(groups):
    return [str(a) for _, a in groups]


def _case(tmp_path, groups, bad, column="channel", **kw):
    return _run(tmp_path, _table(groups, column), _table(groups, column, bad), **kw)


def _shift(bad_amount):
    """Move the bad day's whole-day total: an amount that was corrected at the source, or published late."""
    def change(man):
        man.loc[(man["txn_date"] == BAD.isoformat()) & (man["channel"] == "*"), "amount"] += bad_amount
        return man
    return change


# --- The totals prove it -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("whole_day", [False, True])
@pytest.mark.parametrize("column", ["channel", "category"])
def test_turned_refunds_are_named_and_corrected(tmp_path, column, whole_day):
    day = SALES + REFUNDS
    code, record, written = _case(tmp_path, day, _turn(day, "refund"), column, whole_day=whole_day)
    assert record["detectors"] == ["reconcile_gap", "sign_shift"]
    assert (code, record["decision"], record["applied"]) == (0, "auto-fixed", f"flip_sign({column}=refund)")
    assert written == ["400.0", "300.0", "200.0", "100.0", "-30.0", "-20.0"]
    (alert,) = [a for a in record["context"]["alerts"] if a["detector"] == "sign_shift"]
    assert (alert["value"], alert["usual"], alert["now"]) == ("refund", "negative", "positive")


def test_small_turned_refunds_are_not_divided_by_100(tmp_path):
    """Refunds of 1% of the day against whole-day totals: dividing them by 100 lands inside the 1.35% threshold."""
    day = [("sale", 2000.0), ("sale", 1500.0), ("sale", 1000.0), ("sale", 500.0), *REFUNDS]
    _, record, written = _case(tmp_path, day, _turn(day, "refund"), whole_day=True)
    assert record["applied"] == "flip_sign(channel=refund)"
    assert written == _amounts(day)


def test_sales_that_arrive_negative_are_corrected_too(tmp_path):
    day = SALES + REFUNDS
    _, record, written = _case(tmp_path, day, _turn(day, "sale"))
    assert record["applied"] == "flip_sign(channel=sale)"
    assert written == _amounts(day)


@pytest.mark.parametrize("others, fix", [
    (["fee"], "flip_sign(channel=fee) then flip_sign(channel=refund)"),
    (["fee", "loss", "tax"], " then ".join(f"flip_sign(channel={g})" for g in ("fee", "loss", "refund", "tax"))),
])
def test_every_group_of_a_day_that_lost_its_minus_signs(tmp_path, others, fix):
    day = SALES + REFUNDS + [(g, -7.0 - i) for i, g in enumerate(others)]
    _, record, written = _case(tmp_path, day, _turn(day, "refund", *others))
    assert (record["decision"], record["applied"]) == ("auto-fixed", fix)
    assert written == _amounts(day)


def test_empty_and_zero_amounts_stay_as_they_are(tmp_path):
    day = SALES + REFUNDS + [("refund", None), ("refund", 0.0)]
    bad = SALES + [("refund", 30.0), ("refund", 20.0), ("refund", None), ("refund", 0.0)]
    _, record, written = _case(tmp_path, day, bad)
    assert record["applied"] == "flip_sign(channel=refund)"
    assert written[:6] == _amounts(SALES + REFUNDS)
    assert pd.isna(written[6]) and written[7] == "0.0"  # not -0.0


def test_a_hash_total_confirms_the_corrected_rows(tmp_path):
    day = SALES + REFUNDS
    _, record, written = _case(tmp_path, day, _turn(day, "refund"), totals_args=["--key", "txn_id"])
    assert record["decision"] == "auto-fixed" and written == _amounts(day)


# --- Another fault on the same day -------------------------------------------------------------------------------

def test_turned_refunds_that_were_also_sent_twice(tmp_path):
    day = SALES + REFUNDS
    source, loaded = _table(day), _table(day, bad=_turn(day, "refund"))
    again = loaded[(loaded["txn_date"] == BAD) & (loaded["amount"] == 30.0)]
    _, record, written = _run(tmp_path, source, pd.concat([loaded, again]))
    assert record["applied"] == "dedupe(key=txn_id) then flip_sign(channel=refund)"
    assert written == _amounts(day)


def test_turned_refunds_that_are_also_in_cents(tmp_path):
    day = SALES + REFUNDS
    _, record, written = _case(tmp_path, day, SALES + [("refund", 3000.0), ("refund", 2000.0)])
    assert "scale_shift" in record["detectors"] and "sign_shift" in record["detectors"]
    assert record["applied"] == "rescale(channel=refund, factor=0.01) then flip_sign(channel=refund)"
    assert written == _amounts(day)


@pytest.mark.parametrize("other_fault", [
    lambda r: r[:3] + r[4:],              # one sale of 100.00 is missing
    lambda r: [("sale", 401.0), *r[1:]],  # the row count matches, one sale is wrong by 1.00
])
def test_turned_refunds_with_a_fault_nobody_can_name_go_to_a_person(tmp_path, other_fault):
    day = SALES * 5 + [("refund", -300.0), ("refund", -200.0)]
    bad = other_fault(_turn(day, "refund"))
    code, record, written = _case(tmp_path, day, bad, whole_day=True)
    assert (code, record["decision"]) == (2, "escalate")
    assert record["chosen"]["fix"] == "flip_sign(channel=refund)" and record["chosen"]["tier"] == "escalate"
    assert "to the cent" in record["held_for"]
    assert written == _amounts(bad)


# --- The totals do not prove it ----------------------------------------------------------------------------------

@pytest.mark.parametrize("a, others", [
    ("refund", ["chargeback"]),       # both 50.00: which one was turned?
    ("refund", ["credit", "fee"]),    # 50.00 against 30.00 and 20.00
])
def test_two_explanations_that_fit_equally_well_are_both_shown(tmp_path, a, others):
    amounts = [-50.0] if len(others) == 1 else [-30.0, -20.0]
    day = SALES + [(a, -50.0)] + list(zip(others, amounts))
    bad = _turn(day, a, *others)  # today all of them are positive
    true = _turn(day, *others)    # and at the source only `a` should be negative
    code, record, written = _run(tmp_path, _table(day, bad=true), _table(day, bad=bad), whole_day=True)
    assert (code, record["decision"]) == (2, "escalate")
    assert record["chosen"]["ambiguous_tie"] and "applied" not in record
    assert {c["fix"] for c in record["chosen"]["tie_candidates"]} == {
        f"flip_sign(channel={a})", " then ".join(f"flip_sign(channel={g})" for g in others)}
    assert written == _amounts(bad)


def test_a_total_that_is_one_cent_off_is_not_proof(tmp_path):
    day = SALES + REFUNDS
    code, record, written = _case(tmp_path, day, _turn(day, "refund"), whole_day=True, totals=_shift(0.01))
    assert record["chosen"]["fix"] == "flip_sign(channel=refund)" and record["chosen"]["residual"] < 0.0001
    assert (code, record["decision"]) == (2, "escalate")
    assert written == _amounts(_turn(day, "refund"))


def test_amounts_finer_than_a_cent_match_totals_in_cents(tmp_path):
    day = [("sale", 100.004), ("sale", 200.0), ("refund", -30.0)]
    _, record, _ = _case(tmp_path, day, _turn(day, "refund"), whole_day=True,
                         totals=lambda m: m.assign(amount=m["amount"].where(m["txn_date"] != BAD.isoformat(), 270.0)))
    assert record["decision"] == "auto-fixed"


@pytest.mark.parametrize("first_sale, decision", [
    (400.004, "auto-fixed"), (400.005, "auto-fixed"), (400.0051, "escalate"), (400.0054, "escalate"),
])
def test_the_gap_is_not_rounded_before_it_is_compared(tmp_path, first_sale, decision):
    day = SALES + REFUNDS
    bad = [("sale", first_sale), *_turn(day, "refund")[1:]]
    _, record, written = _case(tmp_path, day, bad, whole_day=True)
    assert record["decision"] == decision
    if decision == "escalate":
        assert written == _amounts(bad)


@pytest.mark.parametrize("scale, extra, decision", [
    (10**9, 0.0, "auto-fixed"), (10**9, 0.004, "auto-fixed"), (10**9, 0.01, "escalate"),  # 950 billion
    (4 * 10**9, 0.0, "auto-fixed"), (4 * 10**9, 0.01, "escalate"),                        # 3.8 trillion
    (10**10, 0.0, "escalate"),                                                            # too large to tell a cent
])
def test_a_cent_is_not_lost_in_very_large_totals(tmp_path, scale, extra, decision):
    day = [(k, a * scale) for k, a in SALES + REFUNDS]
    bad = [("sale", day[0][1] + extra), *_turn(day, "refund")[1:]]
    _, record, written = _case(tmp_path, day, bad, whole_day=True)
    assert record["decision"] == decision
    if decision == "escalate":
        assert written == _amounts(bad)


def test_a_cent_is_not_lost_while_adding_many_rows():
    """Added one after the other, 0.1 a hundred thousand times next to 3 trillion is off by dollars."""
    amounts = [3e12] + [0.1] * 100_000
    part = pd.DataFrame([[i, 1, BAD, "sale", "all", a] for i, a in enumerate(amounts)], columns=COLUMNS)
    totals = lambda amount: pd.DataFrame([{"txn_date": BAD, "channel": "*", "n": len(part), "amount": amount}])
    assert matches_to_the_cent(part, totals(3_000_000_010_000.0), BAD)
    assert not matches_to_the_cent(part, totals(3_000_000_010_000.01), BAD)


# 3 trillion, 35 sales of a cent and two refunds. Added one after the other, the sales and the day drift by most of a cent.
LONG_DAY = [("sale", 3e12), *[("sale", 0.01)] * 35, ("refund", -120e9), ("refund", -80e9)]


@pytest.mark.parametrize("whole_day", [False, True])
def test_totals_of_many_rows_prove_a_turned_sign(tmp_path, whole_day):
    _, record, written = _case(tmp_path, LONG_DAY, _turn(LONG_DAY, "refund"), whole_day=whole_day)
    assert (record["decision"], record["applied"]) == ("auto-fixed", "flip_sign(channel=refund)")
    assert [float(a) for a in written] == [a for _, a in LONG_DAY]


@pytest.mark.parametrize("whole_day", [False, True])
def test_totals_of_many_rows_do_not_hide_a_missing_cent(tmp_path, whole_day):
    bad = [("sale", 3e12 - 0.01), *_turn(LONG_DAY, "refund")[1:]]
    _, record, written = _case(tmp_path, LONG_DAY, bad, whole_day=whole_day)
    assert record["decision"] == "escalate"
    assert [float(a) for a in written] == [a for _, a in bad]


def _in_eu(table):
    return table.assign(channel="EU/" + table["channel"])


def test_channel_names_with_a_slash_are_compared_with_their_totals(tmp_path):
    """Refunds are really positive today and one sale is 100.00 too high. Turning the refunds would make the day
    add up to 950.00, but not the two channels."""
    real = _turn(SALES + REFUNDS, "refund")
    source = _in_eu(_table(SALES + REFUNDS, bad=[("sale", 300.0), *real[1:]]))
    code, record, written = _run(tmp_path, source, _in_eu(_table(SALES + REFUNDS, bad=real)))
    assert (code, record["decision"]) == (2, "escalate")
    assert written == _amounts(real)


def test_turned_refunds_in_a_channel_with_a_slash_are_corrected(tmp_path):
    day = SALES + REFUNDS
    source, loaded = _in_eu(_table(day)), _in_eu(_table(day, bad=_turn(day, "refund")))
    code, record, written = _run(tmp_path, source, loaded)
    assert (code, record["applied"]) == (0, "flip_sign(channel=EU/refund)")
    assert written == _amounts(day)


def test_a_real_reversal_is_not_turned_back_by_a_stale_total(tmp_path):
    """Refunds of 10.00 really came back, and the published total is 12.00 too low. Turning them again would bring
    the day closer to the total (8.00 instead of 12.00 off, both inside the threshold) and make it wrong."""
    day = SALES + [("refund", -10.0)]
    real = _turn(day, "refund")
    code, record, written = _run(tmp_path, _table(day, bad=real), _table(day, bad=real), whole_day=True,
                                 totals=_shift(-12.0))
    fits = {c["fix"]: c["residual"] for c in record["candidates"]}
    assert fits["flip_sign(channel=refund)"] < fits["none()"] < DEFAULT_LAMBDA
    assert (code, record["decision"]) == (2, "escalate")
    assert written == _amounts(real)


def test_a_real_reversal_that_matches_its_totals_is_left_alone(tmp_path):
    day = SALES + REFUNDS
    real = _table(day, bad=_turn(day, "refund"))
    code, record, written = _run(tmp_path, real, real)
    assert (code, record["detectors"], record["decision"]) == (0, ["sign_shift"], "no action needed")
    assert written == _amounts(_turn(day, "refund"))


# --- Nothing turned: the group is never named --------------------------------------------------------------------

@pytest.mark.parametrize("day, bad", [
    (SALES + REFUNDS, [*SALES, ("sale", 900.0), *REFUNDS]),                     # a real rise in sales
    (SALES + REFUNDS, SALES),                                                  # a day without refunds
    (SALES + _turn(REFUNDS, "refund"), SALES + [("refund", 80.0)]),            # refunds kept positive, with a type
    (SALES + REFUNDS, SALES + [("refund", None), ("refund", None)]),           # every refund empty
    (SALES + REFUNDS, SALES + [("refund", 0.0), ("refund", 0.0)]),             # every refund zero
    (SALES + REFUNDS, SALES + [("refund", 30.0), ("refund", -20.0)]),          # some of each sign
    (SALES + [("refund", -5.0)] * 10, SALES + [("refund", 1.0)] * 9 + [("refund", -9.0)]),  # nets to zero
])
def test_groups_that_did_not_turn_are_not_named(tmp_path, day, bad):
    loaded = _table(day, bad=bad)
    _, record, written = _run(tmp_path, loaded, loaded)
    assert len(written) == len(bad)
    assert record is None or "sign_shift" not in record["detectors"]


def _signs(per_day):
    """What the detector says about a group with these signs, one row a day, next to ordinary sales."""
    rows = [[i * 10 + j, 1, DAYS[i], g, "all", a] for i, s in enumerate(per_day)
            for j, (g, a) in enumerate([("sale", 100.0), ("sale", 90.0), ("adjust", 5.0 * s)])]
    found = detect({"transactions": pd.DataFrame(rows, columns=COLUMNS),
                    "customers": pd.DataFrame({"customer_id": [1]})}, DAYS[:len(per_day)])
    return [f.partition for f in found if f.detector == "sign_shift"]


def test_the_history_of_the_group_decides_whether_it_is_named():
    turned = lambda *at: [DAYS[i].isoformat() for i in at]
    assert _signs([-1] * 5 + [1]) == turned(5)
    assert _signs([-1] * 4 + [1]) == []                    # four other days are too few to say what is usual
    assert _signs([-1, 1] * 10) == []                      # changes sign all the time
    assert _signs([-1] * 8 + [1] * 3) == turned(8, 9, 10)  # 8 of the 10 other days are negative
    assert _signs([-1] * 7 + [1] * 3) == []                # 7 of 9 are too few


def test_many_groups_that_turned_in_different_directions_are_not_guessed():
    """With more than three groups only "all of them" is tried. That is one explanation among several here."""
    named = lambda signs: [Finding("sign_shift", "transactions", "2026-10-21", 1.0,
                                   {"column": "channel", "value": f"g{i}", "now": s}) for i, s in enumerate(signs)]
    flips = lambda signs: [f for f in propose(named(signs), False)[0] if f.action != "none"]
    assert len(flips(["positive", "negative", "positive"])) == 7  # every combination of three
    assert [len(f.p("steps")) for f in flips(["positive"] * 4)] == [4]
    assert flips(["positive"] * 3 + ["negative"]) == []


# --- The proof, the clone, the playbook and the report -----------------------------------------------------------

@pytest.mark.parametrize("measure, value", [
    ("n", 3), ("amount", 70.01), ("min_amount", -29.99), ("max_amount", 60.01), ("distinct_customer_id", 1),
    ("hash_total", 1.0), ("sale", 99.99), ("sale_n", 1),
])
def test_every_total_the_source_publishes_must_match(measure, value):
    part = pd.DataFrame([[1, 1, BAD, "sale", "all", 60.0], [2, 2, BAD, "refund", "all", -30.0],
                         [3, 2, BAD, "sale", "all", 40.0], [4, 2, BAD, "refund", "all", 0.0]], columns=COLUMNS)
    whole = {"txn_date": BAD, "channel": "*", "n": 4, "amount": 70.0, "min_amount": -30.0, "max_amount": 60.0,
             "distinct_customer_id": 2, "hash_total": hash_total(part)}
    sale = {"txn_date": BAD, "channel": "sale", "n": 2, "amount": 100.0}
    assert matches_to_the_cent(part, pd.DataFrame([whole, sale]), BAD)
    assert not matches_to_the_cent(part, pd.DataFrame([whole, sale]), DAYS[0])  # no totals for the day
    if measure.startswith("sale"):
        sale["n" if measure == "sale_n" else "amount"] = value
    else:
        whole[measure] = value
    assert not matches_to_the_cent(part, pd.DataFrame([whole, sale]), BAD)


@pytest.mark.parametrize("rows, names, proven", [
    ([("web", "sale", 60.0), ("web", "refund", -30.0)], {"web/sale": (1, 60.0), "web/refund": (1, -30.0)}, True),
    ([("web", "sale", 60.0), ("web", "refund", -30.0)], {"web/refund": (1, 30.0)}, False),    # channel and category
    ([("web/refund", "all", -30.0)], {"web/refund": (1, -30.0)}, True),                       # one channel's name
    ([("web/refund", "all", -30.0)], {"web/refund": (2, -30.0)}, False),
    ([("web", "refund", -30.0), ("web/refund", "all", -5.0)], {"web/refund": (1, -5.0)}, False),  # could be either
    ([("web", "sale", 60.0)], {"web/refund": (1, 0.0)}, False),                               # nothing it could mean
    ([("web", "sale", 60.0)], {"web/refund": (0, 0.0)}, True),                                # nothing, as published
])
def test_a_total_with_a_slash_in_its_name_is_never_skipped(rows, names, proven):
    part = pd.DataFrame([[i, i, BAD, *r] for i, r in enumerate(rows)], columns=COLUMNS)
    whole = {"txn_date": BAD, "channel": "*", "n": len(part), "amount": part["amount"].sum()}
    totals = [{"txn_date": BAD, "channel": c, "n": n, "amount": a} for c, (n, a) in names.items()]
    assert matches_to_the_cent(part, pd.DataFrame([whole, *totals]), BAD) is proven


def test_the_correction_can_be_replayed_on_a_snowflake_clone():
    """The only fix the project writes as SQL. DuckDB runs the statements; quoted keys and new minus signs are in them."""
    day = SALES + REFUNDS
    source, loaded = _table(day), _table(day, bad=_turn(day, "refund"))
    for t in (source, loaded):
        t["txn_id"] = "o'" + t["txn_id"].astype(str)
    by_day = source.groupby("txn_date").agg(n=("amount", "size"), amount=("amount", "sum")).reset_index()
    refs = pd.DataFrame({"customer_id": range(1, 20)})
    fixed = patrol(loaded, refs, by_day.assign(channel="*"), Mapping()).fixed_table
    on_bad = lambda t: t[t["txn_date"] == BAD]
    plan = snowflake_apply.plan_partition(on_bad(loaded), on_bad(fixed), Mapping(), BAD)
    assert plan.set_amounts == [("o'2005", -30.0), ("o'2006", -20.0)]
    before, inside = snowflake_apply.statements(plan, "PAYMENTS", Mapping(), "KEEP")
    assert before == [] and len(inside) == 1
    con = duckdb.connect()
    con.register("loaded", loaded)
    con.execute("create table PAYMENTS as select * replace (txn_date::date as txn_date) from loaded")
    con.execute(inside[0])
    after = con.execute("select * from PAYMENTS order by txn_date, customer_id").df()
    assert after["amount"].tolist() == source["amount"].tolist()


def test_a_playbook_can_hold_every_turned_sign(tmp_path):
    playbook = tmp_path / "playbook.json"
    playbook.write_text(json.dumps({"restrictions": [{"never_autofix": "always", "when": "sign_shift"}]}))
    day = SALES + REFUNDS
    code, record, written = _case(tmp_path, day, _turn(day, "refund"), args=["--playbook", str(playbook)])
    assert (code, record["decision"], record["restricted_by"]["restriction"]) == (2, "escalate", 1)
    assert written == _amounts(_turn(day, "refund"))


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_the_report_names_the_turned_group():
    page = render([], "t", "2026-10-21")
    script = page.split("<script>")[-1].split("</script>")[0]
    names = script[script.index("const FIX"):script.index("const esc")]
    code = names + "console.log(fixName('flip_sign(channel=refund) then flip_sign(category=fee)')+'|'+ALERT.sign_shift)"
    said = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout.strip()
    assert said == ("Turn the sign of refund amounts, then turn the sign of fee amounts|"
                    "Amounts with the opposite sign")


# --- The benchmark case ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("stale", [0.0, 1.0])
def test_benchmark_turned_signs_are_fixed_and_real_reversals_are_not(stale):
    case = inject(generate(3, "small"), mix=SIGN_MIX, p_stale=stale)
    records = {r["partition"]: r for r in run(case) if not r["table_level"]}
    by_kind = {k: [records[i.partition] for i in case.issues if i.kind == k] for k in SIGN_MIX if k != "schema_drift"}
    turned, real = by_kind["turned_sign"], by_kind["refund_reversals"]
    assert len(turned) == len(real) == 2
    for r in turned + real:
        assert "sign_shift" in r["detectors"]
    for r in turned:
        applied = decide(r, "verified", DEFAULT_LAMBDA)
        if stale:  # the published totals miss a few rows, so nothing is proven
            assert applied is None
        else:
            assert applied["action"] == "flip_sign" and applied["correct"]
    for r in real:
        applied = decide(r, "verified", DEFAULT_LAMBDA)
        assert applied is None or (applied["action"] == "none" and applied["correct"])
