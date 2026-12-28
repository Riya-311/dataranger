"""Rows with an empty amount: the report names them, and they are not taken for copies of each other."""
from __future__ import annotations

import csv
import io
import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from dataranger.cli import main
from dataranger.patrol import Mapping, patrol, write_outputs
from dataranger.report import render
from dataranger.restrictions import parse
from dataranger.summary import empty_amounts, junit, markdown

DAYS = [date(2026, 10, 1) + timedelta(days=i) for i in range(30)]
BAD, TODAY = DAYS[20], date(2026, 11, 20)
COLUMNS = ["order_id", "customer_id", "order_date", "channel", "amount"]
WEB = [20.50, 21.50, 20.75, 21.25, 22.50, 23.50, 22.25, 23.75]  # 176.00, the first four 84.00
STORE = [11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0]        # 116.00
MAPPING = Mapping(key="order_id", date="order_date", category=None)


def _day(d, web=WEB, store=STORE):
    """One day of orders. Two customers take turns, so the first four web orders are c0, c1, c0, c1."""
    return [[f"{d}-{channel}-{i}", f"c{i % 2}", d, channel, a]
            for channel, amounts in (("web", web), ("store", store)) for i, a in enumerate(amounts)]


def _frame(rows):
    return pd.DataFrame(rows, columns=COLUMNS)


def _facts(bad, usual=None):
    return _frame([r for d in DAYS for r in (bad if d == BAD else usual(d) if usual else _day(d))])


def _totals(bad_source=None, usual=None):
    """What the source publishes. SQL adds up no amounts to a blank, as min_count does here."""
    t = _facts(_day(BAD) if bad_source is None else bad_source, usual)
    parts = [t.assign(channel="*"), t]
    return pd.concat([p.groupby(["order_date", "channel"], as_index=False).agg(
        n=("order_id", "size"), amount=("amount", lambda a: a.sum(min_count=1))) for p in parts])


def _patrol(bad, bad_source=None, facts=None, totals=None, **options):
    options = {"today": TODAY, **options}
    refs = pd.DataFrame({"customer_id": [f"c{i}" for i in range(100)]})
    return patrol(_facts(bad) if facts is None else facts, refs, _totals(bad_source) if totals is None else totals,
                  MAPPING, **options)


def _alerts(record):
    return {a["detector"]: {k: v for k, v in a.items() if k != "detector"} for a in record["context"]["alerts"]}


def _blank(rows, *positions, value=np.nan):
    return [[*r[:4], value] if i in positions else r for i, r in enumerate(rows)]


# The run from the issue, through the command line.

def _cli(tmp_path, amounts, *args):
    """Patrol a CSV whose bad day has these texts as its first web amounts."""
    paths = {n: str(tmp_path / f"{n}.csv") for n in ("source", "facts", "refs", "totals")}
    source = _facts(_day(BAD))
    source.to_csv(paths["source"], index=False)
    loaded = source.astype({"amount": object})
    first = loaded.index[loaded["order_date"] == BAD][:len(amounts)]
    loaded.loc[first, "amount"] = amounts
    loaded.to_csv(paths["facts"], index=False)
    pd.DataFrame({"customer_id": ["c0", "c1"]}).to_csv(paths["refs"], index=False)
    columns = ["--date", "order_date", "--key", "order_id"]
    assert main(["totals", "--facts-file", paths["source"], "--out", paths["totals"], *columns]) == 0
    return main(["patrol", "--facts-file", paths["facts"], "--ref-file", paths["refs"], "--manifest-file",
                 paths["totals"], "--out", str(tmp_path / "out"), "--summary-md", str(tmp_path / "s.md"),
                 "--junit-out", str(tmp_path / "j.xml"), "--fail-on-escalate", *columns, *args])


