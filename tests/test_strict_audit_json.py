"""audit.jsonl is strict JSON: a residual that could not be checked is null, never Infinity or NaN."""
import json

import pandas as pd

from dataranger.cli import main
from dataranger.patrol import Mapping, patrol, write_outputs


def _refuse_constant(name):
    raise ValueError(f"not strict JSON: {name}")


def _patrol_outputs(tmp_path):
    facts = pd.DataFrame({"txn_id": ["t1", "t2", "t2"], "customer_id": ["c1", "c2", "c2"],
                          "amount": [10.0, 5.0, 5.0], "txn_date": "2026-12-01", "channel": "web"})
    manifest = pd.DataFrame({"txn_date": ["2026-12-01"] * 2, "channel": ["*", "web"], "n": [2, 2], "amount": [15.0, 15.0]})
    res = patrol(facts, pd.DataFrame({"customer_id": ["c1", "c2"]}), manifest, Mapping(category=None))
    write_outputs(res, tmp_path)
    return tmp_path / "audit.jsonl"


def test_audit_log_parses_as_strict_json(tmp_path):
    audit = _patrol_outputs(tmp_path)
    text = audit.read_text()
    assert "Infinity" not in text and "NaN" not in text
    for line in text.splitlines():
        json.loads(line, parse_constant=_refuse_constant)


def test_unchecked_candidate_residual_is_null(tmp_path):
    rec = json.loads(_patrol_outputs(tmp_path).read_text().splitlines()[0])
    assert any(c["residual"] is None for c in rec["candidates"])


def test_calibrate_reads_a_null_residual_as_unchecked(tmp_path, capsys):
    audit = tmp_path / "audit.jsonl"
    records = [{"partition": f"p{i}", "table_level": False,
                "chosen": {"residual": None, "residual_partition": None, "changed": 1, "action": "repair", "tier": "auto"}}
               for i in range(5)]
    audit.write_text("".join(json.dumps(r) + "\n" for r in records))
    labels = tmp_path / "labels.csv"
    pd.DataFrame({"partition": [f"p{i}" for i in range(5)], "verdict": "right"}).to_csv(labels, index=False)
    assert main(["calibrate", "--audit", str(audit), "--labels", str(labels)]) == 0
    assert "not enough to certify" in capsys.readouterr().out
