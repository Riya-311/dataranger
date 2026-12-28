"""Run the patrol loop on your own data.

Inputs: a DuckDB database (or CSV) with a fact table partitioned by date, a reference table, and
the source's control totals (manifest). Column names are mapped to DataRanger's internal ones.
Outputs, all next to each other in an output folder:
  * fixed partitions written as a NEW table version (the input is never modified)
  * audit.jsonl, one line per incident with evidence and decision
  * dashboard.html, the morning report: what broke, what was fixed, what needs a person
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from . import deletions
from ._excel import is_workbook, read_sheet
from ._file_formats import INPUT_FORMATS
from .bench.inject import Case
from .bench.tables import Instance
from .connectors import sql
from .repair import fixes as F
from .repair.agent import run
from .repair.gate import select
from .repair.verify import residual, unusable_totals

# Threshold calibrated on the DQ-Repair benchmark for alpha = 1% (per-channel control totals).
# Recalibrate on your own labeled decisions with `dataranger calibrate` as soon as you have them.
DEFAULT_LAMBDA = 0.0135

INTERNAL = ("txn_id", "customer_id", "txn_date", "channel", "category", "amount")

# Internal name for the optional input-row ID column (`--row-id`). It rides along with the rows
# through the fixes but is never shown to the detectors, so it cannot change a decision.
ROW_ID = "__row_id"


# A text column of the facts with such a name says which currency a row is in: currency, order_currency, ccy_code.
_CURRENCY_NAME = re.compile(r"(currency|ccy)([ _]?code)?\Z", re.IGNORECASE)

_WHOLE_NUMBER_TEXT = re.compile(r"(-?\d+)\.0\Z")


def _segment_label(v):
    """One segment label as text, with a whole number written without a decimal point.

    A numeric segment column with a blank in it is read as a float, so the facts say ``1.0`` where
    the control totals say ``1``: DuckDB reads that column as an integer, since an empty field is
    NULL rather than a float. Read the other way round, a totals file written from a float column
    says ``1.0`` where the facts say ``1``, so the rule has to hold in both directions. A fraction
    keeps its fraction (``1.5`` stays ``1.5``), and a label that is not a whole number in text is
    left alone, so a code such as ``0012`` keeps its leading zeros.
    """
    if pd.isna(v):
        return v
    if isinstance(v, str):
        whole = _WHOLE_NUMBER_TEXT.fullmatch(v)
        return whole.group(1) if whole else v
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _segment_text(values: pd.Series) -> pd.Series:
    """Segment labels as text, on the facts and on the control totals alike.

    The control totals write the segment as text, because the whole-day row is the literal ``'*'``;
    an integer ``channel`` in the facts then matched none of its own totals and the patrol crashed
    sorting a set that held both ``'1'`` and ``1``. A missing segment stays missing, since rows with
    no segment count toward the whole day only.
    """
    return values.map(_segment_label)


@dataclass
class Mapping:
    key: str = "txn_id"
    reference: str = "customer_id"
    date: str = "txn_date"
    segment: str = "channel"
    category: str | None = "category"
    amount: str = "amount"
    ref_key: str = "customer_id"
    row_id: str | None = None

    def _require_columns(self, df: pd.DataFrame, required: list[tuple[str, str]], table_label: str) -> None:
        """Raise SystemExit if any mapped column is missing from *df*."""
        missing = [(name, flag) for name, flag in required if name not in df.columns]
        if not missing:
            return
        names = ", ".join(repr(n) for n, _ in missing)
        flags = ", ".join(f for _, f in missing)
        available = ", ".join(map(str, df.columns.tolist()))
        raise SystemExit(
            f"{table_label} has no column {names} ({flags}); columns are: {available}"
        )

    def validate_facts(self, df: pd.DataFrame) -> None:
        required = [
            (self.key, "--key"),
            (self.reference, "--reference"),
            (self.date, "--date"),
            (self.segment, "--segment"),
            (self.amount, "--amount"),
        ]
        if self.category:
            required.append((self.category, "--category"))
        if self.row_id:
            required.append((self.row_id, "--row-id"))
            mapped = [self.key, self.reference, self.date, self.segment, self.amount, self.category]
            if self.row_id in mapped:
                raise SystemExit(f"--row-id {self.row_id!r} is also a mapped column; give a separate ID column")
        self._require_columns(df, required, "facts table")
        amount = df[self.amount]
        # An object column is not evidence of text: a column of Decimal amounts and an
        # entirely empty column are both object columns, and both are read as numbers
        # today. Refuse the column only when a value that is actually text is in it.
        if pd.api.types.is_object_dtype(amount) or pd.api.types.is_string_dtype(amount):
            text = next((v for v in amount if isinstance(v, str) and v.strip()), None)
            if text is not None:
                raise SystemExit(
                    f"facts table column {self.amount!r} holds text, not numbers"
                    f" (first value {text!r})"
                    ": store amounts as numbers, or convert the column before patrol"
                )

    def validate_refs(self, df: pd.DataFrame) -> None:
        self._require_columns(df, [(self.ref_key, "--ref-key")], "reference table")

    def validate_manifest(self, df: pd.DataFrame) -> None:
        required = [
            (self.date, "--date"),
            (self.segment, "--segment"),
            ("n", "n"),
            ("amount", "--amount / amount"),
        ]
        self._require_columns(df, required, "control totals (manifest)")

    def to_internal(self, df: pd.DataFrame) -> pd.DataFrame:
        self.validate_facts(df)
        m = {self.key: "txn_id", self.reference: "customer_id", self.date: "txn_date",
             self.segment: "channel", self.amount: "amount"}
        if self.category:
            m[self.category] = "category"
        out = df.rename(columns=m)
        if "category" not in out:
            out["category"] = "all"
        out["txn_date"] = pd.to_datetime(out["txn_date"]).dt.date
        out["channel"] = _segment_text(out["channel"])
        return out[list(INTERNAL)]

    def totals_to_internal(self, manifest: pd.DataFrame) -> pd.DataFrame:
        """Control totals with DataRanger's internal names. A `distinct_<column>` measure names one of the
        user's columns (distinct_cust_id for --reference cust_id), so it is renamed along with them; left
        as it was, it would match no column and be skipped without a word."""
        self.validate_manifest(manifest)
        internal = {self.key: "txn_id", self.reference: "customer_id", self.segment: "channel"}
        if self.category:
            internal[self.category] = "category"
        internal = {str(k).lower(): v for k, v in internal.items()}
        names = {self.date: "txn_date", self.segment: "channel"}
        for c in manifest.columns:
            low = str(c).lower()
            if low.startswith("distinct_"):
                names[c] = "distinct_" + internal.get(low[len("distinct_"):], low[len("distinct_"):])
        man = manifest.rename(columns=names).copy()
        man["txn_date"] = pd.to_datetime(man["txn_date"]).dt.date
        man["channel"] = _segment_text(man["channel"])
        for c in ("n", "amount"):  # a column with no value at all is read as text; what is no number counts as blank
            man[c] = pd.to_numeric(man[c], errors="coerce").astype(float)
        return man

    def to_user(self, df: pd.DataFrame) -> pd.DataFrame:
        m = {"txn_id": self.key, "customer_id": self.reference, "txn_date": self.date,
             "channel": self.segment, "amount": self.amount}
        if self.category:
            m["category"] = self.category
        else:
            df = df.drop(columns=["category"])
        if self.row_id and ROW_ID in df.columns:
            m[ROW_ID] = self.row_id
        return df.rename(columns=m)


@dataclass
class PatrolResult:
    incidents: list[dict] = field(default_factory=list)
    fixed_table: pd.DataFrame | None = None
    days: list = field(default_factory=list)
    lam: float = DEFAULT_LAMBDA
    rows: int = 0
    left_alone_gaps: list[dict] = field(default_factory=list)  # see `_left_alone_gaps`


def _days_never_loaded(man: pd.DataFrame, last_loaded: date, today: date) -> list[date]:
    """Days after the last loaded one that the control totals say have rows.

    Only a day that is over counts, by the date of the machine that runs the patrol (as for `--days`): today's
    totals may be ahead of today's load. A day the totals do not mention, or give no rows, is not missing.
    """
    whole_day = man[man["channel"] == "*"]
    has_rows = pd.to_numeric(whole_day["n"], errors="coerce") > 0
    return sorted({d for d in whole_day.loc[has_rows, "txn_date"].dropna() if last_loaded < d < today})


def _several_currencies(facts: pd.DataFrame) -> bool:
    """True when a currency column holds more than one value, a blank included. Known by its name only.

    A nested value (an object or a list in JSON) cannot be told apart, so it counts as several."""
    for name, values in facts.items():
        if not _CURRENCY_NAME.search(str(name)) or pd.api.types.is_numeric_dtype(values):
            continue
        try:
            if values.nunique(dropna=False) > 1:
                return True
        except TypeError:  # unhashable: a dict, a list or an array
            return True
    return False


def _left_alone_gaps(recs: list[dict], t: pd.DataFrame, man: pd.DataFrame, facts: pd.DataFrame) -> list[dict]:
    """What each day that was left alone still differs from its whole-day control total, in rows and amount.

    Loaded minus source, so a negative figure is short of the source. Days that match are not listed. The amount is
    None when it is not known: the control total is blank, or the table may add up several currencies. This only
    reports: it runs after every decision is made and changes none."""
    out = []
    mixed = _several_currencies(facts)
    for r in recs:
        if r["decision"] != "no action needed":
            continue
        d = pd.Timestamp(r["partition"]).date()
        part = t[t["txn_date"] == d]
        tot = man[(man["txn_date"] == d) & (man["channel"] == "*")].iloc[0]
        rows = len(part) - int(tot["n"])  # never blank here: a day with rows and no row count goes to a person
        amount = None
        if pd.notna(tot["amount"]):
            amount = round(math.fsum(part["amount"].dropna()) - float(tot["amount"]), 2) + 0.0  # no -0.0
        if rows or amount:
            out.append({"partition": r["partition"], "rows": rows, "amount": None if mixed else amount})
    return out


def patrol(facts: pd.DataFrame, refs: pd.DataFrame, manifest: pd.DataFrame, mapping: Mapping,
           lam: float = DEFAULT_LAMBDA, source_facts: pd.DataFrame | None = None, retention_days: int = 14,
           lateness_days: int = 0, detect_ties: bool = True, restrictions: list | None = None,
           table: str | None = None, allowed_deletions: set | None = None, today: date | None = None) -> PatrolResult:
    """Detect, propose, verify and gate. `manifest` has columns date, segment ('*' for the total), n, amount.

    `lateness_days` (issue #85): a day that is short of its control totals stays "still open" -- neither
    auto-fixed nor escalated -- for this many days after it occurs, instead of being reported as an
    incident; see `repair.agent.run`. `detect_ties` (issue #91): escalate when two or more candidate
    fixes reconcile equally well but leave different data, instead of silently picking one; see
    `repair.gate.select`. `restrictions` (issue #125): a team's own rules for when a proven fix must still
    go to a person; they can only turn an automatic fix into an escalation. `table` is the table's name, for
    restrictions that name one. `allowed_deletions` (issue #260): the (transaction, row ID) pairs a fix may
    remove; a proven fix that would remove any other input row goes to a person. Needs `mapping.row_id`.
    `today` is the date of the patrol (default: the machine's date); see `_days_never_loaded`."""
    if allowed_deletions is not None and not mapping.row_id:
        raise SystemExit("--allowed-deletions needs --row-id, so each input row can be told apart")
    mapping.validate_facts(facts)
    mapping.validate_refs(refs)
    mapping.validate_manifest(manifest)
    t = mapping.to_internal(facts)
    cust = refs.rename(columns={mapping.ref_key: "customer_id"})[["customer_id"]]
    man = mapping.totals_to_internal(manifest)
    days = sorted(pd.date_range(min(t["txn_date"]), max(t["txn_date"])).date)
    today = today or date.today()
    days += _days_never_loaded(man, days[-1], today)  # the newest days may have totals and no rows at all
    with_totals = set(man.loc[man["channel"] == "*", "txn_date"])
    no_total = [str(d) for d in days if d not in with_totals and (man["txn_date"] == d).any()]
    if no_total:  # every day's check starts from its '*' row; without it the check cannot run at all
        shown = ", ".join(no_total[:5]) + (f" and {len(no_total) - 5} more" if len(no_total) > 5 else "")
        raise SystemExit(
            f"control totals (manifest) have no '*' total row for {shown}. Each date needs one row "
            f"with segment '*' (the whole day) next to its per-segment rows."
        )
    src = mapping.to_internal(source_facts) if source_facts is not None else t.iloc[:0]
    inst = Instance(seed=0, size="user", days=days, customers=cust, source_txn=src)
    case = Case(instance=inst, source={"transactions": src, "customers": cust},
                warehouse={"transactions": t, "customers": cust}, issues=[], manifest=man)
    proposed: dict = {}  # the fixes behind the candidates' names, by (partition, name)
    recs = run(case, retention_days=retention_days if source_facts is not None else -10**6,
              lateness_days=lateness_days, proposed=proposed, last_full_day=today - timedelta(days=1))
    fixed = t.copy()
    if mapping.row_id:  # carried through the fixes, never seen by the detectors or the gate
        fixed[ROW_ID] = facts[mapping.row_id].reindex(t.index).to_numpy()
    for r in recs:
        if r.get("late_open"):
            r["decision"] = "still open"
            r["chosen"] = None
            continue
        r["decision"] = "escalate"
        if r["table_level"]:
            continue
        c = select(r, detect_ties=detect_ties)
        d = pd.Timestamp(r["partition"]).date()
        unusable = unusable_totals(t[t["txn_date"] == d], man, d) or unusable_totals(src[src["txn_date"] == d], man, d)
        if unusable:
            more = f" (and {len(unusable) - 3} more)" if len(unusable) > 3 else ""
            r["held_for"] = f"the control totals cannot prove this day: {'; '.join(unusable[:3])}{more}"
            r["chosen"] = c
            continue
        if c and "volume_drop" in r["detectors"] and c["action"] != "reload":
            # Totals that are short along with the table agree with it and prove nothing: a person decides.
            r["held_for"] = "the day is far below its usual volume and no fix brings the rows back"
            r["chosen"] = c
            continue
        if c and c.get("inexact") and not c.get("ambiguous_tie"):
            r["held_for"] = "a turned sign is corrected only when the result matches every control total to the cent"
        if c and not c.get("ambiguous_tie") and c["tier"] == "auto" and c["residual"] <= lam:
            r["decision"] = "no action needed" if c["action"] == "none" else "auto-fixed"
            r["applied"] = c["fix"]
            if c["action"] != "none":
                part = fixed[fixed["txn_date"] == d]
                sp = src[src["txn_date"] == d] if len(src) else None
                new = F.apply(proposed[r["partition"], c["fix"]], part, sp, cust)
                if residual(new, man, d) > lam + 1e-9:  # what is written must match too, not only what was proven
                    r["decision"] = "escalate"
                    r.pop("applied", None)
                    r["held_for"] = "the repaired day does not match the control totals"
                    r["chosen"] = c
                    continue
                held = _restricted(restrictions, table, d, r, part, new)
                if held is not None:  # the fix is proven, but the team's own rule says a person decides
                    r["decision"] = "escalate"
                    r.pop("applied", None)
                    r["restricted_by"] = {"restriction": held.number, "rule": held.describe()}
                else:
                    if allowed_deletions is not None:
                        scope, unauthorized = deletions.check(part, new, allowed_deletions, ROW_ID)
                        r["deletion_check"] = {"scope": scope, "unauthorized_deletions": unauthorized}
                        if scope != deletions.IN_SCOPE:  # the fix is proven, but it would remove a row nobody allowed
                            r["decision"] = "escalate"
                            r.pop("applied", None)
                            r["chosen"] = c
                            continue
                    if ROW_ID in part.columns:
                        r["row_trace"] = _trace(part, new)
                    fixed = pd.concat([fixed[fixed["txn_date"] != d], new], ignore_index=True)
        r["chosen"] = c
    # A day that matches the source and was flagged only for rows that look alike without an amount is no incident.
    recs = [r for r in recs if not (r.pop("only_look_alikes", False) and r["decision"] == "no action needed")]
    order = ["txn_date", "txn_id"] + ([ROW_ID] if ROW_ID in fixed.columns else [])
    return PatrolResult(recs, mapping.to_user(fixed.sort_values(order, ignore_index=True)),
                        days=[d.isoformat() for d in days], lam=lam, rows=len(t),
                        left_alone_gaps=_left_alone_gaps(recs, t, man, facts))


def _finite_or_none(o):
    """Strict JSON has no Infinity or NaN: a residual that could not be checked is written as null."""
    if isinstance(o, float) and not math.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: _finite_or_none(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_finite_or_none(v) for v in o]
    return o


def _trace(before: pd.DataFrame, after: pd.DataFrame) -> dict:
    """Which input rows a fix kept and which it removed, by input row ID, for each transaction.

    Only transactions that lost at least one row are listed. Rows a fix brought in from the source
    (a reload) have no input row ID, so a reload is reported as `replaced_from_source` instead.
    """
    kept_ids = set(after[ROW_ID].dropna())
    dropped = before[~before[ROW_ID].isin(kept_ids)]
    changes = []
    for txn, rows in dropped.groupby("txn_id", sort=True):
        same = before[before["txn_id"] == txn]
        changes.append({
            "txn_id": _plain(txn),
            "kept": [_plain(v) for v in same[ROW_ID][same[ROW_ID].isin(kept_ids)]],
            "dropped": [_plain(v) for v in rows[ROW_ID]],
        })
    out = {"rows_dropped": int(len(dropped)), "transactions": changes}
    if after[ROW_ID].isna().any():
        out["replaced_from_source"] = True
    return out


def _plain(v):
    """A JSON-friendly Python value for an ID read from a table."""
    return v.item() if hasattr(v, "item") else v


def _restricted(restrictions, table, day, rec, before: pd.DataFrame, after: pd.DataFrame):
    """The first restriction that stops this proven fix from running on its own, or None."""
    if not restrictions:
        return None
    from .restrictions import first_that_applies
    b, a = before.drop_duplicates("txn_id"), after.drop_duplicates("txn_id")
    both = b.merge(a, on="txn_id", suffixes=("_b", "_a"))
    repriced = int((both["amount_b"].round(6) != both["amount_a"].round(6)).sum())
    return first_that_applies(
        restrictions, table=table, day=day, detectors=rec.get("detectors") or [],
        rows_changed=abs(len(before) - len(after)) + repriced,
        amount_changed=float(after["amount"].sum()) - float(before["amount"].sum()))


def write_outputs(res: PatrolResult, out: Path, title: str = "DataRanger patrol report", table: str = "transactions",
                  metadata_report=None) -> None:
    from .report import render
    from .summary import empty_amounts
    out.mkdir(parents=True, exist_ok=True)
    if metadata_report is not None:
        pd.DataFrame(metadata_report.to_rows()).to_csv(out / "metadata.csv", index=False)
    with open(out / "audit.jsonl", "w", encoding="utf-8") as f:
        for r in res.incidents:
            clean = lambda c: {k: v for k, v in c.items() if k != "correct"} if c else c  # drop benchmark-only truth
            rec = {k: v for k, v in r.items() if k not in ("candidates", "kinds", "chosen")}
            rec |= {"chosen": clean(r.get("chosen")), "candidates": [clean(c) for c in r["candidates"]]}
            f.write(json.dumps(_finite_or_none(rec), default=str, allow_nan=False) + "\n")
    rows = []
    for r in res.incidents:
        chosen = r.get("chosen") or {}
        partition = "(whole table)" if r.get("table_level") else r.get("partition")
        rows.append({"partition": partition, "problems": "; ".join(r.get("detectors") or []),
                     "decision": r["decision"], "action": chosen.get("action"),
                     "tier": chosen.get("tier"), "residual": chosen.get("residual")})
    columns = ["partition", "problems", "decision", "action", "tier", "residual"]
    if any("runbooks" in r for r in res.incidents):  # only when the patrol ran with --runbooks
        from .runbooks import label
        for row, r in zip(rows, res.incidents):
            row["runbook"] = label(r["runbooks"][0]) if r.get("runbooks") else None
        columns.append("runbook")
    if any(empty_amounts(r) for r in res.incidents):  # only when a day that misses its totals has empty amounts
        for row, r in zip(rows, res.incidents):
            row["details"] = empty_amounts(r)
        columns.append("details")
    pd.DataFrame(rows, columns=columns).to_csv(out / "incidents.csv", index=False)
    if res.fixed_table is not None:
        res.fixed_table.to_csv(out / "fixed_version.csv", index=False)
    meta = {"table": table, "days": res.days, "lambda": res.lam, "rows": res.rows, "alpha": 0.01}
    if metadata_report is not None:
        meta["metadata"] = metadata_report.to_dict()
    (out / "dashboard.html").write_text(render(res.incidents, title, run_date=date.today().isoformat(), meta=meta), encoding="utf-8")


def _quoted(name: str) -> str:
    """Quote each dot-separated part of a table name, so `gold.payments` reads as
    schema `gold` table `payments` instead of one identifier."""
    return ".".join('"' + part.replace('"', '""') + '"' for part in name.split("."))


def _quoted_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _is_pushdown_date_type(col_type: str) -> bool:
    t = col_type.upper()
    return t in ("DATE", "TIMESTAMP", "TIMESTAMPTZ") or t.startswith(("TIMESTAMP ", "TIMESTAMP_"))


def _can_pushdown(
    con: duckdb.DuckDBPyConnection,
    sources: list[tuple[str, list]],
    date_col: str,
) -> bool:
    """True only when every source has *date_col* with a native DATE or TIMESTAMP type."""
    for source_sql, params in sources:
        desc = con.execute(f"select * from {source_sql} limit 0", params).description
        cols = {d[0]: str(d[1]).upper() for d in desc}
        col_type = cols.get(date_col)
        if col_type is None or not _is_pushdown_date_type(col_type):
            return False
    return True


def _read_source(
    con: duckdb.DuckDBPyConnection,
    source_sql: str,
    params: list,
    date_col: str,
    since: date | None,
) -> pd.DataFrame:
    if since is not None:
        return con.execute(f"select * from {source_sql} where {_quoted_ident(date_col)} >= ?", [*params, since]).df()
    return con.execute(f"select * from {source_sql}", params).df()


def from_duckdb(
    db: str,
    table: str,
    ref_table: str,
    manifest_table: str,
    days: int | None = None,
    date_col: str = "txn_date",
    today: date | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    since = sql.cutoff(days, today)
    con = duckdb.connect(db, read_only=True)
    try:
        facts_sql, man_sql = _quoted(table), _quoted(manifest_table)
        push = since if (since is not None and _can_pushdown(con, [(facts_sql, []), (man_sql, [])], date_col)) else None
        return (
            _read_source(con, facts_sql, [], date_col, push),
            con.execute(f"select * from {_quoted(ref_table)}").df(),
            _read_source(con, man_sql, [], date_col, push),
        )
    finally:
        con.close()


def _reader_for(path: str) -> str:
    """The DuckDB reader for *path*, picked from its extension.

    DuckDB reads gzip and Zstandard directly. Strip one compression suffix
    only to choose the reader; DuckDB still receives the original path.
    """
    name = Path(path)
    compressed = name.suffix.lower() in (".gz", ".zst")
    suffix = Path(name.stem).suffix.lower() if compressed else name.suffix.lower()
    if suffix in (".csv", ".tsv"):
        return "read_csv_auto"
    if suffix in (".jsonl", ".ndjson"):
        return "read_ndjson_auto"
    if suffix in (".parquet", ".pq") and not compressed:
        return "read_parquet"
    if suffix == ".xls":
        raise ValueError(f"{path!r} is the old binary .xls format: save it as .xlsx and pass that")
    raise ValueError(f"unsupported file type for {path!r}: expected {INPUT_FORMATS}")


def _file_source(con: duckdb.DuckDBPyConnection, path: str, sheet: str | None, alias: str) -> tuple[str, list]:
    """SQL for one file input, and its parameters.

    A workbook has no DuckDB reader function, so it is read here and registered on the connection
    under `alias`; everything downstream then treats it like any other relation.
    """
    if is_workbook(path):
        con.register(alias, read_sheet(path, sheet))
        return _quoted(alias), []
    return f"{_reader_for(path)}(?)", [path]


def from_files(
    facts: str,
    refs: str,
    manifest: str,
    days: int | None = None,
    date_col: str = "txn_date",
    today: date | None = None,
    sheet: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Read facts, refs and manifest straight from CSV, Parquet or JSON Lines files.

    Mirrors from_duckdb for people who export a few files before they have a
    database to point at. The reader follows the extension: .csv/.tsv go through
    DuckDB's ``read_csv_auto``, .parquet/.pq through ``read_parquet``, and
    .jsonl/.ndjson through ``read_ndjson_auto``. CSV, TSV and JSON Lines files
    can also end in .gz or .zst (for example payments.csv.zst). An .xlsx workbook is read with the
    optional `excel` extra, the first sheet unless `sheet` names another.
    """
    if sheet is not None and not any(is_workbook(p) for p in (facts, refs, manifest)):
        # A worksheet name with no workbook behind it used to be dropped in silence, which reads as
        # "the flag did nothing" rather than "there was nothing to apply it to".
        raise ValueError(
            f"--sheet {sheet!r} names a worksheet, but none of --facts-file, --ref-file or "
            "--manifest-file is an .xlsx workbook"
        )
    since = sql.cutoff(days, today)
    con = duckdb.connect()
    try:
        facts_sql, facts_params = _file_source(con, facts, sheet, "dataranger_facts")
        refs_sql, refs_params = _file_source(con, refs, sheet, "dataranger_refs")
        man_sql, man_params = _file_source(con, manifest, sheet, "dataranger_manifest")
        push = (
            since
            if (since is not None and _can_pushdown(con, [(facts_sql, facts_params), (man_sql, man_params)], date_col))
            else None
        )
        return (
            _read_source(con, facts_sql, facts_params, date_col, push),
            con.execute(f"select * from {refs_sql}", refs_params).df(),
            _read_source(con, man_sql, man_params, date_col, push),
        )
    finally:
        con.close()