@pytest.mark.parametrize("text", ["", "NaN"])
def test_every_report_names_the_empty_amounts(tmp_path, text):
    assert _cli(tmp_path, [text] * 4) == 2  # still for a person

    (line,) = (tmp_path / "out" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    record = json.loads(line)
    assert (record["partition"], record["decision"]) == ("2026-10-21", "escalate")
    assert record["context"]["alerts"] == [{"detector": "reconcile_gap", "rows_without_amount": 4}]
    assert record["context"]["duplicate_business_rows"] == 0
    assert "only_look_alikes" not in record
    web = record["context"]["channels"]["web"]
    assert (web["amount"], web["source_amount"]) == (92.0, 176.0)

    with open(tmp_path / "out" / "incidents.csv", encoding="utf-8", newline="") as f:
        header, row = csv.reader(f)
    assert header == ["partition", "problems", "decision", "action", "tier", "residual", "details"]
    assert row[:3] == ["2026-10-21", "reconcile_gap", "escalate"]
    assert row[-1] == "4 of 16 rows have no amount"

    assert ("| 2026-10-21 | reconcile_gap (4 of 16 rows have no amount) | none() |"
            in (tmp_path / "s.md").read_text(encoding="utf-8").splitlines())

    case = ET.parse(tmp_path / "j.xml").getroot().find("./testsuite/testcase")
    assert case.get("name") == "2026-10-21: reconcile_gap"  # CI follows a test by its name
    failure = case.find("failure")
    assert failure.get("message") == "needs a person: reconcile_gap (4 of 16 rows have no amount)"
    assert failure.text.splitlines()[:4] == ["partition: 2026-10-21", "problems: reconcile_gap",
                                            "4 of 16 rows have no amount", "decision: escalate"]


@pytest.mark.parametrize("text", [" ", "NULL", "n/a"])
def test_a_column_with_text_in_it_is_still_refused(tmp_path, text):
    with pytest.raises(SystemExit, match="holds text, not numbers"):
        _cli(tmp_path, [text] * 4)


def test_a_table_without_empty_amounts_gets_the_reports_it_always_had(tmp_path):
    assert _cli(tmp_path, ["0"] * 4) == 2  # a zero is an amount, so equal zeros can still be copies

    record = json.loads((tmp_path / "out" / "audit.jsonl").read_text(encoding="utf-8"))
    assert record["context"]["alerts"] == [{"detector": "duplicate_rows", "extra_rows": 2}, {"detector": "reconcile_gap"}]
    assert record["context"]["duplicate_business_rows"] == 2
    header = (tmp_path / "out" / "incidents.csv").read_text(encoding="utf-8").splitlines()[0]
    assert header == "partition,problems,decision,action,tier,residual"
    assert "| 2026-10-21 | duplicate_rows, reconcile_gap | none() |" in (tmp_path / "s.md").read_text(encoding="utf-8")
    assert "no amount" not in (tmp_path / "j.xml").read_text(encoding="utf-8")


# Counting.

@pytest.mark.parametrize("positions, count", [([0], 1), ([0, 8, 10], 3), (range(8), 8), (range(16), 16)])
def test_the_count_covers_the_whole_day(positions, count):
    """Web is 0 to 7 and store 8 to 15, so this is one row, both channels, one whole channel and every row."""
    records = _patrol(_blank(_day(BAD), *positions)).incidents
    (record,) = [r for r in records if r["partition"] == "2026-10-21"]
    assert record["decision"] == "escalate"
    assert _alerts(record)["reconcile_gap"] == {"rows_without_amount": count}
    assert "duplicate_rows" not in record["detectors"]


def test_a_nullable_number_column_is_counted_the_same():
    facts = _facts(_blank(_day(BAD), 0, 1, 2, 3)).astype({"amount": "Float64"})
    (record,) = _patrol(None, facts=facts).incidents
    assert _alerts(record) == {"reconcile_gap": {"rows_without_amount": 4}}


# The words.

def _incident(empty, rows, **more):
    return {"partition": "2026-10-21", "decision": "escalate", "detectors": ["reconcile_gap"], "table_level": False,
            "candidates": [], "chosen": None, "context": {"rows": rows, "channels": {}, "alerts": [
                {"detector": "reconcile_gap", **({"rows_without_amount": empty} if empty else {})}]}, **more}


WORDS = [(4, 16, "4 of 16 rows have no amount"), (1, 16, "1 of 16 rows has no amount"),
         (1, 1, "1 of 1 row has no amount"), (16, 16, "16 of 16 rows have no amount"),
         (1234, 56789, "1,234 of 56,789 rows have no amount")]


@pytest.mark.parametrize("empty, rows, words", [*WORDS, (0, 16, None)])
def test_the_words(empty, rows, words):
    assert empty_amounts(_incident(empty, rows)) == words


def test_an_incident_without_context_has_no_words():
    assert empty_amounts({"partition": None, "decision": "escalate", "table_level": True}) is None


def test_the_words_stand_next_to_reconcile_gap_and_after_the_runbook(tmp_path):
    named = _incident(1, 16, detectors=["orphan_keys", "reconcile_gap", "scale_shift"], runbooks=[])
    plain = _incident(0, 16, partition="2026-10-22")
    res = SimpleNamespace(incidents=[named, plain], days=["2026-10-21", "2026-10-22"], rows=32, lam=0.0135, fixed_table=None)

    assert "| orphan_keys, reconcile_gap (1 of 16 rows has no amount), scale_shift |" in markdown(res, "orders")
    assert junit(res, "orders").count("1 of 16 rows has no amount") == 2  # the message and the text of one case
    write_outputs(res, tmp_path)
    with open(tmp_path / "incidents.csv", encoding="utf-8", newline="") as f:
        header, first, second = csv.reader(f)
    assert header[-2:] == ["runbook", "details"]
    assert (first[-1], second[-1]) == ("1 of 16 rows has no amount", "")


@pytest.mark.skipif(shutil.which("node") is None, reason="node not available")
def test_the_dashboard_uses_the_same_words():
    incidents = [_incident(empty, rows) for empty, rows, _ in WORDS] + [_incident(0, 16)]
    html = render(incidents, title="Patrol", run_date="2026-11-20")
    data, script = html.split('<script type="application/json" id="data">')[1].split("</script><script>")
    harness = """
const el = () => ({value:'', innerHTML:'', dataset:{}, style:{}, setAttribute(){}, getAttribute(){return null},
  addEventListener(){}, querySelectorAll(){return []}, querySelector(){return {}}});
const els = {data: {textContent: %s}};
global.document = {getElementById: id => els[id] = els[id] || el(), querySelectorAll: () => [], documentElement: el()};
global.window = {location: {protocol: 'about:', hash: ''}, addEventListener(){}, localStorage: {}};
let file; global.Blob = class { constructor(parts) { file = parts.join(''); } };
global.URL = {createObjectURL: () => '', revokeObjectURL(){}};
global.document.createElement = () => ({click(){}});
""" % json.dumps(data)
    checks = """
const chips = inc.map(r => { sel = r.i; detail(); return /<span class="chip">([^<]*)<.span>/.exec(els.detail.innerHTML)[1]; });
downloadCsv(inc);
console.log(JSON.stringify({chips, list: els.list.innerHTML, file, found: inc.map(r => matches(r, 'no amount'))}));
"""
    run = subprocess.run(["node", "-e", harness + script.split("</script>")[0] + checks],
                         capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    words = [w for _, _, w in WORDS]
    assert out["chips"] == [f"Does not match source totals: {w}" for w in words] + ["Does not match source totals"]
    assert "Does not match source totals: 4 of 16 rows have no amount</span>" in out["list"]
    assert out["found"] == [True] * 5 + [False]
    header, *rows = csv.reader(io.StringIO(out["file"], newline=""))
    assert header == ["partition", "problems", "decision", "action", "tier", "residual", "details"]
    assert [r[-1] for r in rows] == [*words, ""]


# Copies or not. Rows without an amount that share customer, day and channel look alike.

def test_a_true_copy_beside_empty_amounts_is_found_and_only_that_one_is_counted():
    day = _blank(_day(BAD), 0, 1, 2, 3)
    day.append(["copy", *day[5][1:]])  # 23.50 sent again under a new order_id

    (record,) = _patrol(day).incidents

    assert record["decision"] == "escalate"
    assert _alerts(record) == {"duplicate_rows": {"extra_rows": 1}, "reconcile_gap": {"rows_without_amount": 4}}
    assert record["context"]["duplicate_business_rows"] == 1


def test_rows_sent_again_under_the_same_key_are_found_by_the_key():
    day = _blank(_day(BAD), 0, 1)  # the source has these two without an amount as well

    (record,) = _patrol([*day, day[0], day[1]], bad_source=day).incidents

    assert (record["decision"], record["applied"]) == ("auto-fixed", "dedupe(key=txn_id)")
    assert record["context"]["duplicate_keys"] == 2
    assert _alerts(record)["duplicate_keys"] == {"extra_rows": 2}


def test_rows_sent_again_under_new_keys_are_found_when_the_day_has_too_many_rows():
    day = _blank(_day(BAD), 0, 1)

    res = _patrol([*day, ["new-0", *day[0][1:]], ["new-1", *day[1][1:]]], bad_source=day)

    (record,) = res.incidents
    assert (record["decision"], record["applied"]) == ("auto-fixed", "dedupe_business()")
    assert _alerts(record)["duplicate_rows"] == {"extra_rows": 2}
    assert record["context"]["duplicate_business_rows"] == 2
    assert (res.fixed_table["order_date"] == BAD).sum() == 16


def test_a_copy_in_one_channel_is_not_hidden_by_a_missing_row_in_another():
    day = _blank(_day(BAD), 0)

    (record,) = _patrol([*day[:-1], ["new-0", *day[0][1:]]], bad_source=day).incidents  # 16 rows again: 9 web, 7 store

    assert record["decision"] == "escalate"
    assert _alerts(record)["duplicate_rows"] == {"extra_rows": 1}


@pytest.mark.parametrize("channel,blanks,extra", [
    ("mobile", [0], 1), (None, [0], 1),
    ("mobile", [0, 1, 2, 3], 3)])  # two look-alikes on the web as well, which the source does name
def test_copies_in_a_channel_the_source_does_not_have_are_not_hidden(channel, blanks, extra):
    day = _blank(_day(BAD), *blanks)
    loaded = day[:-2] + [[f"new-{i}", "c0", BAD, channel, np.nan] for i in range(2)]  # 16 rows again, store is 2 short

    (record,) = _patrol(loaded, bad_source=day).incidents

    assert record["decision"] == "escalate"
    assert _alerts(record) == {"duplicate_rows": {"extra_rows": extra},
                               "reconcile_gap": {"rows_without_amount": len(blanks) + 2}}
    assert record["context"]["duplicate_business_rows"] == extra


def test_totals_for_the_whole_day_only_still_tell_look_alikes_from_copies():
    totals = _totals()
    (record,) = _patrol(_blank(_day(BAD), 0, 1, 2, 3), totals=totals[totals["channel"] == "*"]).incidents
    assert _alerts(record) == {"reconcile_gap": {"rows_without_amount": 4}}


def test_a_day_without_control_totals_keeps_the_alert():
    totals = _totals()
    (record,) = _patrol(_blank(_day(BAD), 0, 1, 2, 3), totals=totals[totals["order_date"] != BAD]).incidents
    assert record["decision"] == "escalate"
    assert _alerts(record) == {"duplicate_rows": {"extra_rows": 2}, "reconcile_gap": {"rows_without_amount": 4}}


# No decision changes.

def test_a_day_that_is_empty_at_the_source_too_is_no_incident():
    day = _blank(_day(BAD), 0, 1, 2, 3)
    assert _patrol(day, bad_source=day).incidents == []


def test_another_problem_on_a_matching_day_is_reported_without_the_look_alikes():
    day = _blank(_day(BAD), 0, 1, 2, 3)
    day[9][1] = "nobody"

    (record,) = _patrol(day, bad_source=day).incidents

    assert record["detectors"] == ["orphan_keys"]
    assert empty_amounts(record) is None  # the totals match, so the empty amounts are not what is wrong


def test_a_small_gap_with_look_alikes_still_goes_to_a_person():
    """100 orders, 1,000.00. Two empty amounts of 6.00 leave the day 1.2% short, under the 1.35% that may be left
    alone. Leaving the day as it is and removing a look-alike miss the totals by the same 1.2%, so a person picks."""
    pairs = [5.0, 7.0] + [9.5, 10.5] * 48 + [13.0, 15.0]  # two orders for each of 50 customers

    def usual(d):
        return [[f"{d}-{i}", f"c{i // 2}", d, "web", a] for i, a in enumerate(pairs)]

    (record,) = _patrol(None, facts=_facts(_blank(usual(BAD), 0, 1), usual), totals=_totals(usual(BAD), usual)).incidents

    assert record["decision"] == "escalate"
    assert round(record["chosen"]["residual"], 9) == 0.012
    assert _alerts(record) == {"reconcile_gap": {"rows_without_amount": 2}}


def test_a_short_day_inside_the_lateness_window_still_goes_to_a_person():
    day = _blank(_day(DAYS[-1]), 0, 1, 2, 3)[:-1]
    facts = _frame([r for d in DAYS[:-1] for r in _day(d)] + day)

    (record,) = _patrol(None, facts=facts, today=DAYS[-1] + timedelta(days=1), lateness_days=3).incidents

    assert record["decision"] == "escalate"
    assert _alerts(record) == {"reconcile_gap": {"rows_without_amount": 4}}
    assert empty_amounts(record) == "4 of 15 rows have no amount"


def test_a_playbook_rule_for_duplicate_rows_still_holds_a_repair():
    source = _blank(_day(BAD), 8, 10)  # two look-alikes in store, at the source as well
    loaded = [[*r[:4], r[4] * 100] if r[3] == "web" else r for r in source]
    rule = parse({"restrictions": [{"never_autofix": "always", "when": "duplicate_rows"}]})

    (free,) = _patrol(loaded, bad_source=source).incidents
    (held,) = _patrol(loaded, bad_source=source, restrictions=rule).incidents

    assert (free["decision"], free["applied"]) == ("auto-fixed", "rescale(channel=web, factor=0.01)")
    assert held["decision"] == "escalate" and held["restricted_by"]


def test_a_day_that_lost_every_amount_is_not_dropped_when_its_control_amounts_are_blank():
    """The rows match in number, and blank totals agree with empty amounts. Only the source table tells."""
    totals = _totals()
    totals.loc[totals["order_date"] == BAD, "amount"] = np.nan

    records = _patrol(_blank(_day(BAD), *range(16)), totals=totals, source_facts=_facts(_day(BAD)), retention_days=60).incidents

    (record,) = [r for r in records if r["partition"] == "2026-10-21"]
    assert record["decision"] == "escalate"
    assert "only_look_alikes" not in record
