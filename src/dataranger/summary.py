"""Short patrol summaries for CI job summaries, pull request comments, chat and JUnit reports."""
from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET

# Characters XML 1.0 cannot hold. A table name or a detector label carrying one would
# otherwise produce a report that no CI reader can parse.
_INVALID_XML = re.compile(r"[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd]")


def _xml_text(value) -> str:
    return _INVALID_XML.sub("", "" if value is None else str(value))


def empty_amounts(r: dict) -> str | None:
    """"4 of 16 rows have no amount", for an incident that misses its control totals and has such rows; else None.

    The dashboard says the same in its own script (`emptyAmounts` in report.py)."""
    ctx = r.get("context") or {}
    n = next((a["rows_without_amount"] for a in ctx.get("alerts") or [] if a.get("rows_without_amount")), 0)
    rows = ctx.get("rows")
    return f"{n:,} of {rows:,} row{'s' if rows != 1 else ''} {'have' if n != 1 else 'has'} no amount" if n else None


def left_alone_lines(res) -> list[str]:
    """How far the days that were left alone still are from the source, in words; nothing when they all match.

    Days that are short and days that are over never cancel out: each direction has its own line. An amount that is
    not known is said to be unknown, not counted as nothing."""
    gaps = getattr(res, "left_alone_gaps", [])
    lines = []
    for sign, where in ((-1, "short of"), (1, "over")):
        off = [(max(sign * g["rows"], 0), max(sign * (g["amount"] or 0.0), 0.0)) for g in gaps]
        off = [(rows, amount) for rows, amount in off if rows or amount]
        if not off:
            continue
        rows, amount = sum(o[0] for o in off), math.fsum(o[1] for o in off)
        what = ([f"{rows:,} row{'s' if rows != 1 else ''}"] if rows else []) + ([f"{amount:,.2f}"] if amount else [])
        lines.append(f"{len(off)} day{'s' if len(off) != 1 else ''} left alone {'are' if len(off) != 1 else 'is'} "
                     f"{' and '.join(what)} {where} the source.")
    unknown = sum(g["amount"] is None for g in gaps)
    if unknown:
        lines.append(f"The difference in amount is unknown for {unknown} day{'s' if unknown != 1 else ''} left alone: "
                     "the control total is blank, or the table may hold more than one currency.")
    return lines


def junit(res, table: str) -> str:
    """A JUnit XML report of a patrol, with one test case per incident.

    An incident that needs a person is a failure. One that was fixed or checked and
    left alone passes, and one still waiting on late data is skipped. A clean patrol
    gets a single passing case, so the report is valid and green. ElementTree escapes
    every name and message, so text from the data cannot break or inject into the XML.
    """
    failures = sum(r["decision"] == "escalate" for r in res.incidents)
    skipped = sum(r["decision"] == "still open" for r in res.incidents)
    tests = max(len(res.incidents), 1)
    suites = ET.Element("testsuites", {"tests": str(tests), "failures": str(failures),
                                       "errors": "0", "skipped": str(skipped)})
    suite = ET.SubElement(suites, "testsuite", {"name": _xml_text(table), "tests": str(tests),
                                                "failures": str(failures), "errors": "0",
                                                "skipped": str(skipped)})
    if not res.incidents:
        ET.SubElement(suite, "testcase", {"classname": "dataranger.patrol", "name": "no incidents"})
    for r in res.incidents:
        partition = "whole table" if r.get("table_level") else r.get("partition")
        if r.get("table_level"):
            problems = "a column was renamed or changed type upstream"
        else:
            problems = ", ".join(r.get("detectors") or []) or "unknown"
        case = ET.SubElement(suite, "testcase", {
            "classname": "dataranger.patrol",
            "name": _xml_text(f"{partition}: {problems}"),
        })
        chosen = r.get("chosen") or {}
        details = [f"partition: {partition}", f"problems: {problems}", f"decision: {r['decision']}"]
        cause = empty_amounts(r)
        if cause:
            details.insert(2, cause)
        if chosen.get("fix"):
            details.append(f"best supported fix: {chosen['fix']}")
        if r.get("held_for"):
            details.append(str(r["held_for"]))
        if r.get("restricted_by"):
            details.append(f"held for a person by the playbook: {r['restricted_by']['rule']}")
        if r["decision"] == "escalate":
            failure = ET.SubElement(case, "failure", {
                "message": _xml_text(f"needs a person: {problems}" + (f" ({cause})" if cause else "")),
                "type": "escalate",
            })
            failure.text = _xml_text("\n".join(details))
        elif r["decision"] == "still open":
            skipped_case = ET.SubElement(case, "skipped", {"message": "still waiting on late data"})
            skipped_case.text = _xml_text("\n".join(details))
    ET.indent(suites, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(suites, encoding="unicode") + "\n"


def markdown(res, table: str, report: str | None = None, limit: int = 20) -> str:
    counts = {d: sum(r["decision"] == d for r in res.incidents)
              for d in ("auto-fixed", "no action needed", "escalate", "still open")}
    still_open = f", {counts['still open']} still waiting on late data" if counts["still open"] else ""
    lines = [
        f"## DataRanger patrol: `{table}`",
        "",
        f"**{len(res.incidents)} incidents** across {len(res.days)} days and {res.rows:,} rows: "
        f"{counts['auto-fixed']} fix proven safe, {counts['no action needed']} checked and left alone, "
        f"**{counts['escalate']} need a person**{still_open}.",
    ]
    left_alone = left_alone_lines(res)
    if left_alone:
        lines += ["", " ".join(left_alone)]
    escalated = [r for r in res.incidents if r["decision"] == "escalate"]
    if escalated:
        with_runbooks = any("runbooks" in r for r in escalated)  # the patrol ran with --runbooks
        head = "| Partition | Problems | Best-supported fix |" + (" Runbook |" if with_runbooks else "")
        lines += ["", "### Needs a person", "", head, "|---|---|---|" + ("---|" if with_runbooks else "")]

        def runbook(r):
            if not with_runbooks:
                return ""
            from .runbooks import label
            return f" {label(r['runbooks'][0]).replace('|', '/')} |" if r.get("runbooks") else " |"

        for r in escalated[:limit]:
            if r.get("table_level"):  # schema changes always go to a person
                lines.append("| whole table | a column was renamed or changed type upstream | none: a person applies the fix |"
                             + runbook(r))
                continue
            chosen = r.get("chosen") or {}
            problems = ", ".join(r.get("detectors") or []) or "unknown"
            cause = empty_amounts(r)
            if cause:
                problems = problems.replace("reconcile_gap", f"reconcile_gap ({cause})")
            lines.append(f"| {r.get('partition')} | {problems} | {chosen.get('fix') or 'none proven'} |" + runbook(r))
        if len(escalated) > limit:
            lines.append(f"| ... | {len(escalated) - limit} more in the report | |" + (" |" if with_runbooks else ""))
    else:
        lines += ["", "Nothing needs a person."]
    held = [r for r in res.incidents if r.get("restricted_by")]
    if held:
        lines += ["", f"{len(held)} proven fix{'es were' if len(held) != 1 else ' was'} held for a person by the playbook: "
                  + "; ".join(f"{r['partition']} ({r['restricted_by']['rule']})" for r in held[:limit]) + "."]
    lines += ["", "No data was modified. Proposed fixes are in `fixed_version.csv` for review."]
    if report:
        lines.append(f"Full report: `{report}`")
    return "\n".join(lines) + "\n"
