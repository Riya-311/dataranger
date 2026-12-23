"""Validate the Kestra example flow structure and patrol CLI behavior."""

from __future__ import annotations

from datetime import date
import re
import subprocess
import sys
from pathlib import Path

import duckdb
import yaml

ROOT = Path(__file__).resolve().parents[1]
FLOW_PATH = ROOT / "examples" / "kestra" / "flow.yaml"


def _load_flow() -> dict:
    return yaml.safe_load(FLOW_PATH.read_text(encoding="utf-8"))

def _find_task(tasks: list, task_id: str):
    """Find a task by id, looking inside tasks nested in a WorkingDirectory."""
    for task in tasks:
        if task.get("id") == task_id:
            return task
        found = _find_task(task.get("tasks", []), task_id)
        if found:
            return found
    return None

def _extract_patrol_command(flow: dict) -> list[str]:
    patrol_task = _find_task(flow.get("tasks", []), "patrol")
    assert patrol_task is not None, "Expected a 'patrol' task in flow.yaml"

    script = "\n".join(patrol_task.get("commands", []))
    normalized = re.sub(r"\\[ \t]*\r?\n[ \t]*", " ", script)
    match = re.search(r"(?m)^[ \t]*(dataranger\s+patrol\b[^\r\n]*)", normalized)
    assert match is not None, "Expected a 'dataranger patrol' command in patrol task"

    cmd_str = re.sub(r"\{\{.*?\}\}", "2026-12-01", match.group(1))
    tokens = cmd_str.split()
    assert tokens[:2] == ["dataranger", "patrol"]
    return tokens[2:]


def _write_clean_db(db_path: Path) -> None:
    today = date.today().isoformat()
    with duckdb.connect(str(db_path)) as con:
        con.execute(
            f"""
            create table transactions as
            select 1 as txn_id, 10 as customer_id, DATE '{today}' as txn_date,
                   'card' as channel, 'retail' as category, 10.0 as amount
            union all
            select 2, 11, DATE '{today}', 'p2p', 'retail', 20.0;
            create table customers as
            select 10 as customer_id union all select 11;
            create table control_totals as
            select DATE '{today}' as txn_date, 'card' as channel, 1 as n, 10.0 as amount
            union all select DATE '{today}', 'p2p', 1, 20.0
            union all select DATE '{today}', '*', 2, 30.0;
            """
        )


def test_kestra_flow_structure():
    flow = _load_flow()
    assert flow.get("id") == "dataranger-patrol"
    assert flow.get("namespace")

    triggers = flow.get("triggers", [])
    schedules = [t for t in triggers if t.get("type", "").endswith("Schedule")]
    assert schedules, "Expected a Schedule trigger"
    assert schedules[0].get("cron") == "17 6 * * *"

    args = _extract_patrol_command(flow)
    assert "--fail-on-escalate" in args
    assert "--json" in args


def test_kestra_flow_command_clean_and_demo(tmp_path):
    flow = _load_flow()
    base_args = _extract_patrol_command(flow)

    def _replace_arg(args: list[str], flag: str, value: str) -> list[str]:
        out = list(args)
        if flag in out:
            idx = out.index(flag)
            out[idx + 1] = value
        else:
            out.extend([flag, value])
        return out

    # 1. Clean DB -> exit 0
    clean_db = tmp_path / "clean.duckdb"
    _write_clean_db(clean_db)
    clean_out = tmp_path / "clean-report"
    clean_args = _replace_arg(base_args, "--db", str(clean_db))
    clean_args = _replace_arg(clean_args, "--out", str(clean_out))

    clean_proc = subprocess.run(
        [sys.executable, "-m", "dataranger.cli", "patrol", *clean_args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert clean_proc.returncode == 0, clean_proc.stderr

    # 2. Demo DB -> exit 2 (escalation) + reports written
    demo_db = tmp_path / "demo.duckdb"
    subprocess.run(
        [sys.executable, str(ROOT / "examples" / "scheduled" / "make_demo_db.py"), str(demo_db)],
        check=True,
    )
    demo_out = tmp_path / "demo-report"
    demo_args = _replace_arg(base_args, "--db", str(demo_db))
    demo_args = _replace_arg(demo_args, "--out", str(demo_out))

    demo_proc = subprocess.run(
        [sys.executable, "-m", "dataranger.cli", "patrol", *demo_args],
        capture_output=True,
        text=True,
        check=False,
    )
    assert demo_proc.returncode == 2, demo_proc.stderr
    assert (demo_out / "dashboard.html").is_file()
    assert (demo_out / "audit.jsonl").is_file()